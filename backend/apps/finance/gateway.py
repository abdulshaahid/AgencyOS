"""Online payment links and their reconciliation (Part C.20).

Razorpay is used when ``RAZORPAY_KEY_ID`` / ``RAZORPAY_KEY_SECRET`` are configured; otherwise a built-in *test
mode* provider issues links to the app's own ``/pay/<token>`` page, where a test payment can be simulated. Both
reconcile the same way: the gateway calls ``/api/payments/razorpay/webhook``; the request's HMAC-SHA256 signature
(``X-Razorpay-Signature``) over the raw body must match the webhook secret; each event is stored once
(``GatewayEvent.event_id``), so a redelivered event never records a second receipt.
"""

import base64
import hashlib
import hmac
import json
import logging
import secrets
import urllib.request
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.core.services import log_activity, notify

from .models import GatewayEvent, Invoice, PaymentLink

log = logging.getLogger(__name__)
LINK_DAYS = 15


def _cfg(name: str) -> str:
    return getattr(settings, name, "") or ""


def webhook_secret() -> str:
    return _cfg("RAZORPAY_WEBHOOK_SECRET") or ("test-mode-webhook-secret" if not live() else "")


def live() -> bool:
    """Real Razorpay: keys configured and the ``integrations.razorpay`` flag switched on company-wide."""
    from apps.core.models import FeatureFlag

    return bool(_cfg("RAZORPAY_KEY_ID") and _cfg("RAZORPAY_KEY_SECRET")) and FeatureFlag.objects.filter(
        key="integrations.razorpay", enabled=True).exists()


def sign(body: bytes, secret: str | None = None) -> str:
    return hmac.new((secret or webhook_secret()).encode(), body, hashlib.sha256).hexdigest()


def verify(body: bytes, signature: str) -> bool:
    secret = webhook_secret()
    return bool(secret and signature) and hmac.compare_digest(sign(body, secret), signature)


# ------------------------------------------------------------------ providers
class TestProvider:
    name = "test"

    def create(self, link: PaymentLink) -> tuple[str, str]:
        return f"plink_test_{link.token}", f"{settings.APP_URL}/pay/{link.token}"

    def cancel(self, link: PaymentLink) -> None:
        return None


