from django.db import migrations


def forwards(apps, schema_editor):
    from apps.automation.rules import SEED_RULES

    Rule = apps.get_model("automation", "AutomationRule")
    for i, r in enumerate(SEED_RULES):
        Rule.objects.get_or_create(name=r["name"], is_system=True, defaults=dict(
            trigger=r["trigger"], conditions=r.get("conditions", []), actions=r["actions"],
            params=r.get("params", {}), position=i))


class Migration(migrations.Migration):
    dependencies = [("automation", "0001_initial")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
