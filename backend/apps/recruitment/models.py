"""Recruitment (SRS Module 6) for FyndBiz Job Consultancy (domestic placements) and FyndBiz Abroad Job
Consultancy (overseas placements with documents, eligibility, visa and travel).

Every record carries its department, so the two consultancies (and every other division) only see their own
candidates, employers and vacancies unless a role or an explicit share says otherwise. One real person is one
``crm.Contact``; registering them as a candidate adds a CANDIDATE relationship for the division.
"""

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex, OpClass
from django.db import models
from django.db.models.functions import Lower, Upper

from apps.core.base import OrgOwnedModel, TimeStampedModel
from apps.documents.models import PersonDocument, VisaCaseBase
from apps.rbac.scoping import ScopeSpec


def _spec(owners: dict) -> ScopeSpec:
    return ScopeSpec(module="recruitment", owners=owners, department="department", business_unit="business_unit",
                     team="team", organisation="organisation")


class Track(models.TextChoices):
    DOMESTIC = "DOMESTIC", "Domestic"
    ABROAD = "ABROAD", "Overseas"


class Qualification(models.TextChoices):
    BELOW_10 = "BELOW_10", "Below Class 10"
    CLASS_10 = "CLASS_10", "Class 10"
    CLASS_12 = "CLASS_12", "Class 12"
    ITI = "ITI", "ITI / trade certificate"
    DIPLOMA = "DIPLOMA", "Diploma"
    GRADUATE = "GRADUATE", "Graduate"
    POSTGRADUATE = "POSTGRADUATE", "Post-graduate"
    DOCTORATE = "DOCTORATE", "Doctorate"


QUALIFICATION_RANK = {q: n for n, q in enumerate(Qualification.values)}


class SalaryPeriod(models.TextChoices):
    MONTH = "MONTH", "per month"
    YEAR = "YEAR", "per year"


class JobCategory(TimeStampedModel):
    name = models.CharField(max_length=80, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "job categories"

    def __str__(self) -> str:
        return self.name


class Skill(TimeStampedModel):
    name = models.CharField(max_length=80)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(Lower("name"), name="uniq_skill_name_ci")]

    def __str__(self) -> str:
        return self.name


class Candidate(OrgOwnedModel):
    class Status(models.TextChoices):
        REGISTERED = "REGISTERED", "Registered"
        VERIFIED = "VERIFIED", "Profile verified"
        PLACED = "PLACED", "Placed"
        ON_HOLD = "ON_HOLD", "On hold"
        INACTIVE = "INACTIVE", "Inactive"

    class Eligibility(models.TextChoices):
        PENDING = "PENDING", "Not checked"
        ELIGIBLE = "ELIGIBLE", "Eligible"
        NOT_ELIGIBLE = "NOT_ELIGIBLE", "Not eligible"

    AVAILABLE = (Status.REGISTERED, Status.VERIFIED)

    code = models.CharField(max_length=24, unique=True)
    contact = models.ForeignKey("crm.Contact", on_delete=models.PROTECT, related_name="candidates")
    lead = models.ForeignKey("crm.Lead", null=True, blank=True, on_delete=models.SET_NULL, related_name="candidates")
    track = models.CharField(max_length=8, choices=Track.choices, default=Track.DOMESTIC)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.REGISTERED, db_index=True)
    headline = models.CharField(max_length=160, blank=True, help_text="e.g. Electrician · 6 years in the Gulf")
    current_title = models.CharField(max_length=120, blank=True)
    current_employer = models.CharField(max_length=160, blank=True)
    experience_years = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    highest_qualification = models.CharField(max_length=12, choices=Qualification.choices,
                                             default=Qualification.CLASS_12)
    categories = models.ManyToManyField(JobCategory, blank=True, related_name="candidates")
    skills = models.ManyToManyField(Skill, blank=True, related_name="candidates")
    languages = models.JSONField(default=list, blank=True)
    preferred_locations = models.JSONField(default=list, blank=True, help_text="Cities or countries")
    willing_to_relocate = models.BooleanField(default=True)
    notice_period_days = models.PositiveSmallIntegerField(default=0)
    current_salary = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                         help_text="Annual, INR")
    expected_salary = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                          help_text="Annual, INR")
    nationality = models.CharField(max_length=60, default="Indian", blank=True)
    registered_on = models.DateField()
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    resume_approved_at = models.DateTimeField(null=True, blank=True)
    resume_approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                           on_delete=models.SET_NULL, related_name="+")
    eligibility = models.CharField(max_length=12, choices=Eligibility.choices, default=Eligibility.PENDING)
    eligibility_note = models.CharField(max_length=300, blank=True)
    eligibility_checked_at = models.DateTimeField(null=True, blank=True)
    eligibility_checked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                               on_delete=models.SET_NULL, related_name="+")
    share_consent = models.BooleanField(default=False, help_text="Agreed to share the profile with employers")
    share_consent_at = models.DateTimeField(null=True, blank=True)
    next_follow_up_on = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    scope_spec = _spec({"*": ("owner",)})

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["contact", "department"], name="uniq_candidate_per_division")]

    def __str__(self) -> str:
        return f"{self.code} {self.contact.name}"

    @property
    def name(self) -> str:
        return self.contact.name


