import csv
from datetime import date, timedelta

from django.conf import settings
from django.core.cache import cache
from django.core.files.storage import default_storage
from django.db import connection
from django.db.models import Count, Q, Sum
from django.http import FileResponse, Http404, HttpResponse
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.attendance.models import AttendanceRecord, LeaveRequest
from apps.attendance.views import attendance_scope_ids
from apps.clients.models import Client
from apps.projects.access import manageable_projects, visible_projects
from apps.projects.models import Project, Task
from apps.rbac.drf import requires
from apps.rbac.engine import access_for
from apps.rbac.registry import ALL
from apps.timesheets.models import TimeEntry, Timesheet, week_start_for
from apps.timesheets.views import viewable_user_ids

from . import entities, files, search
from .capabilities import can
from .models import (ActivityLog, Attachment, CustomFieldDefinition, FeatureFlag, Notification, SavedView,
                     SystemSetting)
from .serializers import (
    ActivityLogSerializer,
    AttachmentSerializer,
    CustomFieldDefinitionSerializer,
    FeatureFlagSerializer,
    NotificationSerializer,
    SystemSettingSerializer,
)
from .services import log_activity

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
    """Audit log. Company-wide viewers see everything; department-scoped viewers see their departments
    and their team's actions."""

    serializer_class = ActivityLogSerializer
    permission_classes = [requires("audit.view")]
    filterset_fields = ["target_type", "target_id", "actor", "verb", "department_id"]
    search_fields = ["target_label", "verb", "actor__first_name", "actor__last_name", "ip", "request_id"]

    def get_queryset(self):
        acc = access_for(self.request.user)
        qs = ActivityLog.objects.select_related("actor")
        if acc.level("audit.view") < ALL:
            depts, teams = set(), set()
            for g in acc.grants.get("audit.view", ()):
                depts |= g.departments
                teams |= g.teams
            qs = qs.filter(Q(department_id__in=depts) | Q(actor_id__in=acc.team_user_ids(frozenset(teams))))
        p = self.request.query_params
        if d := p.get("date_from"):
            qs = qs.filter(created_at__date__gte=d)
        if d := p.get("date_to"):
            qs = qs.filter(created_at__date__lte=d)
        return qs

    @action(detail=False, methods=["get"])
    def export(self, request):
        if not access_for(request.user).has("audit.export"):
            raise PermissionDenied("You don't have permission to export the audit log.")
        qs = self.filter_queryset(self.get_queryset())[:20000]
        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = 'attachment; filename="audit-log.csv"'
        w = csv.writer(resp)
        w.writerow(["When", "Actor", "Action", "Record type", "Record id", "Record", "IP", "Request", "Changes"])
        for a in qs:
            w.writerow([a.created_at.isoformat(), a.actor.full_name if a.actor_id and a.actor else "System",
                        a.verb, a.target_type, a.target_id, a.target_label, a.ip or "", a.request_id,
                        "; ".join(f"{k}: {v[0]} → {v[1]}" for k, v in (a.changes or {}).items())])
        log_activity(request.user, "audit.exported", request.user, rows=len(qs))
        return resp


