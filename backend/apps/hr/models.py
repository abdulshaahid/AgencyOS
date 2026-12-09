"""HR records and payroll (SRS Module 13 HR & payroll; Part C.13 statutory deductions and payslips).

* ``EmployeeProfile`` extends the person (``accounts.User``) with employment, statutory and bank details. The
  sensitive parts are guarded by the field permissions ``people.salary``, ``people.bank_details`` and
  ``people.id_documents``; employees always see their own.
* ``SalaryStructure`` is the monthly pay of one employee from a date; a new one (or a change) goes through the
  SALARY approval and only then becomes active.
* ``PayrollRun`` / ``Payslip``: a month's payroll for everyone, computed by ``apps.hr.payroll``. Approved runs
  post to the ledger (salary expense against salary and statutory payables); paying posts the bank transfer.
* ``Review``, ``EmployeeDocument`` (the Stage 3 document checklist, for employees), ``Separation`` with an exit
  clearance checklist.
"""

from decimal import Decimal

from django.conf import settings
from django.db import models

from apps.core.base import AuditedModel, TimeStampedModel
from apps.core.crypto import EncryptedTextField
from apps.documents.models import PersonDocument
from apps.rbac.scoping import ScopedQuerySet, ScopeSpec

ZERO = Decimal("0")


def _money(**kw):
    return models.DecimalField(max_digits=12, decimal_places=2, default=ZERO, **kw)


class Shift(TimeStampedModel):
    """Working hours. Check-ins after ``start_time`` + grace are late."""

    name = models.CharField(max_length=60, unique=True)
    start_time = models.TimeField()
    end_time = models.TimeField()
    grace_minutes = models.PositiveSmallIntegerField(default=10)
    weekly_offs = models.JSONField(default=list, blank=True, help_text="Weekdays off, 0 = Monday … 6 = Sunday")
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["start_time", "name"]

    def __str__(self) -> str:
        return self.name


class EmployeeProfile(AuditedModel):
    class Status(models.TextChoices):
        PROBATION = "PROBATION", "On probation"
        CONFIRMED = "CONFIRMED", "Confirmed"
        NOTICE = "NOTICE", "Serving notice"
        SEPARATED = "SEPARATED", "Left"

    class Regime(models.TextChoices):
        NEW = "NEW", "New regime"
        OLD = "OLD", "Old regime"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="hr_profile")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PROBATION, db_index=True)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(max_length=12, blank=True)
    personal_email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    emergency_contact = models.CharField(max_length=160, blank=True)
    shift = models.ForeignKey(Shift, null=True, blank=True, on_delete=models.SET_NULL, related_name="employees")
    probation_end = models.DateField(null=True, blank=True)
    confirmed_on = models.DateField(null=True, blank=True)
    notice_days = models.PositiveSmallIntegerField(default=30)
    last_working_day = models.DateField(null=True, blank=True)
    # Statutory (people.id_documents)
    pan = EncryptedTextField(blank=True)
    pan_last4 = models.CharField(max_length=4, blank=True)
    uan = models.CharField(max_length=12, blank=True, help_text="EPF universal account number")
    esi_number = models.CharField(max_length=17, blank=True)
    # Payroll settings (people.salary)
    pt_state = models.CharField(max_length=2, default="32", help_text="GST state code where professional tax is paid")
    tax_regime = models.CharField(max_length=3, choices=Regime.choices, default=Regime.NEW)
    # Bank (people.bank_details)
    bank_name = models.CharField(max_length=80, blank=True)
    bank_account = EncryptedTextField(blank=True)
    bank_account_last4 = models.CharField(max_length=4, blank=True)
    bank_ifsc = models.CharField(max_length=11, blank=True)

    objects = ScopedQuerySet.as_manager()
    scope_spec = ScopeSpec(module="hr", owners={"*": ("user",)}, department="user__department",
                           business_unit="user__business_unit", team="user__team",
                           organisation="user__organisation", self_actions=("view",))

    class Meta:
        ordering = ["user__first_name", "user__last_name"]

    def __str__(self) -> str:
        return self.user.full_name

    @property
    def is_active_employee(self) -> bool:
        return self.status != self.Status.SEPARATED and self.user.is_active


