"""Declarative record scoping.

A model opts in by declaring ``scope_spec = ScopeSpec(...)`` and using ``ScopedQuerySet``. The engine
(``apps.rbac.engine``) turns the viewer's grants into one ``Q`` for that spec.
"""

from dataclasses import dataclass, field

from django.db import models


@dataclass(frozen=True)
class ScopeSpec:
    module: str
    # Owner fields per action; "*" is the fallback. A value of "pk" means the record *is* the user.
    owners: dict[str, tuple[str, ...]] = field(default_factory=lambda: {"*": ("owner",)})
    department: str | None = None
    business_unit: str | None = None
    team: str | None = None
    organisation: str | None = None
    # Extra department fields that widen *view* only (e.g. Central Sales sees leads it originated and still
    # supports, without being able to edit them).
    view_departments: tuple[str, ...] = ()
    view_business_units: tuple[str, ...] = ()
    # Actions every user may perform on records they own, whatever their role grants (self-service).
    self_actions: tuple[str, ...] = ()

    def owner_fields(self, action: str) -> tuple[str, ...]:
        return self.owners.get(action) or self.owners.get("*", ())


class ScopedQuerySet(models.QuerySet):
    def visible_to(self, user, action: str = "view"):
        from .engine import access_for

        return access_for(user).filter(self, action)


def spec_for(model) -> ScopeSpec:
    spec = getattr(model, "scope_spec", None)
    if spec is None:
        raise TypeError(f"{model.__name__} does not declare a scope_spec")
    return spec
