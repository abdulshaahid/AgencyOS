"""Seed the permission catalogue and the SRS roles, then give every existing user the roles that match
their old Agency OS role (ADMIN/HR/MANAGER/EMPLOYEE). The old column is dropped in accounts 0004."""

from django.db import migrations


def forwards(apps, schema_editor):
    from apps.rbac import registry, seeds

    Permission = apps.get_model("rbac", "Permission")
    FieldPolicy = apps.get_model("rbac", "FieldPolicy")
    Role = apps.get_model("rbac", "Role")
    RolePermission = apps.get_model("rbac", "RolePermission")
    FieldPermission = apps.get_model("rbac", "FieldPermission")
    UserRole = apps.get_model("rbac", "UserRole")
    User = apps.get_model("accounts", "User")

    seeds.sync(Permission, FieldPolicy, Role, RolePermission, FieldPermission)
    roles = {r.code: r for r in Role.objects.all()}
    for user in User.objects.all():
        for code in registry.LEGACY_ROLE_MAP.get(user.role, ("employee",)):
            UserRole.objects.get_or_create(user=user, role=roles[code], department=None, business_unit=None, team=None)


def backwards(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    UserRole = apps.get_model("rbac", "UserRole")
    order = [("administrator", "ADMIN"), ("hr_executive", "HR"), ("project_manager", "MANAGER"),
             ("team_leader", "MANAGER")]
    for user in User.objects.all():
        codes = set(UserRole.objects.filter(user=user).values_list("role__code", flat=True))
        legacy = next((legacy for code, legacy in order if code in codes), "EMPLOYEE")
        User.objects.filter(pk=user.pk).update(role=legacy)


class Migration(migrations.Migration):
    dependencies = [
        ("rbac", "0001_initial"),
        ("accounts", "0003_security_and_placement"),
    ]

    operations = [migrations.RunPython(forwards, backwards)]
