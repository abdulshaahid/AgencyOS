"""Run automation rules.

``emit(trigger, record, actor=…, **extra)`` is called by services when something happens; ``run_scheduled()``
(Celery beat, every few minutes) finds time-based events (SLA breaches, due and overdue follow-ups, overdue
payments, approaching deadlines). Every run is recorded in ``AutomationRun``; a failing rule never breaks the
change that triggered it.
"""

import logging
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core import entities
from apps.core.models import Notification

from .models import AutomationRule, AutomationRun, Trigger

log = logging.getLogger(__name__)

# Which notification category each trigger's messages belong to (drives preferences).
KIND_FOR = {
    Trigger.LEAD_CREATED: Notification.Kind.LEAD, Trigger.LEAD_ASSIGNED: Notification.Kind.LEAD,
    Trigger.LEAD_SLA_BREACHED: Notification.Kind.LEAD, Trigger.LEAD_STAGE_CHANGED: Notification.Kind.LEAD,
    Trigger.LEAD_WON: Notification.Kind.LEAD, Trigger.LEAD_LOST: Notification.Kind.LEAD,
    Trigger.FOLLOW_UP_DUE: Notification.Kind.FOLLOW_UP, Trigger.FOLLOW_UP_OVERDUE: Notification.Kind.FOLLOW_UP,
    Trigger.PAYMENT_OVERDUE: Notification.Kind.PAYMENT, Trigger.ACADEMY_ADMISSION: Notification.Kind.ACADEMY,
    Trigger.INTERVIEW_SCHEDULED: Notification.Kind.RECRUITMENT, Trigger.PROJECT_DEADLINE: Notification.Kind.PROJECT,
    Trigger.LEAVE_REQUESTED: Notification.Kind.LEAVE,
    Trigger.TICKET_CREATED: Notification.Kind.SUPPORT, Trigger.TICKET_SLA_BREACHED: Notification.Kind.SUPPORT,
    Trigger.DELIVERABLE_DECIDED: Notification.Kind.PROJECT, Trigger.MILESTONE_OVERDUE: Notification.Kind.PROJECT,
    Trigger.PLACEMENT_JOINED: Notification.Kind.RECRUITMENT, Trigger.ADMISSION_CONFIRMED: Notification.Kind.ADMISSIONS,
}
# Document and visa notices belong to whichever division the record is in.
KIND_BY_APP = {"recruitment": Notification.Kind.RECRUITMENT, "admissions": Notification.Kind.ADMISSIONS}

RECIPIENTS = {
    "assignee": "Assigned person / owner",
    "manager": "Assignee's manager",
    "team_leader": "Assignee's team leader",
    "department_head": "Department head",
    "business_unit_head": "Business unit head",
    "finance": "Finance team (Finance Head, Accounts)",
    "accounts": "Accounts staff",
    "operations": "Operations (COO)",
    "academy_team": "Academy team (the record's academy)",
    "project_manager": "Project manager (the record's project)",
    "project_team": "Project team (manager and members)",
    "approver": "Approver(s)",
    "actor": "Whoever made the change",
}
ROLE_GROUPS = {"finance": ("finance_head", "accounts_executive"), "accounts": ("accounts_executive", "finance_head"),
               "operations": ("coo",)}
SETTABLE = {"lead": {"priority", "next_action", "score"}}


class _Local:
    """Template view of a value: datetimes shown in local time, related objects wrapped too, missing → ""."""

    __slots__ = ("_v",)

    def __init__(self, value):
        self._v = value

    def __getattr__(self, name):
        if name.startswith("_") or self._v is None:
            return _Local(None)
        try:
            value = getattr(self._v, name)
        except Exception:  # noqa: BLE001 — missing relation or attribute renders empty
            return _Local(None)
        if callable(value) and name.startswith("get_") and name.endswith("_display"):
            value = value()
        return _Local(value)

    def __format__(self, spec):
        v = self._v
        if v is None:
            return ""
        from datetime import datetime

        if isinstance(v, datetime) and timezone.is_aware(v):
            v = timezone.localtime(v)
        try:
            return format(v, spec)
        except (TypeError, ValueError):
            return str(v)

    def __str__(self):
        return self.__format__("")


