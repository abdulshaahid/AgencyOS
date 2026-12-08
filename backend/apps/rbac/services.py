"""Role assignment, access grants and record sharing — with the escalation guard applied."""

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.core.services import log_activity

from . import registry
from .engine import Access, access_for, invalidate
from .models import Role, RolePermission, UserRole


def roles_for_legacy(code: str) -> list[Role]:
    codes = registry.LEGACY_ROLE_MAP.get(code, ())
    return list(Role.objects.filter(code__in=codes))


def assign_legacy_role(user, legacy: str) -> None:
    for role in roles_for_legacy(legacy):
        UserRole.objects.get_or_create(user=user, role=role, department=None, business_unit=None, team=None)
    invalidate(user)


def ensure_can_manage_user(actor, target) -> None:
    """Actors can only edit people whose access is within their own (stops HR editing admins)."""
    if actor.pk == target.pk:
        return
    if not access_for(actor).covers(Access(target)):
        raise PermissionDenied("This person has access you don't have, so you can't change their account.")


@transaction.atomic
def set_user_roles(actor, user, assignments: list[dict]) -> list[UserRole]:
    """Replace ``user``'s roles. Each assignment: {role, department?, business_unit?, team?}."""
    if actor.pk == user.pk and not actor.is_superuser:
        raise PermissionDenied("You can't change your own roles.")
    ensure_can_manage_user(actor, user)
    acc = access_for(actor)
    current = {(a.role_id, a.department_id, a.business_unit_id, a.team_id): a for a in user.role_assignments.all()}
    wanted = {}
    for item in assignments:
        role = item["role"]
        if not role.is_active:
            raise ValidationError({"roles": f"{role.name} is archived."})
        bu, dept, team = item.get("business_unit"), item.get("department"), item.get("team")
        if bu and dept and bu.department_id != dept.pk:
            raise ValidationError({"roles": f"{bu.name} is not part of {dept.name}."})
        wanted[(role.pk, getattr(dept, "pk", None), getattr(bu, "pk", None), getattr(team, "pk", None))] = item
    if not wanted:
        raise ValidationError({"roles": "Everyone needs at least one role."})
    for key, item in wanted.items():
        if key not in current and not acc.can_grant_role(item["role"]):
            raise PermissionDenied(f"You can't grant {item['role'].name}: it includes access you don't have.")
    for key, a in current.items():
        if key not in wanted:
            if not acc.can_grant_role(a.role):
                raise PermissionDenied(f"You can't remove {a.role.name}: it includes access you don't have.")
            a.delete()
    for key, item in wanted.items():
        if key not in current:
            UserRole.objects.create(user=user, role=item["role"], department=item.get("department"),
                                    business_unit=item.get("business_unit"), team=item.get("team"), granted_by=actor)
    invalidate(user)
    log_activity(actor, "user.roles_changed", user, label=user.full_name,
                 roles=sorted(i["role"].code for i in wanted.values()))
    return list(user.role_assignments.select_related("role", "department", "business_unit", "team"))


