"""Cross-cutting helpers: audit logging and notifications."""

from collections.abc import Iterable

from .models import ActivityLog, Notification


def log_activity(actor, verb: str, target, *, project=None, label: str | None = None, **meta) -> ActivityLog:
    return ActivityLog.objects.create(
        actor=actor if getattr(actor, "pk", None) else None,
        verb=verb,
        target_type=target.__class__.__name__.lower(),
        target_id=target.pk,
        target_label=(label or str(target))[:255],
        project=project,
        meta=meta,
    )


def notify(recipients, *, kind: str, title: str, body: str = "", link: str = "", actor=None) -> int:
    """Create notifications for one or many users, skipping the actor and duplicates."""
    if recipients is None:
        return 0
    if not isinstance(recipients, Iterable):
        recipients = [recipients]
    seen: set[int] = set()
    rows = []
    for user in recipients:
        if user is None or not user.is_active or user.pk in seen:
            continue
        if actor is not None and user.pk == actor.pk:
            continue
        seen.add(user.pk)
        rows.append(Notification(recipient=user, actor=actor, kind=kind, title=title[:200], body=body, link=link))
    Notification.objects.bulk_create(rows)
    return len(rows)
