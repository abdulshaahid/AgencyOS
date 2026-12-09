"""Report jobs (large reports built in the background, downloaded when ready) and the dashboard widgets a
director is explicitly authorised to see (SRS §7.6: directors see only what they're given)."""

from django.conf import settings
from django.db import models

from apps.core.base import TimeStampedModel


class ReportJob(TimeStampedModel):
    class Status(models.TextChoices):
        QUEUED = "QUEUED", "Queued"
        RUNNING = "RUNNING", "Running"
        DONE = "DONE", "Ready"
        FAILED = "FAILED", "Failed"

    class Format(models.TextChoices):
        CSV = "csv", "CSV"
        XLSX = "xlsx", "Excel"
        PDF = "pdf", "PDF"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="report_jobs")
    report = models.CharField(max_length=40)
    params = models.JSONField(default=dict, blank=True)
    format = models.CharField(max_length=4, choices=Format.choices, default=Format.CSV)
    status = models.CharField(max_length=7, choices=Status.choices, default=Status.QUEUED, db_index=True)
    file = models.FileField(upload_to="reports/%Y/%m/", blank=True)
    rows = models.PositiveIntegerField(default=0)
    error = models.CharField(max_length=300, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class DashboardGrant(models.Model):
    """One company-dashboard widget a person without company-wide dashboard access may see."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="dashboard_grants")
    widget = models.CharField(max_length=40)
    granted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    granted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "widget"], name="uniq_dashboard_grant")]
