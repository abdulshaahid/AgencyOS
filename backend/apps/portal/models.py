from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class PortalAccount(TimeStampedModel):
    """A customer's own login (Part C.22): a client, student, candidate or study-abroad applicant, identified by
    their CRM contact. Entirely separate from staff accounts: its own password, its own signed tokens, its own
    endpoints under ``/api/portal``. A staff token never works here and a portal token never works anywhere else."""

    class Status(models.TextChoices):
        INVITED = "INVITED", "Invited"
        ACTIVE = "ACTIVE", "Active"
        DISABLED = "DISABLED", "Disabled"

    contact = models.OneToOneField("crm.Contact", on_delete=models.PROTECT, related_name="portal_account")
    client = models.ForeignKey("clients.Client", null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="portal_accounts", help_text="Also show this client's invoices")
    email = models.EmailField(unique=True)
    password = models.CharField(max_length=128, blank=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.INVITED, db_index=True)
    invite_hash = models.CharField(max_length=64, blank=True, db_index=True)
    invite_expires_at = models.DateTimeField(null=True, blank=True)
    token_version = models.PositiveIntegerField(default=1, help_text="Bumped to sign every session out")
    failed_logins = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    last_login_at = models.DateTimeField(null=True, blank=True)
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.email
