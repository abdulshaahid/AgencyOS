"""Stage 3: sync the catalogue (education admissions joins recruitment) and give seeded roles their default
grants and field permissions on recruitment and admissions. Recruiters and counsellors may now record ID
documents and candidate/student charges; department heads see and edit them for their own divisions."""

from django.db import migrations

STAGE3 = {"recruitment", "admissions"}
FIELDS = ("recruitment.fees", "recruitment.id_documents", "admissions.fees", "admissions.id_documents")


def forwards(apps, schema_editor):
    from apps.rbac import registry, seeds

    Permission = apps.get_model("rbac", "Permission")
    Role = apps.get_model("rbac", "Role")
    RolePermission = apps.get_model("rbac", "RolePermission")
    FieldPolicy = apps.get_model("rbac", "FieldPolicy")
    FieldPermission = apps.get_model("rbac", "FieldPermission")
    seeds.sync(Permission, FieldPolicy, Role, RolePermission, FieldPermission)
    seeds.backfill(Permission, Role, RolePermission, STAGE3)
    policies = {f.key: f for f in FieldPolicy.objects.filter(key__in=FIELDS)}
    for seed in registry.ROLE_SEEDS:
        role = Role.objects.filter(code=seed.code).first()
        if role is None:
            continue
        for key, mode in registry.expand_fields(seed).items():
            if key not in policies:
                continue
            fp, created = FieldPermission.objects.get_or_create(
                role=role, field=policies[key], defaults={"can_view": True, "can_edit": mode == "edit"})
            if not created and mode == "edit" and not fp.can_edit:
                FieldPermission.objects.filter(pk=fp.pk).update(can_view=True, can_edit=True)


class Migration(migrations.Migration):
    dependencies = [("rbac", "0004_stage2_grants")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
