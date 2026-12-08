"""Validation and serialization of admin-defined custom fields (stored in ``custom_data``)."""

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from django.core.validators import URLValidator, validate_email
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import CustomFieldDefinition

T = CustomFieldDefinition.Type


def definitions_for(entity: str, department_id=None):
    qs = CustomFieldDefinition.objects.filter(entity=entity, is_active=True)
    from django.db.models import Q

    return qs.filter(Q(department__isnull=True) | Q(department_id=department_id)) if department_id else \
        qs.filter(department__isnull=True)


def _coerce(d: CustomFieldDefinition, value):
    if value in (None, "", []):
        return None
    try:
        if d.type in (T.TEXT, T.LONG_TEXT):
            s = str(value).strip()
            if len(s) > (5000 if d.type == T.LONG_TEXT else 255):
                raise ValueError("is too long")
            return s
        if d.type == T.NUMBER:
            if isinstance(value, bool):
                raise ValueError("must be a whole number")
            return int(value)
        if d.type == T.DECIMAL:
            return str(Decimal(str(value)))
        if d.type == T.DATE:
            return date.fromisoformat(str(value)).isoformat()
        if d.type == T.BOOLEAN:
            if isinstance(value, bool):
                return value
            raise ValueError("must be true or false")
        if d.type == T.SELECT:
            if value not in d.options:
                raise ValueError("is not one of the options")
            return value
        if d.type == T.MULTI_SELECT:
            if not isinstance(value, list) or any(v not in d.options for v in value):
                raise ValueError("must be a list of the options")
            return value
        if d.type == T.EMAIL:
            validate_email(value)
            return str(value).lower()
        if d.type == T.PHONE:
            s = str(value).strip()
            if not re.fullmatch(r"\+?[0-9 ()-]{6,20}", s):
                raise ValueError("is not a valid phone number")
            return s
        if d.type == T.URL:
            URLValidator()(value)
            return value
    except (ValueError, TypeError, InvalidOperation, DjangoValidationError) as exc:
        msg = exc.messages[0] if isinstance(exc, DjangoValidationError) else (str(exc) or "is invalid")
        raise serializers.ValidationError({d.key: f"{d.label} {msg}" if not msg[0].isupper() else msg})
    return value


def clean(entity: str, data: dict | None, department_id=None, existing: dict | None = None) -> dict:
    data = data or {}
    if not isinstance(data, dict):
        raise serializers.ValidationError("Custom fields must be an object.")
    defs = {d.key: d for d in definitions_for(entity, department_id)}
    unknown = set(data) - set(defs)
    if unknown:
        raise serializers.ValidationError({k: "Unknown field." for k in unknown})
    out = dict(existing or {})
    for key, d in defs.items():
        if key in data:
            out[key] = _coerce(d, data[key])
        if d.required and out.get(key) in (None, "", []):
            raise serializers.ValidationError({key: f"{d.label} is required."})
    return {k: v for k, v in out.items() if v is not None}


class CustomFieldsMixin(serializers.Serializer):
    """Adds a ``custom_fields`` object backed by the model's ``custom_data`` JSON column."""

    custom_fields = serializers.JSONField(source="custom_data", required=False)
    custom_entity: str = ""

    def validate_custom_fields(self, value):
        dept = self.initial_data.get("department_id") if hasattr(self, "initial_data") else None
        if dept is None and self.instance is not None:
            dept = getattr(self.instance, "department_id", None)
        existing = getattr(self.instance, "custom_data", None) if self.instance else None
        return clean(self.custom_entity, value, dept, existing)
