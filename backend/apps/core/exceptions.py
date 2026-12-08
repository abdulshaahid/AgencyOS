"""Uniform API error envelope: {"detail": str, "code": str, "errors": {field: [msg]}}."""

from django.core.exceptions import PermissionDenied, ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.views import exception_handler


class Conflict(exceptions.APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "This action conflicts with the current state."
    default_code = "conflict"

    def __init__(self, detail=None, code=None, extra: dict | None = None):
        super().__init__(detail, code)
        self.extra = extra or {}


def _first_message(data) -> str:
    if isinstance(data, str):
        return data
    if isinstance(data, list) and data:
        return _first_message(data[0])
    if isinstance(data, dict) and data:
        key, value = next(iter(data.items()))
        msg = _first_message(value)
        return msg if key in ("detail", "non_field_errors") else f"{key.replace('_', ' ').capitalize()}: {msg}"
    return "Request failed."


def api_exception_handler(exc, context):
    if isinstance(exc, DjangoValidationError):
        exc = exceptions.ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages)
    elif isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, PermissionDenied):
        exc = exceptions.PermissionDenied()

    response = exception_handler(exc, context)
    if response is None:
        return None

    data = response.data
    payload = {"detail": _first_message(data), "code": getattr(exc, "default_code", "error")}
    if isinstance(exc, exceptions.ValidationError):
        payload["code"] = "invalid"
        payload["errors"] = data if isinstance(data, dict) else {"non_field_errors": data}
    elif isinstance(data, dict) and "detail" in data:
        payload["code"] = getattr(data["detail"], "code", payload["code"])
    payload.update(getattr(exc, "extra", None) or {})
    return Response(payload, status=response.status_code, headers=getattr(response, "headers", None))
