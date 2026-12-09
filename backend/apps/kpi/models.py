"""KPI definitions (SRS §8). A KPI is either a *metric* (a source table, optional filters and flags, an
aggregation and the date that places a row in a period), a *formula* over other KPIs, or a *manual* figure that
someone enters each period (satisfaction surveys). Targets stay in ``marketing.SalesTarget``, which now points at
a KPI; see ``apps.kpi.engine``."""

from django.conf import settings
from django.db import models

from apps.core.base import AuditedModel
from apps.rbac.scoping import ScopedQuerySet, ScopeSpec


class KPIDefinition(AuditedModel):
    class Kind(models.TextChoices):
        METRIC = "METRIC", "Measured from records"
        FORMULA = "FORMULA", "Formula over other KPIs"
        MANUAL = "MANUAL", "Entered each period"

    class Unit(models.TextChoices):
        COUNT = "COUNT", "Number"
        MONEY = "MONEY", "Amount (₹)"
        PERCENT = "PERCENT", "Percentage"
        RATING = "RATING", "Rating"

    key = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=300, blank=True)
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.CASCADE,
                                   related_name="+", help_text="The division whose scorecard shows it; empty = company")
    business_unit = models.ForeignKey("orgs.BusinessUnit", null=True, blank=True, on_delete=models.CASCADE,
                                      related_name="+")
    kind = models.CharField(max_length=7, choices=Kind.choices, default=Kind.METRIC)
    source = models.CharField(max_length=40, blank=True)
    aggregation = models.CharField(max_length=8, default="count")
    field = models.CharField(max_length=60, blank=True, help_text="Field to sum, average or count distinct")
    date_field = models.CharField(max_length=60, blank=True, help_text="Empty = a snapshot (not limited to the period)")
    filters = models.JSONField(default=dict, blank=True, help_text='{"status": ["WON"], "kind": "MEETING"}')
    flags = models.JSONField(default=list, blank=True, help_text="Named conditions of the source")
    formula = models.CharField(max_length=300, blank=True, help_text="e.g. leads_converted / leads_qualified * 100")
    unit = models.CharField(max_length=7, choices=Unit.choices, default=Unit.COUNT)
    higher_is_better = models.BooleanField(default=True)
    position = models.PositiveSmallIntegerField(default=0)
    on_scorecard = models.BooleanField(default=True, help_text="Off for building blocks used only in formulas")
    is_system = models.BooleanField(default=False, help_text="Seeded from SRS §8")
    is_active = models.BooleanField(default=True)

    objects = ScopedQuerySet.as_manager()
    scope_spec = ScopeSpec(module="kpi", owners={"*": ("created_by",)}, department="department",
                           business_unit="business_unit")

    class Meta:
        ordering = ["department__position", "business_unit__name", "position", "name"]

    def __str__(self) -> str:
        return self.name


class KPIEntry(AuditedModel):
    """A manually entered value of a MANUAL KPI for one period and level."""

    kpi = models.ForeignKey(KPIDefinition, on_delete=models.CASCADE, related_name="entries")
    period = models.CharField(max_length=7, default="MONTH")
    period_start = models.DateField()
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    business_unit = models.ForeignKey("orgs.BusinessUnit", null=True, blank=True, on_delete=models.CASCADE,
                                      related_name="+")
    team = models.ForeignKey("orgs.Team", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE,
                             related_name="+")
    value = models.DecimalField(max_digits=14, decimal_places=2)
    note = models.CharField(max_length=300, blank=True)

    objects = ScopedQuerySet.as_manager()
    scope_spec = ScopeSpec(module="kpi", owners={"*": ("user", "created_by")}, department="department",
                           business_unit="business_unit", team="team")

    class Meta:
        ordering = ["-period_start"]
        constraints = [models.UniqueConstraint(
            fields=["kpi", "period", "period_start", "department", "business_unit", "team", "user"],
            name="uniq_kpi_entry", nulls_distinct=False)]