class _Safe(dict):
    def __missing__(self, key):
        return _Local(None)

    def __getitem__(self, key):
        return _Local(super().__getitem__(key)) if key in self else self.__missing__(key)


def render(template: str, ctx: dict) -> str:
    if not template:
        return ""
    try:
        return template.format_map(_Safe(ctx))
    except (AttributeError, IndexError, KeyError, ValueError, TypeError):
        return template


def _label(record) -> str:
    return record.__class__.__name__.lower()


def build_context(record, actor=None, **extra) -> dict:
    ctx = {"record": record, "actor": actor, _label(record): record, **extra}
    assignee = extra.get("assignee")
    if assignee is None:
        for attr in ("owner", "manager", "user", "requester"):
            assignee = getattr(record, attr, None)
            if assignee is not None and hasattr(assignee, "pk"):
                break
            assignee = None
    ctx["assignee"] = assignee
    dept = extra.get("department") or getattr(record, "department", None)
    ctx["department"] = dept
    ctx["business_unit"] = extra.get("business_unit") or getattr(record, "business_unit", None)
    ent = entities.for_model(type(record))
    ctx.setdefault("link", ent.link(record) if ent else "")
    return ctx


def _resolve(field: str, ctx: dict):
    head, *rest = field.split(".")
    value = ctx.get(head)
    for part in rest:
        if value is None:
            return None
        value = getattr(value, part, None)
        if callable(value):
            value = value()
    return value


def conditions_hold(conditions: list, ctx: dict) -> bool:
    for c in conditions or []:
        value, op, want = _resolve(c.get("field", ""), ctx), c.get("op", "eq"), c.get("value")
        if hasattr(value, "pk"):
            value = value.pk
        text = "" if value is None else str(value)
        ok = {
            "eq": lambda: text == str(want),
            "neq": lambda: text != str(want),
            "in": lambda: text in [str(w) for w in (want or [])],
            "not_in": lambda: text not in [str(w) for w in (want or [])],
            "contains": lambda: str(want).lower() in text.lower(),
            "gte": lambda: value is not None and float(value) >= float(want),
            "lte": lambda: value is not None and float(value) <= float(want),
            "empty": lambda: value in (None, "", [], 0),
            "not_empty": lambda: value not in (None, "", [], 0),
        }.get(op)
        try:
            if ok is None or not ok():
                return False
        except (TypeError, ValueError):
            return False
    return True


def people(tokens, ctx) -> list:
    from apps.accounts.models import User
    from apps.rbac.models import UserRole

    out: dict[int, object] = {}

    def add(*users):
        for u in users:
            if u is not None and getattr(u, "is_active", False):
                out[u.pk] = u

    assignee = ctx.get("assignee")
    for token in tokens or []:
        if token == "assignee":
            add(assignee)
        elif token == "actor":
            add(ctx.get("actor"))
        elif token == "manager" and assignee is not None:
            add(assignee.manager)
        elif token == "team_leader" and assignee is not None:
            team = getattr(assignee, "team", None)
            add(team.lead if team is not None and team.lead_id else assignee.manager)
        elif token == "department_head" and ctx.get("department") is not None:
            add(ctx["department"].head)
        elif token == "business_unit_head" and ctx.get("business_unit") is not None:
            add(ctx["business_unit"].head)
        elif token in ROLE_GROUPS:
            add(*User.objects.filter(pk__in=UserRole.objects.filter(role__code__in=ROLE_GROUPS[token])
                                     .values("user_id"), is_active=True))
        elif token == "academy_team" and ctx.get("business_unit") is not None:
            add(*User.objects.filter(business_unit=ctx["business_unit"], is_active=True))
        elif token in ("project_manager", "project_team"):
            project = ctx.get("project") or getattr(ctx.get("record"), "project", None)
            if project is not None:
                add(project.manager)
                if token == "project_team":
                    add(*project.members.filter(is_active=True))
        elif token == "approver":
            add(*(ctx.get("approvers") or []))
        elif token.startswith("role:"):
            add(*User.objects.filter(pk__in=UserRole.objects.filter(role__code=token[5:]).values("user_id"),
                                     is_active=True))
        elif token.startswith("user:") and token[5:].isdigit():
            add(User.objects.filter(pk=int(token[5:]), is_active=True).first())
    return list(out.values())


