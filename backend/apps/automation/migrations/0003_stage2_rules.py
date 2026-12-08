"""Stage 2 rules (support tickets, deliverables, milestones, project payments). The academy payment rule gains a
condition so it only fires for fee instalments, unless an administrator has already given it conditions."""

from django.db import migrations

STAGE2_TRIGGERS = {"ticket.created", "ticket.sla_breached", "deliverable.client_decision", "milestone.overdue"}
PROJECT_PAYMENT_RULE = "Project payment overdue: tell accounts and the project manager"


def forwards(apps, schema_editor):
    from apps.automation.rules import SEED_RULES

    Rule = apps.get_model("automation", "AutomationRule")
    fee_rule = Rule.objects.filter(name="Payment overdue: tell accounts staff", is_system=True).first()
    if fee_rule is not None and not fee_rule.conditions:
        fee_rule.conditions = [{"field": "feeinstallment.pk", "op": "not_empty"}]
        fee_rule.save(update_fields=["conditions"])
    for i, r in enumerate(SEED_RULES):
        if r["trigger"] in STAGE2_TRIGGERS or r["name"] == PROJECT_PAYMENT_RULE:
            Rule.objects.get_or_create(name=r["name"], is_system=True, defaults=dict(
                trigger=r["trigger"], conditions=r.get("conditions", []), actions=r["actions"],
                params=r.get("params", {}), position=i))


class Migration(migrations.Migration):
    dependencies = [("automation", "0002_seed_rules")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
