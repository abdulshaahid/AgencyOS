"""Run Celery beat's periodic jobs inside web requests, for hosts with no worker or scheduler process
(e.g. PythonAnywhere's free plan). Enabled with INLINE_SCHEDULER=true; with Celery beat running, leave it off.

At most once a minute, after an API request, every job in CELERY_BEAT_SCHEDULE whose schedule is due runs
synchronously. Run times live in the cache (use CACHE_DIR so every web worker shares them), and a cache lock
keeps two workers from running jobs at once. Jobs only run while the site is being used; a daily job runs on
the first request after its time.
"""

import logging

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import MiddlewareNotUsed
from django.utils import timezone

log = logging.getLogger(__name__)

CHECK_EVERY_SECONDS = 60
LOCK_SECONDS = 10 * 60
_PREFIX = "fb360:inline-scheduler"


def run_due_jobs() -> list[str]:
    """Run every due periodic job once; return the names that ran."""
    if not cache.add(f"{_PREFIX}:lock", "1", timeout=LOCK_SECONDS):
        return []  # another worker is running them
    ran: list[str] = []
    try:
        from celery.schedules import crontab, maybe_schedule

        from config.celery import app

        app.loader.import_default_modules()
        now = timezone.now()
        for name, entry in settings.CELERY_BEAT_SCHEDULE.items():
            key = f"{_PREFIX}:last:{name}"
            last = cache.get(key)
            if last is None and isinstance(entry["schedule"], crontab):
                # First sighting of a clock-time job (e.g. 09:30 reminders): wait for its next time, don't fire now.
                cache.set(key, now, timeout=None)
                continue
            due = last is None or maybe_schedule(entry["schedule"], app=app).is_due(last).is_due
            if not due:
                continue
            cache.set(key, now, timeout=None)  # recorded first, so a failing job is not retried on every request
            try:
                app.tasks[entry["task"]].apply()
                ran.append(name)
            except Exception:  # noqa: BLE001 — one failing job must not break the request or the other jobs
                log.exception("Inline scheduler: job %s failed", name)
        if ran:
            log.info("Inline scheduler ran: %s", ", ".join(ran))
    finally:
        cache.delete(f"{_PREFIX}:lock")
    return ran


class InlineSchedulerMiddleware:
    def __init__(self, get_response):
        if not getattr(settings, "INLINE_SCHEDULER", False):
            raise MiddlewareNotUsed
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith("/api/") and cache.add(f"{_PREFIX}:checked", "1", timeout=CHECK_EVERY_SECONDS):
            try:
                run_due_jobs()
            except Exception:  # noqa: BLE001
                log.exception("Inline scheduler failed")
        return response
