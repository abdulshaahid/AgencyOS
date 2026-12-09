"""Recruitment rules: registration, profile verification, eligibility, shortlisting, the application stages,
interviews, offers, joining and placement follow-up, and candidate fees."""

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from rest_framework.exceptions import ValidationError

from apps.automation.engine import emit
from apps.automation.models import Trigger
from apps.core.models import SystemSetting
from apps.core.numbering import financial_year, next_code
from apps.core.services import log_activity
from apps.documents import services as docs
from apps.privacy.services import log_consent

from . import matching
from .models import (Application, Candidate, CandidateDocument, Employer, Interview, Offer, Placement,
                     PlacementCheckIn, RegistrationFee, SalaryPeriod, Track, Vacancy, VisaCase)

A = Application.Stage
C = Candidate.Status
ZERO = Decimal("0.00")

DEFAULT_LEGAL_NOTE = (
    "Charges to candidates are recorded separately from any fee paid by employers and are receipted. Domestic "
    "candidates are charged only what they have agreed to in writing. For overseas employment, service charges "
    "may not exceed the limit set under the Emigration Act, 1983 and the Emigration Rules, and are collected only "
    "against a receipt. Confirm the current limits with legal counsel before changing these settings.")


def fee_policy() -> dict:
    """``recruitment.fee_policy`` setting: legal note, per-department caps on what one candidate may be charged in
    total, and whether the candidate must acknowledge the terms first."""
    p = SystemSetting.get("recruitment.fee_policy", {}) or {}
    return {"legal_note": p.get("legal_note") or DEFAULT_LEGAL_NOTE, "caps": p.get("caps") or {"FAJ": 30000},
            "require_acknowledgement": p.get("require_acknowledgement", True)}


def abroad_departments() -> set[str]:
    return set(SystemSetting.get("recruitment.abroad_departments", ["FAJ"]) or ["FAJ"])


def default_track(department) -> str:
    return Track.ABROAD if department is not None and department.code in abroad_departments() else Track.DOMESTIC


