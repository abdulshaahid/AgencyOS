import csv
from datetime import date, timedelta

from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.attendance.models import AttendanceRecord, LeaveRequest
from apps.attendance.views import attendance_scope_ids
from apps.clients.models import Client
from apps.projects.access import visible_projects, visible_tasks
from apps.projects.models import Project, Task
from apps.timesheets.models import TimeEntry, Timesheet, week_start_for

from .capabilities import can
from .models import ActivityLog, Notification
from .permissions import IsAdmin
from .serializers import ActivityLogSerializer, NotificationSerializer

S = Task.Status


class NotificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = NotificationSerializer

    def get_queryset(self):
        qs = Notification.objects.filter(recipient=self.request.user).select_related("actor")
        if self.request.query_params.get("unread") == "1":
            qs = qs.filter(read_at__isnull=True)
        return qs

    @action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        return Response({"count": self.get_queryset().filter(read_at__isnull=True).count()})

    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        Notification.objects.filter(recipient=request.user, pk=pk, read_at__isnull=True).update(read_at=timezone.now())
        return Response(status=204)

    @action(detail=False, methods=["post"], url_path="read-all")
    def read_all(self, request):
        Notification.objects.filter(recipient=request.user, read_at__isnull=True).update(read_at=timezone.now())
        return Response(status=204)


class ActivityLogViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = ActivityLogSerializer
    permission_classes = [IsAdmin]
    filterset_fields = ["target_type", "actor", "verb"]
    search_fields = ["target_label", "verb", "actor__first_name", "actor__last_name"]

    def get_queryset(self):
        return ActivityLog.objects.select_related("actor")


class SearchView(APIView):
    """Global command-palette search, scoped to what the user may see."""

    def get(self, request):
        q = (request.query_params.get("q") or "").strip()
        user = request.user
        if len(q) < 2:
            return Response({"results": []})
        results = []
        if can(user, "view_projects"):
            for p in visible_projects(user).filter(Q(name__icontains=q) | Q(key__iexact=q)).select_related("client")[:5]:
                results.append({"type": "project", "id": p.pk, "title": p.name, "subtitle": p.client.name,
                                "href": f"/projects/{p.pk}"})
            tq = Q(title__icontains=q)
            if "-" in q:
                key, _, num = q.partition("-")
                if num.isdigit():
                    tq |= Q(project__key__iexact=key, number=int(num))
            for t in visible_tasks(user).filter(tq).select_related("project")[:8]:
                results.append({"type": "task", "id": t.pk, "title": t.title, "subtitle": f"{t.code} · {t.project.name}",
                                "href": f"/projects/{t.project_id}?task={t.pk}"})
        if can(user, "view_clients"):
            cq = Client.objects.filter(name__icontains=q)
            if not user.is_admin:
                cq = cq.filter(Q(account_manager=user) | Q(projects__manager=user) | Q(projects__members=user)).distinct()
            for c in cq[:5]:
                results.append({"type": "client", "id": c.pk, "title": c.name, "subtitle": c.industry,
                                "href": f"/clients/{c.pk}"})
        people = User.objects.filter(is_active=True).filter(
            Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(email__icontains=q))[:5]
        for u in people:
            results.append({"type": "person", "id": u.pk, "title": u.full_name, "subtitle": u.job_title,
                            "href": f"/people/{u.pk}"})
        return Response({"results": results})


def _task_counts(qs):
    return qs.aggregate(
        open=Count("id", filter=~Q(status=S.DONE)),
        in_progress=Count("id", filter=Q(status=S.IN_PROGRESS)),
        in_review=Count("id", filter=Q(status=S.IN_REVIEW)),
        changes=Count("id", filter=Q(status=S.CHANGES_REQUESTED)),
        overdue=Count("id", filter=Q(due_date__lt=timezone.localdate()) & ~Q(status=S.DONE)),
    )


def _mini_task(t: Task):
    return {"id": t.pk, "code": t.code, "title": t.title, "status": t.status, "priority": t.priority,
            "due_date": t.due_date, "project": {"id": t.project_id, "name": t.project.name, "color": t.project.color},
            "assignee": {"id": t.assignee_id, "full_name": t.assignee.full_name, "initials": t.assignee.initials}
            if t.assignee else None}


def _hours_series(entries_qs, days: int = 14):
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    by_day = dict(entries_qs.filter(date__gte=start).values_list("date").annotate(m=Sum("minutes")).values_list("date", "m"))
    return [{"date": (start + timedelta(days=i)).isoformat(), "minutes": by_day.get(start + timedelta(days=i), 0)}
            for i in range(days)]


