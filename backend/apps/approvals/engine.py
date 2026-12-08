"""Submit and decide approval requests.

Modules register what happens when a request of their kind is approved or rejected::

    engine.register(Kind.LEAD_REASSIGNMENT, on_approved=apply_reassignment)

Handlers run inside the deciding transaction: if one raises, the decision is rolled back and the approver sees
the error, so an approval can never be recorded without its effect.
"""

from dataclasses import dataclass
from decimal import Decimal

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.core.models import Notification
from apps.core.services import log_activity, notify

from .models import ApprovalAction, ApprovalDelegation, ApprovalPolicy, ApprovalRequest, ApprovalStep, Kind

S = ApprovalRequest.Status
A = ApprovalStep.Approver
D = ApprovalAction.Decision

_HANDLERS: dict[str, list[tuple]] = {}


def register(kind: str, on_approved=None, on_rejected=None, *, model=None) -> None:
    """Run ``on_approved``/``on_rejected`` when a request of ``kind`` is decided. With ``model``, only for
    requests whose subject is an instance of it (several modules can share a kind, e.g. expenses)."""
    handlers = [h for h in _HANDLERS.get(kind, []) if h[0] is not model]
    handlers.append((model, on_approved, on_rejected))
    _HANDLERS[kind] = handlers


def _handlers_for(kind: str, subject):
    for model, on_approved, on_rejected in _HANDLERS.get(kind, []):
        if model is None or isinstance(subject, model):
            yield on_approved, on_rejected


@dataclass
class _Step:
    level: int
    approver_type: str
    role_id: int | None = None
    user_id: int | None = None
    role_in_department: bool = True


DEFAULT_STEPS = [_Step(1, A.MANAGER)]


def policy_for(kind: str, department_id, amount) -> ApprovalPolicy | None:
    amount = Decimal(str(amount or 0))
    qs = ApprovalPolicy.objects.filter(kind=kind, is_active=True).prefetch_related("steps")
    specific = [p for p in qs if department_id and p.department_id == department_id and p.matches(amount)]
    general = [p for p in qs if p.department_id is None and p.matches(amount)]
    return (specific or general or [None])[0]


def _users(ids):
    from apps.accounts.models import User

    return User.objects.filter(pk__in=ids, is_active=True)


def _step_approvers(step, req: ApprovalRequest) -> set[int]:
    from apps.accounts.models import User
    from apps.rbac.models import UserRole

    who = req.requester
    ids: set[int] = set()
    if step.approver_type == A.MANAGER and who.manager_id:
        ids.add(who.manager_id)
    elif step.approver_type == A.TEAM_LEAD:
        lead = getattr(getattr(who, "team", None), "lead_id", None)
        ids |= {lead} if lead else ({who.manager_id} if who.manager_id else set())
    elif step.approver_type == A.BUSINESS_UNIT_HEAD:
        bu = req.business_unit or getattr(who, "business_unit", None)
        if bu and bu.head_id:
            ids.add(bu.head_id)
    elif step.approver_type == A.DEPARTMENT_HEAD:
        dept = req.department or who.department
        if dept and dept.head_id:
            ids.add(dept.head_id)
    elif step.approver_type == A.ROLE and step.role_id:
        holders = UserRole.objects.filter(role_id=step.role_id, user__is_active=True)
        if step.role_in_department and req.department_id:
            holders = holders.filter(Q(department_id=req.department_id) | Q(department__isnull=True,
                                                                             user__department_id=req.department_id)
                                     | Q(business_unit__department_id=req.department_id))
            if not holders.exists():  # nobody in the department holds it: company-wide holders decide
                holders = UserRole.objects.filter(role_id=step.role_id, user__is_active=True)
        ids |= set(holders.values_list("user_id", flat=True))
    elif step.approver_type == A.USER and step.user_id:
        ids.add(step.user_id)
    ids.discard(who.pk)
    if not ids:  # fall back: department head, then administrators
        dept = req.department or who.department
        if dept and dept.head_id and dept.head_id != who.pk:
            ids.add(dept.head_id)
        else:
            ids |= set(UserRole.objects.filter(role__code="administrator", user__is_active=True)
                       .exclude(user=who).values_list("user_id", flat=True))
            if not ids:
                ids |= set(User.objects.filter(is_superuser=True, is_active=True).exclude(pk=who.pk)
                           .values_list("pk", flat=True))
    return ids


