"""Backwards-compatible capability map, now derived from RBAC grants (see ``apps.rbac.registry.CAPABILITIES``)."""

from apps.rbac.engine import access_for
from apps.rbac.registry import CAPABILITIES


def can(user, capability: str) -> bool:
    if not (user and user.is_authenticated):
        return False
    code, lvl = CAPABILITIES[capability]
    return access_for(user).has(code, lvl)


def capabilities_for(user) -> dict[str, bool]:
    return access_for(user).capabilities()
