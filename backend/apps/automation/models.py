"""Notification and automation rules (SRS Module 12): trigger → conditions → actions."""

from django.conf import settings
from django.db import models

from apps.core.base import TimeStampedModel, default_organisation_id


class Trigger(models.TextChoices):
    LEAD_CREATED = "lead.created", "New lead created"
    LEAD_ASSIGNED = "lead.assigned", "Lead assigned or reassigned"
    LEAD_SLA_BREACHED = "lead.sla_breached", "No contact within the first-contact SLA"
    FOLLOW_UP_DUE = "followup.due", "Follow-up due"
    FOLLOW_UP_OVERDUE = "followup.overdue", "Follow-up overdue"
    LEAD_STAGE_CHANGED = "lead.stage_changed", "Lead moved to a pipeline stage"
    LEAD_WON = "lead.won", "Deal won / lead converted"
    LEAD_LOST = "lead.lost", "Lead lost"
    PAYMENT_OVERDUE = "payment.overdue", "Payment overdue"
    ACADEMY_ADMISSION = "academy.admission", "New student admission"
    INTERVIEW_SCHEDULED = "recruitment.interview_scheduled", "Interview scheduled"
    PROJECT_DEADLINE = "project.deadline_approaching", "Project deadline approaching"
    LEAVE_REQUESTED = "leave.requested", "Employee leave request"
    # Stage 2: IT delivery and support
    TICKET_CREATED = "ticket.created", "Support ticket raised"
    TICKET_SLA_BREACHED = "ticket.sla_breached", "Support ticket missed its SLA"
    DELIVERABLE_DECIDED = "deliverable.client_decision", "Client approved a deliverable or asked for changes"
    MILESTONE_OVERDUE = "milestone.overdue", "Project milestone overdue"
    # Stage 3: recruitment and education consultancies
    DOCUMENT_EXPIRING = "document.expiring", "Candidate or student document expiring"
    VISA_DECIDED = "visa.decided", "Visa approved or refused"
    PLACEMENT_JOINED = "placement.joined", "Candidate joined (placement)"
    ADMISSION_CONFIRMED = "admission.confirmed", "Student's admission confirmed"


SCHEDULED_TRIGGERS = {Trigger.LEAD_SLA_BREACHED, Trigger.FOLLOW_UP_DUE, Trigger.FOLLOW_UP_OVERDUE,
                      Trigger.PAYMENT_OVERDUE, Trigger.PROJECT_DEADLINE, Trigger.TICKET_SLA_BREACHED,
                      Trigger.MILESTONE_OVERDUE, Trigger.DOCUMENT_EXPIRING}


class AutomationRule(TimeStampedModel):
    """``conditions``: ``[{"field": "lead.priority", "op": "in", "value": ["HIGH", "URGENT"]}]`` (all must hold).

    ``actions``: ``[{"type": "notify", "to": ["assignee", "department_head"], "title": "…{lead.code}…",
    "body": "…", "channel": "in_app"}]``. Types: notify, escalate, create_task, set_field, send_message.
    ``params`` tunes scheduled triggers (``minutes_before``, ``hours_overdue``, ``days_before``).
    """

    organisation = models.ForeignKey("orgs.Organisation", on_delete=models.PROTECT, related_name="+",
                                     default=default_organisation_id)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    trigger = models.CharField(max_length=40, choices=Trigger.choices, db_index=True)
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.CASCADE,
                                   related_name="+", help_text="Only records of this department; empty = all")
    conditions = models.JSONField(default=list, blank=True)
    actions = models.JSONField(default=list, blank=True)
    params = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)
    is_system = models.BooleanField(default=False, help_text="Seeded from the SRS; can be edited or switched off")
    position = models.PositiveSmallIntegerField(default=0)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        ordering = ["position", "name"]

    def __str__(self) -> str:
        return self.name


class AutomationRun(models.Model):
    class Status(models.TextChoices):
        SUCCESS = "SUCCESS", "Ran"
        SKIPPED = "SKIPPED", "Conditions not met"
        FAILED = "FAILED", "Failed"

    rule = models.ForeignKey(AutomationRule, on_delete=models.CASCADE, related_name="runs")
    trigger = models.CharField(max_length=40)
    target_type = models.CharField(max_length=40)
    target_id = models.PositiveBigIntegerField()
    dedupe_key = models.CharField(max_length=120, null=True, blank=True)
    status = models.CharField(max_length=8, choices=Status.choices)
    detail = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["rule", "dedupe_key"], name="uniq_automation_dedupe")]
