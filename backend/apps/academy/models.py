"""Academy management (SRS Module 5). Each academy is a business unit (FyndAds Academy, Fynd Tech Academy) and
every record carries that unit, so the two academies — and the agency/IT teams next to them — never see each
other's students, fees or results unless a role grants it.
"""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Sum

from apps.core.base import AuditedModel, OrgOwnedModel, TimeStampedModel, default_organisation_id
from apps.rbac.scoping import ScopedQuerySet, ScopeSpec

ZERO = Decimal("0.00")


def _spec(owners: dict, **kw) -> ScopeSpec:
    return ScopeSpec(module="academy", owners=owners, department="department", business_unit="business_unit",
                     organisation="organisation", **kw)


class Academy(AuditedModel):
    organisation = models.ForeignKey("orgs.Organisation", on_delete=models.PROTECT, related_name="+",
                                     default=default_organisation_id)
    business_unit = models.OneToOneField("orgs.BusinessUnit", on_delete=models.PROTECT, related_name="academy")
    department = models.ForeignKey("orgs.Department", on_delete=models.PROTECT, related_name="+")
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=12, unique=True, help_text="Prefix for student and receipt numbers")
    description = models.TextField(blank=True)
    certificate_signatory = models.CharField(max_length=120, blank=True)
    certificate_signatory_title = models.CharField(max_length=120, blank=True)
    is_active = models.BooleanField(default=True)

    objects = ScopedQuerySet.as_manager()
    scope_spec = _spec({"*": ()})

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "academies"

    def __str__(self) -> str:
        return self.name


class _AcademyOwned(OrgOwnedModel):
    """Records that inherit department/business unit from their academy."""

    class Meta:
        abstract = True

    def _place(self, academy):
        self.department_id = academy.department_id
        self.business_unit_id = academy.business_unit_id


class CourseCategory(TimeStampedModel):
    academy = models.ForeignKey(Academy, on_delete=models.CASCADE, related_name="categories")
    name = models.CharField(max_length=80)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["academy", "name"], name="uniq_course_category")]

    def __str__(self) -> str:
        return self.name


class Course(_AcademyOwned):
    class Mode(models.TextChoices):
        CLASSROOM = "CLASSROOM", "Classroom"
        ONLINE = "ONLINE", "Online"
        HYBRID = "HYBRID", "Hybrid"

    academy = models.ForeignKey(Academy, on_delete=models.PROTECT, related_name="courses")
    category = models.ForeignKey(CourseCategory, null=True, blank=True, on_delete=models.SET_NULL, related_name="courses")
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    fee = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    duration_weeks = models.PositiveSmallIntegerField(default=8)
    duration_hours = models.PositiveSmallIntegerField(default=0)
    mode = models.CharField(max_length=10, choices=Mode.choices, default=Mode.CLASSROOM)
    pass_percentage = models.PositiveSmallIntegerField(default=40)
    is_active = models.BooleanField(default=True)

    # Course catalogue: visible across the academy (counsellors sell them); editing needs academy.edit scope.
    scope_spec = _spec({"*": ("owner",)})

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["academy", "code"], name="uniq_course_code")]

    def __str__(self) -> str:
        return self.name


class CourseModule(TimeStampedModel):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="modules")
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    hours = models.PositiveSmallIntegerField(default=0)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["course", "position"]


class Trainer(TimeStampedModel):
    academy = models.ForeignKey(Academy, on_delete=models.CASCADE, related_name="trainers")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="trainer_profiles")
    expertise = models.CharField(max_length=200, blank=True)
    bio = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["user__first_name"]
        constraints = [models.UniqueConstraint(fields=["academy", "user"], name="uniq_trainer")]


class Batch(_AcademyOwned):
    class Status(models.TextChoices):
        PLANNED = "PLANNED", "Planned"
        ONGOING = "ONGOING", "Ongoing"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    academy = models.ForeignKey(Academy, on_delete=models.PROTECT, related_name="batches")
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="batches")
    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=160, blank=True)
    trainer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="trained_batches")
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    days = models.JSONField(default=list, blank=True, help_text='e.g. ["mon","wed","fri"]')
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    capacity = models.PositiveSmallIntegerField(default=25)
    mode = models.CharField(max_length=10, choices=Course.Mode.choices, default=Course.Mode.CLASSROOM)
    location = models.CharField(max_length=160, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PLANNED, db_index=True)

    # Trainers see and run their own batches; counsellors see batches of students they own.
    scope_spec = _spec({"view": ("trainer", "owner", "enrolments__owner"), "*": ("trainer", "owner")})

    class Meta:
        ordering = ["-start_date"]

    def __str__(self) -> str:
        return self.name or self.code


