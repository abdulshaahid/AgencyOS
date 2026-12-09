"""Document checklists and visa cases (SRS Module 6 abroad: documents, eligibility, visa process and decision,
travel; Part C: document checklist per pipeline with expiry tracking).

The catalogue (document types, checklist templates) lives here and is shared. The documents themselves and the
visa cases belong to the record they are about, so each division keeps its own table and its own access rules:
``recruitment.CandidateDocument`` / ``recruitment.VisaCase`` and ``admissions.ApplicantDocument`` /
``admissions.StudentVisa`` inherit the abstract models below. ``apps.documents.services`` holds the shared rules.
"""

from django.conf import settings
from django.db import models

from apps.core.base import OrgOwnedModel, TimeStampedModel


class DocumentType(TimeStampedModel):
    class Category(models.TextChoices):
        IDENTITY = "IDENTITY", "Identity & travel"
        EDUCATION = "EDUCATION", "Education"
        EMPLOYMENT = "EMPLOYMENT", "Employment"
        LANGUAGE = "LANGUAGE", "Language test"
        FINANCIAL = "FINANCIAL", "Financial"
        MEDICAL = "MEDICAL", "Medical"
        LEGAL = "LEGAL", "Police & legal"
        APPLICATION = "APPLICATION", "Application"
        OTHER = "OTHER", "Other"

    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=120)
    category = models.CharField(max_length=12, choices=Category.choices, default=Category.OTHER)
    description = models.CharField(max_length=300, blank=True)
    has_number = models.BooleanField(default=False, help_text="Record a document number (passport no., PCC no.)")
    has_expiry = models.BooleanField(default=False, help_text="Track the expiry date and alert before it lapses")
    is_identity = models.BooleanField(default=False,
                                      help_text="Number and scans are shown only to people allowed to see ID documents")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["category", "name"]

    def __str__(self) -> str:
        return self.name


class ChecklistTemplate(TimeStampedModel):
    """The documents a department collects, optionally narrowed to a track (abroad / domestic) or a country."""

    class AppliesTo(models.TextChoices):
        CANDIDATE = "CANDIDATE", "Job candidates"
        APPLICANT = "APPLICANT", "Education students"
        EMPLOYEE = "EMPLOYEE", "Employees"

    name = models.CharField(max_length=120)
    department = models.ForeignKey("orgs.Department", on_delete=models.CASCADE, related_name="checklists")
    applies_to = models.CharField(max_length=10, choices=AppliesTo.choices)
    track = models.CharField(max_length=10, blank=True, help_text="DOMESTIC / ABROAD / INDIA; empty: every track")
    country = models.CharField(max_length=80, blank=True, help_text="Only for this destination; empty: any")
    description = models.CharField(max_length=300, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["department__name", "name"]

    def __str__(self) -> str:
        return self.name


class ChecklistItem(models.Model):
    template = models.ForeignKey(ChecklistTemplate, on_delete=models.CASCADE, related_name="items")
    document_type = models.ForeignKey(DocumentType, on_delete=models.PROTECT, related_name="+")
    is_required = models.BooleanField(default=True)
    min_validity_months = models.PositiveSmallIntegerField(
        default=0, help_text="Must stay valid this many months from today when verified (e.g. passport: 6)")
    instructions = models.CharField(max_length=300, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["template", "position", "id"]
        constraints = [models.UniqueConstraint(fields=["template", "document_type"], name="uniq_checklist_item")]


class DocStatus(models.TextChoices):
    PENDING = "PENDING", "To collect"
    RECEIVED = "RECEIVED", "Received"
    VERIFIED = "VERIFIED", "Verified"
    REJECTED = "REJECTED", "Rejected"
    EXPIRED = "EXPIRED", "Expired"
    WAIVED = "WAIVED", "Not needed"


class PersonDocument(TimeStampedModel):
    """One document of one person. Concrete subclasses add the FK to their owner record."""

    Status = DocStatus

    document_type = models.ForeignKey(DocumentType, on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=9, choices=DocStatus.choices, default=DocStatus.PENDING, db_index=True)
    is_required = models.BooleanField(default=True)
    min_validity_months = models.PositiveSmallIntegerField(default=0)
    number = models.CharField(max_length=60, blank=True)
    issuing_country = models.CharField(max_length=80, blank=True)
    issued_on = models.DateField(null=True, blank=True)
    expires_on = models.DateField(null=True, blank=True, db_index=True)
    attachment = models.ForeignKey("core.Attachment", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    note = models.CharField(max_length=300, blank=True)
    rejection_reason = models.CharField(max_length=300, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    expiry_alerted_on = models.DateField(null=True, blank=True, help_text="Expiry date the last alert was for")

    class Meta:
        abstract = True
        ordering = ["-is_required", "document_type__category", "document_type__name"]

    def __str__(self) -> str:
        return self.document_type.name


class VisaStatus(models.TextChoices):
    PREPARING = "PREPARING", "Preparing file"
    SUBMITTED = "SUBMITTED", "Submitted"
    BIOMETRICS = "BIOMETRICS", "Biometrics / interview"
    UNDER_REVIEW = "UNDER_REVIEW", "Under review"
    APPROVED = "APPROVED", "Approved"
    REFUSED = "REFUSED", "Refused"
    WITHDRAWN = "WITHDRAWN", "Withdrawn"


class VisaType(models.TextChoices):
    EMPLOYMENT = "EMPLOYMENT", "Employment / work"
    STUDENT = "STUDENT", "Student"
    VISIT = "VISIT", "Visit / business"
    DEPENDENT = "DEPENDENT", "Dependent"
    OTHER = "OTHER", "Other"


class VisaCaseBase(OrgOwnedModel):
    """A visa application, from preparing the file to the decision and travel."""

    Status = VisaStatus
    OPEN = (VisaStatus.PREPARING, VisaStatus.SUBMITTED, VisaStatus.BIOMETRICS, VisaStatus.UNDER_REVIEW)
    DECIDED = (VisaStatus.APPROVED, VisaStatus.REFUSED)

    number = models.CharField(max_length=32, unique=True)
    country = models.CharField(max_length=80)
    visa_type = models.CharField(max_length=10, choices=VisaType.choices, default=VisaType.EMPLOYMENT)
    category = models.CharField(max_length=80, blank=True, help_text="Sub-class or category, e.g. Subclass 500")
    status = models.CharField(max_length=12, choices=VisaStatus.choices, default=VisaStatus.PREPARING, db_index=True)
    reference_number = models.CharField(max_length=60, blank=True, help_text="Embassy / VFS application number")
    submitted_on = models.DateField(null=True, blank=True)
    appointment_at = models.DateTimeField(null=True, blank=True)
    decision_on = models.DateField(null=True, blank=True)
    valid_from = models.DateField(null=True, blank=True)
    valid_until = models.DateField(null=True, blank=True)
    refusal_reason = models.CharField(max_length=300, blank=True)
    travel_date = models.DateField(null=True, blank=True)
    travel_details = models.CharField(max_length=300, blank=True, help_text="Flight, PNR, pickup")
    arrived_on = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        abstract = True
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.number} {self.country}"

    @property
    def is_open(self) -> bool:
        return self.status in self.OPEN