class RazorpayProvider:
    name = "razorpay"
    base = "https://api.razorpay.com/v1"

    def _call(self, method: str, path: str, body: dict | None = None) -> dict:
        auth = base64.b64encode(f"{_cfg('RAZORPAY_KEY_ID')}:{_cfg('RAZORPAY_KEY_SECRET')}".encode()).decode()
        req = urllib.request.Request(f"{self.base}{path}", method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310 - fixed https endpoint
            return json.loads(resp.read() or b"{}")

    def create(self, link: PaymentLink) -> tuple[str, str]:
        data = self._call("POST", "/payment_links", {
            "amount": int(link.amount * 100), "currency": "INR", "accept_partial": False,
            "description": link.description[:2048], "reference_id": link.token,
            "expire_by": int(link.expires_at.timestamp()) if link.expires_at else None,
            "customer": {k: v for k, v in (("name", link.customer_name), ("email", link.customer_email),
                                            ("contact", link.customer_phone)) if v},
            "notify": {"sms": False, "email": False}, "reminder_enable": False,
            "callback_url": f"{settings.APP_URL}/pay/{link.token}", "callback_method": "get"})
        return data["id"], data["short_url"]

    def cancel(self, link: PaymentLink) -> None:
        self._call("POST", f"/payment_links/{link.provider_link_id}/cancel")


def provider():
    return RazorpayProvider() if live() else TestProvider()


# ------------------------------------------------------------------ links
def _open_link(**kw) -> PaymentLink | None:
    return PaymentLink.objects.filter(status=PaymentLink.Status.CREATED, expires_at__gt=timezone.now(), **kw).first()


def link_for_invoice(inv: Invoice, by) -> PaymentLink:
    if inv.kind != Invoice.Kind.INVOICE or inv.status not in Invoice.OPEN:
        raise ValidationError("Only an issued, unpaid invoice can be paid online.")
    existing = _open_link(invoice=inv, amount=inv.balance)
    if existing:
        return existing
    PaymentLink.objects.filter(invoice=inv, status=PaymentLink.Status.CREATED).update(
        status=PaymentLink.Status.CANCELLED)
    contact = inv.contact
    link = _create(kind=PaymentLink.Kind.INVOICE, invoice=inv, amount=inv.balance,
                   description=f"Invoice {inv.number}", customer_name=inv.bill_to_name,
                   customer_email=inv.bill_to_email or getattr(contact, "email", "") or "",
                   customer_phone=getattr(contact, "phone", "") or (inv.client.contact_phone if inv.client_id else ""),
                   by=by)
    Invoice.objects.filter(pk=inv.pk).update(payment_link_url=link.url, payment_link_id=link.provider_link_id)
    log_activity(by, "invoice.payment_link", inv, label=inv.number, amount=str(link.amount))
    return link


def link_for_installment(inst, by) -> PaymentLink:
    if inst.status in ("PAID", "WAIVED"):
        raise ValidationError("This instalment is already settled.")
    due = inst.amount - inst.paid_amount
    existing = _open_link(installment=inst, amount=due)
    if existing:
        return existing
    PaymentLink.objects.filter(installment=inst, status=PaymentLink.Status.CREATED).update(
        status=PaymentLink.Status.CANCELLED)
    enr = inst.enrolment
    c = enr.student.contact
    link = _create(kind=PaymentLink.Kind.INSTALMENT, installment=inst, amount=due,
                   description=f"{enr.course.name}: instalment {inst.number}", customer_name=c.name,
                   customer_email=c.email or "", customer_phone=c.phone or "", by=by)
    log_activity(by, "fee.payment_link", enr, label=c.name, amount=str(due))
    return link


def _create(*, by, **kw) -> PaymentLink:
    if kw["amount"] <= 0:
        raise ValidationError("Nothing is outstanding.")
    p = provider()
    link = PaymentLink(token=secrets.token_urlsafe(16)[:22], provider=p.name, created_by=by,
                       expires_at=timezone.now() + timedelta(days=LINK_DAYS), **kw)
    try:
        link.provider_link_id, link.url = p.create(link)
    except Exception as e:  # noqa: BLE001 - surface a clean error; nothing is saved
        log.warning("payment link creation failed: %s", e)
        raise ValidationError("The payment gateway didn't respond; try again in a minute.")
    link.save()
    return link


def cancel(link: PaymentLink, by) -> PaymentLink:
    if link.status != PaymentLink.Status.CREATED:
        raise ValidationError("This link can't be cancelled.")
    try:
        provider().cancel(link)
    except Exception as e:  # noqa: BLE001
        log.warning("payment link cancel failed: %s", e)
    PaymentLink.objects.filter(pk=link.pk).update(status=PaymentLink.Status.CANCELLED)
    if link.invoice_id:
        Invoice.objects.filter(pk=link.invoice_id, payment_link_id=link.provider_link_id).update(
            payment_link_url="", payment_link_id="")
    link.refresh_from_db()
    return link


# ------------------------------------------------------------------ webhook
def handle(body: bytes, signature: str, event_id: str) -> tuple[int, str]:
    """Verify and process one webhook delivery. Returns (HTTP status, outcome)."""
    if not verify(body, signature):
        return 400, "Signature mismatch."
    try:
        payload = json.loads(body)
    except ValueError:
        return 400, "Not JSON."
    event = payload.get("event", "")
    event_id = event_id or hashlib.sha256(body).hexdigest()[:40]
    try:
        with transaction.atomic():
            ev = GatewayEvent.objects.create(provider="razorpay", event_id=event_id[:80], event=event[:60],
                                             payload=payload)
    except IntegrityError:
        return 200, "Already processed."
    outcome = "Ignored."
    if event == "payment_link.paid":
        outcome = _paid(payload)
    elif event in ("payment_link.cancelled", "payment_link.expired"):
        lid = payload.get("payload", {}).get("payment_link", {}).get("entity", {}).get("id", "")
        n = PaymentLink.objects.filter(provider_link_id=lid, status=PaymentLink.Status.CREATED).update(
            status=PaymentLink.Status.EXPIRED if event.endswith("expired") else PaymentLink.Status.CANCELLED)
        outcome = f"Link {'updated' if n else 'not open'}."
    GatewayEvent.objects.filter(pk=ev.pk).update(processed_at=timezone.now(), outcome=outcome[:300])
    return 200, outcome


def _paid(payload: dict) -> str:
    from apps.academy import services as academy
    from apps.academy.models import FeePayment

    from . import services

    p = payload.get("payload", {})
    plink = p.get("payment_link", {}).get("entity", {})
    pay = p.get("payment", {}).get("entity", {})
    with transaction.atomic():
        link = PaymentLink.objects.select_for_update().filter(provider_link_id=plink.get("id", "")).first()
        if link is None:
            return "Unknown link."
        if link.status == PaymentLink.Status.PAID:
            return "Already reconciled."
        amount = (Decimal(str(plink.get("amount_paid") or pay.get("amount") or 0)) / 100).quantize(Decimal("0.01"))
        pay_id = (pay.get("id") or "")[:60]
        by = link.created_by
        today = timezone.localdate()
        try:
            with transaction.atomic():
                if link.kind == PaymentLink.Kind.INVOICE:
                    inv = link.invoice
                    amt = min(amount, inv.balance)
                    r = services.record_receipt({
                        "date": today, "client_id": inv.client_id, "contact_id": inv.contact_id, "amount": amount,
                        "mode": "ONLINE", "reference": pay_id, "gateway_payment_id": pay_id,
                        "notes": f"Paid online via link {link.provider_link_id}",
                        "allocations": [{"invoice_id": inv.pk, "amount": amt}] if amt > 0 else []}, by)
                    link.receipt = r
                    notify_to, label = inv.owner, inv.number
                else:
                    inst = link.installment
                    fp = academy.record_payment(by, inst.enrolment, amount=amount, mode=FeePayment.Mode.ONLINE,
                                                reference=pay_id, notes="Paid online")
                    link.fee_payment = fp
                    notify_to, label = inst.enrolment.owner, inst.enrolment.student.contact.name
        except ValidationError as e:  # e.g. already settled by hand: keep the money visible for follow-up
            link.status, link.paid_at, link.provider_payment_id = PaymentLink.Status.PAID, timezone.now(), pay_id
            link.error = f"Paid but not reconciled: {e.detail}"[:300]
            link.save()
            for u in _accounts_staff():
                notify(u, kind="PAYMENT", link="/finance/receipts", title="An online payment needs manual matching",
                       body=f"{link.description} · ₹{amount:,} · {pay_id}")
            return link.error
        link.status, link.paid_at, link.provider_payment_id = PaymentLink.Status.PAID, timezone.now(), pay_id
        link.save()
    if notify_to:
        notify(notify_to, kind="PAYMENT", title=f"Online payment received · {label}", body=f"₹{amount:,} ({pay_id})",
               link=f"/finance/invoices/{link.invoice_id}" if link.invoice_id else "/academy")
    return "Reconciled."


def _accounts_staff():
    from apps.accounts.models import User

    return User.objects.with_permission("finance.create").filter(is_active=True)[:10]


def test_payment_payload(link: PaymentLink) -> tuple[bytes, str, str]:
    """A Razorpay-shaped ``payment_link.paid`` event for a test-mode link, signed like the real one."""
    pay_id = f"pay_test_{secrets.token_hex(6)}"
    body = json.dumps({"event": "payment_link.paid", "payload": {
        "payment_link": {"entity": {"id": link.provider_link_id, "amount_paid": int(link.amount * 100),
                                    "status": "paid", "reference_id": link.token}},
        "payment": {"entity": {"id": pay_id, "amount": int(link.amount * 100), "method": "upi"}}}}).encode()
    return body, sign(body), f"evt_test_{secrets.token_hex(8)}"


def expire_if_due(link: PaymentLink) -> None:
    if link.status == PaymentLink.Status.CREATED and link.expires_at and link.expires_at <= timezone.now():
        PaymentLink.objects.filter(pk=link.pk, status=PaymentLink.Status.CREATED).update(
            status=PaymentLink.Status.EXPIRED)
        link.status = PaymentLink.Status.EXPIRED