def _act(rule: AutomationRule, action: dict, ctx: dict) -> str:
    from apps.core.services import notify

    kind = action.get("type")
    record = ctx["record"]
    title = render(action.get("title", ""), ctx) or rule.name
    body = render(action.get("body", ""), ctx)
    link = action.get("link") or ctx.get("link", "")
    if kind in ("notify", "escalate"):
        recipients = people(action.get("to", ["assignee"]), ctx)
        kind_ = KIND_FOR.get(rule.trigger) or KIND_BY_APP.get(record._meta.app_label, Notification.Kind.SYSTEM)
        n = notify(recipients, kind=kind_, title=title, body=body,
                   link=link, actor=ctx.get("actor"))
        if kind == "escalate" and hasattr(record, "escalated_at"):
            type(record).objects.filter(pk=record.pk).update(escalated_at=timezone.now())
        return f"{kind}: {n} recipient(s)"
    if kind == "create_task":
        from apps.crm.models import Activity, Lead

        owners = people(action.get("to", ["assignee"]), ctx)
        lead = record if isinstance(record, Lead) else getattr(record, "lead", None)
        hours = float(action.get("due_in_hours", 24))
        for owner in owners:
            Activity.objects.create(
                kind=action.get("kind", Activity.Kind.FOLLOW_UP), subject=title[:200], body=body, lead=lead,
                contact=getattr(lead, "contact", None), owner=owner,
                department=getattr(record, "department", None), business_unit=getattr(record, "business_unit", None),
                team=getattr(owner, "team", None), due_at=timezone.now() + timedelta(hours=hours))
        return f"created {len(owners)} task(s)"
    if kind == "set_field":
        field, value = action.get("field"), action.get("value")
        if field not in SETTABLE.get(_label(record), set()):
            raise ValueError(f"Field {field} can't be set by automation")
        type(record)._default_manager.filter(pk=record.pk).update(**{field: value})
        return f"set {field}"
    if kind == "send_message":
        channel = action.get("channel", "email")
        to = getattr(record, "email", "") if channel == "email" else getattr(record, "phone", "")
        if not to:
            return f"{channel}: no address on the record"
        if channel == "email":
            from django.core.mail import send_mail

            send_mail(title, body or title, None, [to])
            return "email sent"
        # WhatsApp/SMS go through integrations (Stage 5). Until one is configured the message is recorded so
        # staff can send it by hand.
        from apps.crm.models import Activity, Lead

        if isinstance(record, Lead):
            Activity.objects.create(kind=Activity.Kind.WHATSAPP if channel == "whatsapp" else Activity.Kind.SMS,
                                    subject=f"Send {channel}: {title}"[:200], body=body, lead=record,
                                    contact=record.contact, owner=record.owner, department=record.department,
                                    business_unit=record.business_unit, due_at=timezone.now())
        return f"{channel}: queued for manual sending (no provider configured)"
    raise ValueError(f"Unknown action {kind}")


