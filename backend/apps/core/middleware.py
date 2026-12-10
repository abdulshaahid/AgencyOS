import re
import uuid

from django.conf import settings

from . import context

_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


def client_ip(request) -> str | None:
    """The caller's IP, read the same way DRF's throttles read it (settings.TRUSTED_PROXY_COUNT).

    Each of our proxies appends the address it saw to X-Forwarded-For, so with N trusted proxies the client is
    the N-th entry from the right. Entries further left were sent by the client and can be forged, so they are
    never used."""
    remote = request.META.get("REMOTE_ADDR") or None
    trusted = settings.TRUSTED_PROXY_COUNT
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if not trusted or not forwarded:
        return remote
    hops = [h.strip() for h in forwarded.split(",")]
    return hops[-min(trusted, len(hops))] or remote


class RequestContextMiddleware:
    """Assigns a request id, records IP and user agent for audit entries, and echoes X-Request-ID."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming if _REQUEST_ID.match(incoming) else uuid.uuid4().hex
        request.request_id = request_id
        token = context.set_context(context.RequestContext(
            request_id=request_id, ip=client_ip(request),
            user_agent=request.META.get("HTTP_USER_AGENT", "")[:300], path=request.path[:300],
        ))
        try:
            response = self.get_response(request)
        finally:
            context.reset_context(token)
        response["X-Request-ID"] = request_id
        return response
