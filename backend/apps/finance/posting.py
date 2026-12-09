"""Automatic ledger postings from the divisions (SRS 5.9.8: every transaction tagged with its department, business
unit and source record).

Each function is idempotent per source record (``ledger.post_once``) and is called inside the module's own
transaction, so a fee is never recorded without its journal. Division collections not invoiced through Finance are
GST-inclusive at the rate in ``finance.source_gst`` (default 18%, intra-state). ``backfill()`` posts records that
existed before the ledger.
"""

from decimal import Decimal

from . import defaults, ledger
from .ledger import Draft, money
from .models import EntryKind


def _income_with_gst(d: Draft, income, gross: Decimal, module: str, sign: int = 1, *, party=(), description=""):
    taxable, cgst, sgst = ledger.inclusive_split(gross, ledger.source_gst_rate(module))
    d.cr(income, sign * taxable, party=party, description=description)
    d.cr(ledger.account("cgst_out"), sign * cgst)
    d.cr(ledger.account("sgst_out"), sign * sgst)


# ------------------------------------------------------------------------------------------------ academy
def academy_fee_payment(p, by):
    enr = p.enrolment

    def build():
        contact = enr.student.contact
        party = ("contact", contact.pk, contact.name)
        d = Draft(date=p.paid_on, kind=EntryKind.RECEIPT, department=enr.department, business_unit=enr.business_unit,
                  narration=f"Course fee {p.receipt_no} · {contact.name} · {enr.course.name}",
                  source_label=p.receipt_no, source_link=f"/academy/students/{enr.student_id}")
        d.dr(ledger.money_account(p.mode), p.amount, party=party, description=p.reference)
        _income_with_gst(d, ledger.account("income_academy"), p.amount, "academy", party=party)
        return d

    return ledger.post_once(p, "receipt", build, by)


def academy_refund(r, by):
    enr = r.enrolment

    def build():
        contact = enr.student.contact
        party = ("contact", contact.pk, contact.name)
        d = Draft(date=r.paid_on, kind=EntryKind.REFUND, department=enr.department, business_unit=enr.business_unit,
                  narration=f"Fee refund · {contact.name} · {enr.course.name}",
                  source_label=f"Refund {r.pk}", source_link=f"/academy/students/{enr.student_id}")
        _income_with_gst(d, ledger.account("income_academy"), r.amount, "academy", sign=-1, party=party)
        d.cr(ledger.money_account(r.mode), r.amount, party=party, description=r.reference)
        return d

    return ledger.post_once(r, "refund", build, by)


def _academy_expense_draft(e):
    acct = ledger.account(defaults.ACADEMY_EXPENSE.get(e.category, "misc_expense"))
    d = Draft(date=e.date, kind=EntryKind.EXPENSE, department=e.department, business_unit=e.business_unit,
              narration=f"Academy expense · {e.get_category_display()}" + (f" · {e.description}" if e.description else ""),
              source_label=e.get_category_display(), source_link="/academy?tab=report")
    d.dr(acct, e.amount, description=e.description)
    d.cr(ledger.account("bank"), e.amount)
    return d


def academy_expense(e, by, *, changed: bool = False):
    if changed:
        return ledger.repost(e, "expense", lambda: _academy_expense_draft(e), by, reason="Expense corrected")
    return ledger.post_once(e, "expense", lambda: _academy_expense_draft(e), by)


def academy_expense_deleted(e, by):
    return ledger.unpost(e, by, reason="Expense deleted", purpose="expense")


# ------------------------------------------------------------------------------------------------ projects
def project_receipt(r, by):
    """A receipt on a project payment. If Finance invoiced that payment, the (pre-GST) amount is grossed up by the
    invoice's tax and applied to it; otherwise it's income."""
    from . import services
    from .models import Invoice, Receipt

    if Receipt.objects.filter(number=r.number).exists():
        return None
    project = r.project
    inv = Invoice.objects.filter(source_type="projects.projectpayment", source_id=r.payment_id,
                                 status__in=Invoice.OPEN, kind=Invoice.Kind.INVOICE).first()
    if inv is not None and inv.taxable_value:
        gross = money(r.amount * inv.total / inv.taxable_value)
        pay = r.payment
        if pay.received_amount >= pay.amount or gross > inv.balance:
            gross = inv.balance if pay.received_amount >= pay.amount else min(gross, inv.balance)
        return services.record_receipt({
            "amount": str(gross), "date": r.received_on.isoformat(), "mode": r.mode, "reference": r.reference,
            "client_id": project.client_id, "allocations": [{"invoice_id": inv.pk, "amount": str(gross)}],
            "notes": f"{project.name} · {pay.label}"}, by, source=r, number=r.number, sync_sources=False)

    def build():
        party = ("client", project.client_id, project.client.name)
        d = Draft(date=r.received_on, kind=EntryKind.RECEIPT, department=project.department,
                  business_unit=project.business_unit, narration=f"Project receipt {r.number} · {project.name}",
                  source_label=r.number, source_link=f"/projects/{project.pk}?view=finance")
        d.dr(ledger.money_account(r.mode), r.amount, party=party, description=r.reference)
        d.cr(ledger.income_account_for(project.department, project.business_unit), r.amount, party=party,
             description=r.payment.label)
        return d

    return ledger.post_once(r, "receipt", build, by)


