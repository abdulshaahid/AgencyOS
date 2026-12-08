from django.contrib.contenttypes.models import ContentType
from django.db.models import Count
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core import entities
from apps.core.models import Notification
from apps.core.services import log_activity, notify
from apps.orgs.models import Department, Team

from . import registry, services
from .drf import requires
from .engine import access_for
from .models import RecordShare, Role
from .serializers import RecordShareSerializer, RoleDetailSerializer, RoleSerializer


class CatalogueView(APIView):
    """Everything the role editor needs: modules, actions, scopes, sensitive fields, levels."""

    permission_classes = [requires("rbac.view", "people.edit")]

    def get(self, request):
        return Response({
            "modules": [{"key": m.key, "label": m.label, "group": m.group, "stage": m.stage,
                         "description": m.description,
                         "actions": [{"key": a, "label": registry.ACTION_LABELS[a],
                                      "scoped": a not in registry.UNSCOPED_ACTIONS} for a in m.actions]}
                        for m in registry.MODULES],
            "scopes": [{"key": registry.SCOPES[k], "label": v, "rank": k} for k, v in registry.SCOPE_LABELS.items()],
            "fields": [{"key": f.key, "label": f.label, "category": f.category,
                        "category_label": registry.FIELD_CATEGORIES[f.category], "self_visible": f.self_visible,
                        "stage": f.stage} for f in registry.FIELDS],
            "levels": [{"value": v, "label": label} for v, label in registry.Level.CHOICES],
        })


class RoleViewSet(viewsets.ModelViewSet):
    pagination_class = None
    search_fields = ["name", "code"]

    def get_permissions(self):
        return [requires("rbac.view", "people.edit")()]

    def get_queryset(self):
        return Role.objects.annotate(member_count=Count("assignments__user", distinct=True))

    def get_serializer_class(self):
        return RoleDetailSerializer if self.action == "retrieve" else RoleSerializer

    def _need_edit(self):
        if not access_for(self.request.user).has("rbac.edit"):
            raise PermissionDenied("You don't have permission to change roles.")

    def perform_create(self, serializer):
        self._need_edit()
        role = serializer.save(organisation=self.request.user.organisation, is_system=False)
        log_activity(self.request.user, "role.created", role)

    def perform_update(self, serializer):
        self._need_edit()
        role = serializer.save()
        log_activity(self.request.user, "role.updated", role, fields=sorted(serializer.validated_data))

    def destroy(self, request, *args, **kwargs):
        self._need_edit()
        role = self.get_object()
        if role.is_system:
            return Response({"detail": "Seeded roles can be archived but not deleted.", "code": "conflict"}, status=409)
        if role.assignments.exists():
            return Response({"detail": "People still hold this role. Reassign them first.", "code": "conflict"},
                            status=409)
        log_activity(request.user, "role.deleted", role)
        role.delete()
        return Response(status=204)

    @action(detail=True, methods=["put"])
    def grants(self, request, pk=None):
        self._need_edit()
        role = self.get_object()
        grants, fields = request.data.get("grants") or {}, request.data.get("fields") or {}
        if not isinstance(grants, dict) or not isinstance(fields, dict):
            raise ValidationError({"grants": "Send grants and fields as objects."})
        services.save_role_grants(request.user, role, grants, fields)
        return Response(RoleDetailSerializer(self.get_queryset().get(pk=role.pk)).data)

    @action(detail=True, methods=["get"])
    def members(self, request, pk=None):
        role = self.get_object()
        rows = role.assignments.select_related("user", "department", "business_unit", "team").order_by("user__first_name")
        return Response([{"user": {"id": a.user_id, "full_name": a.user.full_name, "initials": a.user.initials,
                                   "email": a.user.email, "job_title": a.user.job_title, "is_active": a.user.is_active},
                          "department": a.department.name if a.department_id else None,
                          "business_unit": a.business_unit.name if a.business_unit_id else None,
                          "team": a.team.name if a.team_id else None} for a in rows])

    @action(detail=True, methods=["post"])
    def duplicate(self, request, pk=None):
        from .models import FieldPermission, RolePermission

        self._need_edit()
        src = self.get_object()
        name = (request.data.get("name") or f"{src.name} (copy)")[:80]
        code = serializers.SlugField().to_internal_value(request.data.get("code") or f"{src.code}-copy")[:40]
        if Role.objects.filter(code=code).exists() or Role.objects.filter(name=name).exists():
            raise ValidationError({"name": "A role with this name or code already exists."})
        if not access_for(request.user).can_grant_role(src):
            raise PermissionDenied("You can't copy a role with access you don't have.")
        role = Role.objects.create(code=code, name=name, description=src.description, level=src.level,
                                   is_privileged=src.is_privileged, organisation=request.user.organisation)
        RolePermission.objects.bulk_create([RolePermission(role=role, permission_id=g.permission_id, scope=g.scope)
                                            for g in src.grants.all()])
        FieldPermission.objects.bulk_create([FieldPermission(role=role, field_id=f.field_id, can_view=f.can_view,
                                                             can_edit=f.can_edit) for f in src.field_grants.all()])
        log_activity(request.user, "role.created", role, copied_from=src.code)
        return Response(RoleSerializer(self.get_queryset().get(pk=role.pk)).data, status=201)


