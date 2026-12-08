"""The single place that answers "may this user do X to these records?".

``access_for(user)`` loads the user's grants once per request (cached on the user object) and exposes:

* ``has(code, min_scope)`` — module-level checks (``leads.create``),
* ``filter(queryset, action)`` / ``q_for(model, action)`` — record scoping from the model's ``ScopeSpec``,
* ``can(action, obj)`` — object checks that reuse the exact same filter,
* ``can_view_field`` / ``can_edit_field`` — field-level permissions,
* ``covers(other)`` / ``can_grant_role(role)`` — the privilege-escalation guard.
"""

from dataclasses import dataclass, field
from functools import cached_property

from django.contrib.contenttypes.models import ContentType
from django.db.models import Q

from . import registry
from .registry import ALL, BUSINESS_UNIT, DEPARTMENT, OWN, TEAM
from .scoping import ScopeSpec, spec_for

NOTHING = Q(pk__in=[])

# Spec used to scope *people* by a module's grant (e.g. whose attendance can I see?).
USER_SUBJECT = dict(owners={"*": ("pk",)}, department="department", business_unit="business_unit", team="team",
                    organisation="organisation")


@dataclass
class Grant:
    level: int
    departments: set[int] = field(default_factory=set)
    business_units: set[int] = field(default_factory=set)
    teams: set[int] = field(default_factory=set)