class SalaryStructure(AuditedModel):
    """Monthly pay from ``effective_from``. Becomes ACTIVE when the SALARY approval completes; the previous
    active structure is then SUPERSEDED."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PENDING = "PENDING", "Waiting for approval"
        ACTIVE = "ACTIVE", "Active"
        SUPERSEDED = "SUPERSEDED", "Superseded"
        REJECTED = "REJECTED", "Rejected"

    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="salaries")
    effective_from = models.DateField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)
    basic = _money()
    hra = _money()
    special_allowance = _money()
    other_allowances = _money()
    pf_enabled = models.BooleanField(default=True)
    esi_enabled = models.BooleanField(default=True, help_text="Applied only while gross pay is within the ESI limit")
    monthly_tds = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                      help_text="Fixed monthly TDS; empty = computed from the tax regime")
    other_deductions = _money()
    note = models.CharField(max_length=300, blank=True)
    approval = models.ForeignKey("approvals.ApprovalRequest", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+")

    objects = ScopedQuerySet.as_manager()
    scope_spec = ScopeSpec(module="payroll", owners={"*": ("employee__user",)}, department="employee__user__department",
                           business_unit="employee__user__business_unit", team="employee__user__team",
                           organisation="employee__user__organisation", self_actions=("view",))

    class Meta:
        ordering = ["employee", "-effective_from", "-id"]

    def __str__(self) -> str:
        return f"{self.employee} from {self.effective_from}"

    @property
    def employee_user_id(self) -> int:
        return self.employee.user_id

    @property
    def gross(self) -> Decimal:
        return self.basic + self.hra + self.special_allowance + self.other_allowances

    @property
    def annual_ctc(self) -> Decimal:
        from .payroll import employer_pf_monthly

        return (self.gross + employer_pf_monthly(self)) * 12


class PayrollRun(AuditedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PENDING = "PENDING", "Waiting for approval"
        APPROVED = "APPROVED", "Approved"
        PAID = "PAID", "Paid"
        REJECTED = "REJECTED", "Rejected"

    month = models.DateField(unique=True, help_text="First day of the month")
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.DRAFT, db_index=True)
    employees = models.PositiveIntegerField(default=0)
    gross = _money()
    deductions = _money()
    net = _money()
    employer_cost = _money(help_text="Employer PF + ESI")
    approval = models.ForeignKey("approvals.ApprovalRequest", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+")
    journal = models.OneToOneField("finance.JournalEntry", null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="+")
    payment_journal = models.OneToOneField("finance.JournalEntry", null=True, blank=True, on_delete=models.PROTECT,
                                           related_name="+")
    paid_on = models.DateField(null=True, blank=True)
    pay_from = models.ForeignKey("finance.Account", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    note = models.CharField(max_length=300, blank=True)

    # Company-wide: payroll grants with scope "all" see runs; others see their own payslips only.
    objects = ScopedQuerySet.as_manager()
    scope_spec = ScopeSpec(module="payroll", owners={"*": ("created_by",)})

    class Meta:
        ordering = ["-month"]

    def __str__(self) -> str:
        return f"Payroll {self.month:%B %Y}"


class Payslip(TimeStampedModel):
    run = models.ForeignKey(PayrollRun, on_delete=models.CASCADE, related_name="payslips")
    employee = models.ForeignKey(EmployeeProfile, on_delete=models.PROTECT, related_name="payslips")
    structure = models.ForeignKey(SalaryStructure, on_delete=models.PROTECT, related_name="+")
    number = models.CharField(max_length=24, blank=True)
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    business_unit = models.ForeignKey("orgs.BusinessUnit", null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name="+")
    days_in_month = models.PositiveSmallIntegerField()
    lop_days = models.DecimalField(max_digits=4, decimal_places=1, default=ZERO)
    paid_days = models.DecimalField(max_digits=4, decimal_places=1)
    basic = _money()
    hra = _money()
    special_allowance = _money()
    other_allowances = _money()
    gross = _money()
    pf_employee = _money()
    esi_employee = _money()
    professional_tax = _money()
    tds = _money()
    other_deductions = _money()
    total_deductions = _money()
    net_pay = _money()
    pf_employer = _money()
    esi_employer = _money()
    notes = models.JSONField(default=list, blank=True, help_text="How LOP and deductions were worked out")

    objects = ScopedQuerySet.as_manager()
    scope_spec = ScopeSpec(module="payroll", owners={"*": ("employee__user",)}, department="department",
                           business_unit="business_unit", team="employee__user__team",
                           organisation="employee__user__organisation", self_actions=("view",))

    class Meta:
        ordering = ["run", "employee__user__first_name"]
        constraints = [models.UniqueConstraint(fields=["run", "employee"], name="uniq_payslip")]

    def __str__(self) -> str:
        return f"Payslip {self.employee} {self.run.month:%b %Y}"


class Review(AuditedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SHARED = "SHARED", "Shared with employee"
        ACKNOWLEDGED = "ACKNOWLEDGED", "Acknowledged"

    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="reviews")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    period = models.CharField(max_length=40, help_text="e.g. FY 2026-27 H1")
    period_start = models.DateField()
    period_end = models.DateField()
    rating = models.PositiveSmallIntegerField(help_text="1 (needs improvement) to 5 (outstanding)")
    strengths = models.TextField(blank=True)
    improvements = models.TextField(blank=True)
    goals = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    shared_at = models.DateTimeField(null=True, blank=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    employee_comment = models.TextField(blank=True)

    objects = ScopedQuerySet.as_manager()
    scope_spec = ScopeSpec(module="hr", owners={"*": ("reviewer",), "view": ("reviewer", "employee__user")},
                           department="employee__user__department", business_unit="employee__user__business_unit",
                           team="employee__user__team", organisation="employee__user__organisation",
                           self_actions=("view",))

    class Meta:
        ordering = ["-period_end", "-id"]
        constraints = [models.CheckConstraint(condition=models.Q(rating__gte=1, rating__lte=5), name="review_rating")]


class EmployeeDocument(PersonDocument):
    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="documents")

    @property
    def employee_user_id(self) -> int:
        return self.employee.user_id

    objects = ScopedQuerySet.as_manager()
    scope_spec = ScopeSpec(module="hr", owners={"*": ("employee__user",)}, department="employee__user__department",
                           business_unit="employee__user__business_unit", team="employee__user__team",
                           organisation="employee__user__organisation", self_actions=("view",))

    class Meta(PersonDocument.Meta):
        constraints = [models.UniqueConstraint(fields=["employee", "document_type"], name="uniq_employee_document")]


class Separation(AuditedModel):
    class Kind(models.TextChoices):
        RESIGNATION = "RESIGNATION", "Resignation"
        TERMINATION = "TERMINATION", "Termination"
        RETIREMENT = "RETIREMENT", "Retirement"
        CONTRACT_END = "CONTRACT_END", "End of contract"

    class Status(models.TextChoices):
        REQUESTED = "REQUESTED", "Requested"
        ACCEPTED = "ACCEPTED", "Accepted, serving notice"
        COMPLETED = "COMPLETED", "Completed"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"

    OPEN = (Status.REQUESTED, Status.ACCEPTED)

    employee = models.ForeignKey(EmployeeProfile, on_delete=models.CASCADE, related_name="separations")
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.RESIGNATION)
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.REQUESTED, db_index=True)
    notice_date = models.DateField()
    last_working_day = models.DateField()
    reason = models.TextField(blank=True)
    accepted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    accepted_at = models.DateTimeField(null=True, blank=True)
    exit_interview = models.TextField(blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    objects = ScopedQuerySet.as_manager()
    scope_spec = ScopeSpec(module="hr", owners={"*": ("employee__user",)}, department="employee__user__department",
                           business_unit="employee__user__business_unit", team="employee__user__team",
                           organisation="employee__user__organisation", self_actions=("view",))

    class Meta:
        ordering = ["-notice_date", "-id"]
        constraints = [models.UniqueConstraint(fields=["employee"], condition=models.Q(status__in=["REQUESTED",
                                                                                                  "ACCEPTED"]),
                                               name="uniq_open_separation")]


class ClearanceItem(models.Model):
    separation = models.ForeignKey(Separation, on_delete=models.CASCADE, related_name="clearance")
    area = models.CharField(max_length=40, help_text="Who signs it off: Manager, IT, Finance, Admin, HR")
    item = models.CharField(max_length=160)
    done = models.BooleanField(default=False)
    done_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="+")
    done_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["separation", "position", "id"]
