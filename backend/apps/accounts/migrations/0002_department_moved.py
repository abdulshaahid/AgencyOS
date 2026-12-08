import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """Department now lives in the orgs app (same table, so state only)."""

    dependencies = [
        ("accounts", "0001_initial"),
        ("orgs", "0001_initial"),
        ("projects", "0002_department_moved"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="user", name="department",
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                            related_name="members", to="orgs.department"),
                ),
                migrations.DeleteModel(name="Department"),
            ],
            database_operations=[],
        ),
    ]
