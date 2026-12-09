"""Education consultancy rules: registering a student, counselling, applications from shortlist to confirmed
admission, joining, and service fees."""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.automation.engine import emit
from apps.automation.models import Trigger
from apps.core.numbering import financial_year, next_code
from apps.core.services import log_activity
from apps.documents import services as docs
from apps.documents.models import ChecklistTemplate

from .models import (AdmissionApplication, Applicant, ApplicantDocument, CounsellingSession, Destination,
                     ServiceFee, ServiceFeePayment, StudentVisa)

S = AdmissionApplication.Status
ZERO = Decimal("0.00")


def money(v) -> Decimal:
    return Decimal(str(v or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def default_destination(department) -> str:
    from apps.core.models import SystemSetting

    abroad = set(SystemSetting.get("admissions.abroad_departments", ["SAC"]) or ["SAC"])
    return Destination.ABROAD if department is not None and department.code in abroad else Destination.INDIA


def _checklist(a: Applicant, country: str = "", by=None) -> int:
    return docs.apply_checklist(a, doc_model=ApplicantDocument, owner_field="applicant", department=a.department,
                                applies_to=ChecklistTemplate.AppliesTo.APPLICANT, track=a.destination,
                                country=country, by=by)


def _docs_of(a: Applicant):
    return ApplicantDocument.objects.filter(applicant=a).select_related("document_type")


@transaction.atomic
def register(by, *, contact, lead=None, department, business_unit=None, owner=None, destination: str = "",
             fields: dict | None = None) -> Applicant:
    from apps.crm import services as crm
    from apps.crm.models import ContactRelationship

    existing = Applicant.objects.filter(contact=contact, department=department).first()
    if existing is not None:
        raise ValidationError({"contact_id": f"{contact.name} is already registered as {existing.code}."})
    owner = owner or (lead.owner if lead else None) or by
    a = Applicant(contact=contact, lead=lead, department=department, business_unit=business_unit, owner=owner,
                  team=getattr(owner, "team", None), destination=destination or default_destination(department),
                  registered_on=timezone.localdate(), created_by=by, updated_by=by,
                  code=next_code(f"applicant:{department.code}", f"{department.code}-S-", 5))
    for k, v in (fields or {}).items():
        setattr(a, k, v)
    a.save()
    crm.ensure_relationship(contact, department, business_unit, ContactRelationship.Kind.STUDENT, owner)
    _checklist(a)
    log_activity(by, "applicant.registered", a, label=f"{a.code} {contact.name}", destination=a.destination)
    return a


def log_session(a: Applicant, by, data: dict) -> CounsellingSession:
    summary = (data.get("summary") or "").strip()
    if not summary:
        raise ValidationError({"summary": "Write what was discussed."})
    held_at = data.get("held_at") or timezone.now()
    if held_at > timezone.now():
        raise ValidationError({"held_at": "Log sessions after they happen."})
    s = CounsellingSession.objects.create(
        applicant=a, counsellor=by, held_at=held_at, mode=data.get("mode") or CounsellingSession.Mode.IN_PERSON,
        duration_minutes=int(data.get("duration_minutes") or 30), summary=summary,
        recommendations=data.get("recommendations") or "", next_steps=(data.get("next_steps") or "")[:300])
    nxt = data.get("next_follow_up_on")
    if nxt:
        if nxt < timezone.localdate():
            raise ValidationError({"next_follow_up_on": "Choose a date from today."})
        a.next_follow_up_on = nxt
        a.save(update_fields=["next_follow_up_on", "updated_at"])
    log_activity(by, "applicant.counselled", a, label=a.code, mode=s.mode)
    return s


@transaction.atomic
def add_application(by, a: Applicant, program, intake: str) -> AdmissionApplication:
    intake = (intake or "").strip()
    if not intake:
        raise ValidationError({"intake": "Which intake?"})
    if a.status in (Applicant.Status.CLOSED, Applicant.Status.ENROLLED):
        raise ValidationError(f"{a.contact.name}'s file is {a.get_status_display().lower()}.")
    if not program.is_active or not program.institution.is_active:
        raise ValidationError({"program_id": "This programme isn't open for applications."})
    inst = program.institution
    if inst.department_id != a.department_id:
        raise ValidationError({"program_id": "That institution is listed by another division."})
    if (inst.country or "").lower() == "india" and a.destination == Destination.ABROAD:
        raise ValidationError({"program_id": "Choose an institution abroad for a study-abroad student."})
    if AdmissionApplication.objects.filter(applicant=a, program=program, intake__iexact=intake).exists():
        raise ValidationError({"program_id": "Already applying to this programme for that intake."})
    app = AdmissionApplication.objects.create(
        applicant=a, program=program, institution=inst, intake=intake, status=S.SHORTLISTED,
        status_changed_at=timezone.now(), department=a.department, business_unit=a.business_unit, owner=a.owner,
        team=a.team, created_by=by, updated_by=by)
    if a.status == Applicant.Status.COUNSELLING:
        Applicant.objects.filter(pk=a.pk).update(status=Applicant.Status.APPLYING, updated_at=timezone.now())
    if a.destination == Destination.ABROAD and inst.country:
        _checklist(a, inst.country, by)
    log_activity(by, "admission.shortlisted", app, label=f"{a.code} → {program.name}", intake=intake)
    return app


TRANSITIONS = {
    S.SHORTLISTED: {S.SUBMITTED, S.WITHDRAWN},
    S.SUBMITTED: {S.CONDITIONAL_OFFER, S.OFFER, S.REJECTED, S.WITHDRAWN, S.DEFERRED},
    S.CONDITIONAL_OFFER: {S.OFFER, S.ACCEPTED, S.REJECTED, S.WITHDRAWN},
    S.OFFER: {S.ACCEPTED, S.WITHDRAWN, S.DEFERRED},
    S.ACCEPTED: {S.FEE_PAID, S.WITHDRAWN},
    S.FEE_PAID: {S.CONFIRMED, S.WITHDRAWN},
    S.DEFERRED: {S.WITHDRAWN},
    S.CONFIRMED: set(), S.REJECTED: set(), S.WITHDRAWN: set(),
}


def _day(v, field) -> date | None:
    return docs._day(v, field)


def visa_for(app: AdmissionApplication):
    return StudentVisa.objects.filter(applicant=app.applicant, status=StudentVisa.Status.APPROVED,
                                      country__iexact=app.institution.country).order_by("-decision_on").first()


def _set(app, status, by, note="", **extra):
    before = app.status
    app.status, app.status_changed_at, app.updated_by = status, timezone.now(), by
    if status in (S.REJECTED, S.WITHDRAWN, S.DEFERRED):
        app.closed_reason = note[:300]
    app.save()
    log_activity(by, "admission.status", app, label=f"{app.applicant.code} → {app.program.name}",
                 **{"from": before, "to": status}, note=note, **extra)


@transaction.atomic
def move(app: AdmissionApplication, by, status: str, data: dict) -> AdmissionApplication:
    note = (data.get("note") or "").strip()
    today = timezone.localdate()
    if status not in S.values:
        raise ValidationError({"status": "Unknown status."})
    if status not in TRANSITIONS[app.status]:
        raise ValidationError({"status": f"Can't move from {app.get_status_display().lower()} to "
                                         f"{S(status).label.lower()}."})
    a = app.applicant
    if status in (S.REJECTED, S.WITHDRAWN, S.DEFERRED) and not note:
        raise ValidationError({"note": "Say why."})
    if status == S.SUBMITTED:
        missing = docs.outstanding(_docs_of(a))
        if missing:
            raise ValidationError({"status": "Collect and verify these documents first: " + ", ".join(missing) + "."})
        app.submitted_on = _day(data.get("submitted_on"), "submitted_on") or today
        app.reference = (data.get("reference") or app.reference)[:60]
    if status in (S.CONDITIONAL_OFFER, S.OFFER):
        app.offer_on = app.offer_on or _day(data.get("offer_on"), "offer_on") or today
        app.offer_expires_on = _day(data.get("offer_expires_on"), "offer_expires_on") or app.offer_expires_on
        if status == S.CONDITIONAL_OFFER:
            cond = (data.get("offer_conditions") or "").strip()
            if not cond:
                raise ValidationError({"offer_conditions": "What are the conditions?"})
            app.offer_conditions = cond
    if status == S.ACCEPTED:
        app.accepted_on = _day(data.get("accepted_on"), "accepted_on") or today
    if status == S.FEE_PAID:
        amount = money(data.get("fee_amount"))
        if amount <= 0:
            raise ValidationError({"fee_amount": "How much was paid to the institution?"})
        app.fee_amount, app.fee_paid_on = amount, _day(data.get("fee_paid_on"), "fee_paid_on") or today
        app.fee_currency = (data.get("fee_currency") or app.program.currency or "INR")[:3].upper()
        if app.fee_paid_on > today:
            raise ValidationError({"fee_paid_on": "Can't be in the future."})
    if status == S.CONFIRMED:
        if a.destination == Destination.ABROAD and visa_for(app) is None:
            raise ValidationError({"status": f"Record the approved {app.institution.country} student visa first."})
        app.confirmed_on = _day(data.get("confirmed_on"), "confirmed_on") or today
    _set(app, status, by, note)
    if status == S.CONFIRMED:
        for other in a.applications.filter(status__in=AdmissionApplication.OPEN).exclude(pk=app.pk):
            _set(other, S.WITHDRAWN, by, f"Admission confirmed at {app.institution.name}")
        Applicant.objects.filter(pk=a.pk).update(status=Applicant.Status.ADMITTED, updated_at=timezone.now())
        emit(Trigger.ADMISSION_CONFIRMED, app, actor=by, application=app, applicant=a, person=a.contact.name,
             assignee=a.owner, link=f"/admissions/students/{a.pk}")
    return app


def mark_joined(a: Applicant, by, joined_on=None) -> Applicant:
    if a.status != Applicant.Status.ADMITTED:
        raise ValidationError("Confirm an admission first.")
    joined_on = joined_on or timezone.localdate()
    if joined_on > timezone.localdate():
        raise ValidationError({"joined_on": "Record it on or after the day."})
    if a.destination == Destination.ABROAD:
        visa = a.visas.filter(status=StudentVisa.Status.APPROVED).order_by("-decision_on").first()
        if visa is None or visa.travel_date is None:
            raise ValidationError("Record the student's travel on the visa case first.")
    a.status, a.joined_on, a.updated_by = Applicant.Status.ENROLLED, joined_on, by
    a.save()
    log_activity(by, "applicant.joined", a, label=a.code)
    return a


def set_status(a: Applicant, by, status: str, note: str = "") -> Applicant:
    note = (note or "").strip()
    if status not in (Applicant.Status.ON_HOLD, Applicant.Status.CLOSED, Applicant.Status.COUNSELLING):
        raise ValidationError({"status": "Put on hold, close or reopen."})
    if status != Applicant.Status.COUNSELLING and not note:
        raise ValidationError({"note": "Say why."})
    before = a.status
    if status == Applicant.Status.COUNSELLING:
        status = Applicant.Status.APPLYING if a.applications.filter(status__in=AdmissionApplication.OPEN).exists() \
            else Applicant.Status.COUNSELLING
    a.status, a.updated_by = status, by
    a.save()
    if status == Applicant.Status.CLOSED:
        for app in a.applications.filter(status__in=AdmissionApplication.OPEN):
            _set(app, S.WITHDRAWN, by, f"File closed: {note}")
    log_activity(by, "applicant.status", a, label=a.code, **{"from": before, "to": status}, note=note)
    return a


# ------------------------------------------------------------------ service fees
def add_fee(by, a: Applicant, data: dict) -> ServiceFee:
    amount = money(data.get("amount"))
    desc = (data.get("description") or "").strip()
    if amount <= 0:
        raise ValidationError({"amount": "Enter the amount."})
    if not desc:
        raise ValidationError({"description": "What is the fee for?"})
    fee = ServiceFee.objects.create(applicant=a, description=desc[:200], amount=amount, due_on=data.get("due_on"),
                                    department=a.department, business_unit=a.business_unit, owner=a.owner,
                                    team=a.team, created_by=by, updated_by=by)
    log_activity(by, "service_fee.added", a, label=a.code, amount=str(amount), description=desc)
    return fee


@transaction.atomic
def pay(fee: ServiceFee, by, data: dict) -> ServiceFeePayment:
    fee = ServiceFee.objects.select_for_update().get(pk=fee.pk)
    if fee.status in (ServiceFee.Status.PAID, ServiceFee.Status.WAIVED):
        raise ValidationError("Nothing is due on this fee.")
    amount = money(data.get("amount") or fee.balance)
    if amount <= 0 or amount > fee.balance:
        raise ValidationError({"amount": f"Enter up to ₹{fee.balance:,.2f}."})
    mode = data.get("mode") or ""
    if mode not in ServiceFeePayment.Mode.values:
        raise ValidationError({"mode": "How was it paid?"})
    paid_on = data.get("paid_on") or timezone.localdate()
    if paid_on > timezone.localdate():
        raise ValidationError({"paid_on": "Can't be in the future."})
    dept, fy = fee.department.code, financial_year(paid_on)
    p = ServiceFeePayment.objects.create(fee=fee, amount=amount, paid_on=paid_on, mode=mode,
                                         reference=(data.get("reference") or "")[:80], received_by=by,
                                         receipt_number=next_code(f"sfee:{dept}:{fy}", f"{dept}/SF/{fy}/", 4))
    fee.paid_amount = fee.paid_amount + amount
    fee.status = ServiceFee.Status.PAID if fee.paid_amount >= fee.amount else ServiceFee.Status.PARTIAL
    fee.updated_by = by
    fee.save()
    log_activity(by, "service_fee.paid", fee.applicant, label=p.receipt_number, amount=str(amount))
    from apps.finance import posting

    posting.service_fee_payment(p, by)
    return p


def waive(fee: ServiceFee, by, reason: str) -> ServiceFee:
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError({"reason": "Say why."})
    if fee.status != ServiceFee.Status.DUE:
        raise ValidationError("Only unpaid fees can be waived.")
    fee.status, fee.waived_reason, fee.updated_by = ServiceFee.Status.WAIVED, reason[:300], by
    fee.save()
    log_activity(by, "service_fee.waived", fee.applicant, label=fee.description, reason=reason)
    return fee
