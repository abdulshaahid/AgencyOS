"""HR business rules: profiles, salary structures (SALARY approval), reviews and separations."""

from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.core.services import log_activity, notify

from .models import ClearanceItem, EmployeeProfile, Review, SalaryStructure, Separation, Shift

DEFAULT_CLEARANCE = (
    ("Manager", "Handover of work and documents"),
    ("IT", "Laptop and accessories returned"),
    ("IT", "Email, system and app access removed"),
    ("Admin", "ID card and keys returned"),
    ("Finance", "Advances and expense claims settled"),
    ("HR", "Exit interview"),
    ("HR", "Full and final settlement"),
    ("HR", "Relieving and experience letters issued"),
)


def profile_for(user) -> EmployeeProfile:
    """Every person has a profile; it's created on first use."""
    try:
        return user.hr_profile
    except EmployeeProfile.DoesNotExist:
        p, _ = EmployeeProfile.objects.get_or_create(user=user, defaults={"shift": Shift.objects.filter(
            is_default=True, is_active=True).first()})
        return p


def ensure_profiles() -> int:
    from apps.accounts.models import User

    missing = User.objects.filter(hr_profile__isnull=True)
    shift = Shift.objects.filter(is_default=True, is_active=True).first()
    rows = [EmployeeProfile(user=u, shift=shift, status=EmployeeProfile.Status.CONFIRMED) for u in missing]
    EmployeeProfile.objects.bulk_create(rows)
    return len(rows)


def set_secret(profile: EmployeeProfile, field: str, value: str) -> None:
    value = "".join((value or "").split()).upper() if field == "pan" else (value or "").strip()
    if field == "pan" and value and (len(value) != 10 or not (value[:5].isalpha() and value[5:9].isdigit()
                                                              and value[9].isalpha())):
        raise ValidationError({"pan": "A PAN has 10 characters, like ABCDE1234F."})
    if field == "bank_account" and value and not value.isdigit():
        raise ValidationError({"bank_account": "Use digits only."})
    setattr(profile, field, value)
    setattr(profile, f"{field}_last4" if field == "pan" else "bank_account_last4", value[-4:])


# ------------------------------------------------------------------ salary structures
def save_structure(employee: EmployeeProfile, data: dict, by, instance: SalaryStructure | None = None):
    if instance is not None and instance.status not in (SalaryStructure.Status.DRAFT, SalaryStructure.Status.REJECTED):
        raise ValidationError("Only a draft or rejected structure can be changed; create a new revision instead.")
    s = instance or SalaryStructure(employee=employee, created_by=by)
    for f in ("effective_from", "basic", "hra", "special_allowance", "other_allowances", "pf_enabled", "esi_enabled",
              "monthly_tds", "other_deductions", "note"):
        if f in data:
            setattr(s, f, data[f])
    if s.basic is None or s.basic <= 0:
        raise ValidationError({"basic": "Enter the monthly basic pay."})
    for f in ("hra", "special_allowance", "other_allowances", "other_deductions"):
        if getattr(s, f) < 0:
            raise ValidationError({f: "Can't be negative."})
    if s.monthly_tds is not None and s.monthly_tds < 0:
        raise ValidationError({"monthly_tds": "Can't be negative."})
    if not s.effective_from:
        raise ValidationError({"effective_from": "When does this pay start?"})
    s.status, s.updated_by = SalaryStructure.Status.DRAFT, by
    s.save()
    log_activity(by, "salary.saved", employee, label=employee.user.full_name, gross=str(s.gross))
    return s


