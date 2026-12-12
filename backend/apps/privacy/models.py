"""Data protection under India's DPDP Act 2023 (build brief C.21): consent records with purpose and time,
data-principal requests (access, correction, erasure, grievance), retention schedules applied automatically,
a breach log and the published privacy notice. The data principal is a ``crm.Contact``: every lead, student,
candidate, applicant and customer person points at one."""

from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.base import TimeStampedModel


class Purpose(models.TextChoices):
    SERVICE = "SERVICE", "Handle the enquiry and provide the service"
    MARKETING = "MARKETING", "Marketing messages (email, SMS, WhatsApp)"
    PROFILE_SHARING = "PROFILE_SHARING", "Share the profile with employers or institutions"
    PORTAL = "PORTAL", "Self-service portal account"


class ConsentRecord(models.Model):
    """One consent given or withdrawn. Append-only: the latest record per purpose is the current state."""

    class Method(models.TextChoices):
        WEB_FORM = "WEB_FORM", "Web form"
        PORTAL = "PORTAL", "Portal"
        VERBAL = "VERBAL", "Verbal (recorded by staff)"
        WRITTEN = "WRITTEN", "Written or email"
        IMPORT = "IMPORT", "Imported"

    contact = models.ForeignKey("crm.Contact", on_delete=models.CASCADE, related_name="consents")
    purpose = models.CharField(max_length=16, choices=Purpose.choices)
    granted = models.BooleanField()
    method = models.CharField(max_length=8, choices=Method.choices, default=Method.VERBAL)
    notice_version = models.CharField(max_length=20, blank=True, help_text="Privacy notice version shown")
    evidence = models.CharField(max_length=300, blank=True, help_text="Where the consent was captured")
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    recorded_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["-recorded_at", "-id"]
        indexes = [models.Index(fields=["contact", "purpose", "-recorded_at"])]

    def __str__(self) -> str:
        return f"{self.contact_id} {self.purpose} {'granted' if self.granted else 'withdrawn'}"


class DataRequest(TimeStampedModel):
    """A data principal exercising a right. Answered within ``RESPONSE_DAYS``."""

    RESPONSE_DAYS = 30

    class Kind(models.TextChoices):
        ACCESS = "ACCESS", "Access: a copy of their data"
        CORRECTION = "CORRECTION", "Correction or update"
        ERASURE = "ERASURE", "Erasure"
        GRIEVANCE = "GRIEVANCE", "Grievance"
        NOMINATION = "NOMINATION", "Nominate someone"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Received"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        COMPLETED = "COMPLETED", "Completed"
        REJECTED = "REJECTED", "Rejected"

    number = models.CharField(max_length=24, unique=True)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    status = models.CharField(max_length=11, choices=Status.choices, default=Status.OPEN, db_index=True)
    contact = models.ForeignKey("crm.Contact", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="data_requests")
    requester_name = models.CharField(max_length=160)
    requester_email = models.EmailField(blank=True)
    requester_phone = models.CharField(max_length=32, blank=True)
    details = models.TextField(blank=True)
    identity_verified = models.BooleanField(default=False)
    received_at = models.DateTimeField(default=timezone.now)
    due_on = models.DateField()
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    resolution = models.TextField(blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="+")
    export_file = models.FileField(upload_to="privacy/%Y/%m/", blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        ordering = ["-received_at"]

    def save(self, *args, **kwargs):
        if not self.due_on:
            # Local date: a request received just after midnight (UTC still the previous day) gets the full period.
            self.due_on = timezone.localdate(self.received_at or timezone.now()) + timedelta(days=self.RESPONSE_DAYS)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.number


class RetentionPolicy(models.Model):
    """How long one kind of record is kept. The rules themselves live in ``apps.privacy.retention``."""

    key = models.SlugField(max_length=40, unique=True)
    keep_days = models.PositiveIntegerField()
    active = models.BooleanField(default=True)
    last_run_at = models.DateTimeField(null=True, blank=True)
    last_count = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        ordering = ["key"]

    def __str__(self) -> str:
        return self.key


class Breach(TimeStampedModel):
    """A personal-data breach. The Data Protection Board is told within ``BOARD_HOURS`` of detection."""

    BOARD_HOURS = 72

    class Severity(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        CONTAINED = "CONTAINED", "Contained"
        CLOSED = "CLOSED", "Closed"

    number = models.CharField(max_length=24, unique=True)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    severity = models.CharField(max_length=6, choices=Severity.choices, default=Severity.MEDIUM)
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.OPEN, db_index=True)
    occurred_at = models.DateTimeField(null=True, blank=True)
    detected_at = models.DateTimeField(default=timezone.now)
    data_categories = models.CharField(max_length=300, blank=True, help_text="e.g. names, phone numbers, passports")
    affected_count = models.PositiveIntegerField(null=True, blank=True)
    actions_taken = models.TextField(blank=True)
    board_notified_at = models.DateTimeField(null=True, blank=True)
    principals_notified_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")

    class Meta:
        ordering = ["-detected_at"]

    @property
    def board_due_at(self):
        return self.detected_at + timedelta(hours=self.BOARD_HOURS)

    def __str__(self) -> str:
        return self.number


class PrivacyNotice(models.Model):
    """The privacy notice shown on public forms, the portal and the payment page. The newest published wins."""

    version = models.CharField(max_length=20, unique=True)
    body = models.TextField(help_text="Markdown")
    grievance_officer = models.CharField(max_length=160, blank=True)
    grievance_email = models.EmailField(blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        ordering = ["-published_at", "-created_at"]

    @classmethod
    def current(cls):
        return cls.objects.filter(published_at__isnull=False).order_by("-published_at").first()

    def __str__(self) -> str:
        return self.version
