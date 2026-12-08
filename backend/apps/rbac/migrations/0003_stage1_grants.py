"""Stage 1: sync the catalogue (new Business Unit Head role) and give seeded roles the widened default grants on
CRM, academy, approvals and targets modules."""

from django.db import migrations

STAGE1 = {"leads", "pipelines", "contacts", "activities", "marketing", "academy", "approvals", "automation", "kpi",
          "dashboards"}


def forwards(apps, schema_editor):
    from apps.rbac import seeds

    Permission = apps.get_model("rbac", "Permission")
    Role = apps.get_model("rbac", "Role")
    RolePermission = apps.get_model("rbac", "RolePermission")
    seeds.sync(Permission, apps.get_model("rbac", "FieldPolicy"), Role, RolePermission,
               apps.get_model("rbac", "FieldPermission"))
    seeds.backfill(Permission, Role, RolePermission, STAGE1)


class Migration(migrations.Migration):
    dependencies = [("rbac", "0002_seed_and_migrate_legacy_roles")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
