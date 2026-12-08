from django.db.models import Count, Q
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.services import diff_instance, log_activity, snapshot
from apps.rbac.drf import read_any_write
from apps.rbac.engine import access_for

from .models import BusinessUnit, Department, Team
from .serializers import BusinessUnitSerializer, DepartmentSerializer, OrganisationSerializer, TeamSerializer


class _OrgViewSet(viewsets.ModelViewSet):
    """Everyone can read the structure (it drives pickers); changes need org.create/edit/delete."""

    permission_classes = [read_any_write("org.create", "org.edit", "org.delete")]
    pagination_class = None
    verb = ""

    def _need(self, action):
        if not access_for(self.request.user).has(f"org.{action}"):
            raise PermissionDenied(f"You don't have permission to {action} the organisation structure.")

    def perform_create(self, serializer):
        self._need("create")
        obj = serializer.save()
        log_activity(self.request.user, f"{self.verb}.created", obj)

    def perform_update(self, serializer):
        self._need("edit")
        before = snapshot(serializer.instance)
        obj = serializer.save()
        log_activity(self.request.user, f"{self.verb}.updated", obj, changes=diff_instance(before, obj))

    def _blocked(self, message):
        return Response({"detail": message, "code": "conflict"}, status=409)


class DepartmentViewSet(_OrgViewSet):
    serializer_class = DepartmentSerializer
    search_fields = ["name", "code"]
    verb = "department"

    def get_queryset(self):
        return Department.objects.select_related("head").annotate(
            member_count=Count("members", filter=Q(members__is_active=True), distinct=True),
            project_count=Count("projects", distinct=True),
            business_unit_count=Count("business_units", distinct=True),
        )

    def destroy(self, request, *args, **kwargs):
        self._need("delete")
        dept = self.get_object()
        if dept.members.filter(is_active=True).exists():
            return self._blocked("Move or deactivate this department's members before deleting it.")
        if dept.business_units.exists() or dept.teams.exists():
            return self._blocked("Delete or move its business units and teams first.")
        log_activity(request.user, "department.deleted", dept)
        dept.delete()
        return Response(status=204)


class BusinessUnitViewSet(_OrgViewSet):
    serializer_class = BusinessUnitSerializer
    filterset_fields = ["department", "kind", "is_active"]
    verb = "business_unit"

    def get_queryset(self):
        return BusinessUnit.objects.select_related("head", "department").annotate(
            member_count=Count("members", filter=Q(members__is_active=True), distinct=True))

    def destroy(self, request, *args, **kwargs):
        self._need("delete")
        bu = self.get_object()
        if bu.members.filter(is_active=True).exists() or bu.teams.exists():
            return self._blocked("Move its people and teams first.")
        log_activity(request.user, "business_unit.deleted", bu)
        bu.delete()
        return Response(status=204)


class TeamViewSet(_OrgViewSet):
    serializer_class = TeamSerializer
    filterset_fields = ["department", "business_unit", "is_active"]
    verb = "team"

    def get_queryset(self):
        return Team.objects.select_related("lead", "department", "business_unit").annotate(
            member_count=Count("members", filter=Q(members__is_active=True), distinct=True))

    def destroy(self, request, *args, **kwargs):
        self._need("delete")
        team = self.get_object()
        log_activity(request.user, "team.deleted", team)
        User.objects.filter(team=team).update(team=None)
        team.delete()
        return Response(status=204)


class OrganisationView(APIView):
    def get(self, request):
        return Response(OrganisationSerializer(request.user.organisation).data)

    def patch(self, request):
        if not access_for(request.user).has("org.edit", 5):
            raise PermissionDenied("Only company-wide administrators can change organisation details.")
        org = request.user.organisation
        before = snapshot(org)
        ser = OrganisationSerializer(org, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        org = ser.save()
        log_activity(request.user, "organisation.updated", org, changes=diff_instance(before, org))
        return Response(ser.data)


class OrgTreeView(APIView):
    """Organisation → departments → business units → teams, with heads and headcount (org chart)."""

    def get(self, request):
        org = request.user.organisation
        people = dict(User.objects.filter(is_active=True).values_list("department_id").annotate(n=Count("id")))
        bu_people = dict(User.objects.filter(is_active=True).values_list("business_unit_id").annotate(n=Count("id")))
        team_people = dict(User.objects.filter(is_active=True).values_list("team_id").annotate(n=Count("id")))

        def head(u):
            return {"id": u.pk, "full_name": u.full_name, "initials": u.initials, "job_title": u.job_title} if u else None

        teams = list(Team.objects.filter(is_active=True).select_related("lead"))
        bus = list(BusinessUnit.objects.filter(is_active=True).select_related("head"))
        out = []
        for d in Department.objects.filter(organisation=org, is_active=True).select_related("head"):
            d_teams = [t for t in teams if t.department_id == d.pk]
            out.append({
                "id": d.pk, "name": d.name, "code": d.code, "kind": d.kind, "head": head(d.head),
                "headcount": people.get(d.pk, 0),
                "business_units": [{
                    "id": b.pk, "name": b.name, "code": b.code, "kind": b.kind, "head": head(b.head),
                    "headcount": bu_people.get(b.pk, 0),
                    "teams": [{"id": t.pk, "name": t.name, "lead": head(t.lead), "headcount": team_people.get(t.pk, 0)}
                              for t in d_teams if t.business_unit_id == b.pk],
                } for b in bus if b.department_id == d.pk],
                "teams": [{"id": t.pk, "name": t.name, "lead": head(t.lead), "headcount": team_people.get(t.pk, 0)}
                          for t in d_teams if not t.business_unit_id],
            })
        return Response({"organisation": OrganisationSerializer(org).data, "departments": out})