class DashboardView(APIView):
    def get(self, request):
        user = request.user
        today = timezone.localdate()
        week = week_start_for(today)
        data: dict = {"role": user.role, "today": today.isoformat()}

        # --- Personal block (everyone) ---
        my_tasks = Task.objects.filter(assignee=user).select_related("project", "assignee")
        data["me"] = {
            "tasks": _task_counts(my_tasks),
            "focus": [_mini_task(t) for t in my_tasks.exclude(status__in=[S.DONE, S.BACKLOG]).order_by(
                "due_date", "-priority")[:8]],
            "week_minutes": TimeEntry.objects.filter(user=user, date__gte=week).aggregate(s=Sum("minutes"))["s"] or 0,
            "capacity_minutes": user.weekly_capacity_hours * 60,
            "timesheet_status": (Timesheet.objects.filter(user=user, week_start=week).values_list("status", flat=True)
                                 .first() or "DRAFT"),
            "attendance": AttendanceRecord.objects.filter(user=user, date=today).values(
                "status", "check_in", "check_out", "mode").first(),
            "hours_series": _hours_series(TimeEntry.objects.filter(user=user)),
        }

        # --- Approvals inbox counts ---
        approvals = {"reviews": 0, "timesheets": 0, "leave": 0}
        if user.is_admin or user.is_manager:
            rq = Task.objects.filter(status=S.IN_REVIEW)
            approvals["reviews"] = (rq if user.is_admin else rq.filter(project__manager=user)).count()
            ts = Timesheet.objects.filter(status=Timesheet.Status.SUBMITTED).exclude(user=user)
            approvals["timesheets"] = (ts if user.is_admin else ts.filter(user_id__in=user.team_ids())).count()
        if can(user, "approve_leave"):
            lq = LeaveRequest.objects.filter(status=LeaveRequest.Status.PENDING).exclude(user=user)
            if user.is_manager:
                lq = lq.filter(user_id__in=user.team_ids())
            approvals["leave"] = lq.count()
        data["approvals"] = approvals

        # --- Portfolio (admin / manager) ---
        if user.is_admin or user.is_manager:
            projects = visible_projects(user)
            if user.is_manager:
                projects = projects.filter(manager=user)
            open_projects = projects.filter(status__in=[Project.Status.ACTIVE, Project.Status.PLANNING,
                                                        Project.Status.ON_HOLD])
            proj_rows = []
            for p in open_projects.select_related("client").annotate(
                total=Count("tasks"), done=Count("tasks", filter=Q(tasks__status=S.DONE)),
                overdue=Count("tasks", filter=Q(tasks__due_date__lt=today) & ~Q(tasks__status=S.DONE)),
            ).order_by("due_date")[:8]:
                logged = p.time_entries.aggregate(s=Sum("minutes"))["s"] or 0
                proj_rows.append({
                    "id": p.pk, "name": p.name, "key": p.key, "color": p.color, "client": p.client.name,
                    "status": p.status, "due_date": p.due_date, "total": p.total, "done": p.done,
                    "overdue": p.overdue, "logged_minutes": logged, "budget_minutes": int(float(p.budget_hours) * 60),
                })
            scope_tasks = Task.objects.filter(project__in=projects)
            entries = TimeEntry.objects.filter(project__in=projects)
            data["portfolio"] = {
                "active_projects": projects.filter(status=Project.Status.ACTIVE).count(),
                "tasks": _task_counts(scope_tasks),
                "completed_this_week": scope_tasks.filter(completed_at__date__gte=week).count(),
                "week_minutes": entries.filter(date__gte=week).aggregate(s=Sum("minutes"))["s"] or 0,
                "projects": proj_rows,
                "hours_series": _hours_series(entries),
                "at_risk": [_mini_task(t) for t in scope_tasks.filter(
                    due_date__lt=today).exclude(status=S.DONE).select_related("project", "assignee").order_by(
                    "due_date")[:6]],
            }
            if user.is_admin:
                data["portfolio"]["clients"] = Client.objects.filter(status=Client.Status.ACTIVE).count()
                data["portfolio"]["headcount"] = User.objects.filter(is_active=True).count()

        # --- People (admin / HR / manager) ---
        if can(user, "view_team_attendance"):
            ids = attendance_scope_ids(user)
            people = User.objects.filter(is_active=True)
            if ids is not None:
                people = people.filter(pk__in=ids - {user.pk})
            recs = AttendanceRecord.objects.filter(date=today, user__in=people)
            on_leave = LeaveRequest.objects.filter(status=LeaveRequest.Status.APPROVED, start_date__lte=today,
                                                   end_date__gte=today, user__in=people)
            data["people"] = {
                "headcount": people.count(),
                "checked_in": recs.count(),
                "late": recs.filter(status=AttendanceRecord.Status.LATE).count(),
                "remote": recs.filter(mode=AttendanceRecord.Mode.REMOTE).count(),
                "on_leave": on_leave.count(),
                "upcoming_leave": [
                    {"id": l.pk, "user_id": l.user_id, "user": l.user.full_name, "initials": l.user.initials, "type": l.leave_type,
                     "start_date": l.start_date, "end_date": l.end_date, "days": float(l.days)}
                    for l in LeaveRequest.objects.filter(
                        status=LeaveRequest.Status.APPROVED, end_date__gte=today, start_date__lte=today + timedelta(14),
                        user__in=people).select_related("user").order_by("start_date")[:6]
                ],
            }
        return Response(data)


