from celery import shared_task
from django.utils import timezone


@shared_task
def expire_access_grants():
    """Expired shares and department access are already ignored by the engine; this removes the rows."""
    from apps.core.services import log_activity

    from .models import RecordShare, UserDepartmentAccess

    now = timezone.now()
    for grant in UserDepartmentAccess.objects.filter(expires_at__lte=now).select_related("user", "department"):
        log_activity(None, "access.expired", grant.user, label=f"{grant.user.full_name} · {grant.department.name}")
        grant.delete()
    RecordShare.objects.filter(expires_at__lte=now).delete()
