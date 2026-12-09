"""Sales commissions and referral partners (Part C.24, SRS table ``sales_commissions``).

Commissions are earned on money *collected*, never on money invoiced: each customer receipt and student fee
payment earns its salesperson a commission under the most specific active plan, and — if the customer was
referred — earns the referring partner their referral fee. A commission is accrued, approved by finance (which
books the expense and the payable), then paid."""

from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel
from apps.rbac.scoping import ScopeSpec


class CommissionPlan(TimeStampedModel):
    class Basis(models.TextChoices):
        ALL = "ALL", "All collections"
        INVOICES = "INVOICES", "Customer invoices (receipts)"
        FEES = "FEES", "Student fees"

    name = models.CharField(max_length=120)
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.CASCADE,
                                   related_name="+", help_text="Empty: every department")
    business_unit = models.ForeignKey("orgs.BusinessUnit", null=True, blank=True, on_delete=models.CASCADE,
                                      related_name="+")
    basis = models.CharField(max_length=8, choices=Basis.choices, default=Basis.ALL)
    rate = models.DecimalField(max_digits=5, decimal_places=2, help_text="% of the amount collected")
    min_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0,
                                     help_text="Collections below this earn nothing")
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["department__name", "name"]
        constraints = [models.CheckConstraint(condition=models.Q(rate__gte=0, rate__lte=100),
                                              name="commission_plan_rate")]

    def __str__(self) -> str:
        return self.name


class Partner(TimeStampedModel):
    """Someone outside the company who sends us customers: a referrer, an agent or a sub-agent."""

    class Kind(models.TextChoices):
        REFERRER = "REFERRER", "Referrer"
        AGENT = "AGENT", "Agent"
        SUB_AGENT = "SUB_AGENT", "Sub-agent"
        ALUMNUS = "ALUMNUS", "Alumni referral"

    name = models.CharField(max_length=160)
    kind = models.CharField(max_length=9, choices=Kind.choices, default=Kind.REFERRER)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=32, blank=True)
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="+")
    rate = models.DecimalField(max_digits=5, decimal_places=2, default=0, help_text="Referral fee, % of collections")
    is_active = models.BooleanField(default=True)
    notes = models.CharField(max_length=300, blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    scope_spec = ScopeSpec(module="leads", owners={"*": ("owner",)}, department="department")

    class Meta:
        ordering = ["name"]
        constraints = [models.CheckConstraint(condition=models.Q(rate__gte=0, rate__lte=100),
                                              name="partner_rate")]

    def __str__(self) -> str:
        return self.name


class Referral(TimeStampedModel):
    """This contact came to us through this partner. One partner per contact."""

    partner = models.ForeignKey(Partner, on_delete=models.PROTECT, related_name="referrals")
    contact = models.OneToOneField("crm.Contact", on_delete=models.CASCADE, related_name="referral")
    lead = models.ForeignKey("crm.Lead", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="+")
    note = models.CharField(max_length=300, blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    scope_spec = ScopeSpec(module="leads", owners={"*": ("owner", "contact__owner")}, department="department")

    class Meta:
        ordering = ["-created_at"]


class Commission(TimeStampedModel):
    class Earner(models.TextChoices):
        STAFF = "STAFF", "Salesperson"
        PARTNER = "PARTNER", "Partner"

    class Status(models.TextChoices):
        ACCRUED = "ACCRUED", "Accrued"
        APPROVED = "APPROVED", "Approved"
        PAID = "PAID", "Paid"
        CANCELLED = "CANCELLED", "Cancelled"

    earner = models.CharField(max_length=7, choices=Earner.choices)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                             related_name="commissions")
    partner = models.ForeignKey(Partner, null=True, blank=True, on_delete=models.PROTECT, related_name="commissions")
    plan = models.ForeignKey(CommissionPlan, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    contact = models.ForeignKey("crm.Contact", null=True, blank=True, on_delete=models.SET_NULL, related_name="+",
                                help_text="The paying customer")
    source_type = models.CharField(max_length=40)
    source_id = models.PositiveBigIntegerField()
    source_label = models.CharField(max_length=160)
    source_link = models.CharField(max_length=200, blank=True)
    date = models.DateField(db_index=True)
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="+")
    business_unit = models.ForeignKey("orgs.BusinessUnit", null=True, blank=True, on_delete=models.PROTECT,
                                      related_name="+")
    base_amount = models.DecimalField(max_digits=14, decimal_places=2)
    rate = models.DecimalField(max_digits=5, decimal_places=2)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.ACCRUED, db_index=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    approved_at = models.DateTimeField(null=True, blank=True)
    journal = models.ForeignKey("finance.JournalEntry", null=True, blank=True, on_delete=models.PROTECT,
                                related_name="+")
    payment_journal = models.ForeignKey("finance.JournalEntry", null=True, blank=True, on_delete=models.PROTECT,
                                        related_name="+")
    paid_on = models.DateField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True)

    scope_spec = ScopeSpec(module="finance", owners={"view": ("user",)}, department="department",
                           business_unit="business_unit", self_actions=("view",))

    class Meta:
        ordering = ["-date", "-id"]
        constraints = [
            models.UniqueConstraint(fields=["source_type", "source_id", "earner"], name="uniq_commission_source"),
            models.CheckConstraint(condition=(models.Q(earner="STAFF", user__isnull=False, partner__isnull=True)
                                              | models.Q(earner="PARTNER", partner__isnull=False, user__isnull=True)),
                                   name="commission_one_earner")]

    @property
    def earner_name(self) -> str:
        return (self.user.full_name if self.user_id else self.partner.name) or ""
