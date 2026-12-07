from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.models import Role


def has_role(*roles):
    """Permission class factory: ``permission_classes = [has_role(Role.ADMIN, Role.HR)]``."""

    class _HasRole(BasePermission):
        message = "Your role does not have access to this resource."

        def has_permission(self, request, view):
            return bool(request.user and request.user.is_authenticated and request.user.role in roles)

    _HasRole.__name__ = f"HasRole_{'_'.join(roles)}"
    return _HasRole


def read_any_write_roles(*roles):
    """Any authenticated user may read; only the given roles may write."""

    class _Perm(BasePermission):
        message = "Your role cannot modify this resource."

        def has_permission(self, request, view):
            if not (request.user and request.user.is_authenticated):
                return False
            return request.method in SAFE_METHODS or request.user.role in roles

    return _Perm


IsAdmin = has_role(Role.ADMIN)
IsAdminOrHR = has_role(Role.ADMIN, Role.HR)
IsAdminOrManager = has_role(Role.ADMIN, Role.MANAGER)
IsStaffRole = has_role(Role.ADMIN, Role.HR, Role.MANAGER)
