"""Sync the registry into the database.

Runs from the rbac data migration (with historical models) and after every ``migrate`` (``post_migrate``).
Seeded roles get default grants only when the role is first created or a permission is new, so changes made by
administrators survive upgrades.
"""

from . import registry


def sync(Permission, FieldPolicy, Role, RolePermission, FieldPermission) -> dict:
    perms = {p.code: p for p in Permission.objects.all()}
    new_perms: set[str] = set()
    for module in registry.MODULES:
        for action in module.actions:
            code = f"{module.key}.{action}"
            if code not in perms:
                perms[code] = Permission.objects.create(code=code, module=module.key, action=action,
                                                        is_scoped=action not in registry.UNSCOPED_ACTIONS)
                new_perms.add(code)

    fields = {f.key: f for f in FieldPolicy.objects.all()}
    new_fields: set[str] = set()
    for f in registry.FIELDS:
        if f.key not in fields:
            fields[f.key] = FieldPolicy.objects.create(key=f.key, label=f.label, category=f.category,
                                                       self_visible=f.self_visible)
            new_fields.add(f.key)
        else:
            FieldPolicy.objects.filter(pk=fields[f.key].pk).update(label=f.label, category=f.category,
                                                                   self_visible=f.self_visible)

    created_roles = []
    for seed in registry.ROLE_SEEDS:
        role, created = Role.objects.get_or_create(code=seed.code, defaults=dict(
            name=seed.name, description=seed.description, level=seed.level, is_system=True,
            is_privileged=seed.privileged))
        if created:
            created_roles.append(seed.code)
        for code, scope in registry.expand_grants(seed).items():
            if created or code in new_perms:
                RolePermission.objects.get_or_create(role=role, permission=perms[code], defaults={"scope": scope})
        for key, mode in registry.expand_fields(seed).items():
            if created or key in new_fields:
                FieldPermission.objects.get_or_create(role=role, field=fields[key],
                                                      defaults={"can_view": True, "can_edit": mode == "edit"})
    return {"permissions": sorted(new_perms), "fields": sorted(new_fields), "roles": created_roles}


def sync_current() -> dict:
    from .models import FieldPermission, FieldPolicy, Permission, Role, RolePermission

    return sync(Permission, FieldPolicy, Role, RolePermission, FieldPermission)


def backfill(Permission, Role, RolePermission, modules: set[str]) -> int:
    """Give seeded roles any default grant on ``modules`` they lack (used when a stage widens defaults)."""
    perms = {p.code: p for p in Permission.objects.all()}
    n = 0
    for seed in registry.ROLE_SEEDS:
        role = Role.objects.filter(code=seed.code).first()
        if role is None:
            continue
        for code, scope in registry.expand_grants(seed).items():
            if code.split(".", 1)[0] in modules and code in perms:
                _, created = RolePermission.objects.get_or_create(role=role, permission=perms[code],
                                                                  defaults={"scope": scope})
                n += created
    return n
