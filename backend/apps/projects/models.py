from django.conf import settings
from django.contrib.postgres.indexes import GinIndex, OpClass
from django.db.models.functions import Upper
from django.db import models
from django.db.models import Max

from apps.core.base import default_organisation_id
from apps.rbac.scoping import ScopedQuerySet, ScopeSpec


class Priority(models.TextChoices):
    LOW = "LOW", "Low"
    MEDIUM = "MEDIUM", "Medium"
    HIGH = "HIGH", "High"
    URGENT = "URGENT", "Urgent"


class Project(models.Model):
    class Status(models.TextChoices):
        PLANNING = "PLANNING", "Planning"
        ACTIVE = "ACTIVE", "Active"
        ON_HOLD = "ON_HOLD", "On hold"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    class Billing(models.TextChoices):
        FIXED = "FIXED", "Fixed price"
        TIME_AND_MATERIALS = "TM", "Time & materials"
        RETAINER = "RETAINER", "Retainer"
        NON_BILLABLE = "NON_BILLABLE", "Non-billable"

    OPEN_STATUSES = (Status.PLANNING, Status.ACTIVE, Status.ON_HOLD)

    name = models.CharField(max_length=160)
    key = models.CharField(max_length=6, unique=True, help_text="Short prefix used for task codes, e.g. WEB")
    description = models.TextField(blank=True)
    client = models.ForeignKey("clients.Client", on_delete=models.PROTECT, related_name="projects")
    organisation = models.ForeignKey("orgs.Organisation", on_delete=models.PROTECT, related_name="+",
                                     default=default_organisation_id)
    department = models.ForeignKey(
        "orgs.Department", null=True, blank=True, on_delete=models.SET_NULL, related_name="projects"
    )
    business_unit = models.ForeignKey(
        "orgs.BusinessUnit", null=True, blank=True, on_delete=models.SET_NULL, related_name="projects"
    )
    custom_data = models.JSONField(default=dict, blank=True)
    version = models.PositiveIntegerField(default=1)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="managed_projects"
    )
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="projects")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PLANNING, db_index=True)
    priority = models.CharField(max_length=8, choices=Priority.choices, default=Priority.MEDIUM)
    start_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)
    budget_hours = models.DecimalField(max_digits=8, decimal_places=1, default=0)
    billable = models.BooleanField(default=True)
    color = models.CharField(max_length=9, default="#6366f1")
    # IT project extensions (Stage 2). Money is excluding GST; GST is applied when invoicing (Stage 4).
    billing_type = models.CharField(max_length=12, choices=Billing.choices, default=Billing.FIXED)
    contract_value = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    hourly_rate = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True,
                                      help_text="Billing rate for time & materials projects")
    lead = models.ForeignKey("crm.Lead", null=True, blank=True, on_delete=models.SET_NULL, related_name="projects")
    qa_required = models.BooleanField(default=False, help_text="Tasks need a passed QA check before they're done")
    delivered_on = models.DateField(null=True, blank=True)
    maintenance_until = models.DateField(null=True, blank=True, help_text="End of the maintenance / AMC period")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ScopedQuerySet.as_manager()

    # Members see a project; only its manager (own scope) edits it.
    scope_spec = ScopeSpec(module="projects", owners={"view": ("manager", "members"), "*": ("manager",)},
                           department="department", business_unit="business_unit", organisation="organisation")

    class Meta:
        ordering = ["-updated_at"]
        indexes = [GinIndex(OpClass(Upper("name"), name="gin_trgm_ops"), name="project_name_trgm")]

    def save(self, *args, **kwargs):
        if self.pk and not kwargs.get("update_fields"):
            self.version = (self.version or 0) + 1
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name

    def is_participant(self, user) -> bool:
        return self.manager_id == user.pk or self.members.filter(pk=user.pk).exists()


class Task(models.Model):
    class Status(models.TextChoices):
        BACKLOG = "BACKLOG", "Backlog"
        TODO = "TODO", "To do"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        IN_REVIEW = "IN_REVIEW", "In review"
        CHANGES_REQUESTED = "CHANGES_REQUESTED", "Changes requested"
        DONE = "DONE", "Done"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="tasks")
    number = models.PositiveIntegerField(editable=False)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.TODO, db_index=True)
    priority = models.CharField(max_length=8, choices=Priority.choices, default=Priority.MEDIUM, db_index=True)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="assigned_tasks"
    )
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="reported_tasks"
    )
    start_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True, db_index=True)
    estimate_hours = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True)
    labels = models.JSONField(default=list, blank=True)
    position = models.FloatField(default=0, help_text="Ordering within a board column")
    milestone = models.ForeignKey("projects.Milestone", null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="tasks")
    qa_status = models.CharField(max_length=10, choices=[("NOT_TESTED", "Not tested"), ("PASSED", "QA passed"),
                                                         ("FAILED", "QA failed")], default="NOT_TESTED")
    qa_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="+")
    qa_at = models.DateTimeField(null=True, blank=True)
    qa_note = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ScopedQuerySet.as_manager()

    # Tasks follow their project: project members see them, the project manager manages them.
    scope_spec = ScopeSpec(module="projects",
                           owners={"view": ("project__manager", "project__members", "assignee"),
                                   "*": ("project__manager",)},
                           department="project__department", business_unit="project__business_unit")

    class Meta:
        ordering = ["position", "-created_at"]
        constraints = [models.UniqueConstraint(fields=["project", "number"], name="uniq_task_number_per_project")]
        indexes = [models.Index(fields=["project", "status", "position"]),
                   GinIndex(OpClass(Upper("title"), name="gin_trgm_ops"), name="task_title_trgm")]

    def __str__(self) -> str:
        return f"{self.code} {self.title}"

    @property
    def code(self) -> str:
        return f"{self.project.key}-{self.number}"

    def save(self, *args, **kwargs):
        if not self.number:
            # Row-lock the project to serialise number allocation.
            Project.objects.select_for_update().filter(pk=self.project_id).first()
            last = Task.objects.filter(project_id=self.project_id).aggregate(m=Max("number"))["m"] or 0
            self.number = last + 1
        super().save(*args, **kwargs)