class Student(_AcademyOwned):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        COMPLETED = "COMPLETED", "Completed"
        ALUMNI = "ALUMNI", "Alumni"
        DROPPED = "DROPPED", "Dropped out"

    academy = models.ForeignKey(Academy, on_delete=models.PROTECT, related_name="students")
    contact = models.ForeignKey("crm.Contact", on_delete=models.PROTECT, related_name="students")
    lead = models.ForeignKey("crm.Lead", null=True, blank=True, on_delete=models.SET_NULL, related_name="students")
    code = models.CharField(max_length=24, unique=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    qualification = models.CharField(max_length=160, blank=True)
    institution = models.CharField(max_length=160, blank=True)
    guardian_name = models.CharField(max_length=120, blank=True)
    guardian_phone = models.CharField(max_length=32, blank=True)
    registered_on = models.DateField()
    placement_opt_in = models.BooleanField(default=True)
    notes = models.TextField(blank=True)

    # owner = counsellor. Trainers see students in their batches.
    scope_spec = _spec({"view": ("owner", "enrolments__batch__trainer"), "*": ("owner",)})

    class Meta:
        ordering = ["-registered_on", "-id"]
        constraints = [models.UniqueConstraint(fields=["academy", "contact"], name="uniq_student_per_academy")]

    def __str__(self) -> str:
        return f"{self.code} {self.contact.name}"


class Enrolment(_AcademyOwned):
    class Status(models.TextChoices):
        REGISTERED = "REGISTERED", "Registered"
        PAYMENT_PENDING = "PAYMENT_PENDING", "Payment pending"
        CONFIRMED = "CONFIRMED", "Admission confirmed"
        IN_TRAINING = "IN_TRAINING", "In training"
        COMPLETED = "COMPLETED", "Course completed"
        DROPPED = "DROPPED", "Dropped"
        CANCELLED = "CANCELLED", "Cancelled"

    class Discount(models.TextChoices):
        NONE = "NONE", "No discount"
        PENDING = "PENDING", "Awaiting approval"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    ACTIVE = (Status.REGISTERED, Status.PAYMENT_PENDING, Status.CONFIRMED, Status.IN_TRAINING)

    academy = models.ForeignKey(Academy, on_delete=models.PROTECT, related_name="enrolments")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="enrolments")
    course = models.ForeignKey(Course, on_delete=models.PROTECT, related_name="enrolments")
    batch = models.ForeignKey(Batch, null=True, blank=True, on_delete=models.SET_NULL, related_name="enrolments")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.REGISTERED, db_index=True)
    enrolled_on = models.DateField()
    fee = models.DecimalField(max_digits=12, decimal_places=2, default=0, help_text="List fee at enrolment")
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount_reason = models.CharField(max_length=200, blank=True)
    discount_status = models.CharField(max_length=8, choices=Discount.choices, default=Discount.NONE)
    requested_discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    admission_confirmed_at = models.DateTimeField(null=True, blank=True)
    completed_on = models.DateField(null=True, blank=True)
    final_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)

    scope_spec = _spec({"view": ("owner", "batch__trainer"), "*": ("owner",)})

    class Meta:
        ordering = ["-enrolled_on", "-id"]

    def __str__(self) -> str:
        return f"{self.student} · {self.course}"

    @property
    def net_fee(self) -> Decimal:
        return (self.fee or ZERO) - (self.discount or ZERO)

    def paid_total(self) -> Decimal:
        paid = self.payments.aggregate(t=Sum("amount"))["t"] or ZERO
        refunded = self.refunds.filter(status=Refund.Status.PAID).aggregate(t=Sum("amount"))["t"] or ZERO
        return paid - refunded

    def balance(self) -> Decimal:
        return self.net_fee - (self.payments.aggregate(t=Sum("amount"))["t"] or ZERO)