class SearchView(APIView):
    """Global command-palette search across every registered module, scoped to what the user may see."""

    def get(self, request):
        q = (request.query_params.get("q") or "").strip()
        if len(q) < 2:
            return Response({"results": []})
        types = set(filter(None, (request.query_params.get("types") or "").split(","))) or None
        return Response({"results": search.search(request.user, q[:100], types)})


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
        acc = access_for(user)
        today = timezone.localdate()
        week = week_start_for(today)
        role = user.primary_role
        data: dict = {"role": role.code if role else None, "today": today.isoformat()}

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
        approvals = {"reviews": 0, "timesheets": 0, "leave": 0, "requests": 0}
        if acc.has("projects.edit"):
            approvals["reviews"] = Task.objects.filter(status=S.IN_REVIEW, project__in=manageable_projects(user)).count()
        if acc.has("timesheets.approve"):
            ts = Timesheet.objects.filter(status=Timesheet.Status.SUBMITTED).exclude(user=user)
            approvals["timesheets"] = acc.filter(ts, "approve").count()
        if acc.has("leave.approve"):
            lq = LeaveRequest.objects.filter(status=LeaveRequest.Status.PENDING).exclude(user=user)
            approvals["leave"] = acc.filter(lq, "approve").count()
        from apps.approvals.models import ApprovalRequest

        approvals["requests"] = ApprovalRequest.objects.filter(status=ApprovalRequest.Status.PENDING,
                                                               pending_approvers=user).count()
        data["approvals"] = approvals

        # --- Portfolio (admin / manager) ---
        if acc.has("projects.create"):
            projects = manageable_projects(user)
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
            if acc.has("clients.view", ALL):
                data["portfolio"]["clients"] = Client.objects.filter(status=Client.Status.ACTIVE).count()
            if acc.has("people.view", ALL) and acc.has("projects.view", ALL):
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
            if not access_for(user).has("reports.export"):
                raise PermissionDenied("You don't have permission to export reports.")
            log_activity(user, "report.exported", user, report=report, date_from=start, date_to=end)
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
        ids = viewable_user_ids(user)
        if ids is None:
            return qs
        return qs.filter(Q(project__in=manageable_projects(user)) | Q(user_id__in=ids))

    def _require_projects(self, user, what):
        if not access_for(user).has("projects.view"):
            raise PermissionDenied(f"{what} reports need access to projects.")

    def _people(self, user):
        qs = User.objects.filter(is_active=True).select_related("department")
        ids = attendance_scope_ids(user)
        return qs if ids is None else qs.filter(pk__in=ids)

    def time_report(self, user, start, end):
        self._require_projects(user, "Time")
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
        self._require_projects(user, "Utilization")
        people = self._people(user).filter(pk__in=User.objects.with_permission("timesheets.create").values("pk"))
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
        self._require_projects(user, "Project")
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


# --- Attachments ----------------------------------------------------------------------------------

def _guard(entity, user, obj, writing=False):
    if entity.guard is not None:
        entity.guard(user, obj, writing=writing)


def _attachment_target(att: Attachment):
    model = att.content_type.model_class()
    entity = entities.for_model(model)
    if entity is None:
        raise Http404
    return entity


class AttachmentViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.DestroyModelMixin,
                        viewsets.GenericViewSet):
    """Files on any registered record. Listing needs view access to the record; uploading needs edit access."""

    serializer_class = AttachmentSerializer
    parser_classes = [MultiPartParser, FormParser]

    def _record(self, action_name="view"):
        p = self.request.query_params if self.request.method == "GET" else self.request.data
        key, object_id = p.get("entity"), p.get("object_id")
        if not key or not object_id:
            raise ValidationError({"entity": "entity and object_id are required."})
        obj = entities.resolve(self.request.user, key, object_id, action_name)
        _guard(entities.get(key), self.request.user, obj, writing=action_name != "view")
        return key, obj

    def get_queryset(self):
        from django.contrib.contenttypes.models import ContentType

        if self.action == "list":
            _, obj = self._record("view")
            return Attachment.objects.filter(content_type=ContentType.objects.get_for_model(type(obj)),
                                             object_id=obj.pk).select_related("uploaded_by")
        return Attachment.objects.select_related("uploaded_by", "content_type")

    def get_object(self):
        att = super().get_object()
        entity = _attachment_target(att)
        obj = entities.resolve(self.request.user, entity.key, att.object_id, "view")
        _guard(entity, self.request.user, obj)
        return att

    def create(self, request, *args, **kwargs):
        from django.contrib.contenttypes.models import ContentType

        key, obj = self._record("edit")
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": "Choose a file to upload."})
        files.validate_upload(upload)
        needs_scan = bool(settings.UPLOADS["CLAMAV_HOST"])
        att = Attachment.objects.create(
            content_type=ContentType.objects.get_for_model(type(obj)), object_id=obj.pk, file=upload,
            name=upload.name[:255], size=upload.size, mime_type=files.guess_mime(upload.name),
            sha256=files.sha256_of(upload), uploaded_by=request.user,
            scan_status=Attachment.Scan.PENDING if needs_scan else Attachment.Scan.SKIPPED,
        )
        if needs_scan:
            from django.db import transaction

            from .tasks import scan_attachment

            transaction.on_commit(lambda: scan_attachment.delay(att.pk))
        log_activity(request.user, "attachment.added", obj, file=att.name, size=att.size)
        return Response(self.get_serializer(att).data, status=201)

    def perform_destroy(self, att):
        entity = _attachment_target(att)
        obj = entities.resolve(self.request.user, entity.key, att.object_id, "view")
        _guard(entity, self.request.user, obj, writing=True)
        if att.uploaded_by_id != self.request.user.pk and not access_for(self.request.user).can("edit", obj):
            raise PermissionDenied("Only the uploader or someone who can edit the record can remove this file.")
        name = att.name
        default_storage.delete(att.file.name)
        att.delete()
        log_activity(self.request.user, "attachment.removed", obj, file=name)

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        att = self.get_object()
        if not files.is_downloadable(att):
            raise PermissionDenied("This file is still being scanned or was blocked.")
        return Response({"url": files.signed_url(att), "expires_in": settings.UPLOADS["URL_TTL_SECONDS"]})


