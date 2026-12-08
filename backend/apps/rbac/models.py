"""Configurable RBAC (SRS §4): roles, permissions with scopes, field permissions, anchored user roles,
extra department access and explicit record sharing."""

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.db.models import Q
from django.utils import timezone

from . import registry

SCOPE_CHOICES = [(k, v.replace("_", " ").capitalize()) for k, v in registry.SCOPES.items()]


class Permission(models.Model):
    """One module action, e.g. ``leads.assign``. Synced from ``registry.MODULES``."""

    code = models.CharField(max_length=60, unique=True)
    module = models.CharField(max_length=30, db_index=True)
    action = models.CharField(max_length=20)
    is_scoped = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["module", "action"]

    def __str__(self) -> str:
        return self.code


class FieldPolicy(models.Model):
    """A sensitive field that roles must be granted explicitly. Synced from ``registry.FIELDS``."""

    key = models.CharField(max_length=60, unique=True)
    label = models.CharField(max_length=120)
    category = models.CharField(max_length=20)
    self_visible = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["category", "key"]

    def __str__(self) -> str:
        return self.key


class Role(models.Model):
    organisation = models.ForeignKey("orgs.Organisation", on_delete=models.CASCADE, related_name="roles",
                                     null=True, blank=True)
    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=80, unique=True)
    description = models.TextField(blank=True)
    level = models.PositiveSmallIntegerField(choices=registry.Level.CHOICES, default=registry.Level.EMPLOYEE)
    is_system = models.BooleanField(default=False, help_text="Seeded role; can be edited but not deleted")
    is_privileged = models.BooleanField(default=False, help_text="Holders must use multi-factor authentication")
    is_active = models.BooleanField(default=True)
    permissions = models.ManyToManyField(Permission, through="RolePermission", related_name="roles")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["level", "name"]

    def __str__(self) -> str:
        return self.name


class RolePermission(models.Model):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="grants")
    permission = models.ForeignKey(Permission, on_delete=models.CASCADE, related_name="grants")
    scope = models.PositiveSmallIntegerField(choices=SCOPE_CHOICES, default=registry.OWN)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["role", "permission"], name="uniq_role_permission")]


class FieldPermission(models.Model):
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="field_grants")
    field = models.ForeignKey(FieldPolicy, on_delete=models.CASCADE, related_name="grants")
    can_view = models.BooleanField(default=True)
    can_edit = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["role", "field"], name="uniq_role_field")]


class UserRole(models.Model):
    """A role held by a user, optionally anchored to a department, business unit or team.

    The anchor decides which department/BU/team the role's scoped grants cover. Without one,
    the user's own placement is used.
    """

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="role_assignments")
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name="assignments")
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    business_unit = models.ForeignKey("orgs.BusinessUnit", null=True, blank=True, on_delete=models.CASCADE,
                                      related_name="+")
    team = models.ForeignKey("orgs.Team", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    granted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["role__level", "role__name"]
        constraints = [
            models.UniqueConstraint(fields=["user", "role", "department", "business_unit", "team"],
                                    name="uniq_user_role_anchor", nulls_distinct=False),
        ]


class ActiveQuerySet(models.QuerySet):
    def active(self):
        return self.filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()))


class UserDepartmentAccess(models.Model):
    """Extends a user's department- and BU-scoped grants to another department or business unit."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="department_access")
    department = models.ForeignKey("orgs.Department", on_delete=models.CASCADE, related_name="+")
    business_unit = models.ForeignKey("orgs.BusinessUnit", null=True, blank=True, on_delete=models.CASCADE,
                                      related_name="+", help_text="Leave empty for the whole department")
    reason = models.CharField(max_length=255, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    granted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    objects = ActiveQuerySet.as_manager()

    class Meta:
        ordering = ["department__name"]


class RecordShare(models.Model):
    """Explicit access to one record for a user, a team or a department. Never grants anything else."""

    class Access(models.TextChoices):
        READ = "READ", "Can view"
        EDIT = "EDIT", "Can edit"

    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveBigIntegerField()
    record = GenericForeignKey("content_type", "object_id")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE,
                             related_name="shares_received")
    team = models.ForeignKey("orgs.Team", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    access = models.CharField(max_length=4, choices=Access.choices, default=Access.READ)
    reason = models.CharField(max_length=255, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    shared_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="shares_given")
    created_at = models.DateTimeField(auto_now_add=True)

    objects = ActiveQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["content_type", "object_id"])]
        constraints = [
            models.CheckConstraint(
                condition=(Q(user__isnull=False, team__isnull=True, department__isnull=True)
                           | Q(user__isnull=True, team__isnull=False, department__isnull=True)
                           | Q(user__isnull=True, team__isnull=True, department__isnull=False)),
                name="share_has_exactly_one_target"),
        ]
