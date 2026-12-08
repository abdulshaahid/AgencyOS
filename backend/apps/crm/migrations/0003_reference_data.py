from django.db import migrations


def forwards(apps, schema_editor):
    from apps.crm.templates import DEFAULT_LOST_REASONS, DEFAULT_SOURCES

    LeadSource = apps.get_model("crm", "LeadSource")
    LostReason = apps.get_model("crm", "LostReason")
    for i, (name, kind) in enumerate(DEFAULT_SOURCES):
        LeadSource.objects.get_or_create(name=name, defaults={"kind": kind, "position": i})
    for i, name in enumerate(DEFAULT_LOST_REASONS):
        LostReason.objects.get_or_create(name=name, department=None, defaults={"position": i})


class Migration(migrations.Migration):
    dependencies = [("crm", "0002_initial")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
