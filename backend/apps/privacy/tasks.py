from celery import shared_task


@shared_task
def apply_retention():
    """Daily: apply every active retention policy."""
    from .retention import run

    return run()


@shared_task
def remind_overdue_requests():
    """Daily: tell the people handling privacy when a request is close to or past its due date."""
    from datetime import timedelta

    from django.utils import timezone

    from apps.accounts.models import User
    from apps.core.services import notify
    from apps.rbac.engine import access_for

    from .models import DataRequest

    soon = timezone.localdate() + timedelta(days=3)
    late = DataRequest.objects.filter(status__in=["OPEN", "IN_PROGRESS"], due_on__lte=soon)
    if not late.exists():
        return 0
    staff = [u for u in User.objects.filter(is_active=True) if access_for(u).has("privacy.edit")]
    n = 0
    for r in late:
        n += notify([r.assigned_to] if r.assigned_to else staff, kind="SYSTEM",
                    title=f"Privacy request {r.number} is due {r.due_on:%d %b}",
                    body=f"{r.get_kind_display()} from {r.requester_name}", link=f"/privacy?request={r.pk}")
    return n
