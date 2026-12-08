from decimal import Decimal

from django.db import migrations


def forwards(apps, schema_editor):
    from apps.approvals.policies import DEFAULT_POLICIES

    Policy = apps.get_model("approvals", "ApprovalPolicy")
    Step = apps.get_model("approvals", "ApprovalStep")
    Role = apps.get_model("rbac", "Role")
    for i, (kind, name, lo, hi, steps) in enumerate(DEFAULT_POLICIES):
        if Policy.objects.filter(kind=kind, name=name).exists():
            continue
        p = Policy.objects.create(kind=kind, name=name, min_amount=Decimal(str(lo)),
                                  max_amount=None if hi is None else Decimal(str(hi)), position=i)
        for level, s in enumerate(steps, start=1):
            if s.startswith("role:"):
                Step.objects.create(policy=p, level=level, approver_type="ROLE",
                                    role=Role.objects.get(code=s[5:]), role_in_department=False)
            else:
                Step.objects.create(policy=p, level=level, approver_type=s)


class Migration(migrations.Migration):
    dependencies = [("approvals", "0001_initial"), ("rbac", "0003_stage1_grants")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
