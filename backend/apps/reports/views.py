from django.http import FileResponse, HttpResponse
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.services import log_activity
from apps.rbac.engine import access_for
from apps.rbac.registry import ALL

from . import dashboards, jobs, registry
from .export import WRITERS
from .models import DashboardGrant, ReportJob

PREVIEW_ROWS = 1000
DIRECT_EXPORT_ROWS = 2000


# ------------------------------------------------------------------ reports
class ReportCatalogueView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"results": registry.catalogue(request.user),
                         "can_export": access_for(request.user).has("reports.export")})


class ReportRunView(APIView):
    """Run a report now. ``?export=csv|xlsx|pdf`` downloads it directly when it's small; bigger ones are built in
    the background (``POST /analytics/jobs``)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, key):
        result = registry.run(key, request.user, registry.parse_params(request.query_params))
        fmt = request.query_params.get("export")
        if fmt:
            if fmt not in WRITERS:
                raise ValidationError({"export": "Use csv, xlsx or pdf."})
            if not access_for(request.user).has("reports.export"):
                raise PermissionDenied("You don't have permission to export reports.")
            if len(result["rows"]) > DIRECT_EXPORT_ROWS:
                raise ValidationError({"export": "This report is large; generate it in the background instead."})
            write, mime = WRITERS[fmt]
            log_activity(request.user, "report.exported", request.user, report=key, format=fmt, **result["params"])
            resp = HttpResponse(write(result), content_type=mime)
            resp["Content-Disposition"] = (f'attachment; filename="{key}-{result["params"]["from"]}-'
                                           f'{result["params"]["to"]}.{fmt}"')
            return resp
        rows = result["rows"]
        return Response({**result, "rows": rows[:PREVIEW_ROWS], "total_rows": len(rows),
                         "truncated": len(rows) > PREVIEW_ROWS})


class ReportJobSerializer(serializers.ModelSerializer):
    label = serializers.SerializerMethodField()
    has_file = serializers.SerializerMethodField()

    class Meta:
        model = ReportJob
        fields = ["id", "report", "label", "params", "format", "status", "rows", "error", "has_file", "created_at",
                  "finished_at"]
        read_only_fields = ["status", "rows", "error", "created_at", "finished_at"]

    def get_label(self, o):
        r = registry.REPORTS.get(o.report)
        return r.label if r else o.report

    def get_has_file(self, o):
        return bool(o.file)


class ReportJobViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                       viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = ReportJobSerializer

    def get_queryset(self):
        return ReportJob.objects.filter(user=self.request.user)

    def create(self, request):
        key = request.data.get("report")
        fmt = request.data.get("format") or "csv"
        if fmt not in WRITERS:
            raise ValidationError({"format": "Use csv, xlsx or pdf."})
        if not access_for(request.user).has("reports.export"):
            raise PermissionDenied("You don't have permission to export reports.")
        r = registry.REPORTS.get(key)
        if r is None:
            raise ValidationError({"report": "Unknown report."})
        params = registry.parse_params(request.data.get("params") or {})
        acc = access_for(request.user)
        if not any(acc.has(c) for c in r.needs):
            raise PermissionDenied("You don't have access to this report.")
        running = ReportJob.objects.filter(user=request.user, status__in=["QUEUED", "RUNNING"]).count()
        if running >= 5:
            raise ValidationError("You have five reports in progress; wait for one to finish.")
        job = ReportJob.objects.create(user=request.user, report=key, params=params.as_dict(), format=fmt)
        log_activity(request.user, "report.queued", request.user, report=key, format=fmt)
        jobs.enqueue(job)
        return Response(ReportJobSerializer(job).data, status=201)

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        job = self.get_object()
        if job.status != ReportJob.Status.DONE or not job.file:
            raise ValidationError("This report isn't ready.")
        log_activity(request.user, "report.downloaded", request.user, report=job.report, format=job.format)
        return FileResponse(job.file.open("rb"), as_attachment=True, filename=job.file.name.rsplit("/", 1)[-1],
                            content_type=WRITERS[job.format][1])


# ------------------------------------------------------------------ dashboards
def _allowed_widgets(user, board) -> set[str] | None:
    """None = every widget of the board; a set = only those (directors); raises when nothing is allowed."""
    acc = access_for(user)
    if acc.superuser or acc.level("dashboards.view") >= ALL:
        allowed = None
        if board == "ceo" and not (acc.superuser or acc.level("finance.view") >= ALL):
            allowed = set(dashboards.widgets_for(board)) - dashboards.FINANCE_WIDGETS
        return allowed
    granted = set(DashboardGrant.objects.filter(user=user).values_list("widget", flat=True))
    granted &= set(dashboards.widgets_for(board))
    if not granted:
        raise PermissionDenied("This dashboard needs company-wide access, or widgets granted to you.")
    return granted


class CompanyDashboardView(APIView):
    """CEO dashboard (SRS §7.2)."""

    permission_classes = [IsAuthenticated]
    board = "ceo"

    def get(self, request):
        return Response(dashboards.build(self.board, _allowed_widgets(request.user, self.board)))


class OperationsDashboardView(CompanyDashboardView):
    """COO dashboard (SRS §7.3)."""

    board = "coo"


class DashboardGrantView(APIView):
    """Which company-dashboard widgets a person (a director) may see. Managed by role administrators."""

    permission_classes = [IsAuthenticated]

    def _admin(self, request):
        acc = access_for(request.user)
        if not (acc.superuser or acc.has("rbac.edit")):
            raise PermissionDenied("Role administrators grant dashboard widgets.")

    def get(self, request):
        self._admin(request)
        grants = {}
        for g in DashboardGrant.objects.select_related("user"):
            grants.setdefault(g.user_id, {"user": {"id": g.user_id, "name": g.user.full_name}, "widgets": []})
            grants[g.user_id]["widgets"].append(g.widget)
        return Response({"widgets": [{"key": k, "label": v[0], "board": v[1]} for k, v in dashboards.WIDGETS.items()],
                         "grants": list(grants.values())})

    def put(self, request):
        self._admin(request)
        user = User.objects.filter(pk=request.data.get("user_id"), is_active=True).first()
        if user is None:
            raise ValidationError({"user_id": "Choose a person."})
        widgets = request.data.get("widgets") or []
        unknown = set(widgets) - set(dashboards.WIDGETS)
        if unknown:
            raise ValidationError({"widgets": f"Unknown widgets: {', '.join(sorted(unknown))}."})
        DashboardGrant.objects.filter(user=user).exclude(widget__in=widgets).delete()
        for w in widgets:
            DashboardGrant.objects.get_or_create(user=user, widget=w, defaults={"granted_by": request.user})
        log_activity(request.user, "dashboard.widgets_granted", user, label=user.full_name, widgets=sorted(widgets))
        return Response({"user_id": user.pk, "widgets": sorted(widgets)})
