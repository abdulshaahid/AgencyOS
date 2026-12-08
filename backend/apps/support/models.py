"""Client support tickets with SLA timers (SRS Module 7: maintenance and support tickets).

Each ticket takes its targets from an ``SlaPolicy``: the client's maintenance contract's policy, else the
department's default, else the organisation default. Targets are minutes of working time on the department
calendar (``apps.orgs.calendar``) unless the policy runs around the clock. The resolution clock pauses while
the ticket waits on the client.
"""

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex, OpClass
from django.db import models
from django.db.models.functions import Upper

from apps.core.base import OrgOwnedModel, TimeStampedModel
from apps.rbac.scoping import ScopeSpec


class Priority(models.TextChoices):
    CRITICAL = "CRITICAL", "P1 · Critical"
    HIGH = "HIGH", "P2 · High"
    MEDIUM = "MEDIUM", "P3 · Medium"
    LOW = "LOW", "P4 · Low"


DEFAULT_TARGETS = {  # working minutes: first response, resolution
    Priority.CRITICAL: {"response": 60, "resolution": 8 * 60},
    Priority.HIGH: {"response": 4 * 60, "resolution": 2 * 9 * 60},
    Priority.MEDIUM: {"response": 9 * 60, "resolution": 5 * 9 * 60},
    Priority.LOW: {"response": 2 * 9 * 60, "resolution": 10 * 9 * 60},
}


class SlaPolicy(TimeStampedModel):
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=300, blank=True)
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.CASCADE,
                                   related_name="+", help_text="Empty: available to every department")
    is_default = models.BooleanField(default=False, help_text="Used when a ticket's contract names no policy")
    working_hours_only = models.BooleanField(default=True, help_text="Count only the department's working hours")
    targets = models.JSONField(default=dict, help_text='{"CRITICAL": {"response": 60, "resolution": 480}, …}')
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["department__name", "name"]

    def __str__(self) -> str:
        return self.name

    def target(self, priority: str) -> dict:
        t = (self.targets or {}).get(priority) or DEFAULT_TARGETS.get(priority) or DEFAULT_TARGETS[Priority.MEDIUM]
        return {"response": int(t.get("response", 0)), "resolution": int(t.get("resolution", 0))}


class SupportTicket(OrgOwnedModel):
    class Category(models.TextChoices):
        INCIDENT = "INCIDENT", "Incident / outage"
        BUG = "BUG", "Bug"
        CHANGE = "CHANGE", "Change request"
        QUESTION = "QUESTION", "Question / how-to"
        MAINTENANCE = "MAINTENANCE", "Maintenance"

    class Channel(models.TextChoices):
        EMAIL = "EMAIL", "Email"
        PHONE = "PHONE", "Phone"
        WHATSAPP = "WHATSAPP", "WhatsApp"
        PORTAL = "PORTAL", "Client portal"
        INTERNAL = "INTERNAL", "Raised internally"

    class Status(models.TextChoices):
        NEW = "NEW", "New"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        WAITING = "WAITING", "Waiting on client"
        RESOLVED = "RESOLVED", "Resolved"
        CLOSED = "CLOSED", "Closed"

    OPEN_STATUSES = (Status.NEW, Status.IN_PROGRESS, Status.WAITING)

    number = models.CharField(max_length=32, unique=True)
    subject = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    client = models.ForeignKey("clients.Client", null=True, blank=True, on_delete=models.PROTECT,
                               related_name="tickets")
    project = models.ForeignKey("projects.Project", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="tickets")
    contract = models.ForeignKey("sales.Contract", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="tickets")
    priority = models.CharField(max_length=8, choices=Priority.choices, default=Priority.MEDIUM, db_index=True)
    category = models.CharField(max_length=12, choices=Category.choices, default=Category.BUG)
    channel = models.CharField(max_length=8, choices=Channel.choices, default=Channel.EMAIL)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.NEW, db_index=True)
    requester_name = models.CharField(max_length=120, blank=True)
    requester_email = models.EmailField(blank=True)
    requester_phone = models.CharField(max_length=32, blank=True)
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="assigned_tickets")
    sla_policy = models.ForeignKey(SlaPolicy, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    first_response_due_at = models.DateTimeField(null=True, blank=True)
    resolution_due_at = models.DateTimeField(null=True, blank=True, db_index=True)
    first_responded_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    response_breached_at = models.DateTimeField(null=True, blank=True)
    resolution_breached_at = models.DateTimeField(null=True, blank=True)
    escalated_at = models.DateTimeField(null=True, blank=True)
    paused_at = models.DateTimeField(null=True, blank=True)
    paused_minutes = models.PositiveIntegerField(default=0, help_text="Working minutes spent waiting on the client")
    resolution_remaining = models.IntegerField(null=True, blank=True,
                                               help_text="Working minutes left on the resolution clock when paused")
    csat = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Client satisfaction 1–5")
    csat_comment = models.CharField(max_length=300, blank=True)
    issue = models.ForeignKey("projects.Issue", null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="tickets")

    scope_spec = ScopeSpec(
        module="support",
        owners={"view": ("owner", "created_by", "assignee", "project__manager", "project__members"),
                "*": ("owner", "assignee", "project__manager")},
        department="department", business_unit="business_unit", team="team", organisation="organisation",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "priority"]),
                   GinIndex(OpClass(Upper("subject"), name="gin_trgm_ops"), name="ticket_subject_trgm")]

    def __str__(self) -> str:
        return f"{self.number} {self.subject}"

    @property
    def is_open(self) -> bool:
        return self.status in self.OPEN_STATUSES

    @property
    def manager(self):
        return self.project.manager if self.project_id else None


class TicketReply(models.Model):
    class Kind(models.TextChoices):
        PUBLIC = "PUBLIC", "Reply to client"
        INTERNAL = "INTERNAL", "Internal note"
        EVENT = "EVENT", "Status change"

    ticket = models.ForeignKey(SupportTicket, on_delete=models.CASCADE, related_name="replies")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    kind = models.CharField(max_length=8, choices=Kind.choices, default=Kind.PUBLIC)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
