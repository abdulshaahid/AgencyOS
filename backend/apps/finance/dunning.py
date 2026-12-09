"""Payment reminders (dunning, Part C.21).

Every day, each open invoice and fee instalment is checked against the reminder schedule
(``settings.REMINDER_DAYS``, days relative to the due date). On a step's day the customer gets an email with the
amount, the due date and a pay-online link; from ``REMINDER_ESCALATE_FROM`` days overdue the record's owner and
the department head are told too. A ``Reminder`` row per (record, step, due date) means a step is never sent
twice, even if the job runs again or the due date is unchanged after a missed run.
"""

import logging
from datetime import date

from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.services import notify

from . import gateway
from .models import Invoice, Reminder

log = logging.getLogger(__name__)


def _step(due: date, today: date) -> int | None:
    days = (today - due).days
    return days if days in settings.REMINDER_DAYS else None


def _phrase(days: int) -> str:
    if days < 0:
        return f"is due in {-days} day{'s' if days != -1 else ''}"
    if days == 0:
        return "is due today"
    return f"is {days} day{'s' if days != 1 else ''} overdue"


def _escalate(owner, department, title: str, body: str, link: str) -> str:
    people = [u for u in (owner, getattr(department, "head", None)) if u is not None and u.is_active]
    if people:
        notify(people, kind="PAYMENT", title=title, body=body, link=link, force_in_app=True)
    return ", ".join(dict.fromkeys(u.full_name or u.email for u in people))[:200]


def _send(rem: Reminder, email: str, subject: str, text: str) -> None:
    try:
        with transaction.atomic():
            rem.save()
    except IntegrityError:
        raise _AlreadySent
    if email:
        try:
            send_mail(subject, text, None, [email])
        except Exception as e:  # noqa: BLE001 - one bad address mustn't stop the run
            log.warning("reminder email failed for %s: %s", email, e)


class _AlreadySent(Exception):
    pass


def run(today: date | None = None) -> dict:
    today = today or timezone.localdate()
    sent = escalated = 0
    for inv in Invoice.objects.filter(kind=Invoice.Kind.INVOICE, status__in=Invoice.OPEN, due_date__isnull=False) \
            .select_related("owner", "department__head", "contact"):
        days = _step(inv.due_date, today)
        if days is None or inv.balance <= 0:
            continue
        rem = Reminder(invoice=inv, level=days, due_date=inv.due_date,
                       sent_to=inv.bill_to_email or getattr(inv.contact, "email", "") or "")
        try:
            link = gateway.link_for_invoice(inv, inv.owner).url
        except Exception:  # noqa: BLE001 - the reminder still goes out without a link
            link = ""
        text = (f"Dear {inv.bill_to_name},\n\nInvoice {inv.number} for ₹{inv.balance:,} {_phrase(days)} "
                f"(due {inv.due_date:%d %b %Y}).\n" + (f"\nPay online: {link}\n" if link else "") +
                "\nIf you've already paid, please ignore this message.\n")
        if days >= settings.REMINDER_ESCALATE_FROM:
            rem.escalated_to = _escalate(inv.owner, inv.department, f"Invoice {inv.number} {_phrase(days)}",
                                         f"{inv.bill_to_name} · ₹{inv.balance:,} outstanding",
                                         f"/finance/invoices/{inv.pk}")
        try:
            _send(rem, rem.sent_to, f"Payment reminder: invoice {inv.number}", text)
        except _AlreadySent:
            continue
        sent += 1
        escalated += bool(rem.escalated_to)

    from apps.academy.models import FeeInstallment

    for inst in FeeInstallment.objects.filter(status__in=["PENDING", "PARTIAL", "OVERDUE"]).select_related(
            "enrolment__student__contact", "enrolment__course", "enrolment__owner", "enrolment__department__head"):
        days = _step(inst.due_date, today)
        due = inst.amount - inst.paid_amount
        if days is None or due <= 0:
            continue
        enr = inst.enrolment
        c = enr.student.contact
        if days > 0 and inst.status != "OVERDUE":
            type(inst).objects.filter(pk=inst.pk).update(status="OVERDUE")
        rem = Reminder(installment=inst, level=days, due_date=inst.due_date, sent_to=c.email or "")
        try:
            link = gateway.link_for_installment(inst, enr.owner).url
        except Exception:  # noqa: BLE001
            link = ""
        text = (f"Dear {c.name},\n\nInstalment {inst.number} of your {enr.course.name} fee, ₹{due:,}, "
                f"{_phrase(days)} (due {inst.due_date:%d %b %Y}).\n" + (f"\nPay online: {link}\n" if link else "") +
                "\nIf you've already paid, please ignore this message.\n")
        if days >= settings.REMINDER_ESCALATE_FROM:
            rem.escalated_to = _escalate(enr.owner, enr.department, f"Fee instalment {_phrase(days)}: {c.name}",
                                         f"{enr.course.name} · instalment {inst.number} · ₹{due:,}",
                                         f"/academy/students/{enr.student_id}")
        try:
            _send(rem, rem.sent_to, f"Fee reminder: {enr.course.name}", text)
        except _AlreadySent:
            continue
        sent += 1
        escalated += bool(rem.escalated_to)
    return {"sent": sent, "escalated": escalated}
