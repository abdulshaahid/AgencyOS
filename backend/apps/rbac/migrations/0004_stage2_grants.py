"""Stage 2: sync the catalogue (quotations & contracts, support tickets) and give seeded roles their default
grants on them; finance roles gain read access to projects, and department heads may edit project revenue."""

from django.db import migrations

STAGE2 = {"sales", "support", "projects"}


def forwards(apps, schema_editor):
    from apps.rbac import seeds

    Permission = apps.get_model("rbac", "Permission")
    Role = apps.get_model("rbac", "Role")
    RolePermission = apps.get_model("rbac", "RolePermission")
    FieldPolicy = apps.get_model("rbac", "FieldPolicy")
    FieldPermission = apps.get_model("rbac", "FieldPermission")
    seeds.sync(Permission, FieldPolicy, Role, RolePermission, FieldPermission)
    seeds.backfill(Permission, Role, RolePermission, STAGE2)
    field = FieldPolicy.objects.filter(key="projects.revenue").first()
    role = Role.objects.filter(code="department_head").first()
    if field and role:
        fp, _ = FieldPermission.objects.get_or_create(role=role, field=field,
                                                      defaults={"can_view": True, "can_edit": True})
        if not fp.can_edit:
            FieldPermission.objects.filter(pk=fp.pk).update(can_view=True, can_edit=True)


class Migration(migrations.Migration):
    dependencies = [("rbac", "0003_stage1_grants")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