class CandidateExperience(TimeStampedModel):
    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="experiences")
    title = models.CharField(max_length=120)
    employer = models.CharField(max_length=160, blank=True)
    location = models.CharField(max_length=120, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_current = models.BooleanField(default=False)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ["-is_current", "-start_date", "-id"]


class CandidateQualification(TimeStampedModel):
    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="qualifications")
    level = models.CharField(max_length=12, choices=Qualification.choices)
    title = models.CharField(max_length=160, help_text="e.g. B.Tech Mechanical, ITI Electrician")
    institution = models.CharField(max_length=160, blank=True)
    year = models.PositiveSmallIntegerField(null=True, blank=True)
    score = models.CharField(max_length=20, blank=True)

    class Meta:
        ordering = ["-year", "-id"]


class Employer(OrgOwnedModel):
    class Status(models.TextChoices):
        PROSPECT = "PROSPECT", "Prospect"
        ACTIVE = "ACTIVE", "Active"
        INACTIVE = "INACTIVE", "Inactive"

    class FeeBasis(models.TextChoices):
        PERCENT = "PERCENT", "% of first-year salary"
        FIXED = "FIXED", "Fixed per hire"
        NONE = "NONE", "No placement fee"

    code = models.CharField(max_length=24, unique=True)
    name = models.CharField(max_length=160)
    industry = models.CharField(max_length=120, blank=True)
    country = models.CharField(max_length=80, default="India")
    city = models.CharField(max_length=80, blank=True)
    website = models.URLField(blank=True)
    contact = models.ForeignKey("crm.Contact", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="employers")
    contact_name = models.CharField(max_length=120, blank=True)
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=32, blank=True)
    account = models.ForeignKey("clients.Client", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="employers")
    lead = models.ForeignKey("crm.Lead", null=True, blank=True, on_delete=models.SET_NULL, related_name="employers")
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PROSPECT, db_index=True)
    is_verified = models.BooleanField(default=False, help_text="Licence, demand letter or registration checked")
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    verification_note = models.CharField(max_length=300, blank=True)
    fee_basis = models.CharField(max_length=7, choices=FeeBasis.choices, default=FeeBasis.PERCENT)
    fee_value = models.DecimalField(max_digits=12, decimal_places=2, default=0,
                                    help_text="Percent, or rupees per hire")
    replacement_days = models.PositiveSmallIntegerField(default=90, help_text="Free replacement if the hire leaves")
    payment_terms_days = models.PositiveSmallIntegerField(default=30)
    notes = models.TextField(blank=True)

    scope_spec = _spec({"*": ("owner",)})

    class Meta:
        ordering = ["name"]
        indexes = [GinIndex(OpClass(Upper("name"), name="gin_trgm_ops"), name="employer_name_trgm")]

    def __str__(self) -> str:
        return self.name


