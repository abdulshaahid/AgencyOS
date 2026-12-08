"""Support ticket rules: SLA clocks, status changes, replies and breach detection."""

from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.core.numbering import next_code
from apps.core.services import log_activity, notify
from apps.orgs import calendar

from .models import SlaPolicy, SupportTicket, TicketReply

S = SupportTicket.Status
TRANSITIONS = {
    S.NEW: {S.IN_PROGRESS, S.WAITING, S.RESOLVED, S.CLOSED},
    S.IN_PROGRESS: {S.WAITING, S.RESOLVED, S.CLOSED},
    S.WAITING: {S.IN_PROGRESS, S.RESOLVED, S.CLOSED},
    S.RESOLVED: {S.IN_PROGRESS, S.CLOSED},  # reopen or close
    S.CLOSED: {S.IN_PROGRESS},  # reopen
}


def ticket_number(department) -> str:
    prefix = getattr(department, "code", None) or "FB"
    return next_code(f"ticket:{prefix}", f"{prefix}-TKT-")


def policy_for(*, contract=None, department=None) -> SlaPolicy | None:
    if contract is not None and contract.sla_policy_id and contract.sla_policy.is_active:
        return contract.sla_policy
    qs = SlaPolicy.objects.filter(is_active=True, is_default=True)
    return (qs.filter(department=department).first() if department is not None else None) or \
        qs.filter(department__isnull=True).first()


def _add(policy: SlaPolicy | None, department, start, minutes: int):
    if policy is None or policy.working_hours_only:
        return calendar.add_working_minutes(department, start, minutes)
    return start + timedelta(minutes=minutes)


