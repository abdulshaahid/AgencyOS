"""Cross-cutting helpers: audit logging and notifications."""

import logging
from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal

from . import context
from .models import ActivityLog, Notification

# Never copied into audit diffs.
_SECRET_FIELDS = {"password", "secret", "token", "key_hash", "code_hash"}


def _plain(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (list, dict, str, int, float, bool)) or value is None:
        return value
    return str(value)


def snapshot(instance) -> dict:
    """Concrete field values of a model instance, for audit diffs."""
    out = {}
    for f in instance._meta.concrete_fields:
        if f.name in _SECRET_FIELDS or f.name in ("updated_at", "version"):
            continue
        out[f.attname] = _plain(getattr(instance, f.attname))
    return out


def diff_instance(before: dict, after_instance) -> dict:
    after = snapshot(after_instance)
    return {k: [before.get(k), v] for k, v in after.items() if before.get(k) != v}


def log_activity(actor, verb: str, target, *, project=None, label: str | None = None, changes: dict | None = None,
                 **meta) -> ActivityLog:
    ctx = context.current()
    dept = getattr(target, "department_id", None)
    if dept is None and project is not None:
        dept = getattr(project, "department_id", None)
    return ActivityLog.objects.create(
        actor=actor if getattr(actor, "pk", None) else None,
        verb=verb,
        target_type=target.__class__.__name__.lower(),
        target_id=target.pk,
        target_label=(label or str(target))[:255],
        project=project,
        department_id=dept,
        meta={k: _plain(v) if not isinstance(v, (dict, list)) else v for k, v in meta.items()},
        changes=changes or {},
        ip=ctx.ip if ctx else None,
        user_agent=ctx.user_agent if ctx else "",
        request_id=ctx.request_id if ctx else "",
    )


def notify(recipients, *, kind: str, title: str, body: str = "", link: str = "", actor=None,
           force_in_app: bool = False) -> int:
    """Notify one or many users, skipping the actor and duplicates and honouring each person's preferences
    (in-app and/or email). ``force_in_app`` is for security notices that can't be switched off."""
    from django.db import transaction

    from .models import NotificationPreference

    if recipients is None:
        return 0
    if not isinstance(recipients, Iterable):
        recipients = [recipients]
    seen: dict[int, object] = {}
    for user in recipients:
        if user is None or not user.is_active or user.pk in seen:
            continue
        if actor is not None and user.pk == actor.pk:
            continue
        seen[user.pk] = user
    if not seen:
        return 0
    prefs = {p.user_id: p for p in NotificationPreference.objects.filter(user_id__in=seen, kind=kind)}
    rows, emails = [], []
    for pk, user in seen.items():
        pref = prefs.get(pk)
        if pref is None or pref.in_app or force_in_app:
            rows.append(Notification(recipient=user, actor=actor, kind=kind, title=title[:200], body=body, link=link))
        if pref is not None and pref.email and user.email:
            emails.append(pk)
    Notification.objects.bulk_create(rows)
    if emails:
        from .tasks import send_notification_email

        def queue():
            # The in-app notification is already saved; a broker outage must not fail the request that caused it.
            try:
                for pk in emails:
                    send_notification_email.delay(pk, title[:200], body, link)
            except Exception as e:  # noqa: BLE001 - any broker failure is logged, never raised
                logging.getLogger(__name__).warning("Couldn't queue %d notification email(s): %s", len(emails), e)

        transaction.on_commit(queue)
    return len(rows)