class Access:
    def __init__(self, user):
        self.user = user
        self.active = bool(user and getattr(user, "is_authenticated", False) and user.is_active)
        self.superuser = self.active and bool(getattr(user, "is_superuser", False))
        self.grants: dict[str, list[Grant]] = {}
        self.fields: dict[str, tuple[bool, bool]] = {}
        self.roles: list = []
        if self.active:
            self._load()

    # ------------------------------------------------------------------ loading
    def _load(self):
        from .models import FieldPermission, RolePermission, UserDepartmentAccess, UserRole

        user = self.user
        assignments = list(
            UserRole.objects.filter(user=user, role__is_active=True)
            .select_related("role", "business_unit")
        )
        self.roles = assignments
        extra = list(UserDepartmentAccess.objects.active().filter(user=user))
        extra_depts = {e.department_id for e in extra if not e.business_unit_id}
        extra_bus = {e.business_unit_id for e in extra if e.business_unit_id}
        own_bu = getattr(user, "business_unit", None) if getattr(user, "business_unit_id", None) else None

        role_ids = {a.role_id for a in assignments}
        by_role: dict[int, list[tuple[str, int]]] = {}
        for role_id, code, scope in RolePermission.objects.filter(role_id__in=role_ids).values_list(
                "role_id", "permission__code", "scope"):
            by_role.setdefault(role_id, []).append((code, scope))

        for a in assignments:
            dept = a.department_id or (a.business_unit.department_id if a.business_unit_id else None) \
                or user.department_id
            if a.business_unit_id:
                bus = {a.business_unit_id}
            elif own_bu is not None and (not a.department_id or own_bu.department_id == a.department_id):
                bus = {own_bu.pk}
            else:
                bus = set()
            anchor = Grant(0, ({dept} if dept else set()) | extra_depts, bus | extra_bus,
                           {a.team_id} if a.team_id else set())
            for code, scope in by_role.get(a.role_id, []):
                self.grants.setdefault(code, []).append(
                    Grant(scope, anchor.departments, anchor.business_units, anchor.teams))

        for key, view, edit in FieldPermission.objects.filter(role_id__in=role_ids).values_list(
                "field__key", "can_view", "can_edit"):
            v0, e0 = self.fields.get(key, (False, False))
            self.fields[key] = (v0 or view or edit, e0 or edit)

    # ------------------------------------------------------------------ module level
    def level(self, code: str) -> int:
        if self.superuser:
            return ALL
        return max((g.level for g in self.grants.get(code, ())), default=0)

    def has(self, code: str, min_scope: int = OWN) -> bool:
        return self.level(code) >= min_scope

    def has_any(self, *codes: str) -> bool:
        return any(self.has(c) for c in codes)

    def scope_name(self, code: str) -> str | None:
        lvl = self.level(code)
        return registry.SCOPES.get(lvl)

    def permission_map(self) -> dict[str, str]:
        codes = registry.permission_codes() if self.superuser else self.grants.keys()
        return {c: self.scope_name(c) for c in sorted(codes) if self.level(c)}

    def capabilities(self) -> dict[str, bool]:
        return {key: self.has(code, lvl) for key, (code, lvl) in registry.CAPABILITIES.items()}

    @cached_property
    def is_privileged(self) -> bool:
        return self.superuser or any(a.role.is_privileged for a in self.roles)

    # ------------------------------------------------------------------ people sets
    @cached_property
    def led_team_ids(self) -> set[int]:
        from apps.orgs.models import Team

        return set(Team.objects.filter(lead=self.user, is_active=True).values_list("pk", flat=True))

    @cached_property
    def my_team_ids(self) -> set[int]:
        ids = set(self.led_team_ids)
        if getattr(self.user, "team_id", None):
            ids.add(self.user.team_id)
        return ids

    def team_user_ids(self, anchor_teams: frozenset[int] = frozenset()) -> set[int]:
        """Me, everyone who reports to me (recursively) and members of teams I lead or am anchored to."""
        key = anchor_teams
        cache = self.__dict__.setdefault("_team_cache", {})
        if key not in cache:
            from apps.accounts.models import User

            ids = {self.user.pk} | self.user.team_ids()
            teams = self.led_team_ids | set(anchor_teams)
            if teams:
                ids |= set(User.objects.filter(team_id__in=teams).values_list("pk", flat=True))
            cache[key] = ids
        return cache[key]

    # ------------------------------------------------------------------ record level
    def _q(self, spec: ScopeSpec, code: str, action: str, model=None) -> Q | None:
        """``None`` means unrestricted; otherwise a Q selecting the records in scope."""
        if self.superuser:
            return None
        if not self.active:
            return NOTHING
        user = self.user
        parts: list[Q] = []
        owners = spec.owner_fields(action)

        def own_q() -> list[Q]:
            return [Q(pk=user.pk) if f == "pk" else Q(**{f: user.pk}) for f in owners]

        for g in self.grants.get(code, ()):
            if g.level >= ALL:
                if spec.organisation and getattr(user, "organisation_id", None):
                    parts.append(Q(**{spec.organisation: user.organisation_id}))
                    continue
                return None
            parts += own_q()
            if g.level >= TEAM:
                team_users = self.team_user_ids(frozenset(g.teams))
                parts += [Q(pk__in=team_users) if f == "pk" else Q(**{f"{f}__in": team_users}) for f in owners]
                if spec.team and (self.led_team_ids or g.teams):
                    parts.append(Q(**{f"{spec.team}__in": self.led_team_ids | g.teams}))
            if g.level >= BUSINESS_UNIT and spec.business_unit and g.business_units:
                parts.append(Q(**{f"{spec.business_unit}__in": g.business_units}))
                if action == "view":
                    parts += [Q(**{f"{f}__in": g.business_units}) for f in spec.view_business_units]
            if g.level >= DEPARTMENT and spec.department and g.departments:
                parts.append(Q(**{f"{spec.department}__in": g.departments}))
                if action == "view":
                    parts += [Q(**{f"{f}__in": g.departments}) for f in spec.view_departments]

        if action in getattr(spec, "self_actions", ()) or action in _SELF_SERVICE.get(spec.module, ()):
            parts += own_q()

        if model is not None and action in ("view", "edit"):
            shared = self._shared_ids(model, action)
            if shared is not None:
                parts.append(Q(pk__in=shared))

        if not parts:
            return NOTHING
        q = parts[0]
        for p in parts[1:]:
            q |= p
        return q

    def _shared_ids(self, model, action: str):
        from .models import RecordShare

        ct = ContentType.objects.get_for_model(model)
        target = Q(user=self.user)
        if self.my_team_ids:
            target |= Q(team_id__in=self.my_team_ids)
        if getattr(self.user, "department_id", None):
            target |= Q(department_id=self.user.department_id)
        qs = RecordShare.objects.active().filter(target, content_type=ct)
        if action == "edit":
            qs = qs.filter(access=RecordShare.Access.EDIT)
        return qs.values("object_id")

    def q_for(self, model, action: str = "view") -> Q | None:
        spec = spec_for(model)
        return self._q(spec, f"{spec.module}.{action}", action, model)

    def filter(self, qs, action: str = "view"):
        q = self.q_for(qs.model, action)
        if q is None:
            return qs
        # A pk subquery keeps the outer queryset free of join duplicates (members, shares…).
        return qs.filter(pk__in=qs.model._default_manager.filter(q).values("pk"))

    def can(self, action: str, obj) -> bool:
        q = self.q_for(type(obj), action)
        if q is None:
            return True
        return type(obj)._default_manager.filter(q, pk=obj.pk).exists()

    def users_q(self, code: str) -> Q | None:
        """People covered by a grant, e.g. ``users_q("attendance.view")``. ``None`` = everyone."""
        module, _, action = code.partition(".")
        return self._q(ScopeSpec(module=module, **USER_SUBJECT), code, action)

    def covers_user(self, code: str, other) -> bool:
        from apps.accounts.models import User

        q = self.users_q(code)
        return q is None or User.objects.filter(q, pk=other.pk).exists()

    # ------------------------------------------------------------------ fields
    def can_view_field(self, key: str, subject_user_id: int | None = None) -> bool:
        if self.superuser:
            return True
        if subject_user_id is not None and subject_user_id == getattr(self.user, "pk", None) \
                and _FIELD_INFO.get(key, False):
            return True
        return self.fields.get(key, (False, False))[0]

    def can_edit_field(self, key: str) -> bool:
        return self.superuser or self.fields.get(key, (False, False))[1]

    # ------------------------------------------------------------------ escalation guard
    def _within(self, code: str, scope: int) -> bool:
        if self.level(code) >= scope:
            return True
        # Own-scope access to ordinary modules gives no power over anyone else's records.
        return scope <= OWN and code.split(".", 1)[0] not in ADMIN_MODULES

    def can_grant_role(self, role) -> bool:
        """True when every grant in ``role`` is within what this user already holds."""
        if self.superuser:
            return True
        for code, scope in role.grants.values_list("permission__code", "scope"):
            if not self._within(code, scope):
                return False
        for key, view, edit in role.field_grants.values_list("field__key", "can_view", "can_edit"):
            mine = self.fields.get(key, (False, False))
            if (view and not mine[0]) or (edit and not mine[1]):
                return False
        return True

    def covers(self, other: "Access") -> bool:
        """True when ``other``'s administrative access (people, roles, settings, audit, …) is within ours.
        Used before changing someone's account, so nobody can take over a more powerful account."""
        if self.superuser:
            return True
        if other.superuser:
            return False
        return all(self.level(code) >= other.level(code)
                   for code in other.grants if code.split(".", 1)[0] in ADMIN_MODULES)


# Modules whose permissions administer the system itself.
ADMIN_MODULES = {"rbac", "settings", "audit", "org", "people", "integrations", "automation"}


# Modules whose records describe the user themselves: everyone may always view their own.
_SELF_SERVICE: dict[str, tuple[str, ...]] = {"attendance": ("view",), "leave": ("view",), "timesheets": ("view",)}
_FIELD_INFO = {f.key: f.self_visible for f in registry.FIELDS}


def access_for(user) -> Access:
    cached = getattr(user, "_rbac_access", None)
    if cached is not None:
        return cached
    acc = Access(user)
    try:
        user._rbac_access = acc
    except AttributeError:  # AnonymousUser and similar
        pass
    return acc


def invalidate(user) -> None:
    if user is not None and hasattr(user, "_rbac_access"):
        del user._rbac_access


def can(user, code: str, min_scope: int = OWN) -> bool:
    return access_for(user).has(code, min_scope)
