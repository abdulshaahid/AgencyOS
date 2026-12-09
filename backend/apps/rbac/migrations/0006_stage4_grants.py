"""Stage 4: give seeded roles their default grants on HR, payroll and finance — HR executives prepare payroll,
department heads see their department's accounts and HR records, team leaders their team's HR records (the
salary, bank and ID fields stay behind their field permissions)."""

from django.db import migrations

STAGE4 = {"hr", "payroll", "finance"}


def forwards(apps, schema_editor):
    from apps.rbac import seeds

    Permission = apps.get_model("rbac", "Permission")
    Role = apps.get_model("rbac", "Role")
    RolePermission = apps.get_model("rbac", "RolePermission")
    FieldPolicy = apps.get_model("rbac", "FieldPolicy")
    FieldPermission = apps.get_model("rbac", "FieldPermission")
    seeds.sync(Permission, FieldPolicy, Role, RolePermission, FieldPermission)
    seeds.backfill(Permission, Role, RolePermission, STAGE4)


class Migration(migrations.Migration):
    dependencies = [("rbac", "0005_stage3_grants")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
