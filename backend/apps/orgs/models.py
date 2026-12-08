"""Organisation → Department → Business Unit → Team (SRS §2)."""

from django.conf import settings
from django.db import models


class Organisation(models.Model):
    name = models.CharField(max_length=160)
    code = models.CharField(max_length=12, unique=True)
    legal_name = models.CharField(max_length=200, blank=True)
    gstin = models.CharField("GSTIN", max_length=15, blank=True)
    state_code = models.CharField(max_length=2, blank=True, help_text="GST state code of the registered office")
    timezone = models.CharField(max_length=64, default="Asia/Kolkata")
    currency = models.CharField(max_length=3, default="INR")
    fy_start_month = models.PositiveSmallIntegerField(default=4, help_text="Financial year start month (April = 4)")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    @classmethod
    def default(cls) -> "Organisation":
        org = cls.objects.order_by("pk").first()
        if org is None:
            org = cls.objects.create(name="FyndBiz Global", code="FBG", legal_name="FyndBiz Global")
        return org


def _default_org():
    """Field default. Tolerates a database without tables yet (system checks build a bare ``User()``)."""
    from django.db import DatabaseError, connection

    try:
        return Organisation.default().pk
    except DatabaseError:
        if connection.in_atomic_block:
            raise
        return None


class Department(models.Model):
    class Kind(models.TextChoices):
        OPERATING = "OPERATING", "Operating division"
        CENTRAL = "CENTRAL", "Central function"

    organisation = models.ForeignKey(Organisation, on_delete=models.PROTECT, related_name="departments",
                                     default=_default_org)
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=12, unique=True)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.OPERATING)
    description = models.TextField(blank=True)
    head = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="headed_departments")
    settings = models.JSONField(default=dict, blank=True, help_text="Per-department rules (SLA minutes, …)")
    position = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["position", "name"]

    def __str__(self) -> str:
        return self.name


class BusinessUnit(models.Model):
    """A sub-unit of a department, e.g. FyndAds Academy under FyndAds Digital Marketing."""

    class Kind(models.TextChoices):
        SERVICE = "SERVICE", "Service line"
        ACADEMY = "ACADEMY", "Academy"
        CONSULTANCY = "CONSULTANCY", "Consultancy"
        SUPPORT = "SUPPORT", "Support function"

    organisation = models.ForeignKey(Organisation, on_delete=models.PROTECT, related_name="business_units",
                                     default=_default_org)
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="business_units")
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=12, unique=True)
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.SERVICE)
    description = models.TextField(blank=True)
    head = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="headed_business_units")
    position = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["department__position", "position", "name"]
        constraints = [models.UniqueConstraint(fields=["department", "name"], name="uniq_bu_name_per_department")]

    def __str__(self) -> str:
        return self.name


class Team(models.Model):
    organisation = models.ForeignKey(Organisation, on_delete=models.PROTECT, related_name="teams",
                                     default=_default_org)
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="teams")
    business_unit = models.ForeignKey(BusinessUnit, null=True, blank=True, on_delete=models.PROTECT,
                                      related_name="teams")
    name = models.CharField(max_length=120)
    lead = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="led_teams")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["department__position", "name"]
        constraints = [models.UniqueConstraint(fields=["department", "name"], name="uniq_team_name_per_department")]

    def __str__(self) -> str:
        return self.name

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.business_unit_id and self.business_unit.department_id != self.department_id:
            raise ValidationError({"business_unit": "This business unit belongs to another department."})


class Holiday(models.Model):
    """Public and company holidays. ``department`` empty = applies to everyone. Used by SLA timers."""

    organisation = models.ForeignKey(Organisation, on_delete=models.PROTECT, related_name="holidays",
                                     default=_default_org)
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.CASCADE,
                                   related_name="holidays")
    date = models.DateField(db_index=True)
    name = models.CharField(max_length=120)
    is_optional = models.BooleanField(default=False, help_text="Restricted holiday: not skipped by SLA timers")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date"]
        constraints = [models.UniqueConstraint(fields=["date", "department"], name="uniq_holiday_per_department",
                                               nulls_distinct=False)]

    def __str__(self) -> str:
        return f"{self.name} ({self.date})"
