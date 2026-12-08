from django.conf import settings
from django.contrib.postgres.indexes import GinIndex, OpClass
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.db.models.functions import Upper
from django.utils import timezone

from apps.core.crypto import EncryptedTextField
from apps.orgs.models import Department  # noqa: F401  (re-exported for backwards compatibility)
from apps.rbac.scoping import ScopedQuerySet, ScopeSpec


class Role(models.TextChoices):
    """The four Agency OS roles. Authorization no longer reads these: they only map to seeded RBAC roles
    (``apps.rbac.registry.LEGACY_ROLE_MAP``) when passed to ``create_user(role=...)``."""

    ADMIN = "ADMIN", "Administrator"
    HR = "HR", "HR"
    MANAGER = "MANAGER", "Manager"
    EMPLOYEE = "EMPLOYEE", "Employee"


class EmploymentType(models.TextChoices):
    FULL_TIME = "FULL_TIME", "Full-time"
    PART_TIME = "PART_TIME", "Part-time"
    CONTRACT = "CONTRACT", "Contract"
    INTERN = "INTERN", "Intern"


class UserQuerySet(ScopedQuerySet):
    def with_permission(self, code: str):
        """People holding ``code`` through any active role (or superusers)."""
        from django.db.models import Q

        return self.filter(
            Q(is_superuser=True)
            | Q(role_assignments__role__is_active=True, role_assignments__role__grants__permission__code=code)
        ).distinct()


class UserManager(BaseUserManager.from_queryset(UserQuerySet)):
    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError("Email is required")
        legacy_role = extra.pop("role", None)
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra)
        user.set_password(password)
        user.save(using=self._db)
        if legacy_role:
            from apps.rbac.services import assign_legacy_role

            assign_legacy_role(user, legacy_role)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.update(is_staff=True, is_superuser=True, role=Role.ADMIN)
        return self._create_user(email, password, **extra)


def _default_org():
    from apps.orgs.models import _default_org as default

    return default()


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80, blank=True)

    organisation = models.ForeignKey("orgs.Organisation", on_delete=models.PROTECT, related_name="users",
                                     default=_default_org)
    employee_code = models.CharField(max_length=20, unique=True, null=True, blank=True)
    job_title = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    department = models.ForeignKey(
        "orgs.Department", null=True, blank=True, on_delete=models.SET_NULL, related_name="members"
    )
    business_unit = models.ForeignKey(
        "orgs.BusinessUnit", null=True, blank=True, on_delete=models.SET_NULL, related_name="members"
    )
    team = models.ForeignKey("orgs.Team", null=True, blank=True, on_delete=models.SET_NULL, related_name="members")
    manager = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="direct_reports"
    )
    employment_type = models.CharField(
        max_length=16, choices=EmploymentType.choices, default=EmploymentType.FULL_TIME
    )
    hourly_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    weekly_capacity_hours = models.PositiveSmallIntegerField(default=40)
    joined_on = models.DateField(default=timezone.localdate)
    custom_data = models.JSONField(default=dict, blank=True)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    # Security
    failed_login_count = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    password_changed_at = models.DateTimeField(null=True, blank=True)

    objects = UserManager()

    scope_spec = ScopeSpec(module="people", owners={"*": ("pk",)}, department="department",
                           business_unit="business_unit", team="team", organisation="organisation")

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name"]

    class Meta:
        ordering = ["first_name", "last_name"]
        indexes = [
            GinIndex(OpClass(Upper("first_name"), name="gin_trgm_ops"), name="user_first_name_trgm"),
            GinIndex(OpClass(Upper("last_name"), name="gin_trgm_ops"), name="user_last_name_trgm"),
            GinIndex(OpClass(Upper("email"), name="gin_trgm_ops"), name="user_email_trgm"),
        ]

    def __str__(self) -> str:
        return self.full_name

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def initials(self) -> str:
        parts = [p for p in (self.first_name, self.last_name) if p]
        return "".join(p[0] for p in parts).upper()[:2] or self.email[:2].upper()

    @property
    def primary_role(self):
        """Most senior active role (for display only — never for authorization)."""
        a = next((a for a in self.role_assignments.all() if a.role.is_active), None)
        return a.role if a else None

    @property
    def is_locked(self) -> bool:
        return bool(self.locked_until and self.locked_until > timezone.now())

    def team_ids(self) -> set[int]:
        """IDs of users this user manages (direct reports, recursively)."""
        result: set[int] = set()
        frontier = [self.pk]
        while frontier:
            ids = list(
                User.objects.filter(manager_id__in=frontier).exclude(pk__in=result).values_list("pk", flat=True)
            )
            result.update(ids)
            frontier = ids
        return result


# --- Security -------------------------------------------------------------------------------------

class MFADevice(models.Model):
    """A TOTP authenticator. The seed is encrypted at rest."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mfa_device")
    secret = EncryptedTextField()
    confirmed_at = models.DateTimeField(null=True, blank=True)
    last_used_step = models.BigIntegerField(default=0, help_text="Rejects replay of a code already used")
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def is_confirmed(self) -> bool:
        return self.confirmed_at is not None


class RecoveryCode(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recovery_codes")
    code_hash = models.CharField(max_length=64)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class LoginEvent(models.Model):
    class Outcome(models.TextChoices):
        SUCCESS = "SUCCESS", "Signed in"
        FAILED = "FAILED", "Wrong password"
        LOCKED = "LOCKED", "Locked out"
        INACTIVE = "INACTIVE", "Account deactivated"
        MFA_FAILED = "MFA_FAILED", "Wrong verification code"
        LOGOUT = "LOGOUT", "Signed out"

    class Channel(models.TextChoices):
        WEB = "WEB", "Web"
        MOBILE = "MOBILE", "Mobile app"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE,
                             related_name="login_events")
    email = models.CharField(max_length=254, db_index=True)
    outcome = models.CharField(max_length=10, choices=Outcome.choices)
    channel = models.CharField(max_length=6, choices=Channel.choices, default=Channel.WEB)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class UserSession(models.Model):
    """One signed-in browser or device. Revoking it ends the web session or blocks the device's tokens."""

    class Kind(models.TextChoices):
        WEB = "WEB", "Browser"
        MOBILE = "MOBILE", "Mobile app"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sessions")
    kind = models.CharField(max_length=6, choices=Kind.choices, default=Kind.WEB)
    session_key = models.CharField(max_length=40, null=True, blank=True, unique=True)
    refresh_jti = models.CharField(max_length=64, blank=True, db_index=True)
    device_name = models.CharField(max_length=120, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(default=timezone.now)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-last_seen_at"]

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None
