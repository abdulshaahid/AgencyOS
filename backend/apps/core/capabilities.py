"""Single source of truth for what each role may do.

The frontend reads this map from ``/api/auth/me`` to decide what to render;
every view enforces the same rules server-side.
"""

from apps.accounts.models import Role

A, H, M, E = Role.ADMIN, Role.HR, Role.MANAGER, Role.EMPLOYEE

MATRIX: dict[str, set[str]] = {
    "manage_users": {A, H},
    "manage_departments": {A, H},
    "view_clients": {A, M},
    "manage_clients": {A, M},
    "view_projects": {A, M, E},
    "create_projects": {A, M},
    "log_time": {A, M, E},
    "approve_timesheets": {A, M},
    "approve_leave": {A, H, M},
    "view_team_attendance": {A, H, M},
    "edit_attendance": {A, H},
    "view_reports": {A, H, M},
    "view_audit_log": {A},
}


def can(user, capability: str) -> bool:
    return bool(user and user.is_authenticated and user.role in MATRIX.get(capability, set()))


def capabilities_for(user) -> dict[str, bool]:
    return {key: user.role in roles for key, roles in MATRIX.items()}
