"""Campaign performance and target-vs-actual (SRS Module 10, §8)."""

from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.utils import timezone

from .models import SalesTarget

ZERO = Decimal("0")


def campaign_stats(campaigns) -> dict[int, dict]:
    """Per campaign: leads, qualified, converted, revenue won, cost per lead, CAC. De-duplicated by person."""
    from apps.crm.models import Lead

    ids = [c.pk for c in campaigns]
    rows = Lead.all_objects.filter(campaign_id__in=ids, merged_into__isnull=True).values("campaign_id").annotate(
        leads=Count("contact", distinct=True),
        qualified=Count("contact", filter=Q(status__in=["QUALIFIED", "WON"]), distinct=True),
        won=Count("contact", filter=Q(status="WON"), distinct=True),
        revenue=Sum("expected_revenue", filter=Q(status="WON")),
    )
    by = {r["campaign_id"]: r for r in rows}
    out = {}
    for c in campaigns:
        r = by.get(c.pk, {})
        leads, won = r.get("leads", 0), r.get("won", 0)
        spend = c.spend or ZERO
        out[c.pk] = {
            "leads": leads, "qualified": r.get("qualified", 0), "won": won,
            "revenue": str(r.get("revenue") or ZERO),
            "conversion_rate": round(won * 100 / leads, 1) if leads else None,
            "cost_per_lead": str(round(spend / leads, 2)) if leads and spend else None,
            "cac": str(round(spend / won, 2)) if won and spend else None,
        }
    return out


def period_bounds(period: str, start: date) -> tuple[date, date]:
    months = 3 if period == SalesTarget.Period.QUARTER else 1
    y, m = start.year, start.month + months
    y, m = y + (m - 1) // 12, (m - 1) % 12 + 1
    return start, date(y, m, 1) - timedelta(days=1)


def actual(target: SalesTarget) -> Decimal:
    """The achieved value for a target's metric, period and level."""
    from apps.crm.models import Activity, Lead

    start, end = period_bounds(target.period, target.period_start)
    lead_q, act_q = Q(), Q()
    if target.user_id:
        lead_q, act_q = Q(owner_id=target.user_id), Q(owner_id=target.user_id)
    elif target.team_id:
        lead_q, act_q = Q(team_id=target.team_id), Q(team_id=target.team_id)
    elif target.business_unit_id:
        lead_q, act_q = Q(business_unit_id=target.business_unit_id), Q(business_unit_id=target.business_unit_id)
    elif target.department_id:
        lead_q, act_q = Q(department_id=target.department_id), Q(department_id=target.department_id)
    leads = Lead.objects.filter(lead_q)
    acts = Activity.objects.filter(act_q, status=Activity.Status.DONE, completed_at__date__gte=start,
                                   completed_at__date__lte=end)
    M = SalesTarget.Metric
    if target.metric == M.NEW_LEADS:
        return Decimal(leads.filter(created_at__date__gte=start, created_at__date__lte=end).count())
    if target.metric == M.QUALIFIED:
        return Decimal(leads.filter(created_at__date__gte=start, created_at__date__lte=end,
                                    status__in=["QUALIFIED", "WON"]).count())
    if target.metric == M.CONVERSIONS:
        return Decimal(leads.filter(converted_at__date__gte=start, converted_at__date__lte=end).count())
    if target.metric == M.REVENUE:
        return leads.filter(converted_at__date__gte=start, converted_at__date__lte=end) \
            .aggregate(t=Sum("expected_revenue"))["t"] or ZERO
    if target.metric == M.MEETINGS:
        return Decimal(acts.filter(kind=Activity.Kind.MEETING).count())
    if target.metric == M.CALLS:
        return Decimal(acts.filter(kind=Activity.Kind.CALL).count())
    if target.metric == M.FOLLOW_UPS:
        return Decimal(acts.filter(kind=Activity.Kind.FOLLOW_UP).count())
    if target.metric in (M.ADMISSIONS, M.FEE_COLLECTION):
        from apps.academy.models import Enrolment, FeePayment

        scope = {}
        if target.user_id:
            scope = {"owner_id": target.user_id}
        elif target.team_id:
            scope = {"team_id": target.team_id}
        elif target.business_unit_id:
            scope = {"business_unit_id": target.business_unit_id}
        elif target.department_id:
            scope = {"department_id": target.department_id}
        if target.metric == M.ADMISSIONS:
            return Decimal(Enrolment.objects.filter(**scope, admission_confirmed_at__date__gte=start,
                                                    admission_confirmed_at__date__lte=end).count())
        return FeePayment.objects.filter(**{f"enrolment__{k}": v for k, v in scope.items()}, paid_on__gte=start,
                                         paid_on__lte=end).aggregate(t=Sum("amount"))["t"] or ZERO
    return ZERO


def progress(target: SalesTarget) -> dict:
    if target.kpi_id:
        from apps.kpi import engine

        start, end = period_bounds(target.period, target.period_start)
        v = engine.value(target.kpi, start, end, engine.Scope.of(target))
        a = v if v is not None else ZERO
    else:
        a = actual(target)
    t = target.target_value or ZERO
    return {"actual": str(a), "achievement": round(float(a) * 100 / float(t), 1) if t else None}


def current_month_start(today: date | None = None) -> date:
    today = today or timezone.localdate()
    return today.replace(day=1)