def project_expense(e, by):
    project = e.project

    def build():
        acct = ledger.account(defaults.PROJECT_EXPENSE.get(e.category, "misc_expense"))
        who = e.submitted_by
        d = Draft(date=e.date, kind=EntryKind.EXPENSE, department=project.department,
                  business_unit=project.business_unit,
                  narration=f"Project expense · {project.name} · {e.get_category_display()}",
                  source_label=e.get_category_display(), source_link=f"/projects/{project.pk}?view=finance")
        d.dr(acct, e.amount, description=getattr(e, "description", "") or "")
        d.cr(ledger.account("reimbursements_payable"), e.amount,
             party=("employee", who.pk, who.full_name) if who else ())
        return d

    return ledger.post_once(e, "expense", build, by)


# ------------------------------------------------------------------------------------------------ recruitment
def candidate_fee_paid(fee, by):
    def build():
        contact = fee.candidate.contact
        party = ("contact", contact.pk, contact.name)
        d = Draft(date=fee.paid_on, kind=EntryKind.RECEIPT, department=fee.department,
                  business_unit=fee.business_unit,
                  narration=f"Candidate {fee.get_kind_display().lower()} {fee.receipt_number} · {contact.name}",
                  source_label=fee.receipt_number or "", source_link=f"/recruitment/candidates/{fee.candidate_id}")
        d.dr(ledger.money_account(fee.mode), fee.amount, party=party, description=fee.reference)
        _income_with_gst(d, ledger.account("income_recruitment"), fee.amount, "recruitment", party=party)
        return d

    return ledger.post_once(fee, "receipt", build, by)


def candidate_fee_refunded(fee, by):
    def build():
        contact = fee.candidate.contact
        party = ("contact", contact.pk, contact.name)
        d = Draft(date=fee.closed_on or fee.paid_on, kind=EntryKind.REFUND, department=fee.department,
                  business_unit=fee.business_unit, narration=f"Candidate fee refunded · {contact.name}",
                  source_label=fee.receipt_number or "", source_link=f"/recruitment/candidates/{fee.candidate_id}")
        _income_with_gst(d, ledger.account("income_recruitment"), fee.amount, "recruitment", sign=-1, party=party)
        d.cr(ledger.money_account(fee.mode), fee.amount, party=party)
        return d

    return ledger.post_once(fee, "refund", build, by)


# ------------------------------------------------------------------------------------------------ admissions
def service_fee_payment(p, by):
    fee = p.fee

    def build():
        contact = fee.applicant.contact
        party = ("contact", contact.pk, contact.name)
        d = Draft(date=p.paid_on, kind=EntryKind.RECEIPT, department=fee.department, business_unit=fee.business_unit,
                  narration=f"Service fee {p.receipt_number} · {contact.name} · {fee.description}",
                  source_label=p.receipt_number, source_link=f"/admissions/students/{fee.applicant_id}?tab=fees")
        d.dr(ledger.money_account(p.mode), p.amount, party=party, description=p.reference)
        _income_with_gst(d, ledger.account("income_admissions"), p.amount, "admissions", party=party)
        return d

    return ledger.post_once(p, "receipt", build, by)


# ------------------------------------------------------------------------------------------------ backfill
def backfill(by) -> dict:
    """Post every division record that has no journal yet (oldest first). Safe to run repeatedly."""
    from apps.academy.models import AcademyExpense, FeePayment, Refund
    from apps.admissions.models import ServiceFeePayment
    from apps.projects.models import ProjectExpense, ProjectReceipt
    from apps.recruitment.models import RegistrationFee

    out = {}
    jobs = [
        ("academy_fees", FeePayment.objects.select_related("enrolment__student__contact", "enrolment__course")
         .order_by("paid_on", "id"), academy_fee_payment),
        ("academy_refunds", Refund.objects.filter(status=Refund.Status.PAID).order_by("paid_on", "id"),
         academy_refund),
        ("academy_expenses", AcademyExpense.objects.order_by("date", "id"), academy_expense),
        ("project_receipts", ProjectReceipt.objects.select_related("project__client", "payment")
         .order_by("received_on", "id"), project_receipt),
        ("project_expenses", ProjectExpense.objects.filter(status=ProjectExpense.Status.APPROVED)
         .order_by("date", "id"), project_expense),
        ("candidate_fees", RegistrationFee.objects.filter(status__in=["PAID", "REFUNDED"]).exclude(paid_on=None)
         .order_by("paid_on", "id"), candidate_fee_paid),
        ("service_fees", ServiceFeePayment.objects.select_related("fee__applicant__contact").order_by("paid_on", "id"),
         service_fee_payment),
    ]
    for name, qs, fn in jobs:
        n = 0
        for obj in qs:
            if fn(obj, by) is not None:
                n += 1
        out[name] = n
    for fee in RegistrationFee.objects.filter(status="REFUNDED").exclude(paid_on=None):
        candidate_fee_refunded(fee, by)
    return out

