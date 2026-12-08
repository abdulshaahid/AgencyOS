"""Permission classes. Kept for import compatibility; everything delegates to the RBAC engine."""

from apps.rbac.drf import read_any_write, requires

IsAuditViewer = requires("audit.view")

__all__ = ["requires", "read_any_write", "IsAuditViewer"]