class ShareView(APIView):
    """List, create and remove explicit shares on one record: ``?entity=projects.project&object_id=7``."""

    def _record(self, request, action="view"):
        key = request.query_params.get("entity") or request.data.get("entity")
        oid = request.query_params.get("object_id") or request.data.get("object_id")
        return entities.resolve(request.user, key, oid, action)

    def _rows(self, obj):
        ct = ContentType.objects.get_for_model(type(obj))
        qs = RecordShare.objects.active().filter(content_type=ct, object_id=obj.pk) \
            .select_related("user", "team", "department", "shared_by")
        return RecordShareSerializer(qs, many=True).data

    def get(self, request):
        obj = self._record(request)
        return Response({"can_share": access_for(request.user).can("edit", obj), "shares": self._rows(obj)})

    def post(self, request):
        obj = self._record(request, "view")
        d = request.data
        try:
            user = User.objects.get(pk=d["user_id"], is_active=True) if d.get("user_id") else None
            team = Team.objects.get(pk=d["team_id"]) if d.get("team_id") else None
            dept = Department.objects.get(pk=d["department_id"]) if d.get("department_id") else None
        except (User.DoesNotExist, Team.DoesNotExist, Department.DoesNotExist, ValueError, TypeError):
            raise ValidationError({"detail": "Choose who to share with."})
        access = d.get("access", RecordShare.Access.READ)
        if access not in RecordShare.Access.values:
            raise ValidationError({"access": "Choose view or edit."})
        expires = serializers.DateTimeField().to_internal_value(d["expires_at"]) if d.get("expires_at") else None
        services.share_record(request.user, obj, access=access, user=user, team=team, department=dept,
                              expires_at=expires, reason=d.get("reason") or "")
        if user:
            entity = entities.for_model(type(obj))
            notify(user, actor=request.user, kind=Notification.Kind.SHARE,
                   title=f"{request.user.full_name} shared {entity.label.lower() if entity else 'a record'} "
                         f"“{obj}” with you",
                   link=entity.link(obj) if entity else "")
        return Response({"can_share": True, "shares": self._rows(obj)}, status=201)

    def delete(self, request):
        obj = self._record(request)
        share = RecordShare.objects.filter(pk=request.query_params.get("share_id"),
                                           content_type=ContentType.objects.get_for_model(type(obj)),
                                           object_id=obj.pk).first()
        if share is None:
            raise ValidationError({"share_id": "Share not found."})
        if share.shared_by_id != request.user.pk and not access_for(request.user).can("edit", obj):
            raise PermissionDenied("Only the person who shared it or an editor can remove this share.")
        log_activity(request.user, "record.unshared", obj, share_id=share.pk)
        share.delete()
        return Response({"can_share": access_for(request.user).can("edit", obj), "shares": self._rows(obj)})
