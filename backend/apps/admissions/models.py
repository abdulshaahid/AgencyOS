"""Education consultancy (Study Abroad Consultancy and India Education Consultancy): students the consultancy
advises, counselling sessions, institutions and programmes, admission applications through offer, fee payment,
visa (abroad) and confirmed admission, documents, and the consultancy's own service fees (SRS §2.2 departments
5–6, §5 Module 2 pipelines, §8 KPIs).

These are not the academies' students: academies teach their own courses (``apps.academy``); this app places
students at other institutions.
"""

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex, OpClass
from django.db import models
from django.db.models.functions import Upper

from apps.core.base import OrgOwnedModel, TimeStampedModel
from apps.documents.models import PersonDocument, VisaCaseBase
from apps.rbac.scoping import ScopeSpec


def _spec(owners: dict) -> ScopeSpec:
    return ScopeSpec(module="admissions", owners=owners, department="department", business_unit="business_unit",
                     team="team", organisation="organisation")


class Destination(models.TextChoices):
    ABROAD = "ABROAD", "Study abroad"
    INDIA = "INDIA", "India"


class Level(models.TextChoices):
    FOUNDATION = "FOUNDATION", "Foundation / pathway"
    CERTIFICATE = "CERTIFICATE", "Certificate"
    DIPLOMA = "DIPLOMA", "Diploma"
    UG = "UG", "Undergraduate"
    PG = "PG", "Postgraduate"
    DOCTORATE = "DOCTORATE", "Doctorate"


class Institution(OrgOwnedModel):
    class Kind(models.TextChoices):
        UNIVERSITY = "UNIVERSITY", "University"
        COLLEGE = "COLLEGE", "College"
        INSTITUTE = "INSTITUTE", "Institute"
        SCHOOL = "SCHOOL", "School"

    name = models.CharField(max_length=200)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.UNIVERSITY)
    country = models.CharField(max_length=80, default="India")
    city = models.CharField(max_length=80, blank=True)
    website = models.URLField(blank=True)
    is_partner = models.BooleanField(default=False, help_text="Has a representation agreement with us")
    commission_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0,
                                             help_text="Commission on first-year tuition, if a partner")
    contact_name = models.CharField(max_length=120, blank=True)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=32, blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    scope_spec = _spec({"*": ("owner",)})

    class Meta:
        ordering = ["name"]
        indexes = [GinIndex(OpClass(Upper("name"), name="gin_trgm_ops"), name="institution_name_trgm")]

    def __str__(self) -> str:
        return self.name


class Program(TimeStampedModel):
    institution = models.ForeignKey(Institution, on_delete=models.CASCADE, related_name="programs")
    name = models.CharField(max_length=200)
    level = models.CharField(max_length=11, choices=Level.choices, default=Level.PG)
    discipline = models.CharField(max_length=120, blank=True, help_text="e.g. Computer Science")
    duration_months = models.PositiveSmallIntegerField(default=12)
    intakes = models.JSONField(default=list, blank=True, help_text='e.g. ["Sep 2027", "Jan 2028"]')
    tuition_fee = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                      help_text="Per year")
    currency = models.CharField(max_length=3, default="INR")
    application_fee = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    entry_requirements = models.TextField(blank=True)
    english_requirement = models.CharField(max_length=80, blank=True, help_text="e.g. IELTS 6.5 (no band < 6)")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["institution__name", "name"]

    def __str__(self) -> str:
        return f"{self.name} · {self.institution.name}"