@transaction.atomic
def save_role_grants(actor, role: Role, grants: dict[str, str | None], fields: dict[str, str | None]) -> Role:
    """Replace a role's grants. ``grants``: code → scope name (None removes); ``fields``: key → view/edit/None."""
    from .models import FieldPermission, FieldPolicy, Permission

    acc = access_for(actor)
    if role.assignments.filter(user=actor).exists() and not actor.is_superuser:
        raise PermissionDenied("You can't edit a role you hold.")
    perms = {p.code: p for p in Permission.objects.filter(code__in=grants.keys())}
    unknown = set(grants) - set(perms)
    if unknown:
        raise ValidationError({"grants": f"Unknown permissions: {', '.join(sorted(unknown))}"})
    before = dict(role.grants.values_list("permission__code", "scope"))
    for code, scope_name in grants.items():
        perm = perms[code]
        if scope_name in (None, "", "none"):
            RolePermission.objects.filter(role=role, permission=perm).delete()
            continue
        if scope_name not in registry.SCOPE_BY_NAME:
            raise ValidationError({"grants": f"Unknown scope '{scope_name}'."})
        scope = registry.SCOPE_BY_NAME[scope_name] if perm.is_scoped else registry.ALL
        if not acc._within(code, scope):
            raise PermissionDenied(f"You can't grant {code} beyond your own access.")
        RolePermission.objects.update_or_create(role=role, permission=perm, defaults={"scope": scope})
    policies = {f.key: f for f in FieldPolicy.objects.filter(key__in=fields.keys())}
    for key, mode in fields.items():
        if key not in policies:
            raise ValidationError({"fields": f"Unknown field {key}."})
        if mode in (None, "", "none"):
            FieldPermission.objects.filter(role=role, field=policies[key]).delete()
            continue
        if (mode == "edit" and not acc.can_edit_field(key)) or not acc.can_view_field(key):
            raise PermissionDenied(f"You can't grant access to {key} beyond your own.")
        FieldPermission.objects.update_or_create(role=role, field=policies[key],
                                                 defaults={"can_view": True, "can_edit": mode == "edit"})
    after = dict(role.grants.values_list("permission__code", "scope"))
    changes = {c: [registry.SCOPES.get(before.get(c)), registry.SCOPES.get(after.get(c))]
               for c in set(before) | set(after) if before.get(c) != after.get(c)}
    log_activity(actor, "role.permissions_changed", role, label=role.name, changes=changes,
                 fields=sorted(fields))
    return role


def share_record(actor, obj, *, access: str, user=None, team=None, department=None, expires_at=None, reason=""):
    from .models import RecordShare

    acc = access_for(actor)
    if not acc.can("edit", obj):
        raise PermissionDenied("Only people who can edit this record can share it.")
    if sum(x is not None for x in (user, team, department)) != 1:
        raise ValidationError({"detail": "Share with exactly one person, team or department."})
    if user is not None and user.pk == actor.pk:
        raise ValidationError({"user_id": "You already have access."})
    share = RecordShare.objects.create(
        content_type=ContentType.objects.get_for_model(type(obj)), object_id=obj.pk, user=user, team=team,
        department=department, access=access, expires_at=expires_at, reason=reason[:255], shared_by=actor)
    target = user or team or department
    log_activity(actor, "record.shared", obj, label=str(obj), share_id=share.pk, access=access,
                 shared_with=f"{type(target).__name__.lower()}:{target.pk}")
    return share


def approvers_for(obj, subject, action: str = "approve", exclude=None) -> list:
    """Who should be asked to approve ``obj`` (a timesheet, leave request…) for ``subject``.

    The subject's reporting line first (the nearest manager whose grant covers the record), otherwise everyone
    with company-wide approval rights for the module.
    """

    from .engine import Access

    seen, mgr = set(), subject.manager
    while mgr is not None and mgr.pk not in seen:
        seen.add(mgr.pk)
        if mgr.is_active and mgr.pk != subject.pk and Access(mgr).can(action, obj):
            return [mgr]
        mgr = mgr.manager
    return company_wide_holders(f"{obj.scope_spec.module}.{action}", exclude_user=subject, exclude=exclude)


def company_wide_holders(code: str, exclude_user=None, exclude=None) -> list:
    """Active people holding ``code`` with company-wide scope (optionally skipping some roles)."""
    from apps.accounts.models import User

    from .registry import ALL

    qs = User.objects.filter(is_active=True, role_assignments__role__is_active=True,
                             role_assignments__role__grants__permission__code=code,
                             role_assignments__role__grants__scope=ALL).distinct()
    if exclude_user is not None:
        qs = qs.exclude(pk=exclude_user.pk)
    if exclude:
        qs = qs.exclude(role_assignments__role__code__in=exclude)
    return list(qs)
