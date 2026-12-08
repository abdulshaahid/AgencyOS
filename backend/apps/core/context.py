"""Per-request context (actor, IP, user agent, request id) for audit entries and logs."""

from contextvars import ContextVar
from dataclasses import dataclass


@dataclass
class RequestContext:
    request_id: str = ""
    ip: str | None = None
    user_agent: str = ""
    path: str = ""


_current: ContextVar[RequestContext | None] = ContextVar("fb360_request_context", default=None)


def current() -> RequestContext | None:
    return _current.get()


def set_context(ctx: RequestContext | None):
    return _current.set(ctx)


def reset_context(token) -> None:
    _current.reset(token)
