"""Follow-up completion and lead conversion compare like with like (Stage 6 audit).

Follow-ups are any scheduled activity, measured on those that fell due in the period; conversion divides leads won by
leads qualified *of the same leads created in the period*. Standard KPIs are only changed if nobody edited them."""
from django.db import migrations

OLD_FORMULA, NEW_FORMULA = "leads_converted / leads_qualified * 100", "leads_won_cohort / leads_qualified * 100"


def forwards(apps, schema_editor):
    K = apps.get_model("kpi", "KPIDefinition")
    K.objects.filter(key="follow_ups_completed", is_system=True, date_field="completed_at").update(
        date_field="due_at", filters={}, flags=["due_by_now", "done"])
    K.objects.filter(key="follow_ups_due", is_system=True, filters={"kind": "FOLLOW_UP"}).update(filters={})
    if K.objects.filter(key="lead_conversion_rate").exists() and not K.objects.filter(key="leads_won_cohort").exists():
        K.objects.create(key="leads_won_cohort", name="Leads won (of those created)", unit="COUNT", kind="METRIC",
                         source="leads", aggregation="distinct", field="contact", date_field="created_at",
                         filters={"status": "WON"}, flags=[], on_scorecard=False, is_system=True, position=120)
    K.objects.filter(kind="FORMULA", is_system=True, formula=OLD_FORMULA).update(formula=NEW_FORMULA)


def backwards(apps, schema_editor):
    K = apps.get_model("kpi", "KPIDefinition")
    K.objects.filter(kind="FORMULA", is_system=True, formula=NEW_FORMULA).update(formula=OLD_FORMULA)


class Migration(migrations.Migration):
    dependencies = [("kpi", "0001_initial")]
    operations = [migrations.RunPython(forwards, backwards)]
