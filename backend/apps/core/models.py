from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import models

from .base import TimeStampedModel


class Notification(models.Model):
    class Kind(models.TextChoices):
        TASK = "TASK", "Task"
        REVIEW = "REVIEW", "Review"
        COMMENT = "COMMENT", "Comment"
        TIMESHEET = "TIMESHEET", "Timesheet"
        LEAVE = "LEAVE", "Leave"
        ATTENDANCE = "ATTENDANCE", "Attendance"
        PROJECT = "PROJECT", "Project"
        SECURITY = "SECURITY", "Security"
        SHARE = "SHARE", "Shared with you"
        LEAD = "LEAD", "Leads"
        FOLLOW_UP = "FOLLOW_UP", "Follow-ups"
        APPROVAL = "APPROVAL", "Approvals"
        ACADEMY = "ACADEMY", "Academy"
        PAYMENT = "PAYMENT", "Payments"
        SUPPORT = "SUPPORT", "Support tickets"
        RECRUITMENT = "RECRUITMENT", "Recruitment"
        ADMISSIONS = "ADMISSIONS", "Education admissions"
        SYSTEM = "SYSTEM", "System"

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.SYSTEM)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    link = models.CharField(max_length=300, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["recipient", "read_at"])]


class ActivityLog(models.Model):
    """Append-only audit trail.

    A database trigger (migration 0002) rejects UPDATE and DELETE on this table unless the transaction sets
    ``fb360.allow_audit_purge = on`` (demo reset and the retention job only). Foreign keys are not enforced
    so the trail survives deletion of the records it describes.
    """

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.DO_NOTHING, db_constraint=False,
        related_name="activities"
    )
    verb = models.CharField(max_length=60, db_index=True)  # e.g. "task.status_changed"
    target_type = models.CharField(max_length=40)
    target_id = models.PositiveBigIntegerField()
    target_label = models.CharField(max_length=255, blank=True)
    project = models.ForeignKey(
        "projects.Project", null=True, blank=True, on_delete=models.DO_NOTHING, db_constraint=False,
        related_name="activities"
    )
    department_id = models.PositiveBigIntegerField(null=True, blank=True, db_index=True)
    meta = models.JSONField(default=dict, blank=True)
    changes = models.JSONField(default=dict, blank=True, help_text="field → [before, after]")
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    request_id = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["target_type", "target_id"])]

    def save(self, *args, **kwargs):
        if self.pk and not getattr(self, "_allow_rewrite", False):
            raise ValueError("Audit entries are immutable.")
        super().save(*args, **kwargs)


class SystemSetting(models.Model):
    """Organisation-wide key/value settings editable by administrators."""

    key = models.CharField(max_length=80, unique=True)
    value = models.JSONField(default=dict, blank=True)
    description = models.CharField(max_length=255, blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["key"]

    @classmethod
    def get(cls, key: str, default=None):
        row = cls.objects.filter(key=key).values_list("value", flat=True).first()
        return default if row is None else row


class FeatureFlag(TimeStampedModel):
    """Roll a feature out globally, or only to some departments, business units or people."""

    key = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    enabled = models.BooleanField(default=False, help_text="On for everyone")
    departments = models.ManyToManyField("orgs.Department", blank=True, related_name="+")
    business_units = models.ManyToManyField("orgs.BusinessUnit", blank=True, related_name="+")
    users = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="+")
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        ordering = ["key"]

    def __str__(self) -> str:
        return self.key