class ReportsView(APIView):
    """Aggregated reports for a date range. Scope follows the viewer's role."""

    def get(self, request, report: str):
        user = request.user
        if not can(user, "view_reports"):
            raise PermissionDenied("You don't have access to reports.")
        p = request.query_params
        try:
            end = date.fromisoformat(p["to"]) if p.get("to") else timezone.localdate()
            start = date.fromisoformat(p["from"]) if p.get("from") else end - timedelta(days=29)
        except ValueError:
            raise ValidationError({"detail": "Dates must be YYYY-MM-DD."})
        if start > end:
            raise ValidationError({"detail": "'from' must be before 'to'."})

        handler = {
            "time": self.time_report, "utilization": self.utilization, "projects": self.projects_report,
            "attendance": self.attendance_report,
        }.get(report)
        if handler is None:
            raise ValidationError({"detail": "Unknown report."})
        columns, rows, extra = handler(user, start, end)
        if p.get("export") == "csv":
            resp = HttpResponse(content_type="text/csv")
            resp["Content-Disposition"] = f'attachment; filename="{report}-{start}-{end}.csv"'
            w = csv.writer(resp)
            w.writerow([c["label"] for c in columns])
            for r in rows:
                w.writerow([r.get(c["key"], "") for c in columns])
            return resp
        return Response({"from": start, "to": end, "columns": columns, "rows": rows, **extra})

    # Scope helpers
    def _entries(self, user, start, end):
        qs = TimeEntry.objects.filter(date__range=(start, end))
        if user.is_admin or user.is_hr:
            return qs
        return qs.filter(Q(project__manager=user) | Q(user_id__in=user.team_ids() | {user.pk}))

    def _people(self, user):
        qs = User.objects.filter(is_active=True).select_related("department")
        ids = attendance_scope_ids(user)
        return qs if ids is None else qs.filter(pk__in=ids)

    def time_report(self, user, start, end):
        if user.is_hr:
            raise PermissionDenied("Time reports are available to admins and managers.")
        group = self.request.query_params.get("group", "project")
        entries = self._entries(user, start, end)
        key_map = {
            "project": ("project__name", "Project"), "client": ("project__client__name", "Client"),
            "person": ("user__email", "Person"), "department": ("user__department__name", "Department"),
        }
        field, label = key_map.get(group, key_map["project"])
        agg = entries.values(field).annotate(
            total=Sum("minutes"), billed=Sum("minutes", filter=Q(billable=True)), n=Count("id")
        ).order_by("-total")
        names = {}
        if group == "person":
            names = {u.email: u.full_name for u in User.objects.filter(email__in=[a[field] for a in agg])}
        rows = [{
            "name": names.get(a[field], a[field]) or "Unassigned",
            "hours": round((a["total"] or 0) / 60, 1),
            "billable_hours": round((a["billed"] or 0) / 60, 1),
            "billable_pct": round(100 * (a["billed"] or 0) / a["total"]) if a["total"] else 0,
            "entries": a["n"],
        } for a in agg]
        cols = [{"key": "name", "label": label}, {"key": "hours", "label": "Hours"},
                {"key": "billable_hours", "label": "Billable hours"}, {"key": "billable_pct", "label": "Billable %"},
                {"key": "entries", "label": "Entries"}]
        total = sum(r["hours"] for r in rows)
        return cols, rows, {"total_hours": round(total, 1), "series": _hours_series(entries, (end - start).days + 1)
                            if (end - start).days < 92 else []}

    def utilization(self, user, start, end):
        if user.is_hr:
            raise PermissionDenied("Utilization is available to admins and managers.")
        people = self._people(user).exclude(role="HR")
        weekdays = sum(1 for i in range((end - start).days + 1) if (start + timedelta(i)).weekday() < 5)
        rows = []
        mins = dict(TimeEntry.objects.filter(date__range=(start, end), user__in=people)
                    .values_list("user").annotate(m=Sum("minutes")).values_list("user", "m"))
        bill = dict(TimeEntry.objects.filter(date__range=(start, end), user__in=people, billable=True)
                    .values_list("user").annotate(m=Sum("minutes")).values_list("user", "m"))
        for u in people:
            capacity = u.weekly_capacity_hours / 5 * weekdays
            logged = (mins.get(u.pk) or 0) / 60
            billable = (bill.get(u.pk) or 0) / 60
            rows.append({
                "name": u.full_name, "department": u.department.name if u.department else "—",
                "capacity_hours": round(capacity, 1), "logged_hours": round(logged, 1),
                "billable_hours": round(billable, 1),
                "utilization_pct": round(100 * logged / capacity) if capacity else 0,
                "open_tasks": Task.objects.filter(assignee=u).exclude(status=S.DONE).count(),
            })
        rows.sort(key=lambda r: -r["utilization_pct"])
        cols = [{"key": "name", "label": "Person"}, {"key": "department", "label": "Department"},
                {"key": "capacity_hours", "label": "Capacity (h)"}, {"key": "logged_hours", "label": "Logged (h)"},
                {"key": "billable_hours", "label": "Billable (h)"}, {"key": "utilization_pct", "label": "Utilization %"},
                {"key": "open_tasks", "label": "Open tasks"}]
        return cols, rows, {}

    def projects_report(self, user, start, end):
        if user.is_hr:
            raise PermissionDenied("Project reports are available to admins and managers.")
        projects = visible_projects(user).select_related("client", "manager")
        today = timezone.localdate()
        rows = []
        for p in projects.annotate(
            total=Count("tasks", distinct=True),
            done=Count("tasks", filter=Q(tasks__status=S.DONE), distinct=True),
            overdue=Count("tasks", filter=Q(tasks__due_date__lt=today) & ~Q(tasks__status=S.DONE), distinct=True),
        ):
            logged = (p.time_entries.aggregate(s=Sum("minutes"))["s"] or 0) / 60
            period = (p.time_entries.filter(date__range=(start, end)).aggregate(s=Sum("minutes"))["s"] or 0) / 60
            budget = float(p.budget_hours)
            rows.append({
                "name": p.name, "client": p.client.name, "manager": p.manager.full_name, "status": p.status,
                "progress_pct": round(100 * p.done / p.total) if p.total else 0, "overdue_tasks": p.overdue,
                "period_hours": round(period, 1), "total_hours": round(logged, 1), "budget_hours": budget,
                "budget_used_pct": round(100 * logged / budget) if budget else 0,
            })
        cols = [{"key": "name", "label": "Project"}, {"key": "client", "label": "Client"},
                {"key": "manager", "label": "Manager"}, {"key": "status", "label": "Status"},
                {"key": "progress_pct", "label": "Progress %"}, {"key": "overdue_tasks", "label": "Overdue"},
                {"key": "period_hours", "label": "Hours (period)"}, {"key": "total_hours", "label": "Hours (total)"},
                {"key": "budget_hours", "label": "Budget (h)"}, {"key": "budget_used_pct", "label": "Budget used %"}]
        return cols, rows, {}

    def attendance_report(self, user, start, end):
        people = self._people(user)
        recs = AttendanceRecord.objects.filter(date__range=(start, end), user__in=people)
        stats = {r["user"]: r for r in recs.values("user").annotate(
            days=Count("id"), late=Count("id", filter=Q(status=AttendanceRecord.Status.LATE)),
            half=Count("id", filter=Q(status=AttendanceRecord.Status.HALF_DAY)),
            remote=Count("id", filter=Q(mode=AttendanceRecord.Mode.REMOTE)),
        )}
        leave = dict(LeaveRequest.objects.filter(
            status=LeaveRequest.Status.APPROVED, start_date__lte=end, end_date__gte=start, user__in=people
        ).values_list("user").annotate(d=Sum("days")).values_list("user", "d"))
        weekdays = sum(1 for i in range((end - start).days + 1) if (start + timedelta(i)).weekday() < 5)
        rows = []
        for u in people:
            s = stats.get(u.pk, {})
            present = s.get("days", 0)
            rows.append({
                "name": u.full_name, "department": u.department.name if u.department else "—",
                "present_days": present, "late_days": s.get("late", 0), "half_days": s.get("half", 0),
                "remote_days": s.get("remote", 0), "leave_days": float(leave.get(u.pk) or 0),
                "attendance_pct": round(100 * present / weekdays) if weekdays else 0,
            })
        cols = [{"key": "name", "label": "Person"}, {"key": "department", "label": "Department"},
                {"key": "present_days", "label": "Present"}, {"key": "late_days", "label": "Late"},
                {"key": "half_days", "label": "Half days"}, {"key": "remote_days", "label": "Remote"},
                {"key": "leave_days", "label": "Leave"}, {"key": "attendance_pct", "label": "Attendance %"}]
        return cols, rows, {"working_days": weekdays}