class ChecklistItem(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="checklist")
    title = models.CharField(max_length=255)
    is_done = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position", "id"]


class Comment(models.Model):
    class Kind(models.TextChoices):
        COMMENT = "COMMENT", "Comment"
        REVIEW = "REVIEW", "Review note"

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="task_comments")
    kind = models.CharField(max_length=8, choices=Kind.choices, default=Kind.COMMENT)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]


# ---------------------------------------------------------------------------- IT project extensions (Stage 2)
def _project_spec(extra_view=(), extra_edit=()):
    """Sub-records follow their project: members see them, the project manager (or a scoped grant) edits."""
    return ScopeSpec(module="projects",
                     owners={"view": ("project__manager", "project__members", *extra_view),
                             "*": ("project__manager", *extra_edit)},
                     department="project__department", business_unit="project__business_unit",
                     organisation="project__organisation")


class Milestone(models.Model):
    class Status(models.TextChoices):
        PLANNED = "PLANNED", "Planned"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        AWAITING_APPROVAL = "AWAITING_APPROVAL", "Awaiting client approval"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="milestones")
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    position = models.PositiveSmallIntegerField(default=0)
    start_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True, db_index=True)
    status = models.CharField(max_length=18, choices=Status.choices, default=Status.PLANNED, db_index=True)
    completed_on = models.DateField(null=True, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True,
                                 help_text="Amount billable when the milestone is completed")
    requires_client_approval = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ScopedQuerySet.as_manager()
    scope_spec = _project_spec()

    class Meta:
        ordering = ["position", "due_date", "id"]

    def __str__(self) -> str:
        return self.name

    @property
    def on_time(self) -> bool | None:
        if self.status != self.Status.COMPLETED or not self.due_date or not self.completed_on:
            return None
        return self.completed_on <= self.due_date