def submit_structure(s: SalaryStructure, by) -> SalaryStructure:
    from apps.approvals import engine as approvals
    from apps.approvals.models import Kind

    if s.status not in (SalaryStructure.Status.DRAFT, SalaryStructure.Status.REJECTED):
        raise ValidationError("This structure was already submitted.")
    user = s.employee.user
    SalaryStructure.objects.filter(pk=s.pk).update(status=SalaryStructure.Status.PENDING)
    req = approvals.submit(Kind.SALARY, requester=by, title=f"Salary · {user.full_name} from {s.effective_from:%d %b %Y}",
                           subject=s, amount=s.gross, department=user.department, business_unit=user.business_unit,
                           subject_label=user.full_name, subject_link=f"/hr/{user.pk}?tab=salary",
                           description=s.note)
    SalaryStructure.objects.filter(pk=s.pk).update(approval=req)
    s.refresh_from_db()
    return s


def structure_approved(req, s: SalaryStructure, actor) -> None:
    if s is None or s.status != SalaryStructure.Status.PENDING:
        return
    with transaction.atomic():
        SalaryStructure.objects.filter(employee=s.employee, status=SalaryStructure.Status.ACTIVE,
                                       effective_from__lte=s.effective_from).update(
            status=SalaryStructure.Status.SUPERSEDED)
        SalaryStructure.objects.filter(pk=s.pk).update(status=SalaryStructure.Status.ACTIVE)
    log_activity(actor, "salary.approved", s.employee, label=s.employee.user.full_name, gross=str(s.gross))


def structure_rejected(req, s: SalaryStructure, actor) -> None:
    if s is not None and s.status == SalaryStructure.Status.PENDING:
        SalaryStructure.objects.filter(pk=s.pk).update(status=SalaryStructure.Status.REJECTED)


def current_structure(profile: EmployeeProfile, on: date | None = None) -> SalaryStructure | None:
    on = on or timezone.localdate()
    return (profile.salaries.filter(status=SalaryStructure.Status.ACTIVE, effective_from__lte=on)
            .order_by("-effective_from", "-id").first()
            or profile.salaries.filter(status=SalaryStructure.Status.ACTIVE).order_by("effective_from").first())


# ------------------------------------------------------------------ reviews
def share_review(r: Review, by) -> Review:
    if r.status != Review.Status.DRAFT:
        raise ValidationError("This review was already shared.")
    r.status, r.shared_at, r.updated_by = Review.Status.SHARED, timezone.now(), by
    r.save(update_fields=["status", "shared_at", "updated_by", "updated_at"])
    notify(r.employee.user, actor=by, kind="REVIEW", link="/hr/reviews",
           title=f"Your performance review for {r.period} is ready")
    log_activity(by, "review.shared", r.employee, label=r.employee.user.full_name, period=r.period)
    return r


def acknowledge_review(r: Review, by, comment: str = "") -> Review:
    if by.pk != r.employee.user_id:
        raise ValidationError("Only the employee acknowledges their review.")
    if r.status != Review.Status.SHARED:
        raise ValidationError("This review isn't waiting for your acknowledgement.")
    r.status, r.acknowledged_at, r.employee_comment = Review.Status.ACKNOWLEDGED, timezone.now(), comment[:2000]
    r.save(update_fields=["status", "acknowledged_at", "employee_comment", "updated_at"])
    notify(r.reviewer, actor=by, kind="REVIEW", link="/hr/reviews",
           title=f"{by.full_name} acknowledged their review for {r.period}")
    return r


# ------------------------------------------------------------------ separations
@transaction.atomic
def start_separation(profile: EmployeeProfile, data: dict, by) -> Separation:
    if Separation.objects.filter(employee=profile, status__in=Separation.OPEN).exists():
        raise ValidationError("A separation is already in progress for this person.")
    notice = data.get("notice_date") or timezone.localdate()
    last = data.get("last_working_day")
    if last is None:
        last = notice + timedelta(days=profile.notice_days)
    if last < notice:
        raise ValidationError({"last_working_day": "Must be on or after the notice date."})
    kind = data.get("kind") or Separation.Kind.RESIGNATION
    if kind not in Separation.Kind.values:
        raise ValidationError({"kind": "Unknown kind."})
    sep = Separation.objects.create(employee=profile, kind=kind, notice_date=notice, last_working_day=last,
                                    reason=(data.get("reason") or "")[:4000], created_by=by, updated_by=by)
    ClearanceItem.objects.bulk_create([ClearanceItem(separation=sep, area=a, item=i, position=n)
                                       for n, (a, i) in enumerate(DEFAULT_CLEARANCE)])
    log_activity(by, "separation.started", profile, label=profile.user.full_name, kind=kind,
                 last_working_day=str(last))
    if by.pk == profile.user_id and profile.user.manager_id:
        notify(profile.user.manager, actor=by, kind="SYSTEM", link="/hr/separations",
               title=f"{by.full_name} has resigned", body=f"Last working day {last:%d %b %Y}")
    return sep


