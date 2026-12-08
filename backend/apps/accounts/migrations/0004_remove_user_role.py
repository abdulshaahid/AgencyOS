from django.db import migrations, models


class Migration(migrations.Migration):
    """Roles now live in rbac.UserRole (copied by rbac 0002)."""

    dependencies = [
        ("accounts", "0003_security_and_placement"),
        ("rbac", "0002_seed_and_migrate_legacy_roles"),
    ]

    operations = [
        migrations.RemoveField(model_name="user", name="role"),
    ]