class FileDownloadView(APIView):
    """Serves a local-storage file for a signed, expiring token. Access to the record is checked again."""

    def get(self, request, token):
        pk = files.unsign(token)
        att = Attachment.objects.select_related("content_type").filter(pk=pk).first() if pk else None
        if att is None:
            raise Http404
        entity = _attachment_target(att)
        obj = entities.resolve(request.user, entity.key, att.object_id, "view")
        _guard(entity, request.user, obj)
        if not files.is_downloadable(att):
            raise PermissionDenied("This file is still being scanned or was blocked.")
        resp = FileResponse(default_storage.open(att.file.name, "rb"), as_attachment=True, filename=att.name,
                            content_type=att.mime_type or "application/octet-stream")
        resp["X-Content-Type-Options"] = "nosniff"
        resp["Cache-Control"] = "private, no-store"
        return resp


# --- Settings: custom fields, feature flags, system settings ----------------------------------------

class CustomFieldDefinitionViewSet(viewsets.ModelViewSet):
    """Anyone may read the definitions for a record type (forms need them); changing them needs settings.edit."""

    serializer_class = CustomFieldDefinitionSerializer
    pagination_class = None

    def get_permissions(self):
        perms = super().get_permissions()
        if self.request.method not in ("GET", "HEAD", "OPTIONS"):
            perms.append(requires("settings.edit")())
        return perms

    def get_queryset(self):
        qs = CustomFieldDefinition.objects.select_related("department")
        p = self.request.query_params
        if p.get("entity"):
            qs = qs.filter(entity=p["entity"])
        if p.get("active") == "1":
            qs = qs.filter(is_active=True)
        if p.get("department"):
            qs = qs.filter(Q(department__isnull=True) | Q(department_id=p["department"]))
        return qs

    def perform_create(self, serializer):
        obj = serializer.save(created_by=self.request.user)
        log_activity(self.request.user, "custom_field.created", obj, entity=obj.entity, key=obj.key)

    def perform_update(self, serializer):
        obj = serializer.save()
        log_activity(self.request.user, "custom_field.updated", obj, entity=obj.entity, key=obj.key)

    def perform_destroy(self, obj):
        # Values stay in records' custom_data; deactivating keeps history readable.
        obj.is_active = False
        obj.save(update_fields=["is_active", "updated_at"])
        log_activity(self.request.user, "custom_field.archived", obj, entity=obj.entity, key=obj.key)

    @action(detail=False, methods=["get"])
    def entities(self, request):
        return Response([{"key": e.key, "label": e.label} for e in entities.all_entities()])


class FeatureFlagViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                         viewsets.GenericViewSet):
    serializer_class = FeatureFlagSerializer
    queryset = FeatureFlag.objects.prefetch_related("departments", "business_units", "users")
    pagination_class = None
    lookup_field = "key"
    lookup_value_regex = "[^/]+"

    def get_permissions(self):
        code = "settings.view" if self.request.method in ("GET", "HEAD", "OPTIONS") else "settings.edit"
        return super().get_permissions() + [requires(code)()]

    def perform_update(self, serializer):
        was = serializer.instance.enabled
        obj = serializer.save(updated_by=self.request.user)
        log_activity(self.request.user, "feature.updated", obj, label=obj.key, was_enabled=was,
                     enabled=obj.enabled, departments=[d.pk for d in obj.departments.all()],
                     business_units=[b.pk for b in obj.business_units.all()])


class MyFeaturesView(APIView):
    def get(self, request):
        from .flags import enabled_for

        return Response(enabled_for(request.user))


class SystemSettingViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                           viewsets.GenericViewSet):
    serializer_class = SystemSettingSerializer
    queryset = SystemSetting.objects.all()
    lookup_field = "key"
    lookup_value_regex = "[^/]+"
    pagination_class = None

    def get_permissions(self):
        code = "settings.view" if self.request.method in ("GET", "HEAD", "OPTIONS") else "settings.edit"
        return super().get_permissions() + [requires(code)()]

    def perform_update(self, serializer):
        before = serializer.instance.value
        obj = serializer.save(updated_by=self.request.user)
        log_activity(self.request.user, "setting.updated", obj, label=obj.key, before=before, after=obj.value)


# --- Health -----------------------------------------------------------------------------------------

class HealthView(APIView):
    """Liveness: the process answers."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"status": "ok"})


class ReadyView(APIView):
    """Readiness: database, cache, broker and storage reachable. 503 when any required dependency is down."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        checks: dict[str, str] = {}
        try:
            with connection.cursor() as c:
                c.execute("SELECT 1")
            checks["database"] = "ok"
        except Exception as exc:  # noqa: BLE001
            checks["database"] = f"error: {exc.__class__.__name__}"
        try:
            cache.set("fb360:ready", "1", 5)
            checks["cache"] = "ok" if cache.get("fb360:ready") == "1" else "error"
        except Exception as exc:  # noqa: BLE001
            checks["cache"] = f"error: {exc.__class__.__name__}"
        if settings.REDIS_URL and not getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
            try:
                import redis

                redis.Redis.from_url(settings.CELERY_BROKER_URL, socket_timeout=2).ping()
                checks["broker"] = "ok"
            except Exception as exc:  # noqa: BLE001
                checks["broker"] = f"error: {exc.__class__.__name__}"
        else:
            checks["broker"] = "not configured"
        try:
            default_storage.exists("healthcheck")
            checks["storage"] = "ok"
        except Exception as exc:  # noqa: BLE001
            checks["storage"] = f"error: {exc.__class__.__name__}"
        ok = all(v in ("ok", "not configured") for v in checks.values())
        return Response({"status": "ok" if ok else "degraded", "checks": checks}, status=200 if ok else 503)


# ------------------------------------------------------------------ notification preferences & saved views
class NotificationPreferencesView(APIView):
    """GET/PUT the signed-in user's delivery choices per notification kind (in-app, email)."""

    def get(self, request):
        from .models import NotificationPreference

        prefs = {p.kind: p for p in NotificationPreference.objects.filter(user=request.user)}
        return Response([{"kind": k, "label": label, "in_app": prefs[k].in_app if k in prefs else True,
                          "email": prefs[k].email if k in prefs else False,
                          "locked": k == Notification.Kind.SECURITY}
                         for k, label in Notification.Kind.choices])

    def put(self, request):
        from .models import NotificationPreference

        rows = request.data if isinstance(request.data, list) else []
        for r in rows:
            kind = r.get("kind")
            if kind not in Notification.Kind.values or kind == Notification.Kind.SECURITY:
                continue
            NotificationPreference.objects.update_or_create(
                user=request.user, kind=kind,
                defaults={"in_app": bool(r.get("in_app", True)), "email": bool(r.get("email", False))})
        return self.get(request)


class SavedViewSerializer(serializers.ModelSerializer):
    is_mine = serializers.SerializerMethodField()

    class Meta:
        model = SavedView
        fields = ["id", "entity", "name", "filters", "columns", "sort", "layout", "is_shared", "position", "is_mine"]

    def get_is_mine(self, obj):
        return obj.owner_id == self.context["request"].user.pk


class SavedViewViewSet(viewsets.ModelViewSet):
    serializer_class = SavedViewSerializer
    pagination_class = None

    def get_queryset(self):
        from django.db.models import Q

        qs = SavedView.objects.filter(Q(owner=self.request.user) | Q(is_shared=True))
        if e := self.request.query_params.get("entity"):
            qs = qs.filter(entity=e)
        return qs

    def perform_create(self, serializer):
        if serializer.validated_data.get("is_shared") and not access_for(self.request.user).has("settings.edit"):
            serializer.validated_data["is_shared"] = False
        serializer.save(owner=self.request.user)

    def _own(self, obj):
        if obj.owner_id != self.request.user.pk:
            raise PermissionDenied("Only whoever saved this view can change it.")

    def perform_update(self, serializer):
        self._own(serializer.instance)
        serializer.save()

    def perform_destroy(self, obj):
        self._own(obj)
        obj.delete()