class Applicant(OrgOwnedModel):
    """A student the consultancy is placing in a course elsewhere."""

    class Status(models.TextChoices):
        COUNSELLING = "COUNSELLING", "In counselling"
        APPLYING = "APPLYING", "Applying"
        ADMITTED = "ADMITTED", "Admission confirmed"
        ENROLLED = "ENROLLED", "Joined course"
        ON_HOLD = "ON_HOLD", "On hold"
        CLOSED = "CLOSED", "Closed"

    class Qualification(models.TextChoices):
        CLASS_10 = "CLASS_10", "Class 10"
        CLASS_12 = "CLASS_12", "Class 12"
        DIPLOMA = "DIPLOMA", "Diploma"
        GRADUATE = "GRADUATE", "Graduate"
        POSTGRADUATE = "POSTGRADUATE", "Post-graduate"

    ACTIVE = (Status.COUNSELLING, Status.APPLYING, Status.ADMITTED)

    code = models.CharField(max_length=24, unique=True)
    contact = models.ForeignKey("crm.Contact", on_delete=models.PROTECT, related_name="applicants")
    lead = models.ForeignKey("crm.Lead", null=True, blank=True, on_delete=models.SET_NULL, related_name="applicants")
    destination = models.CharField(max_length=6, choices=Destination.choices, default=Destination.INDIA)
    status = models.CharField(max_length=11, choices=Status.choices, default=Status.COUNSELLING, db_index=True)
    preferred_countries = models.JSONField(default=list, blank=True)
    preferred_fields = models.JSONField(default=list, blank=True, help_text="Courses / disciplines of interest")
    level_sought = models.CharField(max_length=11, choices=Level.choices, default=Level.UG)
    target_intake = models.CharField(max_length=40, blank=True, help_text="e.g. Sep 2027")
    budget = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                 help_text="Per year, INR, tuition and living")
    highest_qualification = models.CharField(max_length=12, choices=Qualification.choices,
                                             default=Qualification.CLASS_12)
    academic_score = models.CharField(max_length=20, blank=True, help_text="e.g. 82% or CGPA 8.1")
    graduation_year = models.PositiveSmallIntegerField(null=True, blank=True)
    english_test = models.CharField(max_length=20, blank=True, help_text="IELTS, TOEFL, PTE, Duolingo")
    english_score = models.CharField(max_length=20, blank=True)
    entrance_exam = models.CharField(max_length=40, blank=True, help_text="NEET, JEE, CUET, CAT, GRE, GMAT…")
    entrance_score = models.CharField(max_length=20, blank=True)
    guardian_name = models.CharField(max_length=120, blank=True)
    guardian_phone = models.CharField(max_length=32, blank=True)
    registered_on = models.DateField()
    joined_on = models.DateField(null=True, blank=True, help_text="Started the course / departed")
    next_follow_up_on = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    scope_spec = _spec({"*": ("owner",)})

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["contact", "department"], name="uniq_applicant_per_division")]

    def __str__(self) -> str:
        return f"{self.code} {self.contact.name}"


class CounsellingSession(TimeStampedModel):
    class Mode(models.TextChoices):
        IN_PERSON = "IN_PERSON", "In person"
        PHONE = "PHONE", "Phone"
        VIDEO = "VIDEO", "Video call"

    applicant = models.ForeignKey(Applicant, on_delete=models.CASCADE, related_name="sessions")
    counsellor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    held_at = models.DateTimeField(db_index=True)
    mode = models.CharField(max_length=9, choices=Mode.choices, default=Mode.IN_PERSON)
    duration_minutes = models.PositiveSmallIntegerField(default=30)
    summary = models.TextField()
    recommendations = models.TextField(blank=True, help_text="Countries, courses and institutions suggested")
    next_steps = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-held_at"]