def _delegates(user_ids: set[int], kind: str) -> dict[int, int]:
    """delegate id → the approver they stand in for."""
    out = {}
    for d in ApprovalDelegation.objects.active().filter(user_id__in=user_ids):
        if not d.kinds or kind in d.kinds:
            out.setdefault(d.delegate_id, d.user_id)
    return out


def _steps(req: ApprovalRequest):
    if req.policy_id:
        steps = list(req.policy.steps.all())
        if steps:
            return steps
    return DEFAULT_STEPS


def _enter_level(req: ApprovalRequest, level: int) -> None:
    steps = _steps(req)  # ordered by level; the n-th step is level n
    step = steps[min(level, len(steps)) - 1]
    direct = _step_approvers(step, req)
    delegates = _delegates(direct, req.kind)
    req.current_level = level
    req.payload = {**req.payload, "_direct": sorted(direct), "_delegates": {str(k): v for k, v in delegates.items()}}
    req.save(update_fields=["current_level", "payload", "updated_at"])
    everyone = (direct | set(delegates)) - {req.requester_id}
    req.pending_approvers.set(everyone)
    notify(_users(everyone), kind=Notification.Kind.APPROVAL, title=f"Approval needed: {req.title}",
           body=f"{req.requester.full_name} · {req.get_kind_display()}"
                + (f" · ₹{req.amount:,.2f}" if req.amount is not None else ""),
           link=f"/approvals?request={req.pk}", actor=req.requester)


def submit(kind: str, *, requester, title: str, subject=None, amount=None, department=None, business_unit=None,
           payload: dict | None = None, description: str = "", subject_label: str = "",
           subject_link: str = "") -> ApprovalRequest:
    if kind not in Kind.values:
        raise ValidationError({"kind": "Unknown approval type."})
    department = department or requester.department
    open_dup = ApprovalRequest.objects.filter(kind=kind, status=S.PENDING, requester=requester)
    if subject is not None:
        ct = ContentType.objects.get_for_model(subject)
        if open_dup.filter(content_type=ct, object_id=subject.pk).exists():
            raise ValidationError("A request for this is already waiting for approval.")
    policy = policy_for(kind, getattr(department, "pk", None), amount)
    with transaction.atomic():
        req = ApprovalRequest.objects.create(
            kind=kind, title=title[:200], description=description, amount=amount, requester=requester,
            department=department, business_unit=business_unit, payload=payload or {}, policy=policy,
            content_type=ContentType.objects.get_for_model(subject) if subject is not None else None,
            object_id=getattr(subject, "pk", None), subject_label=(subject_label or str(subject or ""))[:200],
            subject_link=subject_link, total_levels=len(policy.steps.all()) if policy and policy.steps.exists() else 1,
        )
        ApprovalAction.objects.create(request=req, level=0, actor=requester, decision=D.SUBMITTED,
                                      comment=description)
        log_activity(requester, "approval.submitted", req, kind=kind, amount=amount)
        if policy and policy.auto_approve:
            ApprovalAction.objects.create(request=req, level=1, decision=D.AUTO,
                                          comment=f"Within the limit of “{policy.name}”")
            _finish(req, requester, approved=True)
        else:
            _enter_level(req, 1)
    return req


def subject_of(req: ApprovalRequest):
    if not req.content_type_id or not req.object_id:
        return None
    model = req.content_type.model_class()
    manager = getattr(model, "all_objects", model._default_manager)
    return manager.filter(pk=req.object_id).first()


