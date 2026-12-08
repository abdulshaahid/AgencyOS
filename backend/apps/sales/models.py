"""Quotations and contracts (SRS Module 7 and the quotation → contract chain of Part C).

Amounts are in the organisation currency (INR). A quotation's ``subtotal`` and ``discount`` exclude GST;
``tax_amount`` applies one GST rate to the taxable value. The CGST/SGST/IGST split by place of supply arrives
with invoicing in Stage 4.
"""

from decimal import Decimal

from django.db import models
from django.utils import timezone

from apps.core.base import OrgOwnedModel
from apps.rbac.scoping import ScopeSpec

ZERO = Decimal("0")


class Quotation(OrgOwnedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PENDING_APPROVAL = "PENDING_APPROVAL", "Waiting for approval"
        APPROVED = "APPROVED", "Approved to send"
        SENT = "SENT", "Sent to client"
        ACCEPTED = "ACCEPTED", "Accepted"
        DECLINED = "DECLINED", "Declined"
        EXPIRED = "EXPIRED", "Expired"
        CANCELLED = "CANCELLED", "Cancelled"

    EDITABLE = (Status.DRAFT,)
    OPEN = (Status.DRAFT, Status.PENDING_APPROVAL, Status.APPROVED, Status.SENT)

    number = models.CharField(max_length=40, unique=True)
    title = models.CharField(max_length=200)
    revision = models.PositiveSmallIntegerField(default=1)
    previous = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="revisions")
    lead = models.ForeignKey("crm.Lead", null=True, blank=True, on_delete=models.SET_NULL, related_name="quotations")
    client = models.ForeignKey("clients.Client", null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="quotations")
    contact = models.ForeignKey("crm.Contact", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    project = models.ForeignKey("projects.Project", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="quotations")
    status = models.CharField(max_length=18, choices=Status.choices, default=Status.DRAFT, db_index=True)
    issue_date = models.DateField(default=timezone.localdate)
    valid_until = models.DateField(null=True, blank=True)
    currency = models.CharField(max_length=3, default="INR")
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)
    discount = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("18"),
                                   help_text="GST rate in percent")
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)
    payment_plan = models.JSONField(default=list, blank=True,
                                    help_text='[{"label": "Advance", "kind": "ADVANCE", "percent": 40}, …]')
    terms = models.TextField(blank=True, help_text="Shown on the quotation")
    notes = models.TextField(blank=True, help_text="Internal only")
    sent_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True)
    approval = models.ForeignKey("approvals.ApprovalRequest", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+")

    scope_spec = ScopeSpec(
        module="sales",
        owners={"view": ("owner", "created_by", "lead__owner", "project__manager"), "*": ("owner",)},
        department="department", business_unit="business_unit", team="team", organisation="organisation",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["department", "status"])]

    def __str__(self) -> str:
        return f"{self.number} {self.title}"

    @property
    def taxable(self) -> Decimal:
        return max(self.subtotal - self.discount, ZERO)

    @property
    def is_expired(self) -> bool:
        return bool(self.valid_until and self.status in (self.Status.APPROVED, self.Status.SENT)
                    and self.valid_until < timezone.localdate())


class QuotationLine(models.Model):
    quotation = models.ForeignKey(Quotation, on_delete=models.CASCADE, related_name="lines")
    position = models.PositiveSmallIntegerField(default=0)
    description = models.CharField(max_length=300)
    sac_code = models.CharField("SAC / HSN", max_length=10, blank=True)
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("1"))
    unit = models.CharField(max_length=20, default="Nos")
    rate = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)
    amount = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)

    class Meta:
        ordering = ["position", "id"]


class Contract(OrgOwnedModel):
    class Kind(models.TextChoices):
        DEVELOPMENT = "DEVELOPMENT", "Project / development"
        MAINTENANCE = "MAINTENANCE", "Maintenance (AMC)"
        SUPPORT = "SUPPORT", "Support"
        RETAINER = "RETAINER", "Retainer"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PENDING_APPROVAL = "PENDING_APPROVAL", "Waiting for approval"
        APPROVED = "APPROVED", "Approved, awaiting signature"
        ACTIVE = "ACTIVE", "Active"
        COMPLETED = "COMPLETED", "Completed"
        TERMINATED = "TERMINATED", "Terminated"
        EXPIRED = "EXPIRED", "Expired"

    number = models.CharField(max_length=40, unique=True)
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.DEVELOPMENT)
    status = models.CharField(max_length=18, choices=Status.choices, default=Status.DRAFT, db_index=True)
    client = models.ForeignKey("clients.Client", on_delete=models.PROTECT, related_name="contracts")
    project = models.ForeignKey("projects.Project", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="contracts")
    quotation = models.ForeignKey(Quotation, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="contracts")
    value = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO, help_text="Excluding GST")
    currency = models.CharField(max_length=3, default="INR")
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    signed_on = models.DateField(null=True, blank=True)
    client_signatory = models.CharField(max_length=120, blank=True)
    payment_terms = models.TextField(blank=True)
    scope = models.TextField(blank=True, help_text="Scope of work / services covered")
    sla_policy = models.ForeignKey("support.SlaPolicy", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="contracts", help_text="Support response and resolution targets")
    support_hours_per_month = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    ended_on = models.DateField(null=True, blank=True)
    end_reason = models.TextField(blank=True)
    approval = models.ForeignKey("approvals.ApprovalRequest", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+")

    scope_spec = ScopeSpec(
        module="sales",
        owners={"view": ("owner", "created_by", "project__manager"), "*": ("owner",)},
        department="department", business_unit="business_unit", team="team", organisation="organisation",
    )

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.number} {self.title}"

    @property
    def is_current(self) -> bool:
        today = timezone.localdate()
        return self.status == self.Status.ACTIVE and (not self.start_date or self.start_date <= today) \
            and (not self.end_date or self.end_date >= today)
