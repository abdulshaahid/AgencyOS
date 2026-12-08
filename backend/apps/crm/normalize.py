"""Normalising phone numbers and emails for duplicate detection."""

import re

DEFAULT_COUNTRY_CODE = "91"


def phone(value: str | None) -> str:
    """``+91 98765-43210`` / ``098765 43210`` / ``9876543210`` → ``+919876543210``. Empty when not a number."""
    if not value:
        return ""
    raw = str(value).strip()
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return ""
    if raw.startswith("+"):
        return f"+{digits}"
    if raw.startswith("00"):
        return f"+{digits[2:]}"
    digits = digits.lstrip("0")
    if len(digits) == 10:
        return f"+{DEFAULT_COUNTRY_CODE}{digits}"
    if len(digits) == 12 and digits.startswith(DEFAULT_COUNTRY_CODE):
        return f"+{digits}"
    return f"+{digits}" if len(digits) > 10 else digits


def email(value: str | None) -> str:
    return (value or "").strip().lower()
