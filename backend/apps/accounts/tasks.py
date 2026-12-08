from datetime import timedelta

from celery import shared_task
from django.utils import timezone


@shared_task
def prune_security_events(days: int = 365):
    """Keep a year of login history and drop long-dead session rows."""
    from .models import LoginEvent, UserSession

    cutoff = timezone.now() - timedelta(days=days)
    LoginEvent.objects.filter(created_at__lt=cutoff).delete()
    UserSession.objects.filter(revoked_at__lt=timezone.now() - timedelta(days=90)).delete()
