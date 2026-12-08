"""Organisation structure. ``Department`` moves here from ``accounts`` without copying data: the model is
recreated in this app's *state* over the existing table, which is then renamed."""

import django.db.models.deletion
from django.conf import settings
from django.contrib.postgres.operations import TrigramExtension
from django.db import migrations, models


def create_default_org(apps, schema_editor):
    Organisation = apps.get_model("orgs", "Organisation")
    Department = apps.get_model("orgs", "Department")
    org = Organisation.objects.order_by("pk").first() or Organisation.objects.create(
        name="FyndBiz Global", code="FBG", legal_name="FyndBiz Global")
    Department.objects.filter(organisation__isnull=True).update(organisation=org)


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("accounts", "0001_initial"),
        # Every migration that creates a foreign key to accounts.Department must run before the table is renamed.
        ("projects", "0001_initial"),
    ]

    operations = [
        TrigramExtension(),
        migrations.CreateModel(
            name="Organisation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=160)),
                ("code", models.CharField(max_length=12, unique=True)),
                ("legal_name", models.CharField(blank=True, max_length=200)),
                ("gstin", models.CharField(blank=True, max_length=15, verbose_name="GSTIN")),
                ("state_code", models.CharField(blank=True, help_text="GST state code of the registered office", max_length=2)),
                ("timezone", models.CharField(default="Asia/Kolkata", max_length=64)),
                ("currency", models.CharField(default="INR", max_length=3)),
                ("fy_start_month", models.PositiveSmallIntegerField(default=4, help_text="Financial year start month (April = 4)")),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.CreateModel(
                    name="Department",
                    fields=[
                        ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                        ("name", models.CharField(max_length=120, unique=True)),
                        ("code", models.CharField(max_length=12, unique=True)),
                        ("description", models.TextField(blank=True)),
                        ("is_active", models.BooleanField(default=True)),
                        ("created_at", models.DateTimeField(auto_now_add=True)),
                        ("updated_at", models.DateTimeField(auto_now=True)),
                        ("head", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                   related_name="headed_departments", to=settings.AUTH_USER_MODEL)),
                    ],
                    options={"ordering": ["name"], "db_table": "accounts_department"},
                ),
            ],
            database_operations=[],
        ),
        migrations.AlterModelTable(name="department", table=None),
        migrations.AddField(
            model_name="department", name="organisation",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name="departments", to="orgs.organisation"),
        ),
        migrations.AddField(model_name="department", name="kind", field=models.CharField(
            choices=[("OPERATING", "Operating division"), ("CENTRAL", "Central function")], default="OPERATING", max_length=10)),
        migrations.AddField(model_name="department", name="settings", field=models.JSONField(
            blank=True, default=dict, help_text="Per-department rules (SLA minutes, …)")),
        migrations.AddField(model_name="department", name="position", field=models.PositiveSmallIntegerField(default=0)),
        migrations.AlterModelOptions(name="department", options={"ordering": ["position", "name"]}),
        migrations.RunPython(create_default_org, migrations.RunPython.noop),
    ]
