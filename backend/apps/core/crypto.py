"""Encryption at rest for secrets stored in the database (TOTP seeds, API credentials)."""

import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.db import models


@lru_cache(maxsize=1)
def _fernet() -> MultiFernet:
    keys = [k.strip() for k in (settings.FIELD_ENCRYPTION_KEY or "").split(",") if k.strip()]
    if not keys:
        # Derived fallback so local development works without extra setup. Production sets
        # FIELD_ENCRYPTION_KEY explicitly (comma-separated: newest first, to rotate keys).
        keys = [base64.urlsafe_b64encode(hashlib.sha256(f"fb360:{settings.SECRET_KEY}".encode()).digest()).decode()]
    return MultiFernet([Fernet(k) for k in keys])


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as exc:  # pragma: no cover - only on key misconfiguration
        raise ValueError("Unable to decrypt value: check FIELD_ENCRYPTION_KEY") from exc


class EncryptedTextField(models.TextField):
    """Stores Fernet ciphertext; Python code only ever sees plaintext."""

    def from_db_value(self, value, expression, connection):
        return decrypt(value) if value else value

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        return encrypt(value) if value else value
