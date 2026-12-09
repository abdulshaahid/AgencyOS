"""Central Sales & Marketing (SRS Module 10): campaigns, lead distribution and sales targets."""

from django.conf import settings
from django.db import models

from apps.core.base import OrgOwnedModel
from apps.rbac.scoping import ScopeSpec


class Campaign(OrgOwnedModel):
    class Channel(models.TextChoices):
        GOOGLE_ADS = "GOOGLE_ADS", "Google Ads"
        META_ADS = "META_ADS", "Meta ads"
        LINKEDIN = "LINKEDIN", "LinkedIn"
        SEO = "SEO", "SEO / organic"
        EMAIL = "EMAIL", "Email"
        WHATSAPP = "WHATSAPP", "WhatsApp"
        SMS = "SMS", "SMS"
        EVENT = "EVENT", "Event / seminar"
        REFERRAL = "REFERRAL", "Referral programme"
        PRINT = "PRINT", "Print / outdoor"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        PLANNED = "PLANNED", "Planned"
        ACTIVE = "ACTIVE", "Active"
        PAUSED = "PAUSED", "Paused"
        COMPLETED = "COMPLETED", "Completed"

    name = models.CharField(max_length=160)
    code = models.SlugField(max_length=60, unique=True, help_text="Matches utm_campaign")
    channel = models.CharField(max_length=10, choices=Channel.choices, default=Channel.OTHER)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PLANNED, db_index=True)
    target_departments = models.ManyToManyField("orgs.Department", blank=True, related_name="+",
                                                help_text="Divisions the campaign generates leads for")
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    budget = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    spend = models.DecimalField(max_digits=14, decimal_places=2, default=0, help_text="Actual cost to date")
    utm_source = models.CharField(max_length=80, blank=True)
    utm_medium = models.CharField(max_length=80, blank=True)
    description = models.TextField(blank=True)

    scope_spec = ScopeSpec(module="marketing", owners={"*": ("owner",)}, department="department",
                           business_unit="business_unit", organisation="organisation",
                           view_departments=("target_departments",))

    class Meta:
        ordering = ["-start_date", "name"]

    def __str__(self) -> str:
        return self.name


class DistributionRule(OrgOwnedModel):
    """Automatic lead routing (SRS Module 10). Rules are tried in ``position`` order; the first match wins.

    ``conditions`` keys (all optional, all must match): ``source_ids``, ``campaign_ids``, ``cities``,
    ``interest_contains``, ``utm_source``, ``departments`` (the lead's current department).
    """

    class Method(models.TextChoices):
        ROUND_ROBIN = "ROUND_ROBIN", "Round robin"
        LOAD = "LOAD", "Lowest open-lead workload"
        FIXED = "FIXED", "Always the first member"

    name = models.CharField(max_length=120)
    position = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    conditions = models.JSONField(default=dict, blank=True)
    method = models.CharField(max_length=12, choices=Method.choices, default=Method.ROUND_ROBIN)
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="+")
    only_present = models.BooleanField(default=False, help_text="Skip people not checked in today or on leave")
    last_assigned = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name="+")
    assigned_count = models.PositiveIntegerField(default=0)

    scope_spec = ScopeSpec(module="marketing", owners={"*": ("owner",)}, department="department",
                           business_unit="business_unit", organisation="organisation")

    class Meta:
        ordering = ["position", "name"]

    def __str__(self) -> str:
        return self.name


class SalesTarget(OrgOwnedModel):
    """A monthly or quarterly target for a department, business unit, team or person (SRS §8)."""

    class Period(models.TextChoices):
        MONTH = "MONTH", "Monthly"
        QUARTER = "QUARTER", "Quarterly"

    class Metric(models.TextChoices):
        NEW_LEADS = "NEW_LEADS", "New leads"
        QUALIFIED = "QUALIFIED", "Qualified leads"
        CONVERSIONS = "CONVERSIONS", "Conversions"
        REVENUE = "REVENUE", "Revenue won (₹)"
        MEETINGS = "MEETINGS", "Meetings held"
        CALLS = "CALLS", "Calls made"
        FOLLOW_UPS = "FOLLOW_UPS", "Follow-ups completed"
        ADMISSIONS = "ADMISSIONS", "Paid admissions"
        FEE_COLLECTION = "FEE_COLLECTION", "Fee collection (₹)"

    period = models.CharField(max_length=7, choices=Period.choices, default=Period.MONTH)
    period_start = models.DateField(db_index=True)
    metric = models.CharField(max_length=14, choices=Metric.choices, blank=True,
                              help_text="A built-in sales metric; or leave empty and choose a KPI")
    kpi = models.ForeignKey("kpi.KPIDefinition", null=True, blank=True, on_delete=models.PROTECT,
                            related_name="targets")
    target_value = models.DecimalField(max_digits=14, decimal_places=2)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE,
                             related_name="sales_targets", help_text="Empty = a team/unit/department target")
    is_baseline = models.BooleanField(default=False, help_text="Provisional: review after 30 days of data")
    notes = models.CharField(max_length=255, blank=True)

    scope_spec = ScopeSpec(module="kpi", owners={"*": ("user",)}, department="department",
                           business_unit="business_unit", team="team", organisation="organisation")

    class Meta:
        ordering = ["-period_start", "metric"]
        constraints = [models.UniqueConstraint(
            fields=["period", "period_start", "metric", "kpi", "department", "business_unit", "team", "user"],
            name="uniq_sales_target", nulls_distinct=False),
            models.CheckConstraint(condition=~models.Q(metric="") | models.Q(kpi__isnull=False),
                                   name="target_metric_or_kpi")]

    @property
    def level(self) -> str:
        if self.user_id:
            return "user"
        if self.team_id:
            return "team"
        if self.business_unit_id:
            return "business_unit"
        return "department"