def money(v) -> Decimal:
    return Decimal(str(v or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _checklist_args(c: Candidate) -> dict:
    from apps.documents.models import ChecklistTemplate

    return {"department": c.department, "applies_to": ChecklistTemplate.AppliesTo.CANDIDATE, "track": c.track,
            "country": ""}


def _docs_of(c: Candidate):
    return CandidateDocument.objects.filter(candidate=c).select_related("document_type")


# ------------------------------------------------------------------ registration
@transaction.atomic
def register(by, *, contact, lead=None, department, business_unit=None, owner=None, track: str = "",
             fields: dict | None = None) -> Candidate:
    from apps.crm import services as crm
    from apps.crm.models import ContactRelationship

    existing = Candidate.objects.filter(contact=contact, department=department).first()
    if existing is not None:
        raise ValidationError({"contact_id": f"{contact.name} is already registered as {existing.code}."})
    owner = owner or (lead.owner if lead else None) or by
    c = Candidate(contact=contact, lead=lead, department=department, business_unit=business_unit, owner=owner,
                  team=getattr(owner, "team", None), track=track or default_track(department),
                  registered_on=timezone.localdate(), created_by=by, updated_by=by,
                  code=next_code(f"candidate:{department.code}", f"{department.code}-C-", 5))
    for k, v in (fields or {}).items():
        setattr(c, k, v)
    if c.share_consent:
        c.share_consent_at = timezone.now()
    c.save()
    if c.share_consent:
        log_consent(contact, "PROFILE_SHARING", True, by=by, evidence=f"Given at registration ({c.code})")
    crm.ensure_relationship(contact, department, business_unit, ContactRelationship.Kind.CANDIDATE, owner)
    docs.apply_checklist(c, doc_model=CandidateDocument, owner_field="candidate", **_checklist_args(c))
    log_activity(by, "candidate.registered", c, label=f"{c.code} {contact.name}", track=c.track)
    return c


def verify_profile(c: Candidate, by) -> Candidate:
    """Profile verification: contact details present and the resume collected."""
    if c.status not in (C.REGISTERED, C.ON_HOLD):
        raise ValidationError("Only registered candidates can be verified.")
    if not (c.contact.phone or c.contact.email):
        raise ValidationError("Add a phone number or email for the candidate first.")
    resume = _docs_of(c).filter(document_type__code="resume").first()
    if resume is not None and resume.status not in (resume.Status.RECEIVED, resume.Status.VERIFIED):
        raise ValidationError("Collect the candidate's resume before verifying the profile.")
    c.status, c.verified_at, c.verified_by, c.updated_by = C.VERIFIED, timezone.now(), by, by
    c.save()
    log_activity(by, "candidate.verified", c, label=c.code)
    return c


def approve_resume(c: Candidate, by) -> Candidate:
    resume = _docs_of(c).filter(document_type__code="resume").first()
    if resume is None or resume.status not in (resume.Status.RECEIVED, resume.Status.VERIFIED):
        raise ValidationError("Upload the resume first.")
    if resume.status != resume.Status.VERIFIED:
        docs.verify(resume, by)
    c.resume_approved_at, c.resume_approved_by, c.updated_by = timezone.now(), by, by
    c.save()
    log_activity(by, "candidate.resume_approved", c, label=c.code)
    return c


def check_eligibility(c: Candidate, by, *, eligible: bool, note: str = "") -> Candidate:
    """Overseas eligibility: every required document verified (passport validity included) before ELIGIBLE."""
    note = (note or "").strip()
    if eligible:
        missing = docs.outstanding(_docs_of(c))
        if missing:
            raise ValidationError({"eligibility": "Verify these documents first: " + ", ".join(missing) + "."})
    elif not note:
        raise ValidationError({"note": "Say why the candidate isn't eligible."})
    c.eligibility = Candidate.Eligibility.ELIGIBLE if eligible else Candidate.Eligibility.NOT_ELIGIBLE
    c.eligibility_note, c.eligibility_checked_at, c.eligibility_checked_by = note[:300], timezone.now(), by
    c.updated_by = by
    c.save()
    log_activity(by, "candidate.eligibility", c, label=c.code, result=c.eligibility, note=note)
    return c


def set_consent(c: Candidate, by, given: bool) -> Candidate:
    c.share_consent, c.share_consent_at, c.updated_by = given, timezone.now() if given else None, by
    c.save()
    log_consent(c.contact, "PROFILE_SHARING", given, by=by, evidence=f"Changed on candidate {c.code}")
    log_activity(by, "candidate.consent", c, label=c.code, given=given)
    return c


# ------------------------------------------------------------------ vacancies
def open_vacancy(v: Vacancy, by) -> Vacancy:
    if v.status not in (Vacancy.Status.DRAFT, Vacancy.Status.ON_HOLD, Vacancy.Status.CLOSED):
        raise ValidationError("This vacancy is already open or filled.")
    if v.employer.status == Employer.Status.INACTIVE:
        raise ValidationError("The employer is inactive.")
    v.status, v.opened_on, v.updated_by = Vacancy.Status.OPEN, v.opened_on or timezone.localdate(), by
    v.save()
    log_activity(by, "vacancy.opened", v, label=v.code)
    return v


def joined_count(v: Vacancy) -> int:
    return v.applications.filter(stage=A.JOINED).count()


# ------------------------------------------------------------------ applications
@transaction.atomic
def shortlist(by, candidate: Candidate, vacancy: Vacancy, *, override_reason: str = "") -> Application:
    if candidate.department_id != vacancy.department_id:
        raise ValidationError({"vacancy_id": "The candidate and the vacancy belong to different divisions."})
    if candidate.status not in Candidate.AVAILABLE:
        raise ValidationError({"candidate_id": f"{candidate.name} is {candidate.get_status_display().lower()}."})
    if vacancy.status != Vacancy.Status.OPEN:
        raise ValidationError({"vacancy_id": "This vacancy isn't open."})
    if Application.objects.filter(candidate=candidate, vacancy=vacancy).exists():
        raise ValidationError({"vacancy_id": f"{candidate.name} is already in the running for this vacancy."})
    s = matching.score(candidate, vacancy)
    reason = (override_reason or "").strip()
    if s["missing"] and not reason:
        raise ValidationError({"override_reason": "Doesn't meet: " + ", ".join(s["missing"])
                               + ". Give a reason to put the candidate forward anyway."})
    now = timezone.now()
    app = Application.objects.create(
        candidate=candidate, vacancy=vacancy, stage=A.SHORTLISTED, match_score=s["score"], match_detail=s,
        override_reason=reason[:300] if s["missing"] else "", stage_changed_at=now, department=vacancy.department,
        business_unit=vacancy.business_unit, owner=candidate.owner or by, team=candidate.team, created_by=by,
        updated_by=by)
    log_activity(by, "application.shortlisted", app, label=f"{candidate.code} → {vacancy.code}", score=s["score"])
    return app


TRANSITIONS = {
    A.SHORTLISTED: {A.SUBMITTED, A.REJECTED, A.WITHDRAWN},
    A.SUBMITTED: {A.INTERVIEW, A.SELECTED, A.REJECTED, A.WITHDRAWN},
    A.INTERVIEW: {A.SELECTED, A.REJECTED, A.WITHDRAWN},
    A.SELECTED: {A.OFFERED, A.REJECTED, A.WITHDRAWN},
    A.OFFERED: {A.JOINED, A.REJECTED, A.WITHDRAWN},
    A.JOINED: set(), A.REJECTED: set(), A.WITHDRAWN: set(),
}


def _set_stage(app: Application, stage: str, by, note: str = "", **extra) -> Application:
    before = app.stage
    app.stage, app.stage_changed_at, app.updated_by = stage, timezone.now(), by
    if stage in (A.REJECTED, A.WITHDRAWN):
        app.closed_reason, app.closed_at_stage = note[:300], before
    app.save()
    log_activity(by, "application.stage", app, label=f"{app.candidate.code} → {app.vacancy.code}",
                 **{"from": before, "to": stage}, note=note, **extra)
    return app


def submission_blockers(app: Application) -> list[str]:
    c, v = app.candidate, app.vacancy
    out = []
    if c.status != C.VERIFIED:
        out.append("verify the candidate's profile")
    if not c.share_consent:
        out.append("record the candidate's consent to share their profile")
    if c.track == Track.ABROAD:
        if c.eligibility != Candidate.Eligibility.ELIGIBLE:
            out.append("complete the eligibility check")
        if not v.is_verified:
            out.append("verify the vacancy's demand letter")
    return out


def move(app: Application, by, stage: str, note: str = "") -> Application:
    """Manual stage changes. Interviews, offers and joining have their own steps."""
    note = (note or "").strip()
    if stage not in A.values:
        raise ValidationError({"stage": "Unknown stage."})
    if stage not in TRANSITIONS[app.stage]:
        raise ValidationError({"stage": f"Can't move from {app.get_stage_display().lower()} to "
                                        f"{A(stage).label.lower()}."})
    if stage in (A.OFFERED, A.JOINED, A.INTERVIEW):
        raise ValidationError({"stage": {A.OFFERED: "Record the offer instead.", A.JOINED: "Record the joining instead.",
                                         A.INTERVIEW: "Schedule an interview instead."}[stage]})
    if stage in (A.REJECTED, A.WITHDRAWN) and not note:
        raise ValidationError({"note": "Say why."})
    if stage == A.SUBMITTED:
        blockers = submission_blockers(app)
        if blockers:
            raise ValidationError({"stage": "Before submitting: " + "; ".join(blockers) + "."})
        app.submitted_at = timezone.now()
    if app.stage == A.OFFERED and hasattr(app, "offer") and app.offer.status == Offer.Status.EXTENDED:
        Offer.objects.filter(pk=app.offer.pk).update(status=Offer.Status.WITHDRAWN)
    return _set_stage(app, stage, by, note)


@transaction.atomic
def schedule_interview(app: Application, by, data: dict) -> Interview:
    if app.stage not in (A.SUBMITTED, A.INTERVIEW, A.SELECTED):
        raise ValidationError("Submit the candidate to the employer before scheduling interviews.")
    at = data.get("scheduled_at")
    if at is None:
        raise ValidationError({"scheduled_at": "When is the interview?"})
    if at <= timezone.now():
        raise ValidationError({"scheduled_at": "Choose a time in the future."})
    dur = int(data.get("duration_minutes") or 60)
    clash = Interview.objects.filter(application__candidate=app.candidate, status=Interview.Status.SCHEDULED,
                                     scheduled_at__lt=at + timedelta(minutes=dur),
                                     scheduled_at__gt=at - timedelta(minutes=180))
    for iv in clash:
        if iv.scheduled_at + timedelta(minutes=iv.duration_minutes) > at:
            raise ValidationError({"scheduled_at": f"{app.candidate.name} already has an interview then "
                                                   f"({iv.application.vacancy.title})."})
    rnd = (app.interviews.order_by("-round").values_list("round", flat=True).first() or 0) + 1
    iv = Interview.objects.create(
        application=app, round=rnd, title=(data.get("title") or f"Round {rnd}")[:120], scheduled_at=at,
        duration_minutes=dur, mode=data.get("mode") or Interview.Mode.VIDEO,
        location=(data.get("location") or "")[:300], interviewer=(data.get("interviewer") or "")[:160],
        created_by=by)
    if app.stage == A.SUBMITTED:
        _set_stage(app, A.INTERVIEW, by)
    log_activity(by, "interview.scheduled", app, label=f"{app.candidate.code} · {iv.title}",
                 at=timezone.localtime(at).isoformat())
    emit(Trigger.INTERVIEW_SCHEDULED, iv, actor=by, assignee=app.candidate.owner, department=app.department,
         business_unit=app.business_unit, candidate=app.candidate, vacancy=app.vacancy, application=app,
         link=f"/recruitment/candidates/{app.candidate_id}")
    return iv


def reschedule(iv: Interview, by, at, reason: str = "") -> Interview:
    if iv.status != Interview.Status.SCHEDULED:
        raise ValidationError("Only scheduled interviews can be moved.")
    if at is None or at <= timezone.now():
        raise ValidationError({"scheduled_at": "Choose a time in the future."})
    iv.scheduled_at = at
    iv.save(update_fields=["scheduled_at", "updated_at"])
    app = iv.application
    log_activity(by, "interview.rescheduled", app, label=iv.title, at=timezone.localtime(at).isoformat(),
                 reason=reason)
    emit(Trigger.INTERVIEW_SCHEDULED, iv, actor=by, assignee=app.candidate.owner, department=app.department,
         business_unit=app.business_unit, candidate=app.candidate, vacancy=app.vacancy, application=app,
         link=f"/recruitment/candidates/{app.candidate_id}")
    return iv


def close_interview(iv: Interview, by, *, status: str, result: str = "", reason: str = "") -> Interview:
    S = Interview.Status
    if iv.status != S.SCHEDULED:
        raise ValidationError("This interview is already closed.")
    if status not in (S.COMPLETED, S.NO_SHOW, S.CANCELLED):
        raise ValidationError({"status": "Mark it completed, no-show or cancelled."})
    if status == S.COMPLETED:
        if result not in Interview.Result.values:
            raise ValidationError({"result": "Unknown result."})
        if iv.scheduled_at > timezone.now():
            raise ValidationError({"status": "This interview hasn't happened yet."})
    elif not (reason or "").strip():
        raise ValidationError({"reason": "Say what happened."})
    iv.status, iv.result = status, result if status == S.COMPLETED else ""
    iv.cancel_reason = (reason or "")[:300]
    iv.save(update_fields=["status", "result", "cancel_reason", "updated_at"])
    log_activity(by, "interview.closed", iv.application, label=iv.title, status=status, result=result)
    return iv


def add_feedback(iv: Interview, by, data: dict):
    from .models import InterviewFeedback

    rating = data.get("rating")
    if rating not in (None, ""):
        try:
            rating = int(rating)
        except (TypeError, ValueError):
            raise ValidationError({"rating": "Rate from 1 to 5."})
        if not 1 <= rating <= 5:
            raise ValidationError({"rating": "Rate from 1 to 5."})
    if (data.get("recommendation") or "") not in ("", *InterviewFeedback.Recommendation.values):
        raise ValidationError({"recommendation": "Unknown recommendation."})
    if (data.get("source") or InterviewFeedback.Source.EMPLOYER) not in InterviewFeedback.Source.values:
        raise ValidationError({"source": "Unknown source."})
    text = any((data.get(k) or "").strip() for k in ("strengths", "concerns"))
    if rating in (None, "") and not data.get("recommendation") and not text:
        raise ValidationError({"strengths": "Write some feedback."})
    fb = InterviewFeedback.objects.create(
        interview=iv, source=data.get("source") or InterviewFeedback.Source.EMPLOYER,
        given_by=(data.get("given_by") or "")[:120], author=by, rating=rating or None,
        recommendation=data.get("recommendation") or "", strengths=data.get("strengths") or "",
        concerns=data.get("concerns") or "")
    log_activity(by, "interview.feedback", iv.application, label=iv.title, source=fb.source)
    return fb


@transaction.atomic
def make_offer(app: Application, by, data: dict) -> Offer:
    if app.stage != A.SELECTED:
        raise ValidationError("Mark the candidate as selected before recording an offer.")
    salary = money(data.get("salary"))
    if salary <= 0:
        raise ValidationError({"salary": "Enter the offered salary."})
    today = timezone.localdate()
    offer, _ = Offer.objects.update_or_create(application=app, defaults=dict(
        position=(data.get("position") or app.vacancy.title)[:160], salary=salary,
        salary_currency=(data.get("salary_currency") or app.vacancy.salary_currency or "INR")[:3].upper(),
        salary_period=data.get("salary_period") or app.vacancy.salary_period,
        offered_on=data.get("offered_on") or today, respond_by=data.get("respond_by"),
        joining_date=data.get("joining_date"), status=Offer.Status.EXTENDED, responded_on=None, decline_reason="",
        created_by=by))
    if offer.joining_date and offer.joining_date < offer.offered_on:
        raise ValidationError({"joining_date": "Joining can't be before the offer date."})
    _set_stage(app, A.OFFERED, by, salary=str(salary))
    return offer


def respond_offer(app: Application, by, *, accepted: bool, reason: str = "") -> Offer:
    offer = getattr(app, "offer", None)
    if offer is None or offer.status != Offer.Status.EXTENDED:
        raise ValidationError("There's no offer awaiting a reply.")
    reason = (reason or "").strip()
    if not accepted and not reason:
        raise ValidationError({"reason": "Why did the candidate decline?"})
    offer.status = Offer.Status.ACCEPTED if accepted else Offer.Status.DECLINED
    offer.responded_on, offer.decline_reason = timezone.localdate(), reason[:300]
    offer.save()
    log_activity(by, "offer.accepted" if accepted else "offer.declined", app, label=app.vacancy.code, reason=reason)
    if not accepted:
        _set_stage(app, A.REJECTED, by, f"Offer declined: {reason}")
    return offer


def _fee_for(employer: Employer, salary, period) -> Decimal:
    if employer.fee_basis == Employer.FeeBasis.FIXED:
        return money(employer.fee_value)
    if employer.fee_basis == Employer.FeeBasis.PERCENT and salary:
        yearly = Decimal(salary) * (12 if period == SalaryPeriod.MONTH else 1)
        return money(yearly * Decimal(employer.fee_value) / 100)
    return ZERO


def check_in_days() -> list[int]:
    return [int(d) for d in (SystemSetting.get("recruitment.check_in_days", [7, 30, 90]) or [7, 30, 90])]


@transaction.atomic
def record_joining(app: Application, by, *, joined_on=None) -> Placement:
    offer = getattr(app, "offer", None)
    if app.stage != A.OFFERED or offer is None or offer.status != Offer.Status.ACCEPTED:
        raise ValidationError("The candidate must accept the offer before joining.")
    today = timezone.localdate()
    joined_on = joined_on or today
    if joined_on > today:
        raise ValidationError({"joined_on": "Record the joining on or after the day it happens."})
    c, v = app.candidate, app.vacancy
    if c.track == Track.ABROAD:
        visa = VisaCase.objects.filter(candidate=c, status=VisaCase.Status.APPROVED,
                                       country__iexact=v.country).order_by("-decision_on").first()
        if visa is None:
            raise ValidationError(f"Record the approved {v.country} visa before the candidate joins.")
        if visa.travel_date is None:
            raise ValidationError("Record the candidate's travel first.")
    employer = v.employer
    fee = _fee_for(employer, offer.salary, offer.salary_period)
    p = Placement.objects.create(
        application=app, candidate=c, employer=employer, vacancy=v, joined_on=joined_on, salary=offer.salary,
        salary_currency=offer.salary_currency, salary_period=offer.salary_period,
        guarantee_until=joined_on + timedelta(days=employer.replacement_days) if employer.replacement_days else None,
        placement_fee=fee, fee_status=Placement.FeeStatus.TO_INVOICE if fee > 0 else Placement.FeeStatus.NONE,
        department=app.department, business_unit=app.business_unit, owner=c.owner, team=c.team, created_by=by,
        updated_by=by)
    PlacementCheckIn.objects.bulk_create([
        PlacementCheckIn(placement=p, label=f"Day {d}", due_on=joined_on + timedelta(days=d)) for d in check_in_days()])
    _set_stage(app, A.JOINED, by)
    Candidate.objects.filter(pk=c.pk).update(status=C.PLACED, updated_at=timezone.now())
    for other in c.applications.filter(stage__in=Application.OPEN).exclude(pk=app.pk):
        _set_stage(other, A.WITHDRAWN, by, f"Placed at {employer.name}")
    if joined_count(v) >= v.openings:
        Vacancy.objects.filter(pk=v.pk).update(status=Vacancy.Status.FILLED, updated_at=timezone.now())
    log_activity(by, "placement.joined", p, label=f"{c.code} at {employer.name}", fee=str(fee))
    emit(Trigger.PLACEMENT_JOINED, p, actor=by, placement=p, candidate=c, employer=employer, vacancy=v,
         link=f"/recruitment/candidates/{c.pk}")
    return p


def complete_check_in(ci: PlacementCheckIn, by, *, outcome: str, note: str = "") -> PlacementCheckIn:
    if ci.done_at:
        raise ValidationError("This check-in is already recorded.")
    if outcome not in (PlacementCheckIn.Outcome.SETTLED, PlacementCheckIn.Outcome.CONCERN, PlacementCheckIn.Outcome.LEFT):
        raise ValidationError({"outcome": "How is the candidate doing?"})
    if outcome != PlacementCheckIn.Outcome.SETTLED and not (note or "").strip():
        raise ValidationError({"note": "Add a note."})
    ci.outcome, ci.note, ci.done_at, ci.done_by = outcome, (note or "")[:300], timezone.now(), by
    ci.save()
    log_activity(by, "placement.check_in", ci.placement, label=ci.label, outcome=outcome)
    if outcome == PlacementCheckIn.Outcome.LEFT:
        mark_left(ci.placement, by, left_on=timezone.localdate(), reason=note)
    return ci


def mark_left(p: Placement, by, *, left_on=None, reason: str = "") -> Placement:
    if p.status == Placement.Status.LEFT:
        raise ValidationError("Already recorded as left.")
    if not (reason or "").strip():
        raise ValidationError({"reason": "Why did the candidate leave?"})
    left_on = left_on or timezone.localdate()
    if left_on < p.joined_on:
        raise ValidationError({"left_on": "Can't be before the joining date."})
    p.status, p.left_on, p.left_reason = Placement.Status.LEFT, left_on, reason[:300]
    p.replacement_due = bool(p.guarantee_until and left_on <= p.guarantee_until)
    p.updated_by = by
    p.save()
    p.check_ins.filter(done_at__isnull=True).delete()
    Candidate.objects.filter(pk=p.candidate_id).update(status=C.VERIFIED, updated_at=timezone.now())
    if p.replacement_due and p.vacancy.status == Vacancy.Status.FILLED:
        Vacancy.objects.filter(pk=p.vacancy_id).update(status=Vacancy.Status.OPEN, updated_at=timezone.now())
    log_activity(by, "placement.left", p, label=p.candidate.code, replacement=p.replacement_due, reason=reason)
    return p


def sweep_placements(now=None) -> int:
    today = timezone.localdate(now)
    return Placement.objects.filter(status=Placement.Status.ACTIVE, guarantee_until__lt=today).update(
        status=Placement.Status.COMPLETED)


# ------------------------------------------------------------------ candidate fees
def _charged(c: Candidate) -> Decimal:
    return c.fees.exclude(status__in=[RegistrationFee.Status.WAIVED, RegistrationFee.Status.REFUNDED]) \
        .aggregate(t=Sum("amount"))["t"] or ZERO


@transaction.atomic
def add_fee(by, c: Candidate, data: dict) -> RegistrationFee:
    policy = fee_policy()
    amount = money(data.get("amount"))
    if amount <= 0:
        raise ValidationError({"amount": "Enter the amount."})
    if policy["require_acknowledgement"] and not data.get("acknowledged"):
        raise ValidationError({"acknowledged": "The candidate must accept the written fee terms first."})
    cap = (policy["caps"] or {}).get(c.department.code)
    if cap is not None and _charged(c) + amount > money(cap):
        raise ValidationError({"amount": f"This takes the candidate's total charges above the ₹{money(cap):,.0f} "
                                         f"limit set for {c.department.name}."})
    fee = RegistrationFee.objects.create(
        candidate=c, kind=data.get("kind") or RegistrationFee.Kind.REGISTRATION,
        description=(data.get("description") or "")[:200], amount=amount, due_on=data.get("due_on"),
        legal_note=policy["legal_note"], acknowledged=bool(data.get("acknowledged")), department=c.department,
        business_unit=c.business_unit, owner=c.owner, team=c.team, created_by=by, updated_by=by)
    log_activity(by, "candidate_fee.added", c, label=c.code, kind=fee.kind, amount=str(amount))
    if data.get("paid"):
        pay_fee(fee, by, data)
    return fee


def pay_fee(fee: RegistrationFee, by, data: dict) -> RegistrationFee:
    if fee.status != RegistrationFee.Status.DUE:
        raise ValidationError("This charge isn't due.")
    mode = data.get("mode") or ""
    if mode not in RegistrationFee.Mode.values:
        raise ValidationError({"mode": "How was it paid?"})
    paid_on = data.get("paid_on") or timezone.localdate()
    if paid_on > timezone.localdate():
        raise ValidationError({"paid_on": "Can't be in the future."})
    dept = fee.department.code
    fy = financial_year(paid_on)
    fee.status, fee.paid_on, fee.mode = RegistrationFee.Status.PAID, paid_on, mode
    fee.reference, fee.received_by = (data.get("reference") or "")[:80], by
    fee.receipt_number = next_code(f"cfee:{dept}:{fy}", f"{dept}/RF/{fy}/", 4)
    fee.updated_by = by
    fee.save()
    log_activity(by, "candidate_fee.paid", fee.candidate, label=fee.receipt_number, amount=str(fee.amount))
    from apps.finance import posting

    posting.candidate_fee_paid(fee, by)
    return fee


@transaction.atomic
def close_fee(fee: RegistrationFee, by, *, status: str, reason: str) -> RegistrationFee:
    S = RegistrationFee.Status
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError({"reason": "Say why."})
    if status == S.WAIVED and fee.status != S.DUE:
        raise ValidationError("Only unpaid charges can be waived.")
    if status == S.REFUNDED and fee.status != S.PAID:
        raise ValidationError("Only paid charges can be refunded.")
    if status not in (S.WAIVED, S.REFUNDED):
        raise ValidationError({"status": "Waive or refund."})
    fee.status, fee.closed_reason, fee.closed_on, fee.updated_by = status, reason[:300], timezone.localdate(), by
    fee.save()
    log_activity(by, f"candidate_fee.{status.lower()}", fee.candidate, label=fee.receipt_number or fee.kind,
                 amount=str(fee.amount), reason=reason)
    if status == S.REFUNDED:
        from apps.finance import posting

        posting.candidate_fee_refunded(fee, by)
    return fee


def sweep(now=None) -> dict:
    return {"placements_completed": sweep_placements(now)}
