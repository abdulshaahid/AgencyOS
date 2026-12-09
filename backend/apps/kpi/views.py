from datetime import date

from django.db.models import Q
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.flags import feature_required
from apps.core.services import diff_instance, log_activity, snapshot
from apps.orgs.models import BusinessUnit, Department, Team
from apps.rbac.drf import requires
from apps.rbac.engine import access_for
from apps.rbac.registry import ALL, BUSINESS_UNIT, DEPARTMENT, TEAM

from . import engine
from .defaults import ensure_kpis
from .engine import Scope
from .models import KPIDefinition, KPIEntry
from .sources import catalogue

KPI = feature_required("kpi")


def _ensure():
    if not KPIDefinition.objects.filter(key="revenue").exists():
        ensure_kpis()


# ------------------------------------------------------------------ who may look at which level
def resolve_scope(request) -> tuple[Scope | None, object]:
    """Read ``level`` + ``id`` from the query and check the viewer may see that level. Returns (scope, subject)."""
    p = request.query_params
    level = p.get("level") or "user"
    raw = p.get("id")
    user = request.user
    acc = access_for(user)
    grants = acc.grants.get("kpi.view", ())
    top = acc.superuser or acc.level("kpi.view") >= ALL
    depts = {d for g in grants if g.level >= DEPARTMENT for d in g.departments}
    units = {b for g in grants if g.level >= BUSINESS_UNIT for b in g.business_units}
    team_level = acc.level("kpi.view") >= TEAM

    def obj(model):
        try:
            o = model.objects.get(pk=int(raw))
        except (TypeError, ValueError, model.DoesNotExist):
            raise NotFound()
        return o

    if level == "company":
        if not top:
            raise PermissionDenied("The company scorecard needs company-wide KPI access.")
        return None, None
    if level == "department":
        d = obj(Department)
        if not (top or d.pk in depts):
            raise PermissionDenied("You can't see this department's KPIs.")
        return Scope(department_id=d.pk), d
    if level == "business_unit":
        b = obj(BusinessUnit)
        if not (top or b.department_id in depts or b.pk in units):
            raise PermissionDenied("You can't see this unit's KPIs.")
        return Scope(business_unit_id=b.pk), b
    if level == "team":
        t = obj(Team)
        if not (top or t.department_id in depts or t.business_unit_id in units
                or (team_level and (t.pk in acc.my_team_ids or t.lead_id == user.pk))):
            raise PermissionDenied("You can't see this team's KPIs.")
        return Scope(team_id=t.pk), t
    if level == "user":
        u = obj(User) if raw else user
        if u.pk != user.pk and not (top or u.department_id in depts or u.business_unit_id in units
                                    or (team_level and u.pk in acc.team_user_ids())):
            raise PermissionDenied("You can't see this person's KPIs.")
        return Scope(user_id=u.pk), u
    raise ValidationError({"level": "Use company, department, business_unit, team or user."})


def kpis_for(subject) -> tuple[list[KPIDefinition], dict[int, Scope]]:
    """The KPI list a scorecard shows for ``subject``, and for division KPIs placed on a business unit, the
    narrower scope to evaluate them with (a department scorecard shows each unit's KPIs for that unit)."""
    qs = KPIDefinition.objects.filter(is_active=True).select_related("department", "business_unit")
    company = list(qs.filter(department__isnull=True, on_scorecard=True))
    dept = bu = None
    if isinstance(subject, Department):
        dept = subject
    elif isinstance(subject, BusinessUnit):
        bu, dept = subject, subject.department
    elif isinstance(subject, (Team, User)):
        bu = subject.business_unit if subject.business_unit_id else None
        dept = subject.department if subject.department_id else None
    if dept is None:
        return company, {}
    own = qs.filter(department=dept)
    if bu is not None:
        narrowed = own.filter(Q(business_unit=bu) | Q(business_unit__isnull=True))
        own = narrowed if narrowed.exists() else own.none()
    rows = list(own)
    if not rows:
        return company, {}
    narrow = {}
    if isinstance(subject, Department):
        narrow = {k.pk: Scope(business_unit_id=k.business_unit_id) for k in rows if k.business_unit_id}
    return rows, narrow


def _period(request) -> tuple[str, date]:
    period = request.query_params.get("period") or "MONTH"
    if period not in ("MONTH", "QUARTER"):
        raise ValidationError({"period": "Use MONTH or QUARTER."})
    raw = request.query_params.get("start")
    try:
        start = date.fromisoformat(raw) if raw else date.today()
    except ValueError:
        raise ValidationError({"start": "Use YYYY-MM-DD."})
    return period, (engine.quarter_start(start) if period == "QUARTER" else engine.month_start(start))


