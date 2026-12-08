import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """Point Project.department at orgs.Department (same table, so state only)."""

    dependencies = [
        ("projects", "0001_initial"),
        ("orgs", "0001_initial"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="project", name="department",
                    field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                            related_name="projects", to="orgs.department"),
                ),
            ],
            database_operations=[],
        ),
    ]
