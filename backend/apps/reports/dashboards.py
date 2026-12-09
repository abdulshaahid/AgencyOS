"""CEO (SRS §7.2) and COO (§7.3) dashboards: company-wide, consolidated figures.

Each widget is a function of the request context; the dashboard runs the widgets the viewer may see. People with
company-wide dashboard access see every widget; anyone else (a director) sees only the widgets granted to them by
name (``DashboardGrant``), and nothing else of the company. Leads are counted once per person across divisions.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Avg, Count, F, Q, Sum
from django.utils import timezone

from apps.orgs.models import Department

ZERO = Decimal("0")


@dataclass
class Ctx:
    today: date
    month: date
    fy_start: date
    fy_end: date
    now: datetime


def _ctx() -> Ctx:
    from apps.finance.reports import fy_bounds

    today = timezone.localdate()
    s, e = fy_bounds(day=today)
    return Ctx(today=today, month=today.replace(day=1), fy_start=s, fy_end=e, now=timezone.now())


def _depts():
    return {d.pk: d for d in Department.objects.filter(is_active=True).order_by("position", "name")}


def _name(depts, pk):
    return depts[pk].name if pk in depts else "Unassigned"


def _s(v) -> str:
    return str((v or ZERO).quantize(Decimal("0.01"))) if isinstance(v, Decimal) else str(v or 0)


def _rate(n, d):
    return round(n * 100 / d, 1) if d else None


def _day_bounds(day: date):
    start = timezone.make_aware(datetime.combine(day, time.min))
    return start, start + timedelta(days=1)


# ------------------------------------------------------------------ finance widgets (CEO)
def w_revenue(c: Ctx):
    from apps.finance import reports

    fy = reports.profit_and_loss(start=c.fy_start, end=c.today)
    month = reports.profit_and_loss(start=c.month, end=c.today)
    series = []
    m = c.fy_start
    while m <= c.today:
        end = (m.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        pl = reports.profit_and_loss(start=m, end=min(end, c.today))
        series.append({"month": m, "revenue": pl["income"]["total"], "expenses": pl["expenses"]["total"]})
        m = end + timedelta(days=1)
    return {"year": fy["income"]["total"], "month": month["income"]["total"],
            "expenses_year": fy["expenses"]["total"], "expenses_month": month["expenses"]["total"],
            "result_year": fy["net_profit"], "result_month": month["net_profit"], "series": series}


def w_department_revenue(c: Ctx):
    from apps.finance import reports

    pl = reports.profit_and_loss(start=c.fy_start, end=c.today, by_department=True)
    return {"rows": pl.get("departments", [])}


def w_position(c: Ctx):
    from apps.finance import reports

    s = reports.summary(start=c.fy_start, end=c.today)
    ar = reports.receivables(on=c.today)
    overdue = sum((Decimal(v) for k, v in ar["totals"].items() if k != "current"), ZERO)
    return {"cash_and_bank": s["cash_and_bank"], "accounts": reports.cash_position(), "receivables": s["receivables"],
            "receivables_overdue": _s(overdue), "payables": s["payables"], "salary_payable": s["salary_payable"]}


# ------------------------------------------------------------------ sales
def w_leads(c: Ctx):
    from apps.crm.models import Lead

    depts = _depts()
    month = Lead.objects.filter(created_at__date__gte=c.month)
    won = Lead.objects.filter(converted_at__date__gte=c.month)

    def people(qs):  # each person once, plus leads without a contact
        return qs.exclude(contact__isnull=True).values("contact").distinct().count() + qs.filter(
            contact__isnull=True).count()

    by = defaultdict(lambda: {"new": 0, "won": 0})
    for r in month.values("department_id").annotate(n=Count("contact", distinct=True)):
        by[r["department_id"]]["new"] = r["n"]
    for r in won.values("department_id").annotate(n=Count("contact", distinct=True)):
        by[r["department_id"]]["won"] = r["n"]
    rows = [{"id": k or 0, "name": _name(depts, k), **v} for k, v in by.items()]
    rows.sort(key=lambda r: -r["new"])
    return {"new": people(month), "won": people(won), "raw_new": month.count(), "by_department": rows,
            "note": "A person who enquired with more than one division counts once in the company totals."}


def w_targets(c: Ctx):
    from apps.kpi import engine
    from apps.marketing.metrics import progress
    from apps.marketing.models import SalesTarget

    q = engine.quarter_start(c.today)
    rows = []
    for t in SalesTarget.objects.filter(user__isnull=True, team__isnull=True).filter(
            Q(period="MONTH", period_start=c.month) | Q(period="QUARTER", period_start=q)).select_related(
            "kpi", "department", "business_unit"):
        p = progress(t)
        rows.append({"id": t.pk, "for": (t.business_unit.name if t.business_unit_id else t.department.name
                                         if t.department_id else "Company"),
                     "measure": t.kpi.name if t.kpi_id else t.get_metric_display(), "period": t.period,
                     "target": str(t.target_value), "actual": p["actual"], "achievement": p["achievement"],
                     "is_baseline": t.is_baseline})
    rows.sort(key=lambda r: (r["for"], r["measure"]))
    return {"rows": rows}


# ------------------------------------------------------------------ people
def w_productivity(c: Ctx):
    from apps.accounts.models import User
    from apps.projects.models import Task
    from apps.timesheets.models import TimeEntry

    depts = _depts()
    days = (c.today - c.month).days + 1
    people = User.objects.filter(is_active=True)
    cap = {r["department_id"]: r["h"] or 0 for r in people.values("department_id").annotate(h=Sum("weekly_capacity_hours"))}
    hours = {r["user__department_id"]: (r["m"] or 0) / 60 for r in TimeEntry.objects.filter(
        date__gte=c.month, date__lte=c.today).values("user__department_id").annotate(m=Sum("minutes"))}
    done = {r["assignee__department_id"]: r["n"] for r in Task.objects.filter(
        completed_at__date__gte=c.month).values("assignee__department_id").annotate(n=Count("id"))}
    heads = {r["department_id"]: r["n"] for r in people.values("department_id").annotate(n=Count("id"))}
    rows = []
    for k in set(heads) | set(hours) | set(done):
        capacity = cap.get(k, 0) * days / 7  # weekly hours pro-rated to the days elapsed
        rows.append({"id": k or 0, "name": _name(depts, k), "people": heads.get(k, 0),
                     "hours": round(hours.get(k, 0), 1), "utilisation": _rate(hours.get(k, 0), capacity),
                     "tasks_completed": done.get(k, 0)})
    rows.sort(key=lambda r: -r["hours"])
    total_h = sum(hours.values())
    total_cap = sum(cap.values()) * days / 7
    return {"hours": round(total_h, 1), "utilisation": _rate(total_h, total_cap),
            "tasks_completed": sum(done.values()), "by_department": rows}


def w_attendance(c: Ctx):
    from apps.accounts.models import User
    from apps.attendance.models import AttendanceRecord, LeaveRequest

    depts = _depts()
    people = User.objects.filter(is_active=True)
    recs = AttendanceRecord.objects.filter(date=c.today)
    leave = set(LeaveRequest.objects.filter(status="APPROVED", start_date__lte=c.today, end_date__gte=c.today)
                .values_list("user_id", flat=True))
    status = {r.user_id: r.status for r in recs}
    rows = defaultdict(lambda: {"people": 0, "present": 0, "late": 0, "on_leave": 0, "not_in": 0})
    for u in people.values("pk", "department_id"):
        r = rows[u["department_id"]]
        r["people"] += 1
        st = status.get(u["pk"])
        if u["pk"] in leave or st == "ON_LEAVE":
            r["on_leave"] += 1
        elif st == "LATE":
            r["late"] += 1
            r["present"] += 1
        elif st in ("PRESENT", "HALF_DAY"):
            r["present"] += 1
        else:
            r["not_in"] += 1
    out = [{"id": k or 0, "name": _name(depts, k), **v, "rate": _rate(v["present"], v["people"] - v["on_leave"])}
           for k, v in rows.items()]
    out.sort(key=lambda r: r["name"])
    tot = {k: sum(r[k] for r in out) for k in ("people", "present", "late", "on_leave", "not_in")}
    return {"date": c.today, **tot, "rate": _rate(tot["present"], tot["people"] - tot["on_leave"]),
            "by_department": out}


def w_tasks(c: Ctx):
    from apps.projects.models import Task

    depts = _depts()
    open_ = Task.objects.exclude(status="DONE")
    by = defaultdict(lambda: {"open": 0, "due_today": 0, "overdue": 0, "done_today": 0})
    for r in open_.values("project__department_id").annotate(
            n=Count("id"), today=Count("id", filter=Q(due_date=c.today)),
            late=Count("id", filter=Q(due_date__lt=c.today))):
        by[r["project__department_id"]].update(open=r["n"], due_today=r["today"], overdue=r["late"])
    s, e = _day_bounds(c.today)
    for r in Task.objects.filter(completed_at__gte=s, completed_at__lt=e).values("project__department_id") \
            .annotate(n=Count("id")):
        by[r["project__department_id"]]["done_today"] = r["n"]
    rows = sorted(({"id": k or 0, "name": _name(depts, k), **v} for k, v in by.items()), key=lambda r: -r["open"])
    return {k: sum(r[k] for r in rows) for k in ("open", "due_today", "overdue", "done_today")} | {"by_department": rows}


# ------------------------------------------------------------------ operations
def w_follow_ups(c: Ctx):
    from apps.crm.models import Activity

    depts = _depts()
    overdue = Activity.objects.filter(status="PLANNED", due_at__lt=c.now)
    rows = sorted(({"id": r["department_id"] or 0, "name": _name(depts, r["department_id"]), "overdue": r["n"]}
                   for r in overdue.values("department_id").annotate(n=Count("id"))), key=lambda r: -r["overdue"])
    week = Activity.objects.filter(completed_at__date__gte=c.today - timedelta(days=6), status="DONE")
    done = {r["department_id"]: r["n"] for r in week.values("department_id").annotate(n=Count("id"))}
    for r in rows:
        r["done_7d"] = done.get(r["id"] or None, 0)
    return {"overdue": overdue.count(), "done_7d": week.count(), "by_department": rows}


def w_department_activity(c: Ctx):
    from apps.crm.models import Activity, Lead
    from apps.projects.models import Task

    depts = _depts()
    since = c.today - timedelta(days=6)
    acts = {r["department_id"]: r for r in Activity.objects.filter(status="DONE", completed_at__date__gte=since)
            .values("department_id").annotate(n=Count("id"), calls=Count("id", filter=Q(kind="CALL")),
                                              meetings=Count("id", filter=Q(kind="MEETING")))}
    leads = {r["department_id"]: r["n"] for r in Lead.objects.filter(created_at__date__gte=since)
             .values("department_id").annotate(n=Count("id"))}
    tasks = {r["project__department_id"]: r["n"] for r in Task.objects.filter(completed_at__date__gte=since)
             .values("project__department_id").annotate(n=Count("id"))}
    rows = []
    for k in depts:
        a = acts.get(k, {})
        rows.append({"id": k, "name": depts[k].name, "activities": a.get("n", 0), "calls": a.get("calls", 0),
                     "meetings": a.get("meetings", 0), "new_leads": leads.get(k, 0), "tasks_completed": tasks.get(k, 0)})
    return {"since": since, "rows": rows}


def w_sales_progress(c: Ctx):
    from apps.crm.models import Lead

    depts = _depts()
    rows = []
    agg = {r["department_id"]: r for r in Lead.objects.filter(created_at__date__gte=c.month).values("department_id")
           .annotate(new=Count("id"), qualified=Count("id", filter=Q(status__in=["QUALIFIED", "WON"])))}
    won = {r["department_id"]: r for r in Lead.objects.filter(converted_at__date__gte=c.month).values("department_id")
           .annotate(n=Count("id"), value=Sum("expected_revenue"))}
    open_ = {r["department_id"]: r["n"] for r in Lead.objects.filter(status__in=["NEW", "CONTACTED", "QUALIFIED"])
             .values("department_id").annotate(n=Count("id"))}
    for k, d in depts.items():
        a, w = agg.get(k, {}), won.get(k, {})
        if not (a or w or open_.get(k)):
            continue
        rows.append({"id": k, "name": d.name, "new": a.get("new", 0), "qualified": a.get("qualified", 0),
                     "won": w.get("n", 0), "won_value": _s(w.get("value") or ZERO), "open": open_.get(k, 0),
                     "conversion": _rate(w.get("n", 0), a.get("qualified", 0))})
    return {"rows": rows}


def w_service(c: Ctx):
    from apps.projects.models import Deliverable
    from apps.support.models import SupportTicket

    open_ = SupportTicket.objects.exclude(status__in=["RESOLVED", "CLOSED"])
    breached = open_.filter(Q(response_breached_at__isnull=False) | Q(resolution_breached_at__isnull=False))
    csat = SupportTicket.objects.filter(resolved_at__date__gte=c.today - timedelta(days=30),
                                        csat__isnull=False).aggregate(v=Avg("csat"))["v"]
    return {"open": open_.count(), "breached": breached.count(),
            "urgent": open_.filter(priority__in=["URGENT", "HIGH"]).count(),
            "by_priority": list(open_.values("priority").annotate(n=Count("id")).order_by("priority")),
            "waiting_on_client": Deliverable.objects.filter(status="SUBMITTED").count(),
            "csat_30d": csat if csat is None else round(csat, 2)}


def w_admissions(c: Ctx):
    from apps.academy.models import Enrolment
    from apps.admissions.models import AdmissionApplication

    acad = {r["status"]: r["n"] for r in Enrolment.objects.values("status").annotate(n=Count("id"))}
    month = Enrolment.objects.filter(enrolled_on__gte=c.month)
    by_academy = list(Enrolment.objects.filter(admission_confirmed_at__date__gte=c.month)
                      .values(name=F("academy__name")).annotate(n=Count("id")).order_by("-n"))
    apps_ = {r["status"]: r["n"] for r in AdmissionApplication.objects.values("status").annotate(n=Count("id"))}
    return {"academy": {"registered_month": month.count(),
                        "confirmed_month": Enrolment.objects.filter(admission_confirmed_at__date__gte=c.month).count(),
                        "by_status": acad, "confirmed_by_academy": by_academy},
            "education": {"by_status": apps_,
                          "confirmed_month": AdmissionApplication.objects.filter(confirmed_on__gte=c.month).count(),
                          "offers_month": AdmissionApplication.objects.filter(offer_on__gte=c.month).count()}}


def w_recruitment(c: Ctx):
    from apps.academy.models import Placement as AcademyPlacement
    from apps.recruitment.models import Application, Placement

    depts = _depts()
    stages = {r["stage"]: r["n"] for r in Application.objects.exclude(stage__in=["REJECTED", "WITHDRAWN", "JOINED"])
              .values("stage").annotate(n=Count("id"))}
    by_dept = [{"id": r["department_id"] or 0, "name": _name(depts, r["department_id"]), "placements": r["n"]}
               for r in Placement.objects.filter(created_at__date__gte=c.fy_start).values("department_id")
               .annotate(n=Count("id"))]
    return {"pipeline": stages, "placements_month": Placement.objects.filter(created_at__date__gte=c.month).count(),
            "placements_year": Placement.objects.filter(created_at__date__gte=c.fy_start).count(),
            "joined_month": Placement.objects.filter(joined_on__gte=c.month).count(), "by_department": by_dept,
            "academy_placed_year": AcademyPlacement.objects.filter(status="PLACED", placed_on__gte=c.fy_start).count()}


def w_projects(c: Ctx):
    from apps.projects.models import Project, Task

    qs = Project.objects.all()
    status = {r["status"]: r["n"] for r in qs.values("status").annotate(n=Count("id"))}
    active = qs.filter(status__in=["PLANNING", "ACTIVE", "ON_HOLD"])
    overdue = active.filter(due_date__lt=c.today)
    rows = []
    for p in active.select_related("client", "manager").annotate(
            total=Count("tasks"), done=Count("tasks", filter=Q(tasks__status="DONE"))).order_by("due_date")[:12]:
        rows.append({"id": p.pk, "name": p.name, "client": p.client.name if p.client_id else "",
                     "manager": p.manager.full_name if p.manager_id else "", "status": p.status, "due_date": p.due_date,
                     "progress": _rate(p.done, p.total), "overdue": bool(p.due_date and p.due_date < c.today)})
    return {"by_status": status, "active": active.count(), "overdue": overdue.count(),
            "delivered_year": qs.filter(delivered_on__gte=c.fy_start).count(),
            "overdue_tasks": Task.objects.filter(project__in=active, due_date__lt=c.today).exclude(status="DONE").count(),
            "projects": rows}


def w_approvals(c: Ctx):
    from apps.approvals.models import ApprovalRequest

    pending = ApprovalRequest.objects.filter(status="PENDING")
    oldest = pending.order_by("created_at").first()
    return {"pending": pending.count(), "amount": _s(pending.aggregate(t=Sum("amount"))["t"] or ZERO),
            "by_kind": list(pending.values("kind").annotate(n=Count("id")).order_by("-n")),
            "oldest_days": (c.now - oldest.created_at).days if oldest else None,
            "over_3_days": pending.filter(created_at__lt=c.now - timedelta(days=3)).count()}


def w_issues(c: Ctx):
    """Things going wrong right now, most urgent first (COO: operational issues)."""
    from apps.approvals.models import ApprovalRequest
    from apps.crm.models import Lead
    from apps.finance.models import Invoice
    from apps.projects.models import Task
    from apps.support.models import SupportTicket

    items = [
        ("tickets_breached", "Support tickets past their SLA", SupportTicket.objects.exclude(
            status__in=["RESOLVED", "CLOSED"]).filter(resolution_breached_at__isnull=False).count(), "/support"),
        ("leads_uncontacted", "New leads past first-contact time", Lead.objects.filter(
            status="NEW", sla_breached_at__isnull=False).count(), "/leads"),
        ("tasks_week_late", "Tasks over a week late", Task.objects.exclude(status="DONE").filter(
            due_date__lt=c.today - timedelta(days=7)).count(), "/projects"),
        ("invoices_overdue", "Invoices overdue over 30 days", Invoice.objects.filter(
            status__in=Invoice.OPEN, due_date__lt=c.today - timedelta(days=30)).count(), "/finance/invoices"),
        ("approvals_stuck", "Approvals waiting over 3 days", ApprovalRequest.objects.filter(
            status="PENDING", created_at__lt=c.now - timedelta(days=3)).count(), "/approvals"),
    ]
    return {"rows": [{"key": k, "label": label, "count": n, "link": link} for k, label, n, link in items if n]}


WIDGETS = {
    # key: (label, dashboard, function)
    "revenue": ("Revenue, expenses and operating result", "ceo", w_revenue),
    "department_revenue": ("Department-wise revenue", "ceo", w_department_revenue),
    "position": ("Cash, bank, receivables and payables", "ceo", w_position),
    "leads": ("New leads and conversions", "ceo", w_leads),
    "targets": ("Department target achievement", "ceo", w_targets),
    "productivity": ("Employee productivity", "both", w_productivity),
    "admissions": ("Admissions", "both", w_admissions),
    "recruitment": ("Candidate processing and placements", "both", w_recruitment),
    "projects": ("IT projects and delivery", "both", w_projects),
    "approvals": ("Pending approvals", "ceo", w_approvals),
    "attendance": ("Attendance today", "coo", w_attendance),
    "department_activity": ("Department activity (7 days)", "coo", w_department_activity),
    "tasks": ("Daily and pending tasks", "coo", w_tasks),
    "follow_ups": ("Overdue follow-ups", "coo", w_follow_ups),
    "sales_progress": ("Department sales progress", "coo", w_sales_progress),
    "service": ("Customer service issues", "coo", w_service),
    "issues": ("Operational issues", "coo", w_issues),
}
FINANCE_WIDGETS = {"revenue", "department_revenue", "position"}


def widgets_for(board: str) -> list[str]:
    return [k for k, (_, b, _) in WIDGETS.items() if b in (board, "both")]


def build(board: str, allowed: set[str] | None) -> dict:
    """Run the dashboard's widgets; ``allowed`` limits them (None = all)."""
    c = _ctx()
    out = {}
    for key in widgets_for(board):
        if allowed is not None and key not in allowed:
            continue
        out[key] = {"label": WIDGETS[key][0], **WIDGETS[key][2](c)}
    return {"board": board, "as_of": c.now, "financial_year": {"start": c.fy_start, "end": c.fy_end},
            "widgets": out}