class ScorecardView(APIView):
    """KPIs of a company / department / unit / team / person for a month or quarter, with last period, the
    target set at that level and achievement (actual ÷ target × 100)."""

    permission_classes = [IsAuthenticated, KPI]

    def get(self, request):
        _ensure()
        scope, subject = resolve_scope(request)
        period, start = _period(request)
        kpis, narrow = kpis_for(subject)
        s = scope or Scope()
        targets = _targets(kpis, period, start, s)
        rows = []
        for k in kpis:
            rows += engine.scorecard([k], period, start, narrow.get(k.pk, scope), targets)
        label = "Company" if subject is None else getattr(subject, "full_name", None) or subject.name
        return Response({"level": s.level, "label": label, "period": period, "start": start,
                         "end": engine.bounds(period, start)[1], "results": rows})


def _targets(kpis, period, start, s: Scope) -> dict:
    from apps.marketing.models import SalesTarget

    qs = SalesTarget.objects.filter(kpi__in=kpis, period=period, period_start=start)
    if s.level == "user":
        qs = qs.filter(user_id=s.user_id)
    elif s.level == "team":
        qs = qs.filter(user__isnull=True, team_id=s.team_id)
    elif s.level == "business_unit":
        qs = qs.filter(user__isnull=True, team__isnull=True, business_unit_id=s.business_unit_id)
    elif s.level == "department":
        qs = qs.filter(user__isnull=True, team__isnull=True, business_unit__isnull=True, department_id=s.department_id)
    else:
        qs = qs.filter(user__isnull=True, team__isnull=True, business_unit__isnull=True, department__isnull=True)
    return {t.kpi_id: t for t in qs}


# ------------------------------------------------------------------ definitions (builder)
class KPIDefinitionSerializer(serializers.ModelSerializer):
    department_id = serializers.PrimaryKeyRelatedField(source="department", queryset=Department.objects.all(),
                                                       required=False, allow_null=True)
    business_unit_id = serializers.PrimaryKeyRelatedField(source="business_unit", queryset=BusinessUnit.objects.all(),
                                                          required=False, allow_null=True)
    department_name = serializers.CharField(source="department.name", read_only=True, default=None)
    business_unit_name = serializers.CharField(source="business_unit.name", read_only=True, default=None)

    class Meta:
        model = KPIDefinition
        fields = ["id", "key", "name", "description", "department_id", "department_name", "business_unit_id",
                  "business_unit_name", "kind", "source", "aggregation", "field", "date_field", "filters", "flags",
                  "formula", "unit", "higher_is_better", "position", "on_scorecard", "is_system", "is_active"]
        read_only_fields = ["is_system"]

    def validate(self, attrs):
        fields = ("key", "kind", "source", "aggregation", "field", "date_field", "filters", "flags", "formula")
        current = {f: getattr(self.instance, f) for f in fields} if self.instance else {}
        merged = {**current, **attrs}
        attrs.update(engine.validate_definition(merged))
        bu, dept = attrs.get("business_unit"), attrs.get("department")
        if bu is not None and dept is not None and bu.department_id != dept.pk:
            raise serializers.ValidationError({"business_unit_id": "That unit isn't in the department."})
        if bu is not None and dept is None:
            attrs["department"] = bu.department
        return attrs


class KPIDefinitionViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, KPI, requires("kpi.view")]
    serializer_class = KPIDefinitionSerializer
    pagination_class = None
    search_fields = ["name", "key"]

    def get_queryset(self):
        _ensure()
        p = self.request.query_params
        qs = KPIDefinition.objects.select_related("department", "business_unit")
        if p.get("active") == "1":
            qs = qs.filter(is_active=True)
        if v := p.get("department"):
            qs = qs.filter(department_id=None if v == "company" else v)
        if v := p.get("kind"):
            qs = qs.filter(kind__in=v.split(","))
        return qs

    def _may_edit(self, department, system=False):
        acc = access_for(self.request.user)
        if acc.superuser or acc.level("kpi.edit") >= ALL:
            return
        if system:
            raise PermissionDenied("Seeded KPIs are changed by company-wide KPI editors.")
        if department is None:
            raise PermissionDenied("Company KPIs need company-wide KPI access.")
        if not any(department.pk in g.departments for g in acc.grants.get("kpi.edit", ()) if g.level >= DEPARTMENT):
            raise PermissionDenied("You can only add KPIs for your own department.")

    def perform_create(self, serializer):
        self._may_edit(serializer.validated_data.get("department"))
        k = serializer.save(created_by=self.request.user, updated_by=self.request.user)
        log_activity(self.request.user, "kpi.created", k, label=k.name)

    def perform_update(self, serializer):
        k = serializer.instance
        self._may_edit(k.department, system=k.is_system)
        before = snapshot(k)
        k = serializer.save(updated_by=self.request.user)
        log_activity(self.request.user, "kpi.updated", k, label=k.name, changes=diff_instance(before, k))

    def perform_destroy(self, k):
        self._may_edit(k.department, system=k.is_system)
        if k.is_system:
            raise ValidationError("Seeded KPIs can be switched off, not deleted.")
        if k.targets.exists():
            raise ValidationError("Targets use this KPI; switch it off instead.")
        users = KPIDefinition.objects.filter(kind="FORMULA", formula__regex=rf"\m{k.key}\M").exclude(pk=k.pk)
        if users.exists():
            raise ValidationError(f"Used in: {', '.join(users.values_list('name', flat=True)[:5])}.")
        log_activity(self.request.user, "kpi.deleted", k, label=k.name)
        k.delete()

    @action(detail=False, methods=["get"])
    def sources(self, request):
        return Response(catalogue())

    @action(detail=False, methods=["post"])
    def preview(self, request):
        """Evaluate a draft definition (this month, at the level asked for) before saving it."""
        cleaned = engine.validate_definition(request.data)
        k = KPIDefinition(key=request.data.get("key") or "_preview", **cleaned)
        scope, _ = resolve_scope(request)
        period, start = _period(request)
        s, e = engine.bounds(period, start)
        v = engine.value(k, s, e, scope)
        return Response({"value": None if v is None else str(v), "from": s, "to": e})

    @action(detail=True, methods=["get"])
    def baseline(self, request, pk=None):
        scope, _ = resolve_scope(request)
        return Response(engine.baseline(self.get_object(), scope))

    @action(detail=False, methods=["post"], url_path="load-defaults")
    def load_defaults(self, request):
        self._may_edit(None)
        return Response({"created": ensure_kpis()})


# ------------------------------------------------------------------ manual entries
class KPIEntrySerializer(serializers.ModelSerializer):
    kpi_id = serializers.PrimaryKeyRelatedField(source="kpi", queryset=KPIDefinition.objects.filter(kind="MANUAL"))
    kpi_name = serializers.CharField(source="kpi.name", read_only=True)

    class Meta:
        model = KPIEntry
        fields = ["id", "kpi_id", "kpi_name", "period", "period_start", "department", "business_unit", "team", "user",
                  "value", "note"]

    def validate(self, attrs):
        if attrs.get("period", "MONTH") not in ("MONTH", "QUARTER"):
            raise serializers.ValidationError({"period": "Use MONTH or QUARTER."})
        if attrs["period_start"].day != 1:
            raise serializers.ValidationError({"period_start": "Use the first day of the period."})
        return attrs


class KPIEntryViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, KPI, requires("kpi.view")]
    serializer_class = KPIEntrySerializer

    def get_queryset(self):
        qs = access_for(self.request.user).filter(KPIEntry.objects.select_related("kpi"), "view")
        if v := self.request.query_params.get("kpi"):
            qs = qs.filter(kpi_id=v)
        return qs

    def _check(self, data):
        """Entering a value needs KPI edit access covering the level it's entered for."""
        acc = access_for(self.request.user)
        if acc.superuser or acc.level("kpi.edit") >= ALL:
            return
        grants = [g for g in acc.grants.get("kpi.edit", ())]
        depts = {d for g in grants if g.level >= DEPARTMENT for d in g.departments}
        units = {b for g in grants if g.level >= BUSINESS_UNIT for b in g.business_units}
        dept, bu, team, user = (data.get(f) for f in ("department", "business_unit", "team", "user"))
        place = user or team
        d = getattr(place, "department_id", None) or getattr(bu, "department_id", None) or getattr(dept, "pk", None)
        b = getattr(place, "business_unit_id", None) or getattr(bu, "pk", None)
        if (d and d in depts) or (b and b in units):
            return
        if user is not None and acc.level("kpi.edit") >= TEAM and user.pk in acc.team_user_ids():
            return
        raise PermissionDenied("You can't enter KPI values at this level.")

    def perform_create(self, serializer):
        self._check(serializer.validated_data)
        e = serializer.save(created_by=self.request.user, updated_by=self.request.user)
        log_activity(self.request.user, "kpi.entry", e.kpi, label=e.kpi.name, value=str(e.value))

    def perform_update(self, serializer):
        self._check({**{f: getattr(serializer.instance, f) for f in ("department", "business_unit", "team", "user")},
                     **serializer.validated_data})
        serializer.save(updated_by=self.request.user)

    def perform_destroy(self, e):
        self._check({f: getattr(e, f) for f in ("department", "business_unit", "team", "user")})
        e.delete()
