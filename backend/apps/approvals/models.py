"""Generic approval engine (SRS §9).

``ApprovalPolicy`` rows form the delegation-of-authority matrix: for a kind of request (and optionally one
department) and an amount band, an ordered list of ``ApprovalStep``s says who must approve. ``ApprovalRequest``
tracks one request through those steps; every decision is an ``ApprovalAction``.
"""

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.base import TimeStampedModel, default_organisation_id
from apps.rbac.scoping import ScopedQuerySet, ScopeSpec


class Kind(models.TextChoices):
    EXPENSE = "EXPENSE", "Expense"
    DISCOUNT = "DISCOUNT", "Discount"
    REFUND = "REFUND", "Refund"
    LEAVE = "LEAVE", "Leave"
    SALARY = "SALARY", "Salary"
    PURCHASE = "PURCHASE", "Purchase"
    QUOTATION = "QUOTATION", "Quotation"
    CONTRACT = "CONTRACT", "Contract"
    LEAD_REASSIGNMENT = "LEAD_REASSIGNMENT", "Lead reassignment"
    FINANCIAL_ADJUSTMENT = "FINANCIAL_ADJUSTMENT", "Financial adjustment"


class ApprovalPolicy(TimeStampedModel):
    organisation = models.ForeignKey("orgs.Organisation", on_delete=models.PROTECT, related_name="+",
                                     default=default_organisation_id)
    kind = models.CharField(max_length=20, choices=Kind.choices, db_index=True)
    name = models.CharField(max_length=120)
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.CASCADE,
                                   related_name="+", help_text="Empty = every department")
    min_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    max_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True,
                                     help_text="Empty = no upper limit")
    auto_approve = models.BooleanField(default=False, help_text="Within this band no approval is needed")
    is_active = models.BooleanField(default=True)
    position = models.PositiveSmallIntegerField(default=0)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        ordering = ["kind", "department_id", "min_amount", "position"]

    def __str__(self) -> str:
        return self.name

    def matches(self, amount) -> bool:
        amount = amount or 0
        return amount >= self.min_amount and (self.max_amount is None or amount <= self.max_amount)


class ApprovalStep(models.Model):
    class Approver(models.TextChoices):
        MANAGER = "MANAGER", "Requester's manager"
        TEAM_LEAD = "TEAM_LEAD", "Requester's team leader"
        BUSINESS_UNIT_HEAD = "BU_HEAD", "Business unit head"
        DEPARTMENT_HEAD = "DEPT_HEAD", "Department head"
        ROLE = "ROLE", "Anyone with a role"
        USER = "USER", "A specific person"

    policy = models.ForeignKey(ApprovalPolicy, on_delete=models.CASCADE, related_name="steps")
    level = models.PositiveSmallIntegerField(default=1)
    approver_type = models.CharField(max_length=10, choices=Approver.choices, default=Approver.MANAGER)
    role = models.ForeignKey("rbac.Role", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                             related_name="+")
    role_in_department = models.BooleanField(default=True,
                                             help_text="ROLE: only holders in the request's department")

    class Meta:
        ordering = ["policy", "level"]
        constraints = [models.UniqueConstraint(fields=["policy", "level"], name="uniq_approval_step_level")]


class ApprovalRequest(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"

    organisation = models.ForeignKey("orgs.Organisation", on_delete=models.PROTECT, related_name="+",
                                     default=default_organisation_id)
    kind = models.CharField(max_length=20, choices=Kind.choices, db_index=True)
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default="INR")
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="approval_requests")
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    business_unit = models.ForeignKey("orgs.BusinessUnit", null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name="+")
    content_type = models.ForeignKey(ContentType, null=True, blank=True, on_delete=models.SET_NULL)
    object_id = models.PositiveBigIntegerField(null=True, blank=True)
    subject_label = models.CharField(max_length=200, blank=True)
    subject_link = models.CharField(max_length=300, blank=True)
    payload = models.JSONField(default=dict, blank=True, help_text="What happens when approved")
    policy = models.ForeignKey(ApprovalPolicy, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    current_level = models.PositiveSmallIntegerField(default=1)
    total_levels = models.PositiveSmallIntegerField(default=1)
    pending_approvers = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    error = models.CharField(max_length=300, blank=True, help_text="Set when applying the approved change failed")

    objects = ScopedQuerySet.as_manager()

    # Requesters see their own; approvers see what waits for them or what they decided; approvals.view grants
    # department/team oversight.
    scope_spec = ScopeSpec(
        module="approvals",
        owners={"view": ("requester", "pending_approvers", "actions__actor"), "*": ("requester",)},
        department="department", business_unit="business_unit", organisation="organisation",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["content_type", "object_id"])]

    def __str__(self) -> str:
        return self.title


class ApprovalAction(models.Model):
    class Decision(models.TextChoices):
        SUBMITTED = "SUBMITTED", "Submitted"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        COMMENTED = "COMMENTED", "Commented"
        CANCELLED = "CANCELLED", "Cancelled"
        AUTO = "AUTO", "Approved automatically"

    request = models.ForeignKey(ApprovalRequest, on_delete=models.CASCADE, related_name="actions")
    level = models.PositiveSmallIntegerField(default=0)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="+")
    on_behalf_of = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="+", help_text="Set when a delegate decided")
    decision = models.CharField(max_length=10, choices=Decision.choices)
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class DelegationQuerySet(models.QuerySet):
    def active(self, on=None):
        on = on or timezone.localdate()
        return self.filter(is_active=True, start_date__lte=on).filter(Q(end_date__isnull=True) | Q(end_date__gte=on))


class ApprovalDelegation(TimeStampedModel):
    """While ``user`` is away, ``delegate`` may decide their approvals (optionally only some kinds)."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="delegations_out")
    delegate = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="delegations_in")
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    kinds = models.JSONField(default=list, blank=True, help_text="Empty = every kind")
    reason = models.CharField(max_length=200, blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    objects = DelegationQuerySet.as_manager()

    class Meta:
        ordering = ["-start_date"]