def _between(policy: SlaPolicy | None, department, start, end) -> int:
    if policy is None or policy.working_hours_only:
        return calendar.working_minutes_between(department, start, end)
    return max(0, int((end - start).total_seconds() // 60))


def apply_sla(t: SupportTicket, start=None) -> None:
    """Set the due times from the ticket's policy and priority (on creation or when the priority changes)."""
    start = start or t.created_at or timezone.now()
    target = (t.sla_policy.target(t.priority) if t.sla_policy_id else
              {"response": 9 * 60, "resolution": 5 * 9 * 60})
    t.first_response_due_at = _add(t.sla_policy, t.department, start, target["response"])
    t.resolution_due_at = _add(t.sla_policy, t.department, start, target["resolution"] + t.paused_minutes)


@transaction.atomic
def create_ticket(by, *, subject: str, description: str = "", client=None, project=None, priority="MEDIUM",
                  category="BUG", channel="EMAIL", assignee=None, requester_name="", requester_email="",
                  requester_phone="", contract=None) -> SupportTicket:
    from apps.sales.services import active_support_contract

    if project is not None and client is None:
        client = project.client
    if project is not None and client is not None and project.client_id != client.pk:
        raise ValidationError({"project_id": "That project belongs to another client."})
    if client is None:
        raise ValidationError({"client_id": "Choose the client the ticket is for."})
    contract = contract or active_support_contract(client=client, project=project)
    department = (project.department if project is not None else None) or client.department or by.department
    business_unit = (project.business_unit if project is not None else None) or client.business_unit
    if assignee is not None and project is not None and not project.is_participant(assignee):
        raise ValidationError({"assignee_id": f"{assignee.full_name} isn't on {project.name}."})
    t = SupportTicket(
        number=ticket_number(department), subject=subject.strip()[:200], description=description, client=client,
        project=project, contract=contract, priority=priority, category=category, channel=channel,
        assignee=assignee or (project.manager if project is not None else None),
        requester_name=requester_name[:120], requester_email=requester_email, requester_phone=requester_phone[:32],
        department=department, business_unit=business_unit, owner=by, created_by=by, updated_by=by,
        sla_policy=policy_for(contract=contract, department=department))
    now = timezone.now()
    apply_sla(t, now)
    t.save()
    log_activity(by, "ticket.created", t, label=t.number, priority=priority)
    from apps.automation.engine import emit
    from apps.automation.models import Trigger

    emit(Trigger.TICKET_CREATED, t, actor=by, assignee=t.assignee, project=t.project, link=f"/support/{t.pk}")
    return t


def _event(t: SupportTicket, by, text: str) -> None:
    TicketReply.objects.create(ticket=t, author=by, kind=TicketReply.Kind.EVENT, body=text)


@transaction.atomic
def reply(t: SupportTicket, by, body: str, *, internal: bool = False) -> TicketReply:
    if not body.strip():
        raise ValidationError({"body": "Write something first."})
    if t.status == S.CLOSED and not internal:
        raise ValidationError("Reopen the ticket before replying to the client.")
    r = TicketReply.objects.create(ticket=t, author=by, body=body.strip(),
                                   kind=TicketReply.Kind.INTERNAL if internal else TicketReply.Kind.PUBLIC)
    fields = ["updated_at"]
    if not internal and t.first_responded_at is None:
        t.first_responded_at = timezone.now()
        fields.append("first_responded_at")
    if t.status == S.NEW:
        t.status = S.IN_PROGRESS
        fields.append("status")
    t.save(update_fields=fields)
    log_activity(by, "ticket.replied" if not internal else "ticket.noted", t, label=t.number)
    if t.assignee_id and t.assignee_id != by.pk:
        notify(t.assignee, actor=by, kind="SUPPORT", link=f"/support/{t.pk}",
               title=f"{by.full_name} {'noted' if internal else 'replied'} on {t.number}", body=body[:300])
    return r


@transaction.atomic
def set_status(t: SupportTicket, by, status: str, note: str = "") -> SupportTicket:
    if status not in S.values:
        raise ValidationError({"status": "Unknown status."})
    if status == t.status:
        return t
    if status not in TRANSITIONS[t.status]:
        raise ValidationError({"status": f"A {t.get_status_display().lower()} ticket can't move to "
                                         f"{S(status).label.lower()}."})
    if status == S.RESOLVED and not note.strip():
        raise ValidationError({"note": "Describe the resolution for the client."})
    now, previous = timezone.now(), t.status
    if previous == S.WAITING and t.paused_at:  # resume: give back the paused working time
        paused = _between(t.sla_policy, t.department, t.paused_at, now)
        t.paused_minutes += paused
        if t.resolution_remaining is not None and t.resolved_at is None:
            t.resolution_due_at = _add(t.sla_policy, t.department, now, max(t.resolution_remaining, 0))
        t.paused_at, t.resolution_remaining = None, None
    if status == S.WAITING:
        t.paused_at = now
        t.resolution_remaining = _between(t.sla_policy, t.department, now, t.resolution_due_at) \
            if t.resolution_due_at and t.resolution_due_at > now else 0
    if status == S.RESOLVED:
        t.resolved_at = now
        if t.first_responded_at is None:
            t.first_responded_at = now
        TicketReply.objects.create(ticket=t, author=by, kind=TicketReply.Kind.PUBLIC, body=note.strip())
    elif status == S.CLOSED:
        t.closed_at = now
        t.resolved_at = t.resolved_at or now
    elif status == S.IN_PROGRESS and previous in (S.RESOLVED, S.CLOSED):  # reopened
        t.resolved_at = t.closed_at = None
    t.status = status
    t.updated_by = by
    t.save()
    _event(t, by, f"{S(previous).label} → {S(status).label}" + (f": {note.strip()}" if note.strip()
                                                                    and status != S.RESOLVED else ""))
    log_activity(by, "ticket.status_changed", t, label=t.number, **{"from": previous, "to": status})
    return t


@transaction.atomic
def assign(t: SupportTicket, by, user) -> SupportTicket:
    if user is not None and t.project_id and not t.project.is_participant(user):
        raise ValidationError({"assignee_id": f"{user.full_name} isn't on {t.project.name}."})
    t.assignee = user
    t.save(update_fields=["assignee", "updated_at"])
    _event(t, by, f"Assigned to {user.full_name}" if user else "Unassigned")
    log_activity(by, "ticket.assigned", t, label=t.number, to=getattr(user, "full_name", None))
    if user is not None and user.pk != by.pk:
        notify(user, actor=by, kind="SUPPORT", link=f"/support/{t.pk}", title=f"{t.number} was assigned to you",
               body=t.subject)
    return t


@transaction.atomic
def change_priority(t: SupportTicket, by, priority: str) -> SupportTicket:
    from .models import Priority

    if priority not in Priority.values:
        raise ValidationError({"priority": "Unknown priority."})
    if priority == t.priority:
        return t
    old = t.priority
    t.priority = priority
    if t.is_open and t.status != S.WAITING:  # re-plan the clocks from creation with the new targets
        apply_sla(t, t.created_at)
    t.save()
    _event(t, by, f"Priority {Priority(old).label} → {Priority(priority).label}")
    log_activity(by, "ticket.priority_changed", t, label=t.number, **{"from": old, "to": priority})
    return t


def rate(t: SupportTicket, by, score: int, comment: str = "") -> SupportTicket:
    if t.status not in (S.RESOLVED, S.CLOSED):
        raise ValidationError("Record satisfaction once the ticket is resolved.")
    if score not in (1, 2, 3, 4, 5):
        raise ValidationError({"csat": "Give a score from 1 to 5."})
    t.csat, t.csat_comment = score, comment.strip()[:300]
    t.save(update_fields=["csat", "csat_comment", "updated_at"])
    log_activity(by, "ticket.rated", t, label=t.number, csat=score)
    return t


@transaction.atomic
def raise_issue(t: SupportTicket, by, *, severity: str = "MAJOR"):
    """Log a bug on the ticket's project and link it."""
    from apps.projects import delivery

    if not t.project_id:
        raise ValidationError("Link the ticket to a project first.")
    if t.issue_id:
        raise ValidationError("This ticket already has a bug.")
    issue = delivery.report_issue(t.project, by, title=t.subject, description=t.description, severity=severity,
                                  source="PRODUCTION", assignee=t.assignee
                                  if t.assignee and t.project.is_participant(t.assignee) else None)
    t.issue = issue
    t.save(update_fields=["issue", "updated_at"])
    _event(t, by, f"Bug {issue.code} raised")
    return issue


def sweep(now=None) -> int:
    """Record SLA breaches (and raise the escalation rule once per breach); auto-close stale resolved tickets."""
    from apps.automation.engine import build_context, run_rule
    from apps.automation.engine import _rules as rules_for
    from apps.automation.models import Trigger

    now = now or timezone.now()
    rules = rules_for(Trigger.TICKET_SLA_BREACHED)
    n = 0
    base = SupportTicket.objects.select_related("project__manager", "department", "business_unit", "client",
                                                "assignee")
    response = list(base.filter(first_responded_at__isnull=True, first_response_due_at__lt=now,
                                response_breached_at__isnull=True, status__in=[S.NEW, S.IN_PROGRESS]))
    resolution = list(base.filter(resolved_at__isnull=True, resolution_due_at__lt=now,
                                  resolution_breached_at__isnull=True, status__in=[S.NEW, S.IN_PROGRESS]))
    SupportTicket.objects.filter(pk__in=[t.pk for t in response]).update(response_breached_at=now)
    SupportTicket.objects.filter(pk__in=[t.pk for t in resolution]).update(resolution_breached_at=now)
    for kind, tickets in (("response", response), ("resolution", resolution)):
        for t in tickets:
            n += 1
            ctx = build_context(t, assignee=t.assignee, project=t.project, breach=f"First {kind}"
                                if kind == "response" else "Resolution", link=f"/support/{t.pk}")
            for r in rules:
                run_rule(r, ctx, dedupe=f"ticket:{kind}:{t.pk}")
    # Resolved tickets close themselves after the department's grace period (default 3 days).
    for t in SupportTicket.objects.filter(status=S.RESOLVED, resolved_at__lt=now - timedelta(days=1)) \
            .select_related("department"):
        days = int(((t.department.settings if t.department_id else {}) or {}).get("ticket_auto_close_days", 3))
        if t.resolved_at < now - timedelta(days=days):
            SupportTicket.objects.filter(pk=t.pk).update(status=S.CLOSED, closed_at=now)
            TicketReply.objects.create(ticket=t, kind=TicketReply.Kind.EVENT,
                                       body=f"Closed automatically {days} days after resolution")
    return n


def visible_tickets(user):
    from apps.rbac.engine import access_for

    acc = access_for(user)
    if not acc.has("support.view"):
        return SupportTicket.objects.none()
    return acc.filter(SupportTicket.objects.all(), "view")


def breached_q() -> Q:
    return Q(response_breached_at__isnull=False) | Q(resolution_breached_at__isnull=False)