class AdmissionApplication(OrgOwnedModel):
    class Status(models.TextChoices):
        SHORTLISTED = "SHORTLISTED", "Shortlisted"
        SUBMITTED = "SUBMITTED", "Application submitted"
        CONDITIONAL_OFFER = "CONDITIONAL_OFFER", "Conditional offer"
        OFFER = "OFFER", "Unconditional offer"
        ACCEPTED = "ACCEPTED", "Offer accepted"
        FEE_PAID = "FEE_PAID", "Fee / deposit paid"
        CONFIRMED = "CONFIRMED", "Admission confirmed"
        REJECTED = "REJECTED", "Rejected"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"
        DEFERRED = "DEFERRED", "Deferred"

    OPEN = (Status.SHORTLISTED, Status.SUBMITTED, Status.CONDITIONAL_OFFER, Status.OFFER, Status.ACCEPTED,
            Status.FEE_PAID)
    OFFERS = (Status.CONDITIONAL_OFFER, Status.OFFER, Status.ACCEPTED, Status.FEE_PAID, Status.CONFIRMED)

    applicant = models.ForeignKey(Applicant, on_delete=models.CASCADE, related_name="applications")
    program = models.ForeignKey(Program, on_delete=models.PROTECT, related_name="applications")
    institution = models.ForeignKey(Institution, on_delete=models.PROTECT, related_name="applications")
    intake = models.CharField(max_length=40)
    status = models.CharField(max_length=17, choices=Status.choices, default=Status.SHORTLISTED, db_index=True)
    reference = models.CharField(max_length=60, blank=True, help_text="The institution's application number")
    submitted_on = models.DateField(null=True, blank=True)
    offer_on = models.DateField(null=True, blank=True)
    offer_conditions = models.TextField(blank=True)
    offer_expires_on = models.DateField(null=True, blank=True)
    accepted_on = models.DateField(null=True, blank=True)
    fee_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                     help_text="Tuition deposit paid to the institution")
    fee_currency = models.CharField(max_length=3, default="INR")
    fee_paid_on = models.DateField(null=True, blank=True)
    confirmed_on = models.DateField(null=True, blank=True)
    closed_reason = models.CharField(max_length=300, blank=True)
    status_changed_at = models.DateTimeField(null=True, blank=True)

    scope_spec = _spec({"*": ("owner", "applicant__owner")})

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["applicant", "program", "intake"], name="uniq_admission_app")]

    def __str__(self) -> str:
        return f"{self.applicant.code} → {self.program}"

    @property
    def is_open(self) -> bool:
        return self.status in self.OPEN


class ServiceFee(OrgOwnedModel):
    """The consultancy's own charge to the student (counselling, application processing); India Education's
    'fee collections' KPI. Tuition paid to institutions is recorded on the application, not here."""

    class Status(models.TextChoices):
        DUE = "DUE", "Due"
        PARTIAL = "PARTIAL", "Part paid"
        PAID = "PAID", "Paid"
        WAIVED = "WAIVED", "Waived"

    applicant = models.ForeignKey(Applicant, on_delete=models.PROTECT, related_name="service_fees")
    description = models.CharField(max_length=200)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    paid_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    due_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=7, choices=Status.choices, default=Status.DUE, db_index=True)
    waived_reason = models.CharField(max_length=300, blank=True)

    scope_spec = _spec({"*": ("owner", "applicant__owner")})

    class Meta:
        ordering = ["-created_at"]

    @property
    def balance(self):
        return self.amount - self.paid_amount


class ServiceFeePayment(TimeStampedModel):
    class Mode(models.TextChoices):
        UPI = "UPI", "UPI"
        CASH = "CASH", "Cash"
        CARD = "CARD", "Card"
        BANK = "BANK", "Bank transfer"
        CHEQUE = "CHEQUE", "Cheque"

    fee = models.ForeignKey(ServiceFee, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    paid_on = models.DateField()
    mode = models.CharField(max_length=6, choices=Mode.choices)
    reference = models.CharField(max_length=80, blank=True)
    receipt_number = models.CharField(max_length=32, unique=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-paid_on", "-id"]


class ApplicantDocument(PersonDocument):
    applicant = models.ForeignKey(Applicant, on_delete=models.CASCADE, related_name="documents")

    scope_spec = ScopeSpec(module="admissions", owners={"*": ("applicant__owner",)},
                           department="applicant__department", business_unit="applicant__business_unit",
                           team="applicant__team", organisation="applicant__organisation")

    class Meta(PersonDocument.Meta):
        constraints = [models.UniqueConstraint(fields=["applicant", "document_type"], name="uniq_applicant_document")]


class StudentVisa(VisaCaseBase):
    applicant = models.ForeignKey(Applicant, on_delete=models.PROTECT, related_name="visas")
    application = models.ForeignKey(AdmissionApplication, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="visas")

    scope_spec = _spec({"*": ("owner", "applicant__owner")})

    class Meta(VisaCaseBase.Meta):
        pass