def run_rule(rule: AutomationRule, ctx: dict, *, dedupe: str | None = None) -> str | None:
    record = ctx["record"]
    if rule.department_id and getattr(ctx.get("department"), "pk", None) != rule.department_id:
        return None
    if not conditions_hold(rule.conditions, ctx):
        return None
    try:
        with transaction.atomic():
            run = AutomationRun.objects.create(rule=rule, trigger=rule.trigger, target_type=_label(record),
                                               target_id=record.pk, dedupe_key=dedupe, status=AutomationRun.Status.SUCCESS)
            details = [_act(rule, a, ctx) for a in rule.actions or []]
            AutomationRun.objects.filter(pk=run.pk).update(detail="; ".join(details))
        return AutomationRun.Status.SUCCESS
    except IntegrityError:
        return None  # already ran for this dedupe key
    except Exception as exc:  # noqa: BLE001 — record and carry on
        log.warning("automation rule %s failed: %s", rule.pk, exc)
        AutomationRun.objects.create(rule=rule, trigger=rule.trigger, target_type=_label(record), target_id=record.pk,
                                     status=AutomationRun.Status.FAILED, detail=str(exc)[:1000])
        return AutomationRun.Status.FAILED


def emit(trigger: str, record, *, actor=None, dedupe: str | None = None, **extra) -> int:
    rules = list(AutomationRule.objects.filter(trigger=trigger, is_active=True))
    if not rules:
        return 0
    ctx = build_context(record, actor, **extra)
    return sum(1 for r in rules if run_rule(r, ctx, dedupe=f"{dedupe}" if dedupe else None)
               == AutomationRun.Status.SUCCESS)


# ------------------------------------------------------------------ scheduled triggers
def _rules(trigger):
    return list(AutomationRule.objects.filter(trigger=trigger, is_active=True))


def run_scheduled(now=None) -> dict:
    from apps.crm.models import Activity, Lead

    now = now or timezone.now()
    counts: dict[str, int] = {}

    # 1. First-contact SLA. The breach is recorded whether or not a rule notifies anyone.
    breached = list(Lead.objects.filter(status=Lead.Status.NEW, first_contacted_at__isnull=True,
                                        first_contact_due_at__lt=now, sla_breached_at__isnull=True)
                    .select_related("owner", "department", "business_unit", "owner__team"))
    Lead.objects.filter(pk__in=[l.pk for l in breached]).update(sla_breached_at=now)
    rules = _rules(Trigger.LEAD_SLA_BREACHED)
    for lead in breached:
        for r in rules:
            run_rule(r, build_context(lead), dedupe=f"sla:{lead.pk}")
    counts["sla_breached"] = len(breached)

    # 2/3. Follow-ups due soon and overdue.
    planned = Activity.objects.filter(status=Activity.Status.PLANNED, due_at__isnull=False) \
        .exclude(kind=Activity.Kind.NOTE).select_related("owner", "owner__team", "lead", "department", "business_unit")
    n = 0
    for r in _rules(Trigger.FOLLOW_UP_DUE):
        window = now + timedelta(minutes=int(r.params.get("minutes_before", 15)))
        for act in planned.filter(due_at__lte=window, due_at__gte=now - timedelta(hours=1)):
            if run_rule(r, build_context(act), dedupe=f"due:{act.pk}:{act.due_at:%Y%m%d%H%M}"):
                n += 1
                Activity.objects.filter(pk=act.pk).update(reminded_at=now)
    counts["followups_due"] = n
    n = 0
    for r in _rules(Trigger.FOLLOW_UP_OVERDUE):
        cutoff = now - timedelta(hours=float(r.params.get("hours_overdue", 2)))
        for act in planned.filter(due_at__lt=cutoff):
            if run_rule(r, build_context(act), dedupe=f"overdue:{act.pk}:{act.due_at:%Y%m%d%H%M}"):
                n += 1
    counts["followups_overdue"] = n

    # 4. Overdue fee instalments (academy).
    counts["payments_overdue"] = _overdue_payments(now)

    # 5. Project deadlines.
    counts["project_deadlines"] = _project_deadlines(now)

    # 6. Stage 2: overdue project payments and milestones, support SLAs, expiring quotations.
    counts["project_payments_overdue"] = _overdue_project_payments(now)
    counts["milestones_overdue"] = _milestones_overdue(now)
    from apps.support import services as support
    from apps.sales import services as sales

    counts["tickets_breached"] = support.sweep(now)
    counts["quotations_expired"] = sales.expire_quotations(now)

    # 7. Stage 3: expiring candidate and student documents, placement guarantee periods.
    from apps.documents import services as documents
    from apps.recruitment import services as recruitment

    counts["documents_expiring"] = documents.sweep_expiry(now)
    counts.update(recruitment.sweep(now))
    return counts