def _finish(req: ApprovalRequest, actor, approved: bool) -> None:
    req.status = S.APPROVED if approved else S.REJECTED
    req.decided_at = timezone.now()
    req.save(update_fields=["status", "decided_at", "updated_at"])
    req.pending_approvers.clear()
    subject = subject_of(req)
    for on_approved, on_rejected in _handlers_for(req.kind, subject):
        handler = on_approved if approved else on_rejected
        if handler:
            handler(req, subject, actor)
    log_activity(actor, f"approval.{'approved' if approved else 'rejected'}", req, kind=req.kind)
    notify(req.requester, kind=Notification.Kind.APPROVAL,
           title=f"{'Approved' if approved else 'Rejected'}: {req.title}",
           link=req.subject_link or f"/approvals?request={req.pk}", actor=actor)


def can_decide(req: ApprovalRequest, user) -> bool:
    return req.status == S.PENDING and user.pk != req.requester_id and \
        req.pending_approvers.filter(pk=user.pk).exists()


def decide(req: ApprovalRequest, user, decision: str, comment: str = "") -> ApprovalRequest:
    if decision not in (D.APPROVED, D.REJECTED, D.COMMENTED):
        raise ValidationError({"decision": "Choose approve, reject or comment."})
    with transaction.atomic():
        req = ApprovalRequest.objects.select_for_update().get(pk=req.pk)
        if decision == D.COMMENTED:
            if not comment.strip():
                raise ValidationError({"comment": "Write a comment."})
            ApprovalAction.objects.create(request=req, level=req.current_level, actor=user, decision=D.COMMENTED,
                                          comment=comment)
            return req
        if req.status != S.PENDING:
            raise ValidationError("This request has already been decided.")
        if not can_decide(req, user):
            raise PermissionDenied("You're not an approver for this request at this step.")
        if decision == D.REJECTED and not comment.strip():
            raise ValidationError({"comment": "Say why you're rejecting it."})
        direct = set(req.payload.get("_direct", []))
        on_behalf = None
        if user.pk not in direct:
            on_behalf = req.payload.get("_delegates", {}).get(str(user.pk))
        ApprovalAction.objects.create(request=req, level=req.current_level, actor=user, decision=decision,
                                      comment=comment, on_behalf_of_id=on_behalf)
        if decision == D.REJECTED:
            _finish(req, user, approved=False)
        elif req.current_level < req.total_levels:
            log_activity(user, "approval.level_approved", req, level=req.current_level)
            _enter_level(req, req.current_level + 1)
        else:
            _finish(req, user, approved=True)
    return req


def cancel(req: ApprovalRequest, user, comment: str = "") -> ApprovalRequest:
    if req.requester_id != user.pk:
        raise PermissionDenied("Only the requester can withdraw a request.")
    if req.status != S.PENDING:
        raise ValidationError("Only pending requests can be withdrawn.")
    with transaction.atomic():
        req.status = S.CANCELLED
        req.decided_at = timezone.now()
        req.save(update_fields=["status", "decided_at", "updated_at"])
        req.pending_approvers.clear()
        ApprovalAction.objects.create(request=req, level=req.current_level, actor=user, decision=D.CANCELLED,
                                      comment=comment)
        # A withdrawn request leaves its subject as a rejection would (e.g. a quotation goes back to draft).
        subject = subject_of(req)
        for _, on_rejected in _handlers_for(req.kind, subject):
            if on_rejected:
                on_rejected(req, subject, user)
        log_activity(user, "approval.cancelled", req)
    return req


def refresh_delegates() -> int:
    """Re-resolve approvers on pending requests (delegations start and end; heads change). Celery beat."""
    n = 0
    for req in ApprovalRequest.objects.filter(status=S.PENDING).select_related("requester", "policy"):
        direct = set(req.payload.get("_direct", []))
        delegates = _delegates(direct, req.kind)
        wanted = (direct | set(delegates)) - {req.requester_id}
        current = set(req.pending_approvers.values_list("pk", flat=True))
        if wanted != current:
            req.payload = {**req.payload, "_delegates": {str(k): v for k, v in delegates.items()}}
            req.save(update_fields=["payload", "updated_at"])
            req.pending_approvers.set(wanted)
            n += 1
    return n
