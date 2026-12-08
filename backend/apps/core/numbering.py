"""Human-readable document numbers."""

from datetime import date

from django.utils import timezone

from .models import NumberSequence


def financial_year(day: date | None = None, start_month: int = 4) -> str:
    """``2026-27`` for any date from 1 April 2026 to 31 March 2027 (Indian financial year)."""
    day = day or timezone.localdate()
    first = day.year if day.month >= start_month else day.year - 1
    return f"{first}-{str(first + 1)[-2:]}"


def next_code(series: str, prefix: str, width: int = 6) -> str:
    return f"{prefix}{NumberSequence.next(series):0{width}d}"