class Vacancy(OrgOwnedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        OPEN = "OPEN", "Open"
        ON_HOLD = "ON_HOLD", "On hold"
        FILLED = "FILLED", "Filled"
        CLOSED = "CLOSED", "Closed"

    class EmploymentType(models.TextChoices):
        FULL_TIME = "FULL_TIME", "Full-time"
        CONTRACT = "CONTRACT", "Contract"
        PART_TIME = "PART_TIME", "Part-time"
        TEMPORARY = "TEMPORARY", "Temporary"

    code = models.CharField(max_length=24, unique=True)
    employer = models.ForeignKey(Employer, on_delete=models.PROTECT, related_name="vacancies")
    title = models.CharField(max_length=160)
    category = models.ForeignKey(JobCategory, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="vacancies")
    description = models.TextField(blank=True)
    location = models.CharField(max_length=120, blank=True, help_text="City")
    country = models.CharField(max_length=80, default="India")
    openings = models.PositiveSmallIntegerField(default=1)
    employment_type = models.CharField(max_length=10, choices=EmploymentType.choices,
                                       default=EmploymentType.FULL_TIME)
    experience_min = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    experience_max = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    qualification_min = models.CharField(max_length=12, choices=Qualification.choices, blank=True)
    salary_min = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    salary_max = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    salary_currency = models.CharField(max_length=3, default="INR")
    salary_period = models.CharField(max_length=5, choices=SalaryPeriod.choices, default=SalaryPeriod.YEAR)
    benefits = models.CharField(max_length=300, blank=True, help_text="Accommodation, food, air ticket, insurance")
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.OPEN, db_index=True)
    is_verified = models.BooleanField(default=False, help_text="Demand letter / job order checked")
    opened_on = models.DateField(null=True, blank=True)
    closes_on = models.DateField(null=True, blank=True)
    recruiters = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="assigned_vacancies",
                                        help_text="Recruiters working on this vacancy (they can see it)")

    scope_spec = _spec({"view": ("owner", "employer__owner", "recruiters"), "*": ("owner", "employer__owner")})

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "vacancies"
        indexes = [GinIndex(OpClass(Upper("title"), name="gin_trgm_ops"), name="vacancy_title_trgm")]

    def __str__(self) -> str:
        return f"{self.code} {self.title}"


class VacancyRequirement(models.Model):
    class Kind(models.TextChoices):
        SKILL = "SKILL", "Skill"
        LANGUAGE = "LANGUAGE", "Language"
        CERTIFICATE = "CERTIFICATE", "Certificate / licence"

    vacancy = models.ForeignKey(Vacancy, on_delete=models.CASCADE, related_name="requirements")
    kind = models.CharField(max_length=11, choices=Kind.choices, default=Kind.SKILL)
    skill = models.ForeignKey(Skill, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    value = models.CharField(max_length=120, blank=True, help_text="Language or certificate name")
    is_mandatory = models.BooleanField(default=False)
    weight = models.PositiveSmallIntegerField(default=3, help_text="1 (nice to have) – 5 (critical)")

    class Meta:
        ordering = ["-is_mandatory", "-weight", "id"]

    @property
    def label(self) -> str:
        return self.skill.name if self.skill_id else self.value


class Application(OrgOwnedModel):
    """A candidate put forward for a vacancy (SRS: candidate_applications)."""

    class Stage(models.TextChoices):
        SHORTLISTED = "SHORTLISTED", "Shortlisted"
        SUBMITTED = "SUBMITTED", "Submitted to employer"
        INTERVIEW = "INTERVIEW", "Interviewing"
        SELECTED = "SELECTED", "Selected"
        OFFERED = "OFFERED", "Offer made"
        JOINED = "JOINED", "Joined"
        REJECTED = "REJECTED", "Rejected"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"

    OPEN = (Stage.SHORTLISTED, Stage.SUBMITTED, Stage.INTERVIEW, Stage.SELECTED, Stage.OFFERED)

    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="applications")
    vacancy = models.ForeignKey(Vacancy, on_delete=models.PROTECT, related_name="applications")
    stage = models.CharField(max_length=11, choices=Stage.choices, default=Stage.SHORTLISTED, db_index=True)
    match_score = models.PositiveSmallIntegerField(default=0)
    match_detail = models.JSONField(default=dict, blank=True)
    override_reason = models.CharField(max_length=300, blank=True,
                                       help_text="Why the candidate was put forward without a mandatory requirement")
    submitted_at = models.DateTimeField(null=True, blank=True)
    stage_changed_at = models.DateTimeField(null=True, blank=True)
    closed_reason = models.CharField(max_length=300, blank=True)
    closed_at_stage = models.CharField(max_length=11, blank=True)

    scope_spec = _spec({"view": ("owner", "candidate__owner", "vacancy__owner"), "*": ("owner", "candidate__owner")})

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["candidate", "vacancy"], name="uniq_application")]

    def __str__(self) -> str:
        return f"{self.candidate} → {self.vacancy}"

    @property
    def is_open(self) -> bool:
        return self.stage in self.OPEN