class CustomFieldDefinition(TimeStampedModel):
    """Admin-defined field on a module, optionally only for one department."""

    class Type(models.TextChoices):
        TEXT = "TEXT", "Text"
        LONG_TEXT = "LONG_TEXT", "Long text"
        NUMBER = "NUMBER", "Number"
        DECIMAL = "DECIMAL", "Decimal"
        DATE = "DATE", "Date"
        BOOLEAN = "BOOLEAN", "Checkbox"
        SELECT = "SELECT", "Select"
        MULTI_SELECT = "MULTI_SELECT", "Multi-select"
        EMAIL = "EMAIL", "Email"
        PHONE = "PHONE", "Phone"
        URL = "URL", "URL"

    entity = models.CharField(max_length=60, db_index=True, help_text="e.g. clients.client")
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.CASCADE,
                                   related_name="+", help_text="Empty = every department")
    key = models.SlugField(max_length=40)
    label = models.CharField(max_length=80)
    type = models.CharField(max_length=14, choices=Type.choices, default=Type.TEXT)
    options = models.JSONField(default=list, blank=True, help_text="Choices for select fields")
    required = models.BooleanField(default=False)
    help_text = models.CharField(max_length=200, blank=True)
    position = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        ordering = ["entity", "position", "label"]
        constraints = [models.UniqueConstraint(fields=["entity", "key"], name="uniq_custom_field_key")]

    def __str__(self) -> str:
        return f"{self.entity}.{self.key}"


def attachment_path(instance, filename):
    import uuid
    from pathlib import Path

    ext = Path(filename).suffix.lower()[:10]
    return f"attachments/{instance.content_type.app_label}/{instance.content_type.model}/{uuid.uuid4().hex}{ext}"


class Attachment(models.Model):
    """A file attached to any record. Stored privately; downloads use short-lived signed URLs."""

    class Scan(models.TextChoices):
        PENDING = "PENDING", "Scanning"
        CLEAN = "CLEAN", "Clean"
        INFECTED = "INFECTED", "Blocked"
        SKIPPED = "SKIPPED", "Not scanned"
        ERROR = "ERROR", "Scan failed"

    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveBigIntegerField()
    file = models.FileField(upload_to=attachment_path, max_length=300)
    name = models.CharField(max_length=255)
    size = models.PositiveBigIntegerField()
    mime_type = models.CharField(max_length=120, blank=True)
    sha256 = models.CharField(max_length=64, blank=True)
    scan_status = models.CharField(max_length=8, choices=Scan.choices, default=Scan.PENDING)
    scan_detail = models.CharField(max_length=255, blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["content_type", "object_id"])]

    def __str__(self) -> str:
        return self.name


class NotificationPreference(models.Model):
    """Per-user delivery choice for one notification kind. No row = defaults (in-app on, email off)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notification_prefs")
    kind = models.CharField(max_length=16, choices=Notification.Kind.choices)
    in_app = models.BooleanField(default=True)
    email = models.BooleanField(default=False)
    push = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "kind"], name="uniq_notification_pref")]


class NumberSequence(models.Model):
    """Gap-tolerant counters for human-readable codes (``FAD-L-000123``, ``RCPT/2026-27/000045``)."""

    key = models.CharField(max_length=80, unique=True)
    value = models.PositiveBigIntegerField(default=0)

    @classmethod
    def next(cls, key: str) -> int:
        from django.db import transaction
        from django.db.models import F

        with transaction.atomic():
            row, _ = cls.objects.select_for_update().get_or_create(key=key)
            cls.objects.filter(pk=row.pk).update(value=F("value") + 1)
            row.refresh_from_db(fields=["value"])
            return row.value


class SavedView(TimeStampedModel):
    """A named set of filters, sort and columns on a list (leads, contacts…). Private unless shared."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_views")
    entity = models.CharField(max_length=60, db_index=True)
    name = models.CharField(max_length=80)
    filters = models.JSONField(default=dict, blank=True)
    columns = models.JSONField(default=list, blank=True)
    sort = models.CharField(max_length=60, blank=True)
    layout = models.CharField(max_length=12, default="table")
    is_shared = models.BooleanField(default=False, help_text="Visible to everyone who can open the list")
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "name"]


class IdempotencyKey(models.Model):
    """A client-chosen key that makes a money-moving POST safe to retry (Part C): the first response is stored
    and replayed for the same user and key."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    key = models.CharField(max_length=100)
    scope = models.CharField(max_length=200, help_text="The endpoint and record the key was used for")
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    response = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "key"], name="uniq_idempotency_key")]
