"""Registry of record types that support attachments, custom fields and sharing.

Each module registers its main models in ``AppConfig.ready``:  ``entities.register("clients.client", Client,
label="Client", href="/clients/{id}")``. Access to an entity is always decided by the model's ``scope_spec``.
"""

from dataclasses import dataclass

from rest_framework.exceptions import NotFound, ValidationError


@dataclass(frozen=True)
class Entity:
    key: str
    model: type
    label: str
    href: str = ""
    department_field: str | None = "department_id"
    # Optional extra check for files on this record type: ``guard(user, obj, writing=False)`` raises
    # PermissionDenied (e.g. scans of ID documents need the ID-documents field permission).
    guard: object = None

    def link(self, obj) -> str:
        """``href`` with ``{field}`` placeholders filled from the record (``/projects/{project_id}?task={id}``)."""

        class _Attrs(dict):
            def __missing__(self, key):
                return getattr(obj, "pk" if key == "id" else key, "")

        return self.href.format_map(_Attrs()) if self.href else ""


_REGISTRY: dict[str, Entity] = {}


def register(key: str, model, *, label: str, href: str = "", department_field: str | None = "department_id",
             guard=None):
    _REGISTRY[key] = Entity(key, model, label, href, department_field, guard)


def get(key: str) -> Entity:
    try:
        return _REGISTRY[key]
    except KeyError:
        raise ValidationError({"entity": f"Unknown record type '{key}'."})


def for_model(model) -> Entity | None:
    return next((e for e in _REGISTRY.values() if e.model is model), None)


def all_entities() -> list[Entity]:
    return list(_REGISTRY.values())


def resolve(user, key: str, object_id, action: str = "view"):
    """Fetch a record the user may ``action``; 404 when out of view scope, 403 when visible but not allowed."""
    from rest_framework.exceptions import PermissionDenied

    from apps.rbac.engine import access_for

    entity = get(key)
    acc = access_for(user)
    try:
        obj = acc.filter(entity.model._default_manager.all(), "view").get(pk=object_id)
    except (entity.model.DoesNotExist, ValueError, TypeError):
        raise NotFound()
    if action != "view" and not acc.can(action, obj):
        raise PermissionDenied(f"You don't have permission to {action} this record.")
    return obj
