"""The report catalogue (SRS Module 11). Every report takes the same filters — a date range plus department,
business unit, team and employee — and builds rows only from querysets scoped to what the viewer may see, so a
report can never show more than the lists behind it. Money columns obey the field permissions of their module.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Callable

from django.db.models import Count, F, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.orgs.models import BusinessUnit, Department, Team
from apps.rbac.engine import access_for
from apps.rbac.registry import ALL, DEPARTMENT

ZERO = Decimal("0")


@dataclass
class Params:
    start: date
    end: date
    department: Department | None = None
    business_unit: BusinessUnit | None = None
    team: Team | None = None
    employee: User | None = None
    interval: str = "month"  # day | week | month (department report)

    def as_dict(self) -> dict:
        return {"from": self.start.isoformat(), "to": self.end.isoformat(),
                "department": self.department.pk if self.department else None,
                "business_unit": self.business_unit.pk if self.business_unit else None,
                "team": self.team.pk if self.team else None, "employee": self.employee.pk if self.employee else None,
                "interval": self.interval}


def parse_params(data) -> Params:
    def d(key, default):
        v = data.get(key)
        if not v:
            return default
        try:
            return date.fromisoformat(str(v)[:10])
        except ValueError:
            raise ValidationError({key: "Use YYYY-MM-DD."})

    def obj(model, key):
        v = data.get(key)
        if v in (None, "", "null"):
            return None
        try:
            return model.objects.get(pk=int(v))
        except (ValueError, TypeError, model.DoesNotExist):
            raise ValidationError({key: "Unknown."})

    today = timezone.localdate()
    end = d("to", today)
    start = d("from", end.replace(day=1))
    if start > end:
        raise ValidationError({"from": "The start is after the end."})
    if (end - start).days > 3 * 366:
        raise ValidationError({"from": "Choose at most three years."})
    interval = data.get("interval") or "month"
    if interval not in ("day", "week", "month"):
        raise ValidationError({"interval": "Use day, week or month."})
    return Params(start, end, obj(Department, "department"), obj(BusinessUnit, "business_unit"), obj(Team, "team"),
                  obj(User, "employee"), interval)


def col(key, label, kind="text"):
    return {"key": key, "label": label, "type": kind}


def _m(v) -> str:
    return str((v or ZERO).quantize(Decimal("0.01")))


def _rate(n, d):
    return round(n * 100 / d, 1) if d else None


def _place(qs, p: Params, *, dept="department", bu="business_unit", team="team", user="owner"):
    """Apply the department / unit / team / employee filters through the given paths (None = not applicable)."""
    if p.department and dept:
        qs = qs.filter(**{f"{dept}_id" if "__" not in dept else f"{dept}__id": p.department.pk})
    if p.business_unit and bu:
        qs = qs.filter(**{f"{bu}_id" if "__" not in bu else f"{bu}__id": p.business_unit.pk})
    if p.team and team:
        qs = qs.filter(**{f"{team}_id" if "__" not in team else f"{team}__id": p.team.pk})
    if p.employee and user:
        qs = qs.filter(**{f"{user}_id" if "__" not in user else f"{user}__id": p.employee.pk})
    return qs


def _people(user, p: Params, code="reports.view"):
    q = access_for(user).users_q(code)
    qs = User.objects.filter(is_active=True).select_related("department", "business_unit")
    if q is not None:
        qs = qs.filter(q)
    return _place(qs, p, user="", dept="department", bu="business_unit", team="team").filter(
        **({"pk": p.employee.pk} if p.employee else {}))


def _finance_department(user, p: Params):
    """Finance reports: company-wide finance viewers see any department; department-scoped viewers only theirs."""
    acc = access_for(user)
    if acc.superuser or acc.level("finance.view") >= ALL:
        return p.department
    allowed = {d for g in acc.grants.get("finance.view", ()) if g.level >= DEPARTMENT for d in g.departments}
    if not allowed:
        raise PermissionDenied("This report needs department-level finance access.")
    if p.department and p.department.pk in allowed:
        return p.department
    if p.department:
        raise PermissionDenied("You can't see this department's finances.")
    pick = user.department_id if user.department_id in allowed else next(iter(allowed))
    return Department.objects.get(pk=pick)


def _bucket(day: date, interval: str) -> date:
    if interval == "day":
        return day
    if interval == "week":
        return day - timedelta(days=day.weekday())
    return day.replace(day=1)


# ------------------------------------------------------------------ CRM and sales
def department_report(user, p: Params):
    from apps.crm.models import Activity, Lead
    from apps.projects.models import Task

    acc = access_for(user)
    leads = _place(acc.filter(Lead.objects.all(), "view"), p)
    acts = _place(acc.filter(Activity.objects.filter(status="DONE"), "view"), p)
    tasks = _place(acc.filter(Task.objects.all(), "view"), p, dept="project__department",
                   bu="project__business_unit", team="assignee__team", user="assignee")
    depts = {d.pk: d.name for d in Department.objects.all()}
    rows = defaultdict(lambda: {"new_leads": 0, "won": 0, "activities": 0, "meetings": 0, "tasks_completed": 0})
    rng = (p.start, p.end)

    def add(qs, when, key, dept="department_id"):
        for r in qs.filter(**{f"{when}__date__range": rng}).annotate(d=TruncDate(when)).values("d", dept) \
                .annotate(n=Count("id")):
            rows[(_bucket(r["d"], p.interval), r[dept])][key] += r["n"]

    add(leads, "created_at", "new_leads")
    add(leads, "converted_at", "won")
    add(acts, "completed_at", "activities")
    add(acts.filter(kind="MEETING"), "completed_at", "meetings")
    add(tasks, "completed_at", "tasks_completed", dept="project__department_id")
    out = [{"period": k[0], "department": depts.get(k[1], "Unassigned"), **v} for k, v in rows.items()]
    out.sort(key=lambda r: (r["period"], r["department"]))
    return [col("period", "Period", "date"), col("department", "Department"), col("new_leads", "New leads", "number"),
            col("won", "Won", "number"), col("activities", "Activities done", "number"),
            col("meetings", "Meetings", "number"), col("tasks_completed", "Tasks completed", "number")], out


def employee_performance(user, p: Params):
    from apps.crm.models import Activity, Lead
    from apps.projects.models import Task
    from apps.timesheets.models import TimeEntry

    people = list(_people(user, p))
    ids = [u.pk for u in people]
    rng = (p.start, p.end)

    def by(qs, field="owner_id"):
        return {r[field]: r["n"] for r in qs.values(field).annotate(n=Count("id"))}

    new = by(Lead.objects.filter(owner_id__in=ids, created_at__date__range=rng))
    won = by(Lead.objects.filter(owner_id__in=ids, converted_at__date__range=rng))
    done = by(Activity.objects.filter(owner_id__in=ids, status="DONE", completed_at__date__range=rng))
    fu_due = by(Activity.objects.filter(owner_id__in=ids, kind="FOLLOW_UP", due_at__date__range=rng).exclude(
        status="CANCELLED"))
    fu_done = by(Activity.objects.filter(owner_id__in=ids, kind="FOLLOW_UP", status="DONE", due_at__date__range=rng))
    tasks = by(Task.objects.filter(assignee_id__in=ids, completed_at__date__range=rng), "assignee_id")
    hours = {r["user_id"]: (r["m"] or 0) / 60 for r in TimeEntry.objects.filter(user_id__in=ids, date__range=rng)
             .values("user_id").annotate(m=Sum("minutes"))}
    rows = [{"employee": u.full_name, "department": u.department.name if u.department_id else "",
             "new_leads": new.get(u.pk, 0), "won": won.get(u.pk, 0), "activities": done.get(u.pk, 0),
             "follow_up_completion": _rate(fu_done.get(u.pk, 0), fu_due.get(u.pk, 0)),
             "tasks_completed": tasks.get(u.pk, 0), "hours": round(hours.get(u.pk, 0), 1)} for u in people]
    rows.sort(key=lambda r: (-r["won"], -r["tasks_completed"], r["employee"]))
    return [col("employee", "Employee"), col("department", "Department"), col("new_leads", "New leads", "number"),
            col("won", "Won", "number"), col("activities", "Activities", "number"),
            col("follow_up_completion", "Follow-up completion %", "percent"),
            col("tasks_completed", "Tasks completed", "number"), col("hours", "Hours logged", "number")], rows


def sales_conversion(user, p: Params):
    from apps.crm.models import Lead

    qs = _place(access_for(user).filter(Lead.objects.filter(created_at__date__range=(p.start, p.end)), "view"), p)
    rows = []
    for r in qs.values("department__name", "pipeline__name").annotate(
            leads=Count("contact", distinct=True), qualified=Count("id", filter=Q(status__in=["QUALIFIED", "WON"])),
            won=Count("id", filter=Q(status="WON")), lost=Count("id", filter=Q(status="LOST")),
            value=Sum("expected_revenue", filter=Q(status="WON"))).order_by("department__name"):
        rows.append({"department": r["department__name"] or "Unassigned", "pipeline": r["pipeline__name"] or "",
                     "leads": r["leads"], "qualified": r["qualified"], "won": r["won"], "lost": r["lost"],
                     "conversion": _rate(r["won"], r["qualified"]), "won_value": _m(r["value"])})
    cols = [col("department", "Department"), col("pipeline", "Pipeline"), col("leads", "Leads (people)", "number"),
            col("qualified", "Qualified", "number"), col("won", "Won", "number"), col("lost", "Lost", "number"),
            col("conversion", "Conversion %", "percent")]
    if access_for(user).can_view_field("leads.expected_revenue"):
        cols.append(col("won_value", "Won value", "money"))
    else:
        for r in rows:
            r.pop("won_value")
    return cols, rows


def lead_sources(user, p: Params):
    from apps.crm.models import Lead

    qs = _place(access_for(user).filter(Lead.objects.filter(created_at__date__range=(p.start, p.end)), "view"), p)
    rows = [{"source": r["source__name"] or "Not recorded", "leads": r["leads"], "qualified": r["qualified"],
             "won": r["won"], "conversion": _rate(r["won"], r["leads"])}
            for r in qs.values("source__name").annotate(
                leads=Count("id"), qualified=Count("id", filter=Q(status__in=["QUALIFIED", "WON"])),
                won=Count("id", filter=Q(status="WON"))).order_by("-leads")]
    return [col("source", "Source"), col("leads", "Leads", "number"), col("qualified", "Qualified", "number"),
            col("won", "Won", "number"), col("conversion", "Conversion %", "percent")], rows


def follow_up_completion(user, p: Params):
    from apps.crm.models import Activity

    now = timezone.now()
    qs = _place(access_for(user).filter(Activity.objects.filter(kind="FOLLOW_UP", due_at__date__range=(p.start, p.end))
                                        .exclude(status="CANCELLED"), "view"), p)
    rows = []
    for r in qs.values("owner__first_name", "owner__last_name", "department__name").annotate(
            due=Count("id"), done=Count("id", filter=Q(status="DONE")),
            on_time=Count("id", filter=Q(status="DONE", completed_at__lte=F("due_at"))),
            overdue=Count("id", filter=Q(status="PLANNED", due_at__lt=now))):
        rows.append({"employee": f"{r['owner__first_name'] or ''} {r['owner__last_name'] or ''}".strip() or "Unassigned",
                     "department": r["department__name"] or "", "due": r["due"], "done": r["done"],
                     "on_time": r["on_time"], "overdue": r["overdue"], "completion": _rate(r["done"], r["due"])})
    rows.sort(key=lambda r: (r["completion"] is None, -(r["completion"] or 0)))
    return [col("employee", "Employee"), col("department", "Department"), col("due", "Due", "number"),
            col("done", "Done", "number"), col("on_time", "Done on time", "number"),
            col("overdue", "Overdue", "number"), col("completion", "Completion %", "percent")], rows


# ------------------------------------------------------------------ finance
def revenue_collection(user, p: Params):
    from apps.finance import reports

    dept = _finance_department(user, p)
    c = reports.collections(start=p.start, end=p.end, department=dept)
    rows = [{"group": "Department", "label": r["name"], "amount": r["amount"]} for r in c["by_department"]]
    rows += [{"group": "Source", "label": r["label"], "amount": r["amount"]} for r in c["by_source"]]
    rows += [{"group": "Account", "label": r["label"], "amount": r["amount"]} for r in c["by_account"]]
    return ([col("group", "By"), col("label", "Name"), col("amount", "Collected", "money")], rows,
            {"collected": c["collected"], "due": c["due"], "efficiency": c["efficiency"]})


def pending_payments(user, p: Params):
    from apps.academy.models import Enrolment, FeeInstallment
    from apps.finance import reports
    from apps.finance.models import Invoice

    acc = access_for(user)
    rows = []
    if acc.has("finance.view"):
        dept = _finance_department(user, p)
        inv = acc.filter(Invoice.objects.all(), "view")
        if dept:
            inv = inv.filter(department=dept)
        for r in reports.receivables(on=p.end, invoices=inv)["invoices"]:
            rows.append({"kind": "Invoice", "reference": r["number"], "party": r["party"],
                         "department": r["department"], "due_date": r["due_date"], "amount": r["balance"],
                         "days_overdue": r["days_overdue"]})
    if acc.has("academy.view") and acc.can_view_field("academy.fees"):
        enr = _place(acc.filter(Enrolment.objects.all(), "view"), p)
        inst = FeeInstallment.objects.exclude(status="PAID").filter(enrolment__in=enr, due_date__lte=p.end)
        for i in inst.select_related("enrolment__student__contact", "enrolment__department"):
            rows.append({"kind": "Academy fee", "reference": f"Instalment {i.number}",
                         "party": i.enrolment.student.contact.name, "department": i.enrolment.department.name
                         if i.enrolment.department_id else "", "due_date": i.due_date,
                         "amount": _m(i.amount - i.paid_amount), "days_overdue": max(0, (p.end - i.due_date).days)})
    if not rows and not (acc.has("finance.view") or acc.has("academy.view")):
        raise PermissionDenied("This report needs finance or academy access.")
    rows.sort(key=lambda r: -r["days_overdue"])
    total = sum((Decimal(r["amount"]) for r in rows), ZERO)
    return ([col("kind", "Type"), col("reference", "Reference"), col("party", "Owed by"),
             col("department", "Department"), col("due_date", "Due", "date"), col("amount", "Outstanding", "money"),
             col("days_overdue", "Days overdue", "number")], rows, {"total": _m(total)})


def department_expenses(user, p: Params):
    from apps.finance import reports

    dept = _finance_department(user, p)
    pl = reports.profit_and_loss(start=p.start, end=p.end, department=dept, business_unit=p.business_unit,
                                 by_department=True)
    depts = {d.pk: d.name for d in Department.objects.all()}
    rows = []
    for g in pl["expenses"]["groups"]:
        for r in g["rows"]:
            for dept_id, amt in r.get("departments", {}).items():
                if Decimal(amt):
                    rows.append({"department": depts.get(int(dept_id), "Unassigned"), "group": g["name"],
                                 "account": f"{r['code']} {r['name']}", "amount": amt})
    rows.sort(key=lambda r: (r["department"], -Decimal(r["amount"])))
    return ([col("department", "Department"), col("group", "Group"), col("account", "Account"),
             col("amount", "Amount", "money")], rows, {"total": pl["expenses"]["total"]})


def budget_vs_actual(user, p: Params):
    from apps.core.numbering import financial_year
    from apps.finance import reports

    dept = _finance_department(user, p)
    b = reports.budget_vs_actual(fy=financial_year(p.end), department=dept, upto=p.end)
    rows = [{"department": r["department"], "account": f"{r['account']['code']} {r['account']['name']}",
             "annual": r["annual"], "to_date": r["to_date"], "actual": r["actual"], "variance": r["variance"],
             "used": r["used_percent"]} for r in b["rows"]]
    return ([col("department", "Department"), col("account", "Account"), col("annual", "Annual budget", "money"),
             col("to_date", "Budget to date", "money"), col("actual", "Actual", "money"),
             col("variance", "Variance (+ favourable)", "money"), col("used", "Used %", "percent")], rows,
            b["totals"])


def profit_and_loss(user, p: Params):
    from apps.finance import reports

    dept = _finance_department(user, p)
    pl = reports.profit_and_loss(start=p.start, end=p.end, department=dept, business_unit=p.business_unit)
    rows = []
    for section, data in (("Income", pl["income"]), ("Expenses", pl["expenses"])):
        for g in data["groups"]:
            for r in g["rows"]:
                rows.append({"section": section, "group": g["name"], "account": f"{r['code']} {r['name']}",
                             "amount": r["amount"]})
    return ([col("section", "Section"), col("group", "Group"), col("account", "Account"),
             col("amount", "Amount", "money")], rows,
            {"income": pl["income"]["total"], "expenses": pl["expenses"]["total"], "net_profit": pl["net_profit"]})


# ------------------------------------------------------------------ divisions
def academy_admissions(user, p: Params):
    from apps.academy.models import Enrolment

    qs = _place(access_for(user).filter(Enrolment.objects.all(), "view"), p)
    rng = (p.start, p.end)
    rows = []
    for r in qs.values("academy__name", "course__name").annotate(
            registered=Count("id", filter=Q(enrolled_on__range=rng)),
            confirmed=Count("id", filter=Q(admission_confirmed_at__date__range=rng)),
            completed=Count("id", filter=Q(completed_on__range=rng)),
            dropped=Count("id", filter=Q(status__in=["DROPPED", "CANCELLED"], updated_at__date__range=rng))
    ).order_by("academy__name", "course__name"):
        if r["registered"] or r["confirmed"] or r["completed"] or r["dropped"]:
            rows.append({"academy": r["academy__name"], "course": r["course__name"], "registered": r["registered"],
                         "confirmed": r["confirmed"], "completed": r["completed"], "dropped": r["dropped"],
                         "conversion": _rate(r["confirmed"], r["registered"])})
    return [col("academy", "Academy"), col("course", "Course"), col("registered", "Registered", "number"),
            col("confirmed", "Paid admissions", "number"), col("completed", "Completed", "number"),
            col("dropped", "Dropped", "number"), col("conversion", "Registration → admission %", "percent")], rows


def student_fees(user, p: Params):
    from apps.academy.models import Enrolment, FeePayment

    acc = access_for(user)
    if not acc.can_view_field("academy.fees"):
        raise PermissionDenied("This report needs access to student fees.")
    enr = _place(acc.filter(Enrolment.objects.exclude(status="CANCELLED"), "view"), p)
    paid = {r["enrolment__batch_id"]: r["t"] for r in FeePayment.objects.filter(
        enrolment__in=enr, paid_on__range=(p.start, p.end)).values("enrolment__batch_id").annotate(t=Sum("amount"))}
    paid_all = {r["enrolment__batch_id"]: r["t"] for r in FeePayment.objects.filter(enrolment__in=enr)
                .values("enrolment__batch_id").annotate(t=Sum("amount"))}
    rows = []
    for r in enr.values("batch_id", "batch__code", "course__name", "academy__name").annotate(
            n=Count("id"), billed=Sum("fee"), discount=Sum("discount")).order_by("academy__name", "batch__code"):
        net = (r["billed"] or ZERO) - (r["discount"] or ZERO)
        got = paid_all.get(r["batch_id"]) or ZERO
        rows.append({"academy": r["academy__name"], "batch": r["batch__code"] or "No batch", "course": r["course__name"],
                     "students": r["n"], "fees": _m(net), "collected_in_period": _m(paid.get(r["batch_id"])),
                     "collected_total": _m(got), "balance": _m(net - got)})
    return ([col("academy", "Academy"), col("batch", "Batch"), col("course", "Course"),
             col("students", "Students", "number"), col("fees", "Fees (net of discount)", "money"),
             col("collected_in_period", "Collected in period", "money"),
             col("collected_total", "Collected to date", "money"), col("balance", "Balance", "money")], rows,
            {"collected_in_period": _m(sum((Decimal(r["collected_in_period"]) for r in rows), ZERO)),
             "balance": _m(sum((Decimal(r["balance"]) for r in rows), ZERO))})


def candidate_placements(user, p: Params):
    from apps.recruitment.models import Placement

    acc = access_for(user)
    qs = _place(acc.filter(Placement.objects.filter(created_at__date__range=(p.start, p.end)), "view"), p)
    fees = acc.can_view_field("recruitment.fees")
    rows = []
    for pl in qs.select_related("candidate__contact", "employer", "vacancy", "department").order_by("-created_at"):
        r = {"candidate": pl.candidate.contact.name, "employer": pl.employer.name, "position": pl.vacancy.title,
             "department": pl.department.name if pl.department_id else "", "joined_on": pl.joined_on,
             "status": pl.get_status_display()}
        if fees:
            r.update(fee=_m(pl.placement_fee), fee_status=pl.fee_status)
        rows.append(r)
    cols = [col("candidate", "Candidate"), col("employer", "Employer"), col("position", "Position"),
            col("department", "Department"), col("joined_on", "Joined", "date"), col("status", "Status")]
    if fees:
        cols += [col("fee", "Placement fee", "money"), col("fee_status", "Fee status")]
    return cols, rows


def it_projects(user, p: Params):
    from apps.projects.models import Project
    from apps.timesheets.models import TimeEntry

    qs = _place(access_for(user).filter(Project.objects.all(), "view"), p, team=None, user="manager").filter(
        Q(status__in=["PLANNING", "ACTIVE", "ON_HOLD"]) | Q(delivered_on__range=(p.start, p.end)))
    qs = qs.annotate(total=Count("tasks", distinct=True), done=Count("tasks", filter=Q(tasks__status="DONE"),
                                                                     distinct=True))
    logged = {r["project_id"]: (r["m"] or 0) / 60 for r in TimeEntry.objects.filter(project__in=qs)
              .values("project_id").annotate(m=Sum("minutes"))}
    today = timezone.localdate()
    rows = [{"project": pr.name, "client": pr.client.name if pr.client_id else "", "manager":
             pr.manager.full_name if pr.manager_id else "", "status": pr.get_status_display(), "due": pr.due_date,
             "delivered": pr.delivered_on, "budget_hours": pr.budget_hours, "logged_hours": round(logged.get(pr.pk, 0), 1),
             "tasks": f"{pr.done}/{pr.total}", "progress": _rate(pr.done, pr.total),
             "on_time": ("Yes" if pr.delivered_on and pr.due_date and pr.delivered_on <= pr.due_date else
                         "No" if (pr.delivered_on and pr.due_date) or (pr.due_date and pr.due_date < today) else "")}
            for pr in qs.select_related("client", "manager").order_by("due_date")]
    return [col("project", "Project"), col("client", "Client"), col("manager", "Manager"), col("status", "Status"),
            col("due", "Due", "date"), col("delivered", "Delivered", "date"),
            col("budget_hours", "Budget hours", "number"), col("logged_hours", "Logged hours", "number"),
            col("tasks", "Tasks done"), col("progress", "Progress %", "percent"), col("on_time", "On time")], rows


def attendance(user, p: Params):
    from apps.attendance.models import AttendanceRecord, LeaveRequest

    if not access_for(user).has("attendance.view"):
        raise PermissionDenied("This report needs attendance access.")
    people = list(_people(user, p, "attendance.view"))
    ids = [u.pk for u in people]
    recs = defaultdict(lambda: defaultdict(int))
    for r in AttendanceRecord.objects.filter(user_id__in=ids, date__range=(p.start, p.end)).values(
            "user_id", "status").annotate(n=Count("id")):
        recs[r["user_id"]][r["status"]] = r["n"]
    leave = defaultdict(Decimal)
    for lv in LeaveRequest.objects.filter(user_id__in=ids, status="APPROVED", start_date__lte=p.end,
                                          end_date__gte=p.start):
        leave[lv.user_id] += lv.days
    rows = [{"employee": u.full_name, "department": u.department.name if u.department_id else "",
             "present": recs[u.pk]["PRESENT"], "late": recs[u.pk]["LATE"], "half_day": recs[u.pk]["HALF_DAY"],
             "absent": recs[u.pk]["ABSENT"], "leave_days": str(leave[u.pk])} for u in people]
    return [col("employee", "Employee"), col("department", "Department"), col("present", "Present", "number"),
            col("late", "Late", "number"), col("half_day", "Half days", "number"), col("absent", "Absent", "number"),
            col("leave_days", "Leave days", "number")], rows


def salary_pending(user, p: Params):
    from apps.finance import ledger
    from apps.hr.models import PayrollRun

    acc = access_for(user)
    if not (acc.superuser or acc.level("payroll.view") >= ALL):
        raise PermissionDenied("This report needs company-wide payroll access.")
    rows = []
    for run in PayrollRun.objects.filter(month__range=(p.start.replace(day=1), p.end)).order_by("-month"):
        rows.append({"month": run.month, "status": run.get_status_display(), "employees": run.employees,
                     "gross": _m(run.gross), "net": _m(run.net), "paid_on": run.paid_on,
                     "pending": _m(run.net if run.status in ("APPROVED",) else ZERO)})
    payable = ledger.balance_of(ledger.account("salary_payable"))
    return ([col("month", "Month", "date"), col("status", "Status"), col("employees", "Employees", "number"),
             col("gross", "Gross", "money"), col("net", "Net pay", "money"), col("paid_on", "Paid on", "date"),
             col("pending", "Pending", "money")], rows, {"salary_payable": _m(payable)})


@dataclass(frozen=True)
class Report:
    key: str
    label: str
    group: str
    needs: tuple[str, ...]  # any of these permissions
    build: Callable
    description: str = ""


REPORTS: dict[str, Report] = {r.key: r for r in (
    Report("department", "Department report", "Sales & CRM", ("leads.view", "projects.view"), department_report,
           "New leads, wins, activities and tasks per department by day, week or month."),
    Report("employee-performance", "Employee performance", "People", ("reports.view",), employee_performance,
           "Leads, wins, activities, follow-up completion, tasks and hours per person."),
    Report("sales-conversion", "Sales conversion", "Sales & CRM", ("leads.view",), sales_conversion,
           "Leads, qualified, won and lost per department and pipeline (people counted once)."),
    Report("lead-sources", "Lead source performance", "Sales & CRM", ("leads.view",), lead_sources),
    Report("follow-ups", "Follow-up completion", "Sales & CRM", ("activities.view",), follow_up_completion),
    Report("collections", "Revenue collection", "Finance", ("finance.view",), revenue_collection),
    Report("pending-payments", "Pending payments", "Finance", ("finance.view", "academy.view"), pending_payments,
           "Open invoices and overdue academy instalments, oldest first."),
    Report("department-expenses", "Department expenses", "Finance", ("finance.view",), department_expenses),
    Report("budget-vs-actual", "Budget versus actual", "Finance", ("finance.view",), budget_vs_actual),
    Report("profit-and-loss", "Profit and loss", "Finance", ("finance.view",), profit_and_loss),
    Report("academy-admissions", "Academy admissions", "Divisions", ("academy.view",), academy_admissions),
    Report("student-fees", "Student fee collection", "Divisions", ("academy.view",), student_fees),
    Report("candidate-placements", "Candidate placements", "Divisions", ("recruitment.view",), candidate_placements),
    Report("it-projects", "IT project status", "Divisions", ("projects.view",), it_projects),
    Report("attendance", "Employee attendance", "People", ("attendance.view",), attendance),
    Report("salary-pending", "Salary pending", "People", ("payroll.view",), salary_pending),
)}


def run(report_key: str, user, p: Params) -> dict:
    r = REPORTS.get(report_key)
    if r is None:
        raise ValidationError({"report": "Unknown report."})
    acc = access_for(user)
    if not (acc.has("reports.view") and any(acc.has(c) for c in r.needs)):
        raise PermissionDenied("You don't have access to this report.")
    out = r.build(user, p)
    cols, rows = out[0], out[1]
    totals = out[2] if len(out) > 2 else {}
    return {"report": r.key, "label": r.label, "params": p.as_dict(), "columns": cols, "rows": rows,
            "totals": totals}


def catalogue(user) -> list[dict]:
    acc = access_for(user)
    if not acc.has("reports.view"):
        return []
    return [{"key": r.key, "label": r.label, "group": r.group, "description": r.description}
            for r in REPORTS.values() if any(acc.has(c) for c in r.needs)]