class FeeInstallment(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Due"
        PARTIAL = "PARTIAL", "Part paid"
        PAID = "PAID", "Paid"
        OVERDUE = "OVERDUE", "Overdue"
        WAIVED = "WAIVED", "Waived"

    enrolment = models.ForeignKey(Enrolment, on_delete=models.CASCADE, related_name="installments")
    number = models.PositiveSmallIntegerField()
    due_date = models.DateField(db_index=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    paid_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING, db_index=True)

    class Meta:
        ordering = ["enrolment", "number"]
        constraints = [models.UniqueConstraint(fields=["enrolment", "number"], name="uniq_installment_number")]

    # Automation context helpers
    @property
    def department(self):
        return self.enrolment.department

    @property
    def business_unit(self):
        return self.enrolment.business_unit

    @property
    def owner(self):
        return self.enrolment.owner


class FeePayment(TimeStampedModel):
    """A receipt. Immutable once recorded: corrections are refunds (Finance in Stage 4 adds reversals)."""

    class Mode(models.TextChoices):
        CASH = "CASH", "Cash"
        UPI = "UPI", "UPI"
        CARD = "CARD", "Card"
        BANK = "BANK", "Bank transfer"
        CHEQUE = "CHEQUE", "Cheque"
        ONLINE = "ONLINE", "Online gateway"

    enrolment = models.ForeignKey(Enrolment, on_delete=models.PROTECT, related_name="payments")
    installment = models.ForeignKey(FeeInstallment, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="payments")
    receipt_no = models.CharField(max_length=40, unique=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    paid_on = models.DateField(db_index=True)
    mode = models.CharField(max_length=7, choices=Mode.choices, default=Mode.UPI)
    reference = models.CharField(max_length=120, blank=True)
    notes = models.CharField(max_length=255, blank=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-paid_on", "-id"]


class Refund(TimeStampedModel):
    class Status(models.TextChoices):
        REQUESTED = "REQUESTED", "Awaiting approval"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"
        PAID = "PAID", "Refunded"

    enrolment = models.ForeignKey(Enrolment, on_delete=models.PROTECT, related_name="refunds")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reason = models.CharField(max_length=300)
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.REQUESTED)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    paid_on = models.DateField(null=True, blank=True)
    mode = models.CharField(max_length=7, choices=FeePayment.Mode.choices, blank=True)
    reference = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["-created_at"]


class Session(TimeStampedModel):
    """A timetable slot of a batch."""

    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="sessions")
    module = models.ForeignKey(CourseModule, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    date = models.DateField(db_index=True)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    topic = models.CharField(max_length=200, blank=True)
    trainer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="+")
    is_cancelled = models.BooleanField(default=False)
    attendance_taken = models.BooleanField(default=False)

    class Meta:
        ordering = ["date", "start_time"]


class StudentAttendance(models.Model):
    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        LATE = "LATE", "Late"
        ABSENT = "ABSENT", "Absent"
        EXCUSED = "EXCUSED", "Excused"

    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="attendance")
    enrolment = models.ForeignKey(Enrolment, on_delete=models.CASCADE, related_name="attendance")
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PRESENT)
    marked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    marked_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["session", "enrolment"], name="uniq_student_attendance")]


class Assessment(TimeStampedModel):
    class Kind(models.TextChoices):
        ASSIGNMENT = "ASSIGNMENT", "Assignment"
        QUIZ = "QUIZ", "Quiz"
        EXAM = "EXAM", "Examination"
        PROJECT = "PROJECT", "Project"

    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="assessments")
    title = models.CharField(max_length=160)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.ASSIGNMENT)
    max_marks = models.DecimalField(max_digits=6, decimal_places=2, default=100)
    weight = models.PositiveSmallIntegerField(default=1, help_text="Relative weight in the final score")
    due_date = models.DateField(null=True, blank=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["due_date", "id"]


class AssessmentResult(TimeStampedModel):
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="results")
    enrolment = models.ForeignKey(Enrolment, on_delete=models.CASCADE, related_name="results")
    marks = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=10, choices=[("SUBMITTED", "Submitted"), ("MISSING", "Not submitted"),
                                                      ("EXEMPT", "Exempt")], default="SUBMITTED")
    feedback = models.TextField(blank=True)
    graded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["assessment", "enrolment"], name="uniq_assessment_result")]


class Certificate(TimeStampedModel):
    enrolment = models.OneToOneField(Enrolment, on_delete=models.PROTECT, related_name="certificate")
    number = models.CharField(max_length=40, unique=True)
    verification_code = models.CharField(max_length=16, unique=True)
    issued_on = models.DateField()
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    grade = models.CharField(max_length=20, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_reason = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-issued_on"]


class Placement(_AcademyOwned):
    class Status(models.TextChoices):
        ASSISTING = "ASSISTING", "Assisting"
        INTERVIEWING = "INTERVIEWING", "Interviewing"
        PLACED = "PLACED", "Placed"
        NOT_PLACED = "NOT_PLACED", "Not placed"
        OPTED_OUT = "OPTED_OUT", "Opted out"

    academy = models.ForeignKey(Academy, on_delete=models.PROTECT, related_name="placements")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="placements")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ASSISTING)
    company = models.CharField(max_length=160, blank=True)
    role_title = models.CharField(max_length=120, blank=True)
    annual_package = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    placed_on = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    scope_spec = _spec({"*": ("owner", "student__owner")})

    class Meta:
        ordering = ["-created_at"]


class AcademyExpense(_AcademyOwned):
    """Direct academy costs for its independent P&L (trainer fees, venue, marketing). Superseded by the general
    ledger in Stage 4, which will import these."""

    class Category(models.TextChoices):
        TRAINER = "TRAINER", "Trainer fees"
        VENUE = "VENUE", "Venue & infrastructure"
        MARKETING = "MARKETING", "Marketing"
        MATERIAL = "MATERIAL", "Course material"
        SOFTWARE = "SOFTWARE", "Software & tools"
        OTHER = "OTHER", "Other"

    academy = models.ForeignKey(Academy, on_delete=models.PROTECT, related_name="expenses")
    batch = models.ForeignKey(Batch, null=True, blank=True, on_delete=models.SET_NULL, related_name="expenses")
    date = models.DateField(db_index=True)
    category = models.CharField(max_length=10, choices=Category.choices, default=Category.OTHER)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    description = models.CharField(max_length=255, blank=True)

    scope_spec = _spec({"*": ("owner",)})

    class Meta:
        ordering = ["-date"]
