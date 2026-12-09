"""Idempotency keys for payment and sync endpoints.

A client sends ``Idempotency-Key: <uuid>`` with a POST. The first successful response is stored and returned
again for any retry with the same key (with ``Idempotent-Replayed: true``), so a double-click or a retried
request on a flaky connection records a payment once. Failed requests are not stored and can be retried.
"""

import json

from django.db import IntegrityError, transaction
from rest_framework.exceptions import ValidationError
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from .exceptions import Conflict
from .models import IdempotencyKey

HEADER = "Idempotency-Key"


def idempotent(request, scope: str, run) -> Response:
    key = (request.headers.get(HEADER) or "").strip()
    if not key:
        with transaction.atomic():  # a payment and its ledger posting succeed or fail together
            return run()
    if len(key) > 100:
        raise ValidationError({HEADER: "Use a key of at most 100 characters (a UUID is ideal)."})
    existing = IdempotencyKey.objects.filter(user=request.user, key=key).first()
    if existing is not None:
        if existing.scope != scope:
            raise ValidationError({HEADER: "This key was already used for a different request."})
        if existing.status_code is None:
            raise Conflict("The same request is still being processed.")
        return Response(existing.response, status=existing.status_code, headers={"Idempotent-Replayed": "true"})
    with transaction.atomic():
        try:
            with transaction.atomic():
                row = IdempotencyKey.objects.create(user=request.user, key=key, scope=scope)
        except IntegrityError:
            raise Conflict("The same request is already being processed.")
        response = run()
        if response.status_code >= 400:
            transaction.set_rollback(True)
            return response
        row.status_code = response.status_code
        row.response = json.loads(JSONRenderer().render(response.data) or b"null")
        row.save(update_fields=["status_code", "response"])
    return response


def prune(days: int = 2) -> int:
    from datetime import timedelta

    from django.utils import timezone

    return IdempotencyKey.objects.filter(created_at__lt=timezone.now() - timedelta(days=days)).delete()[0]