@transaction.atomic
def accept_separation(sep: Separation, by, last_working_day: date | None = None) -> Separation:
    if sep.status != Separation.Status.REQUESTED:
        raise ValidationError("Only a new request can be accepted.")
    if last_working_day:
        if last_working_day < sep.notice_date:
            raise ValidationError({"last_working_day": "Must be on or after the notice date."})
        sep.last_working_day = last_working_day
    sep.status, sep.accepted_by, sep.accepted_at, sep.updated_by = (Separation.Status.ACCEPTED, by, timezone.now(), by)
    sep.save()
    EmployeeProfile.objects.filter(pk=sep.employee_id).update(status=EmployeeProfile.Status.NOTICE,
                                                              last_working_day=sep.last_working_day)
    log_activity(by, "separation.accepted", sep.employee, label=sep.employee.user.full_name)
    notify(sep.employee.user, actor=by, kind="SYSTEM", link="/hr/separations",
           title=f"Your last working day is {sep.last_working_day:%d %b %Y}")
    return sep


def tick_clearance(item: ClearanceItem, by, done: bool, note: str = "") -> ClearanceItem:
    if item.separation.status not in Separation.OPEN:
        raise ValidationError("This separation is closed.")
    item.done, item.note = done, (note or item.note)[:300]
    item.done_by, item.done_at = (by, timezone.now()) if done else (None, None)
    item.save()
    return item


@transaction.atomic
def complete_separation(sep: Separation, by, exit_interview: str = "") -> Separation:
    from apps.accounts.security import revoke_all

    if sep.status != Separation.Status.ACCEPTED:
        raise ValidationError("Accept the separation first.")
    pending = list(sep.clearance.filter(done=False).values_list("item", flat=True))
    if pending:
        raise ValidationError({"clearance": f"Still to clear: {', '.join(pending)}."})
    if sep.last_working_day > timezone.localdate():
        raise ValidationError("The separation can be completed on or after the last working day.")
    sep.status, sep.completed_at, sep.updated_by = Separation.Status.COMPLETED, timezone.now(), by
    if exit_interview:
        sep.exit_interview = exit_interview[:8000]
    sep.save()
    profile = sep.employee
    EmployeeProfile.objects.filter(pk=profile.pk).update(status=EmployeeProfile.Status.SEPARATED,
                                                         last_working_day=sep.last_working_day)
    user = profile.user
    if user.is_active:
        user.is_active = False
        user.save(update_fields=["is_active", "updated_at"])
        revoke_all(user)
    log_activity(by, "separation.completed", profile, label=user.full_name)
    return sep


def withdraw_separation(sep: Separation, by) -> Separation:
    if sep.status not in Separation.OPEN:
        raise ValidationError("This separation is closed.")
    sep.status, sep.updated_by = Separation.Status.WITHDRAWN, by
    sep.save(update_fields=["status", "updated_by", "updated_at"])
    EmployeeProfile.objects.filter(pk=sep.employee_id, status=EmployeeProfile.Status.NOTICE).update(
        status=EmployeeProfile.Status.CONFIRMED, last_working_day=None)
    log_activity(by, "separation.withdrawn", sep.employee, label=sep.employee.user.full_name)
    return sep
