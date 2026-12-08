"""Working-hours calendars (per department) used by SLA timers.

A department's ``settings`` may hold::

    {"working_hours": {"mon": ["09:30", "18:30"], ..., "sun": null},
     "first_contact_minutes": 30}

Anything missing falls back to ``DEFAULT_HOURS`` (Mon–Sat 09:30–18:30, Sunday off) and ``DEFAULT_FIRST_CONTACT``.
Holidays (``orgs.Holiday``, company-wide or for the department) are skipped unless marked optional.
"""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DEFAULT_HOURS = {d: ["09:30", "18:30"] for d in DAYS[:6]} | {"sun": None}
DEFAULT_FIRST_CONTACT = 30


def _tz():
    return ZoneInfo(getattr(settings, "TIME_ZONE", "Asia/Kolkata") or "Asia/Kolkata")


def hours_for(department) -> dict:
    custom = (getattr(department, "settings", None) or {}).get("working_hours") or {}
    return {d: custom.get(d, DEFAULT_HOURS[d]) for d in DAYS}


def first_contact_minutes(department) -> int:
    value = (getattr(department, "settings", None) or {}).get("first_contact_minutes")
    try:
        return max(1, int(value)) if value is not None else DEFAULT_FIRST_CONTACT
    except (TypeError, ValueError):
        return DEFAULT_FIRST_CONTACT


def _holidays(department, start, end) -> set:
    from django.db.models import Q

    from .models import Holiday

    q = Q(department__isnull=True)
    if department is not None:
        q |= Q(department=department)
    return set(Holiday.objects.filter(q, date__gte=start, date__lte=end, is_optional=False)
               .values_list("date", flat=True))


def _parse(hhmm: str) -> time:
    h, m = hhmm.split(":")
    return time(int(h), int(m))


def add_working_minutes(department, start: datetime, minutes: int) -> datetime:
    """The moment ``minutes`` of working time after ``start`` has elapsed (aware datetime)."""
    tz = _tz()
    hours = hours_for(department)
    cursor = timezone.localtime(start, tz)
    holidays = _holidays(department, cursor.date(), cursor.date() + timedelta(days=60))
    remaining = timedelta(minutes=minutes)
    for _ in range(60):  # never loop forever on a calendar with no working days
        day = cursor.date()
        window = hours[DAYS[day.weekday()]]
        if window and day not in holidays:
            open_at = datetime.combine(day, _parse(window[0]), tz)
            close_at = datetime.combine(day, _parse(window[1]), tz)
            begin = max(cursor, open_at)
            if begin < close_at:
                available = close_at - begin
                if remaining <= available:
                    return begin + remaining
                remaining -= available
        cursor = datetime.combine(day + timedelta(days=1), time(0, 0), tz)
    return start + timedelta(minutes=minutes)


def is_working_time(department, moment: datetime | None = None) -> bool:
    tz = _tz()
    moment = timezone.localtime(moment or timezone.now(), tz)
    window = hours_for(department)[DAYS[moment.weekday()]]
    if not window or moment.date() in _holidays(department, moment.date(), moment.date()):
        return False
    return _parse(window[0]) <= moment.time() < _parse(window[1])


def working_minutes_between(department, start: datetime, end: datetime) -> int:
    """Working minutes in ``[start, end)``; 0 when ``end`` is not after ``start``. Used to pause SLA clocks."""
    if end <= start:
        return 0
    tz = _tz()
    hours = hours_for(department)
    cursor, end = timezone.localtime(start, tz), timezone.localtime(end, tz)
    holidays = _holidays(department, cursor.date(), end.date())
    total = timedelta()
    while cursor < end:
        day = cursor.date()
        window = hours[DAYS[day.weekday()]]
        if window and day not in holidays:
            open_at = datetime.combine(day, _parse(window[0]), tz)
            close_at = datetime.combine(day, _parse(window[1]), tz)
            begin, finish = max(cursor, open_at), min(end, close_at)
            if begin < finish:
                total += finish - begin
        cursor = datetime.combine(day + timedelta(days=1), time(0, 0), tz)
    return int(total.total_seconds() // 60)
