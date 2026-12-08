"""Stage 3 rules (document expiry, visa decisions, joinings, confirmed admissions). The interview rule gets a
useful title and body unless an administrator has already changed it."""

from django.db import migrations

STAGE3_TRIGGERS = {"document.expiring", "visa.decided", "placement.joined", "admission.confirmed"}
INTERVIEW_RULE = "Interview scheduled: tell the candidate owner"


def forwards(apps, schema_editor):
    from apps.automation.rules import SEED_RULES

    Rule = apps.get_model("automation", "AutomationRule")
    for i, r in enumerate(SEED_RULES):
        if r["trigger"] in STAGE3_TRIGGERS:
            Rule.objects.get_or_create(name=r["name"], is_system=True, defaults=dict(
                trigger=r["trigger"], conditions=r.get("conditions", []), actions=r["actions"],
                params=r.get("params", {}), position=i))
        elif r["name"] == INTERVIEW_RULE:
            rule = Rule.objects.filter(name=INTERVIEW_RULE, is_system=True).first()
            if rule is not None and rule.actions == [{"type": "notify", "to": ["assignee"],
                                                      "title": "Interview scheduled"}]:
                rule.actions = r["actions"]
                rule.save(update_fields=["actions"])


class Migration(migrations.Migration):
    dependencies = [("automation", "0005_stage3_triggers")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