class Deliverable(models.Model):
    """Something handed to the client for sign-off. Client decisions are recorded by staff (with evidence
    attached) until the client portal ships."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Not started"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        SUBMITTED = "SUBMITTED", "With client for approval"
        APPROVED = "APPROVED", "Approved by client"
        CHANGES_REQUESTED = "CHANGES_REQUESTED", "Client asked for changes"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="deliverables")
    milestone = models.ForeignKey(Milestone, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="deliverables")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=18, choices=Status.choices, default=Status.PENDING, db_index=True)
    round = models.PositiveSmallIntegerField(default=0, help_text="How many times it has been sent to the client")
    submitted_at = models.DateTimeField(null=True, blank=True)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="+")
    decided_on = models.DateField(null=True, blank=True)
    decided_by_name = models.CharField(max_length=120, blank=True, help_text="Client person who decided")
    decision_note = models.TextField(blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    rating = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Client satisfaction 1–5")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ScopedQuerySet.as_manager()
    scope_spec = _project_spec()

    class Meta:
        ordering = ["due_date", "id"]

    def __str__(self) -> str:
        return self.title


class Issue(models.Model):
    """A bug found in testing, by the client or in production."""

    class Severity(models.TextChoices):
        CRITICAL = "CRITICAL", "Critical"
        MAJOR = "MAJOR", "Major"
        MINOR = "MINOR", "Minor"
        TRIVIAL = "TRIVIAL", "Trivial"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        FIXED = "FIXED", "Fixed, to verify"
        CLOSED = "CLOSED", "Verified & closed"
        WONT_FIX = "WONT_FIX", "Won't fix"

    class Source(models.TextChoices):
        QA = "QA", "QA / testing"
        CLIENT = "CLIENT", "Client"
        PRODUCTION = "PRODUCTION", "Production / support"
        INTERNAL = "INTERNAL", "Internal"

    OPEN_STATUSES = (Status.OPEN, Status.IN_PROGRESS, Status.FIXED)

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="issues")
    number = models.PositiveIntegerField(editable=False)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    steps = models.TextField(blank=True, help_text="Steps to reproduce")
    severity = models.CharField(max_length=8, choices=Severity.choices, default=Severity.MAJOR, db_index=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN, db_index=True)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.QA)
    environment = models.CharField(max_length=80, blank=True, help_text="e.g. staging, production, iOS 18")
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
                                    related_name="reported_issues")
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="assigned_issues")
    task = models.ForeignKey(Task, null=True, blank=True, on_delete=models.SET_NULL, related_name="issues")
    milestone = models.ForeignKey(Milestone, null=True, blank=True, on_delete=models.SET_NULL, related_name="issues")
    fixed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+")
    fixed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")
    closed_at = models.DateTimeField(null=True, blank=True)
    reopen_count = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ScopedQuerySet.as_manager()
    scope_spec = _project_spec(extra_view=("assignee", "reported_by"), extra_edit=("assignee",))

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["project", "number"], name="uniq_issue_number_per_project")]
        indexes = [GinIndex(OpClass(Upper("title"), name="gin_trgm_ops"), name="issue_title_trgm")]

    def __str__(self) -> str:
        return f"{self.code} {self.title}"

    @property
    def code(self) -> str:
        return f"{self.project.key}-BUG-{self.number}"

    def save(self, *args, **kwargs):
        if not self.number:
            Project.objects.select_for_update().filter(pk=self.project_id).first()
            last = Issue.objects.filter(project_id=self.project_id).aggregate(m=Max("number"))["m"] or 0
            self.number = last + 1
        super().save(*args, **kwargs)


class ProjectPayment(models.Model):
    """One line of the client payment schedule (advance, milestone, final…), excluding GST."""

    class Kind(models.TextChoices):
        ADVANCE = "ADVANCE", "Advance"
        MILESTONE = "MILESTONE", "Milestone"
        FINAL = "FINAL", "Final payment"
        RETAINER = "RETAINER", "Retainer"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PARTIAL = "PARTIAL", "Part paid"
        PAID = "PAID", "Paid"
        OVERDUE = "OVERDUE", "Overdue"
        CANCELLED = "CANCELLED", "Cancelled"

    OPEN_STATUSES = (Status.PENDING, Status.PARTIAL, Status.OVERDUE)

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="payments")
    milestone = models.ForeignKey(Milestone, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="payments")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.MILESTONE)
    label = models.CharField(max_length=160)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    due_date = models.DateField(null=True, blank=True, db_index=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    received_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    position = models.PositiveSmallIntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ScopedQuerySet.as_manager()
    scope_spec = _project_spec()

    class Meta:
        ordering = ["position", "due_date", "id"]

    def __str__(self) -> str:
        return f"{self.project.key} · {self.label}"

    @property
    def outstanding(self):
        return max(self.amount - self.received_amount, 0) if self.status != self.Status.CANCELLED else 0

    # Keeps the automation context's assignee/department pointing at the project.
    @property
    def owner(self):
        return self.project.manager

    @property
    def department(self):
        return self.project.department

    @property
    def business_unit(self):
        return self.project.business_unit


class ProjectReceipt(models.Model):
    class Mode(models.TextChoices):
        BANK = "BANK", "Bank transfer"
        UPI = "UPI", "UPI"
        CHEQUE = "CHEQUE", "Cheque"
        CARD = "CARD", "Card"
        CASH = "CASH", "Cash"

    project = models.ForeignKey(Project, on_delete=models.PROTECT, related_name="receipts")
    payment = models.ForeignKey(ProjectPayment, on_delete=models.PROTECT, related_name="receipts")
    number = models.CharField(max_length=40, unique=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    received_on = models.DateField()
    mode = models.CharField(max_length=8, choices=Mode.choices, default=Mode.BANK)
    reference = models.CharField(max_length=120, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    objects = ScopedQuerySet.as_manager()
    scope_spec = _project_spec()

    class Meta:
        ordering = ["-received_on", "-id"]


class ProjectExpense(models.Model):
    """A direct project cost (software, hosting, contractors…). Counts towards profitability once approved."""

    class Category(models.TextChoices):
        SOFTWARE = "SOFTWARE", "Software & licences"
        HOSTING = "HOSTING", "Hosting & cloud"
        CONTRACTOR = "CONTRACTOR", "Contractor / freelancer"
        TRAVEL = "TRAVEL", "Travel"
        HARDWARE = "HARDWARE", "Hardware & devices"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Waiting for approval"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    project = models.ForeignKey(Project, on_delete=models.PROTECT, related_name="expenses")
    date = models.DateField()
    category = models.CharField(max_length=10, choices=Category.choices, default=Category.OTHER)
    description = models.CharField(max_length=255)
    vendor = models.CharField(max_length=160, blank=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING, db_index=True)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
                                     related_name="+")
    approval = models.ForeignKey("approvals.ApprovalRequest", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+")
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ScopedQuerySet.as_manager()
    scope_spec = _project_spec(extra_view=("submitted_by",))

    class Meta:
        ordering = ["-date", "-id"]

    def __str__(self) -> str:
        return f"{self.project.key} · {self.description}"
