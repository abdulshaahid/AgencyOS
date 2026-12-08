"""Automatic lead distribution (SRS Module 10): rule-based routing + round robin or lowest workload."""

from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from .models import DistributionRule

M = DistributionRule.Method


def _value(data, key):
    v = data.get(key) if isinstance(data, dict) else getattr(data, key, None)
    return v


def matches(rule: DistributionRule, data) -> bool:
    c = rule.conditions or {}
    dept = _value(data, "department")
    if rule.department_id and getattr(dept, "pk", dept) != rule.department_id:
        return False
    if rule.business_unit_id:
        bu = _value(data, "business_unit")
        if getattr(bu, "pk", bu) != rule.business_unit_id:
            return False
    src = _value(data, "source")
    if c.get("source_ids") and getattr(src, "pk", src) not in c["source_ids"]:
        return False
    camp = _value(data, "campaign")
    if c.get("campaign_ids") and getattr(camp, "pk", camp) not in c["campaign_ids"]:
        return False
    city = (_value(data, "city") or "").strip().lower()
    if c.get("cities") and city not in [x.strip().lower() for x in c["cities"]]:
        return False
    interest = (_value(data, "interest") or "").lower()
    if c.get("interest_contains") and not any(w.lower() in interest for w in c["interest_contains"]):
        return False
    utm = _value(data, "utm") or {}
    if c.get("utm_source") and (utm.get("utm_source") or "").lower() != c["utm_source"].lower():
        return False
    return True


def _eligible(rule: DistributionRule):
    members = list(rule.members.filter(is_active=True).order_by("pk"))
    if rule.only_present and members:
        from apps.attendance.models import AttendanceRecord, LeaveRequest

        today = timezone.localdate()
        away = set(LeaveRequest.objects.filter(user__in=members, status=LeaveRequest.Status.APPROVED,
                                               start_date__lte=today, end_date__gte=today).values_list("user_id", flat=True))
        present = set(AttendanceRecord.objects.filter(user__in=members, date=today, check_in__isnull=False)
                      .values_list("user_id", flat=True))
        members = [m for m in members if m.pk in present and m.pk not in away] or \
            [m for m in members if m.pk not in away]
    return members


def choose(rule: DistributionRule):
    from apps.crm.models import Lead

    members = _eligible(rule)
    if not members:
        return None
    if rule.method == M.FIXED:
        return members[0]
    if rule.method == M.LOAD:
        load = dict(Lead.objects.filter(owner__in=members, status__in=Lead.OPEN_STATUSES)
                    .values_list("owner").annotate(n=Count("pk")))
        return min(members, key=lambda u: (load.get(u.pk, 0), u.pk))
    ids = [m.pk for m in members]
    last = rule.last_assigned_id
    nxt = members[0] if last not in ids else members[(ids.index(last) + 1) % len(members)]
    return nxt


def pick_owner(data) -> tuple[object | None, str | None]:
    """First active matching rule → (user, assignment method). Updates the rule's round-robin pointer."""
    from apps.crm.models import LeadAssignment

    for rule in DistributionRule.objects.filter(is_active=True).order_by("position", "pk"):
        if not matches(rule, data):
            continue
        with transaction.atomic():
            locked = DistributionRule.objects.select_for_update().get(pk=rule.pk)
            user = choose(locked)
            if user is None:
                continue
            DistributionRule.objects.filter(pk=locked.pk).update(last_assigned=user,
                                                                 assigned_count=locked.assigned_count + 1)
        method = {M.ROUND_ROBIN: LeadAssignment.Method.ROUND_ROBIN, M.LOAD: LeadAssignment.Method.LOAD}.get(
            rule.method, LeadAssignment.Method.RULE)
        return user, method
    return None, None


def distribute(leads, by) -> dict:
    """Assign unowned open leads using the rules. Returns {assigned, unmatched}."""
    from apps.crm import services

    assigned = unmatched = 0
    for lead in leads:
        if lead.owner_id or not lead.is_open:
            continue
        user, method = pick_owner(lead)
        if user is None:
            unmatched += 1
            continue
        services.assign(lead, user, by, method=method, reason="Automatic distribution")
        assigned += 1
    return {"assigned": assigned, "unmatched": unmatched}
