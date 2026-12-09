from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.core.services import log_activity, notify

from .models import Commission, CommissionPlan, Referral

ZERO = Decimal("0")


def _pct(base: Decimal, rate: Decimal) -> Decimal:
    return (base * rate / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def plan_for(day: date, department_id, business_unit_id, basis: str) -> CommissionPlan | None:
    """The most specific active plan: business unit, then department, then company-wide."""
    qs = CommissionPlan.objects.filter(
        Q(effective_to__isnull=True) | Q(effective_to__gte=day), is_active=True, effective_from__lte=day,
        basis__in=[CommissionPlan.Basis.ALL, basis]).filter(
        Q(department__isnull=True) | Q(department_id=department_id)).filter(
        Q(business_unit__isnull=True) | Q(business_unit_id=business_unit_id))
    return max(qs, key=lambda p: (p.business_unit_id is not None, p.department_id is not None,
                                  p.basis != CommissionPlan.Basis.ALL, p.effective_from), default=None)


def _collections(start: date, end: date):
    """(source, type key, label, link, date, amount, dept, bu, salesperson, contact, basis) for every
    collection in the window."""
    from apps.academy.models import FeePayment
    from apps.finance.models import Receipt

    for r in Receipt.objects.filter(date__range=(start, end), is_cancelled=False).select_related(
            "client__account_manager", "contact__owner"):
        seller = (r.client.account_manager if r.client_id else None) or (r.contact.owner if r.contact_id else None)
        yield (r, "finance.receipt", f"Receipt {r.number} · {r.party_name}", f"/finance/receipts/{r.pk}", r.date,
               r.amount + r.tds_deducted, r.department_id, r.business_unit_id, seller, r.contact,
               CommissionPlan.Basis.INVOICES)
    for p in FeePayment.objects.filter(paid_on__range=(start, end)).select_related(
            "enrolment__owner", "enrolment__student__contact", "enrolment__course"):
        e = p.enrolment
        yield (p, "academy.feepayment", f"Fee {p.receipt_no} · {e.student.contact.name}",
               f"/academy/students/{e.student_id}", p.paid_on, p.amount, e.department_id, e.business_unit_id,
               e.owner, e.student.contact, CommissionPlan.Basis.FEES)


def accrue(start: date, end: date, by) -> dict:
    """Create the commissions earned on collections between ``start`` and ``end``. Safe to run repeatedly: a
    collection earns each kind of commission once. Commissions on receipts cancelled since are cancelled while
    still unapproved."""
    if start > end:
        raise ValidationError({"to": "The end date is before the start date."})
    made = {"staff": 0, "partner": 0, "cancelled": 0}
    for src, st, label, link, day, amount, dept, bu, seller, contact, basis in _collections(start, end):
        common = {"source_type": st, "source_id": src.pk, "source_label": label[:160], "source_link": link,
                  "date": day, "department_id": dept, "business_unit_id": bu, "base_amount": amount, "contact": contact}
        plan = plan_for(day, dept, bu, basis)
        if seller is not None and seller.is_active and plan and amount >= plan.min_amount and plan.rate > 0:
            made["staff"] += _create(earner=Commission.Earner.STAFF, user=seller, plan=plan, rate=plan.rate,
                                     amount=_pct(amount, plan.rate), **common)
        ref = Referral.objects.select_related("partner").filter(contact=contact).first() if contact else None
        if ref and ref.partner.is_active and ref.partner.rate > 0:
            made["partner"] += _create(earner=Commission.Earner.PARTNER, partner=ref.partner, rate=ref.partner.rate,
                                       amount=_pct(amount, ref.partner.rate), **common)
    from apps.finance.models import Receipt

    gone = Receipt.objects.filter(is_cancelled=True).values_list("pk", flat=True)
    made["cancelled"] = Commission.objects.filter(source_type="finance.receipt", source_id__in=gone,
                                                  status=Commission.Status.ACCRUED).update(
        status=Commission.Status.CANCELLED, note="The receipt was cancelled.")
    log_activity(by, "commissions.accrued", by, label=f"{start} – {end}", **made)
    return made


def _create(**kw) -> int:
    if kw["amount"] <= 0:
        return 0
    try:
        with transaction.atomic():
            Commission.objects.create(**kw)
    except IntegrityError:
        return 0
    return 1


def _party(c: Commission) -> tuple:
    return ("employee", c.user_id, c.user.full_name) if c.user_id else ("partner", c.partner_id, c.partner.name)


def _keys(c: Commission) -> tuple[str, str]:
    return ("sales_commission", "commission_payable") if c.earner == Commission.Earner.STAFF else (
        "referral_fees", "referral_payable")


def approve(items: list[Commission], by) -> int:
    """Book each commission: Dr commission / referral expense (its department), Cr the payable."""
    from apps.finance import ledger
    from apps.finance.models import EntryKind

    done = 0
    for c in items:
        if c.status != Commission.Status.ACCRUED:
            continue
        expense, payable = _keys(c)

        day = c.date if _open(c.date) else timezone.localdate()  # a closed month books into today

        def build(c=c, expense=expense, payable=payable, day=day):
            return ledger.Draft(date=day,
                                kind=EntryKind.JOURNAL, narration=f"Commission: {c.earner_name} on {c.source_label}",
                                department=c.department, business_unit=c.business_unit,
                                source_label=c.source_label, source_link="/finance/commissions") \
                .dr(ledger.account(expense), c.amount).cr(ledger.account(payable), c.amount, party=_party(c))

        with transaction.atomic():
            e = ledger.post_once(c, "commission", build, by)
            Commission.objects.filter(pk=c.pk).update(status=Commission.Status.APPROVED, approved_by=by,
                                                      approved_at=timezone.now(), journal=e)
        if c.user_id:
            notify(c.user, actor=by, kind="PAYMENT", link="/finance/commissions",
                   title=f"Commission approved: ₹{c.amount:,}", body=c.source_label)
        done += 1
    log_activity(by, "commissions.approved", by, label=f"{done} commissions", count=done)
    return done


def _open(day: date) -> bool:
    from apps.finance import ledger

    try:
        ledger.check_open(day)
        return True
    except ValidationError:
        return False


def pay(items: list[Commission], by, *, pay_from, paid_on: date | None = None, reference: str = "") -> int:
    from apps.finance import ledger
    from apps.finance.models import EntryKind

    if pay_from is None or not pay_from.is_money:
        raise ValidationError({"pay_from_id": "Choose the bank or cash account it's paid from."})
    paid_on = paid_on or timezone.localdate()
    done = 0
    for c in items:
        if c.status != Commission.Status.APPROVED:
            continue
        _, payable = _keys(c)

        def build(c=c, payable=payable):
            return ledger.Draft(date=paid_on, kind=EntryKind.PAYMENT,
                                narration=f"Commission paid: {c.earner_name}" + (f" · {reference}" if reference else ""),
                                department=c.department, business_unit=c.business_unit,
                                source_label=c.source_label, source_link="/finance/commissions") \
                .dr(ledger.account(payable), c.amount, party=_party(c)).cr(pay_from, c.amount)

        with transaction.atomic():
            e = ledger.post_once(c, "commission_paid", build, by)
            Commission.objects.filter(pk=c.pk).update(status=Commission.Status.PAID, payment_journal=e,
                                                      paid_on=paid_on)
        done += 1
    log_activity(by, "commissions.paid", by, label=f"{done} commissions", count=done)
    return done


def cancel(c: Commission, by, reason: str) -> Commission:
    from apps.finance import ledger

    if not (reason or "").strip():
        raise ValidationError({"reason": "Say why."})
    if c.status == Commission.Status.PAID:
        raise ValidationError("A paid commission can't be cancelled; recover it from the next payout.")
    if c.status == Commission.Status.CANCELLED:
        return c
    with transaction.atomic():
        if c.status == Commission.Status.APPROVED:
            ledger.unpost(c, by, reason=reason, purpose="commission")
        Commission.objects.filter(pk=c.pk).update(status=Commission.Status.CANCELLED, note=reason[:300])
    c.refresh_from_db()
    log_activity(by, "commission.cancelled", c, label=c.source_label, reason=reason)
    return c
