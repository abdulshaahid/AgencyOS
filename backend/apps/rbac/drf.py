"""DRF building blocks so every endpoint gets scoping, object checks, field filtering and auditing."""

from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.core.exceptions import Conflict
from apps.core.services import diff_instance, log_activity, snapshot

from .engine import access_for
from .registry import OWN


def requires(*codes: str, min_scope: int = OWN):
    """Permission class: the user holds at least one of ``codes``."""

    class _Requires(BasePermission):
        message = "You don't have permission to do this."

        def has_permission(self, request, view):
            return bool(request.user and request.user.is_authenticated
                        and any(access_for(request.user).has(c, min_scope) for c in codes))

    _Requires.__name__ = "Requires_" + "_".join(c.replace(".", "_") for c in codes)
    return _Requires


def read_any_write(*codes: str):
    """Any authenticated user may read; writing needs one of ``codes``."""

    class _Perm(BasePermission):
        message = "You don't have permission to change this."

        def has_permission(self, request, view):
            if not (request.user and request.user.is_authenticated):
                return False
            return request.method in SAFE_METHODS or any(access_for(request.user).has(c) for c in codes)

    return _Perm


class ScopedViewSetMixin:
    """Mixin for ModelViewSets over a model with a ``scope_spec``.

    * list/retrieve: queryset scoped by ``<module>.view`` (others' records are 404),
    * create: needs ``<module>.create``,
    * update/destroy: the object must be within ``<module>.edit`` / ``.delete`` scope (403 otherwise),
    * writes set ``created_by``/``updated_by``, honour ``version`` and write an audit entry with a diff.
    """

    action_map = {"list": "view", "retrieve": "view", "create": "create", "update": "edit",
                  "partial_update": "edit", "destroy": "delete"}
    audit_verb: str | None = None

    @property
    def access(self):
        return access_for(self.request.user)

    @property
    def module(self) -> str:
        return self.queryset_model().scope_spec.module

    def queryset_model(self):
        return self.get_serializer_class().Meta.model

    def base_queryset(self):
        return self.queryset_model()._default_manager.all()

    def get_queryset(self):
        if not self.access.has(f"{self.module}.view"):
            return self.base_queryset().none()
        return self.access.filter(self.base_queryset(), "view")

    def check_permissions(self, request):
        super().check_permissions(request)
        act = self.action_map.get(self.action)
        if act == "create" and not self.access.has(f"{self.module}.create"):
            raise PermissionDenied("You don't have permission to create this.")

    def check_object_permissions(self, request, obj):
        super().check_object_permissions(request, obj)
        act = self.action_map.get(self.action)
        if act in ("edit", "delete") and not self.access.can(act, obj):
            raise PermissionDenied(f"You don't have permission to {act} this record.")

    def _verb(self, what: str) -> str:
        return f"{self.audit_verb or self.queryset_model()._meta.model_name}.{what}"

    def perform_create(self, serializer):
        extra = {}
        fields = {f.name for f in serializer.Meta.model._meta.fields}
        if "created_by" in fields:
            extra["created_by"] = self.request.user
        if "updated_by" in fields:
            extra["updated_by"] = self.request.user
        obj = serializer.save(**extra)
        log_activity(self.request.user, self._verb("created"), obj)
        return obj

    def perform_update(self, serializer):
        check_version(self.request, serializer.instance)
        before = snapshot(serializer.instance)
        extra = {"updated_by": self.request.user} if hasattr(serializer.instance, "updated_by_id") else {}
        obj = serializer.save(**extra)
        changes = diff_instance(before, obj)
        if changes:
            log_activity(self.request.user, self._verb("updated"), obj, changes=changes)
        return obj

    def perform_destroy(self, instance):
        log_activity(self.request.user, self._verb("deleted"), instance, snapshot=snapshot(instance))
        instance.delete()


def check_version(request, instance) -> None:
    """Optimistic concurrency: reject writes based on a stale ``version`` (body field or If-Match header)."""
    if not hasattr(instance, "version"):
        return
    sent = request.data.get("version") if hasattr(request.data, "get") else None
    sent = sent or request.headers.get("If-Match", "").strip('"') or None
    if sent is not None and str(sent) != str(instance.version):
        raise Conflict("Someone else changed this record. Reload to see their changes, then try again.")


class FieldPermissionMixin:
    """Serializer mixin. ``sensitive_fields = {"hourly_cost": "people.hourly_cost"}``.

    Fields the viewer can't see are dropped from output; writing a field without edit access is a 403.
    ``subject_user_field`` names the attribute holding the person the record describes ("pk" for users),
    so ``self_visible`` fields are shown to that person.
    """

    sensitive_fields: dict[str, str] = {}
    subject_user_field: str | None = None

    def _viewer_access(self):
        request = self.context.get("request")
        return access_for(request.user) if request else None

    def _subject_id(self, instance):
        if not self.subject_user_field or instance is None:
            return None
        return getattr(instance, "pk" if self.subject_user_field == "pk" else self.subject_user_field, None)

    def to_representation(self, instance):
        data = super().to_representation(instance)
        acc = self._viewer_access()
        if acc is None:
            for name in self.sensitive_fields:
                data.pop(name, None)
            return data
        subject = self._subject_id(instance)
        for name, key in self.sensitive_fields.items():
            if name in data and not acc.can_view_field(key, subject):
                data.pop(name)
        return data

    def validate(self, attrs):
        attrs = super().validate(attrs)
        acc = self._viewer_access()
        if acc is not None:
            for name, key in self.sensitive_fields.items():
                if name in attrs:
                    current = getattr(self.instance, name, None) if self.instance else None
                    if self.instance is not None and current == attrs[name]:
                        continue
                    if not acc.can_edit_field(key):
                        if self.instance is None and not attrs[name]:
                            continue  # leaving a sensitive field empty on create is fine
                        raise PermissionDenied(f"You can't set {name.replace('_', ' ')}.")
        return attrs


class VersionField(serializers.IntegerField):
    def __init__(self, **kwargs):
        kwargs.setdefault("read_only", True)
        super().__init__(**kwargs)