def _overdue_project_payments(now) -> int:
    from apps.projects.models import ProjectPayment

    today = timezone.localdate(now)
    P = ProjectPayment.Status
    ProjectPayment.objects.filter(due_date__lt=today, status__in=[P.PENDING, P.PARTIAL]).update(status=P.OVERDUE)
    rules = _rules(Trigger.PAYMENT_OVERDUE)
    n = 0
    for pay in ProjectPayment.objects.filter(status=P.OVERDUE).select_related(
            "project__manager", "project__department", "project__business_unit", "project__client"):
        for r in rules:
            if (today - pay.due_date).days < int(r.params.get("grace_days", 0)):
                continue
            ctx = build_context(pay, assignee=pay.project.manager, department=pay.project.department,
                                business_unit=pay.project.business_unit, project=pay.project,
                                link=f"/projects/{pay.project_id}?view=finance")
            if run_rule(r, ctx, dedupe=f"projpay:{pay.pk}:{pay.due_date}"):
                n += 1
    return n


def _milestones_overdue(now) -> int:
    from apps.projects.models import Milestone, Project

    today = timezone.localdate(now)
    n = 0
    for r in _rules(Trigger.MILESTONE_OVERDUE):
        cutoff = today - timedelta(days=int(r.params.get("days_overdue", 0)))
        late = Milestone.objects.filter(due_date__lt=cutoff, project__status__in=Project.OPEN_STATUSES).exclude(
            status__in=[Milestone.Status.COMPLETED, Milestone.Status.CANCELLED]).select_related(
            "project__manager", "project__department", "project__business_unit")
        for m in late:
            ctx = build_context(m, assignee=m.project.manager, department=m.project.department,
                                business_unit=m.project.business_unit, project=m.project,
                                link=f"/projects/{m.project_id}?view=milestones")
            if run_rule(r, ctx, dedupe=f"milestone:{m.pk}:{m.due_date}"):
                n += 1
    return n


def _overdue_payments(now) -> int:
    from apps.academy.models import FeeInstallment

    today = timezone.localdate(now)
    late = FeeInstallment.objects.filter(due_date__lt=today, status__in=[FeeInstallment.Status.PENDING,
                                                                       FeeInstallment.Status.PARTIAL])
    late.update(status=FeeInstallment.Status.OVERDUE)
    rules = _rules(Trigger.PAYMENT_OVERDUE)
    n = 0
    for inst in FeeInstallment.objects.filter(status=FeeInstallment.Status.OVERDUE).select_related(
            "enrolment__student__contact", "enrolment__owner", "enrolment__department", "enrolment__business_unit"):
        grace = None
        for r in rules:
            grace = int(r.params.get("grace_days", 0))
            if (today - inst.due_date).days < grace:
                continue
            enr = inst.enrolment
            ctx = build_context(inst, assignee=enr.owner, department=enr.department, business_unit=enr.business_unit,
                                enrolment=enr, student=enr.student, link=f"/academy/students/{enr.student_id}")
            if run_rule(r, ctx, dedupe=f"pay:{inst.pk}:{inst.due_date}"):
                n += 1
    return n


def _project_deadlines(now) -> int:
    from apps.projects.models import Project

    today = timezone.localdate(now)
    n = 0
    for r in _rules(Trigger.PROJECT_DEADLINE):
        horizon = today + timedelta(days=int(r.params.get("days_before", 3)))
        for p in Project.objects.filter(status__in=[Project.Status.PLANNING, Project.Status.ACTIVE],
                                        due_date__gte=today, due_date__lte=horizon).select_related("manager", "department"):
            if run_rule(r, build_context(p, assignee=p.manager), dedupe=f"deadline:{p.pk}:{p.due_date}"):
                n += 1
    return n