class Interview(TimeStampedModel):
    class Mode(models.TextChoices):
        IN_PERSON = "IN_PERSON", "In person"
        VIDEO = "VIDEO", "Video call"
        PHONE = "PHONE", "Phone"

    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        COMPLETED = "COMPLETED", "Completed"
        NO_SHOW = "NO_SHOW", "No-show"
        CANCELLED = "CANCELLED", "Cancelled"

    class Result(models.TextChoices):
        PENDING = "", "Awaiting result"
        PASSED = "PASSED", "Cleared"
        FAILED = "FAILED", "Not cleared"
        ON_HOLD = "ON_HOLD", "On hold"

    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="interviews")
    round = models.PositiveSmallIntegerField(default=1)
    title = models.CharField(max_length=120, default="Interview")
    scheduled_at = models.DateTimeField(db_index=True)
    duration_minutes = models.PositiveSmallIntegerField(default=60)
    mode = models.CharField(max_length=9, choices=Mode.choices, default=Mode.VIDEO)
    location = models.CharField(max_length=300, blank=True, help_text="Address or meeting link")
    interviewer = models.CharField(max_length=160, blank=True, help_text="Employer's interviewer or panel")
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.SCHEDULED, db_index=True)
    result = models.CharField(max_length=7, choices=Result.choices, default=Result.PENDING, blank=True)
    cancel_reason = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["scheduled_at"]


class InterviewFeedback(TimeStampedModel):
    class Source(models.TextChoices):
        EMPLOYER = "EMPLOYER", "Employer"
        CANDIDATE = "CANDIDATE", "Candidate"
        CONSULTANT = "CONSULTANT", "Our recruiter"

    class Recommendation(models.TextChoices):
        STRONG_YES = "STRONG_YES", "Strong yes"
        YES = "YES", "Yes"
        MAYBE = "MAYBE", "Maybe"
        NO = "NO", "No"

    interview = models.ForeignKey(Interview, on_delete=models.CASCADE, related_name="feedback")
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.EMPLOYER)
    given_by = models.CharField(max_length=120, blank=True)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    rating = models.PositiveSmallIntegerField(null=True, blank=True, help_text="1–5")
    recommendation = models.CharField(max_length=10, choices=Recommendation.choices, blank=True)
    strengths = models.TextField(blank=True)
    concerns = models.TextField(blank=True)

    class Meta:
        ordering = ["created_at"]


class Offer(TimeStampedModel):
    class Status(models.TextChoices):
        EXTENDED = "EXTENDED", "Awaiting reply"
        ACCEPTED = "ACCEPTED", "Accepted"
        DECLINED = "DECLINED", "Declined"
        WITHDRAWN = "WITHDRAWN", "Withdrawn"

    application = models.OneToOneField(Application, on_delete=models.CASCADE, related_name="offer")
    position = models.CharField(max_length=160)
    salary = models.DecimalField(max_digits=12, decimal_places=2)
    salary_currency = models.CharField(max_length=3, default="INR")
    salary_period = models.CharField(max_length=5, choices=SalaryPeriod.choices, default=SalaryPeriod.YEAR)
    offered_on = models.DateField()
    respond_by = models.DateField(null=True, blank=True)
    joining_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.EXTENDED)
    responded_on = models.DateField(null=True, blank=True)
    decline_reason = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")


