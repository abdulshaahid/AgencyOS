"""Seed the default SLA policies (editable in Settings → Support)."""

from django.db import migrations

H = 60
DAY = 9 * H  # one working day (09:30–18:30)

POLICIES = [
    ("Standard support", "Business hours. The default for every ticket without a contract policy.", True, True, {
        "CRITICAL": {"response": 1 * H, "resolution": 8 * H},
        "HIGH": {"response": 4 * H, "resolution": 2 * DAY},
        "MEDIUM": {"response": 1 * DAY, "resolution": 5 * DAY},
        "LOW": {"response": 2 * DAY, "resolution": 10 * DAY},
    }),
    ("Premium AMC (24×7 critical)", "Round-the-clock clocks for clients on a premium maintenance contract.", False,
     False, {
         "CRITICAL": {"response": 30, "resolution": 4 * H},
         "HIGH": {"response": 2 * H, "resolution": 12 * H},
         "MEDIUM": {"response": 8 * H, "resolution": 48 * H},
         "LOW": {"response": 24 * H, "resolution": 120 * H},
     }),
]


def forwards(apps, schema_editor):
    SlaPolicy = apps.get_model("support", "SlaPolicy")
    for name, description, is_default, working, targets in POLICIES:
        SlaPolicy.objects.get_or_create(name=name, department=None, defaults=dict(
            description=description, is_default=is_default, working_hours_only=working, targets=targets))


class Migration(migrations.Migration):
    dependencies = [("support", "0001_initial")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