class Placement(OrgOwnedModel):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "In guarantee period"
        COMPLETED = "COMPLETED", "Guarantee completed"
        LEFT = "LEFT", "Left early"

    class FeeStatus(models.TextChoices):
        NONE = "NONE", "No fee"
        TO_INVOICE = "TO_INVOICE", "To invoice"
        INVOICED = "INVOICED", "Invoiced"
        PAID = "PAID", "Paid"
        WAIVED = "WAIVED", "Waived"

    application = models.OneToOneField(Application, on_delete=models.PROTECT, related_name="placement")
    candidate = models.ForeignKey(Candidate, on_delete=models.PROTECT, related_name="placements")
    employer = models.ForeignKey(Employer, on_delete=models.PROTECT, related_name="placements")
    vacancy = models.ForeignKey(Vacancy, on_delete=models.PROTECT, related_name="placements")
    joined_on = models.DateField()
    salary = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    salary_currency = models.CharField(max_length=3, default="INR")
    salary_period = models.CharField(max_length=5, choices=SalaryPeriod.choices, default=SalaryPeriod.YEAR)
    guarantee_until = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    left_on = models.DateField(null=True, blank=True)
    left_reason = models.CharField(max_length=300, blank=True)
    replacement_due = models.BooleanField(default=False)
    placement_fee = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    fee_status = models.CharField(max_length=10, choices=FeeStatus.choices, default=FeeStatus.TO_INVOICE)

    scope_spec = _spec({"*": ("owner", "candidate__owner")})

    class Meta:
        ordering = ["-joined_on", "-id"]


class PlacementCheckIn(models.Model):
    class Outcome(models.TextChoices):
        PENDING = "", "Due"
        SETTLED = "SETTLED", "Settled in"
        CONCERN = "CONCERN", "Concern raised"
        LEFT = "LEFT", "Has left"

    placement = models.ForeignKey(Placement, on_delete=models.CASCADE, related_name="check_ins")
    label = models.CharField(max_length=40)
    due_on = models.DateField(db_index=True)
    outcome = models.CharField(max_length=7, choices=Outcome.choices, default=Outcome.PENDING, blank=True)
    note = models.CharField(max_length=300, blank=True)
    done_at = models.DateTimeField(null=True, blank=True)
    done_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="+")

    class Meta:
        ordering = ["due_on"]


class RegistrationFee(OrgOwnedModel):
    """Charges to candidates, kept apart from employer placement fees (SRS Module 6). Each row stores the legal
    note in force when it was recorded."""

    class Kind(models.TextChoices):
        REGISTRATION = "REGISTRATION", "Registration fee"
        DOCUMENTATION = "DOCUMENTATION", "Documentation charges"
        SERVICE = "SERVICE", "Service charge (overseas)"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        DUE = "DUE", "Due"
        PAID = "PAID", "Paid"
        WAIVED = "WAIVED", "Waived"
        REFUNDED = "REFUNDED", "Refunded"

    class Mode(models.TextChoices):
        UPI = "UPI", "UPI"
        CASH = "CASH", "Cash"
        CARD = "CARD", "Card"
        BANK = "BANK", "Bank transfer"
        CHEQUE = "CHEQUE", "Cheque"

    candidate = models.ForeignKey(Candidate, on_delete=models.PROTECT, related_name="fees")
    kind = models.CharField(max_length=13, choices=Kind.choices, default=Kind.REGISTRATION)
    description = models.CharField(max_length=200, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.DUE, db_index=True)
    due_on = models.DateField(null=True, blank=True)
    paid_on = models.DateField(null=True, blank=True)
    mode = models.CharField(max_length=6, choices=Mode.choices, blank=True)
    reference = models.CharField(max_length=80, blank=True)
    receipt_number = models.CharField(max_length=32, unique=True, null=True, blank=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    legal_note = models.TextField(blank=True)
    acknowledged = models.BooleanField(default=False, help_text="The candidate accepted the written fee terms")
    closed_reason = models.CharField(max_length=300, blank=True, help_text="Why it was waived or refunded")
    closed_on = models.DateField(null=True, blank=True)

    scope_spec = _spec({"*": ("owner", "candidate__owner")})

    class Meta:
        ordering = ["-created_at"]


class CandidateDocument(PersonDocument):
    candidate = models.ForeignKey(Candidate, on_delete=models.CASCADE, related_name="documents")

    scope_spec = ScopeSpec(module="recruitment", owners={"*": ("candidate__owner",)},
                           department="candidate__department", business_unit="candidate__business_unit",
                           team="candidate__team", organisation="candidate__organisation")

    class Meta(PersonDocument.Meta):
        constraints = [models.UniqueConstraint(fields=["candidate", "document_type"], name="uniq_candidate_document")]


class VisaCase(VisaCaseBase):
    candidate = models.ForeignKey(Candidate, on_delete=models.PROTECT, related_name="visas")
    application = models.ForeignKey(Application, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="visas")

    scope_spec = _spec({"*": ("owner", "candidate__owner")})

    class Meta(VisaCaseBase.Meta):
        pass
