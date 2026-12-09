"""What KPIs can measure. Each source is one table with the fields a KPI may filter on, aggregate and date by,
and the paths that place a row in the organisation (department, business unit, team, person). Seeded KPIs and
custom ones built in the UI use the same catalogue, so a custom KPI can never reach a field that isn't listed here.
"""

from dataclasses import dataclass, field

from django.apps import apps
from django.db.models import F, Q
from django.db.models.functions import Now


@dataclass(frozen=True)
class Source:
    key: str
    label: str
    model: str  # app_label.Model
    dates: dict[str, str]  # field path -> label; the first is the default
    scope: dict[str, str]  # department / business_unit / team / user -> field path
    filters: dict[str, str] = field(default_factory=dict)  # field path -> label
    numbers: dict[str, str] = field(default_factory=dict)  # summable / averageable field path -> label
    distinct: dict[str, str] = field(default_factory=dict)  # count-distinct field path -> label
    flags: dict[str, tuple[str, Q]] = field(default_factory=dict)  # named conditions -> (label, Q)
    manager: str = "objects"

    def queryset(self):
        return getattr(apps.get_model(self.model), self.manager).all()


def _org(prefix=""):
    p = f"{prefix}__" if prefix else ""
    return {"department": f"{p}department", "business_unit": f"{p}business_unit", "team": f"{p}team",
            "user": f"{p}owner"}


SOURCES: dict[str, Source] = {s.key: s for s in (
    Source("leads", "Leads", "crm.Lead", {"created_at": "Created", "converted_at": "Converted",
                                          "closed_at": "Closed", "assigned_at": "Assigned"}, _org(),
           filters={"status": "Status", "source__name": "Source", "priority": "Priority",
                    "campaign__name": "Campaign", "origin_department__code": "Originating department"},
           numbers={"expected_revenue": "Expected revenue", "score": "Score"},
           distinct={"contact": "Person (counts each person once)"},
           flags={"open": ("Still open", Q(status__in=["NEW", "CONTACTED", "QUALIFIED"])),
                  "qualified": ("Qualified or won", Q(status__in=["QUALIFIED", "WON"])),
                  "first_contact_late": ("First contact missed its SLA", Q(sla_breached_at__isnull=False))}),
    Source("activities", "Follow-ups & activities", "crm.Activity",
           {"completed_at": "Completed", "due_at": "Due", "created_at": "Created"}, _org(),
           filters={"kind": "Kind", "status": "Status", "outcome": "Outcome", "direction": "Direction"},
           numbers={"rating": "Rating (feedback)", "duration_minutes": "Duration (minutes)"},
           flags={"done": ("Done", Q(status="DONE")),
                  "due_by_now": ("Due by now (not cancelled)", ~Q(status="CANCELLED") & Q(due_at__lte=Now()))}),
    Source("quotations", "Quotations & proposals", "sales.Quotation",
           {"sent_at": "Sent", "issue_date": "Issued", "decided_at": "Decided", "created_at": "Created"}, _org(),
           filters={"status": "Status"}, numbers={"total": "Total"},
           flags={"sent": ("Sent to the client", Q(sent_at__isnull=False))}),
    Source("projects", "IT projects", "projects.Project",
           {"created_at": "Created", "start_date": "Started", "delivered_on": "Delivered", "due_date": "Due"},
           {"department": "department", "business_unit": "business_unit", "user": "manager"},
           filters={"status": "Status", "billing_type": "Billing"}, numbers={"contract_value": "Contract value"},
           flags={"on_time": ("Delivered on or before the due date",
                              Q(delivered_on__isnull=False, due_date__isnull=False, delivered_on__lte=F("due_date"))),
                  "delivered": ("Delivered", Q(delivered_on__isnull=False))}),
    Source("tasks", "Tasks", "projects.Task", {"completed_at": "Completed", "due_date": "Due", "created_at": "Created"},
           {"department": "project__department", "business_unit": "project__business_unit",
            "team": "assignee__team", "user": "assignee"},
           filters={"status": "Status", "priority": "Priority"}, numbers={"estimate_hours": "Estimate (hours)"},
           flags={"done": ("Done", Q(status="DONE")), "assigned": ("Assigned to someone", Q(assignee__isnull=False))}),
    Source("tickets", "Support tickets", "support.SupportTicket",
           {"created_at": "Opened", "resolved_at": "Resolved"},
           {"department": "department", "business_unit": "business_unit", "team": "team", "user": "assignee"},
           filters={"status": "Status", "priority": "Priority", "category": "Category"},
           numbers={"csat": "Satisfaction (1–5)"},
           flags={"breached": ("SLA breached", Q(resolution_breached_at__isnull=False) |
                               Q(response_breached_at__isnull=False))}),
    Source("clients", "Clients", "clients.Client", {"created_at": "Added"},
           {"department": "department", "business_unit": "business_unit", "user": "account_manager"},
           filters={"status": "Status", "industry": "Industry"}, numbers={"monthly_retainer": "Monthly retainer"}),
    Source("enrolments", "Academy enrolments", "academy.Enrolment",
           {"enrolled_on": "Registered", "admission_confirmed_at": "Admission confirmed", "completed_on": "Completed"},
           _org(), filters={"status": "Status", "course__name": "Course", "batch__code": "Batch"},
           numbers={"fee": "Fee", "final_score": "Final score"},
           flags={"paid_admission": ("Admission confirmed", Q(admission_confirmed_at__isnull=False)),
                  "active": ("In a running batch", Q(status__in=["CONFIRMED", "IN_TRAINING"]))}),
    Source("batches", "Academy batches", "academy.Batch", {"start_date": "Starts", "end_date": "Ends"}, _org(),
           filters={"status": "Status", "mode": "Mode"}, numbers={"capacity": "Seats"},
           flags={"running": ("Running or about to start", Q(status__in=["PLANNED", "ONGOING"]))}),
    Source("academy_fees", "Academy fee payments", "academy.FeePayment", {"paid_on": "Paid"},
           _org("enrolment"), filters={"mode": "Mode"}, numbers={"amount": "Amount"}),
    Source("student_attendance", "Academy class attendance", "academy.StudentAttendance", {"session__date": "Class date"},
           _org("enrolment"), filters={"status": "Status"},
           flags={"present": ("Present or late", Q(status__in=["PRESENT", "LATE"]))}),
    Source("academy_placements", "Academy placement assistance", "academy.Placement", {"placed_on": "Placed",
                                                                                      "created_at": "Started"},
           _org(), filters={"status": "Status"}, numbers={"annual_package": "Annual package"}),
    Source("candidates", "Candidates", "recruitment.Candidate",
           {"registered_on": "Registered", "verified_at": "Verified", "created_at": "Created"}, _org(),
           filters={"status": "Status", "track": "Track"},
           flags={"verified": ("Verified profile", Q(verified_at__isnull=False))}),
    Source("employers", "Employers", "recruitment.Employer", {"created_at": "Added", "verified_at": "Verified"}, _org(),
           filters={"status": "Status", "country": "Country"},
           flags={"verified": ("Verified employer", Q(is_verified=True))}),
    Source("vacancies", "Vacancies", "recruitment.Vacancy", {"opened_on": "Opened", "created_at": "Created"}, _org(),
           filters={"status": "Status", "country": "Country", "employment_type": "Type"},
           numbers={"openings": "Openings"}, flags={"verified": ("Verified vacancy", Q(is_verified=True))}),
    Source("job_applications", "Job applications", "recruitment.Application",
           {"submitted_at": "Submitted to employer", "stage_changed_at": "Stage changed", "created_at": "Shortlisted"},
           _org(), filters={"stage": "Stage", "candidate__track": "Track"},
           flags={"submitted": ("Submitted to the employer", Q(submitted_at__isnull=False)),
                  "offered": ("Offered or joined", Q(stage__in=["OFFERED", "JOINED"]))}),
    Source("interviews", "Interviews", "recruitment.Interview", {"scheduled_at": "Scheduled"},
           _org("application"), filters={"status": "Status", "result": "Result", "mode": "Mode"}),
    Source("placements", "Job placements", "recruitment.Placement", {"joined_on": "Joined", "created_at": "Placed"},
           _org(), filters={"status": "Status", "fee_status": "Fee status"}, numbers={"placement_fee": "Placement fee"}),
    Source("applicants", "Education students", "admissions.Applicant",
           {"registered_on": "Registered", "joined_on": "Joined", "created_at": "Created"}, _org(),
           filters={"status": "Status", "destination": "Destination"}),
    Source("admission_applications", "Admission applications", "admissions.AdmissionApplication",
           {"submitted_on": "Submitted", "offer_on": "Offer", "confirmed_on": "Confirmed", "created_at": "Created"},
           _org(), filters={"status": "Status", "institution__country": "Country"},
           numbers={"fee_amount": "Tuition fee"},
           flags={"submitted": ("Submitted", Q(submitted_on__isnull=False)),
                  "offer": ("Offer received", Q(offer_on__isnull=False)),
                  "confirmed": ("Admission confirmed", Q(confirmed_on__isnull=False))}),
    Source("student_visas", "Student visas", "admissions.StudentVisa", {"decision_on": "Decided",
                                                                        "submitted_on": "Submitted"}, _org(),
           filters={"status": "Status", "country": "Country"},
           flags={"decided": ("Decided", Q(status__in=["APPROVED", "REFUSED"])),
                  "approved": ("Approved", Q(status="APPROVED"))}),
    Source("service_fees", "Education service fee payments", "admissions.ServiceFeePayment", {"paid_on": "Paid"},
           _org("fee"), filters={"mode": "Mode"}, numbers={"amount": "Amount"}),
    Source("receipts", "Receipts (finance)", "finance.Receipt", {"date": "Date"},
           {"department": "department", "business_unit": "business_unit", "user": "owner"},
           filters={"mode": "Mode"}, numbers={"amount": "Amount"},
           flags={"live": ("Not cancelled", Q(is_cancelled=False))}),
    Source("invoices", "Invoices (finance)", "finance.Invoice", {"date": "Date", "due_date": "Due"},
           {"department": "department", "business_unit": "business_unit", "user": "owner"},
           filters={"status": "Status", "kind": "Kind"},
           numbers={"total": "Total", "taxable_value": "Taxable value", "paid_amount": "Paid"},
           flags={"issued": ("Issued (not draft or cancelled)", Q(status__in=["ISSUED", "PARTIAL", "PAID"]))}),
    Source("income", "Income (ledger)", "finance.JournalLine", {"entry__date": "Date"},
           {"department": "department", "business_unit": "business_unit"},
           numbers={"credit": "Credit", "debit": "Debit"},
           flags={"income": ("Income accounts", Q(account__type="INCOME", entry__status="POSTED")),
                  "expense": ("Expense accounts", Q(account__type="EXPENSE", entry__status="POSTED"))}),
    Source("attendance", "Staff attendance", "attendance.AttendanceRecord", {"date": "Date"},
           {"department": "user__department", "business_unit": "user__business_unit", "team": "user__team",
            "user": "user"}, filters={"status": "Status", "mode": "Mode"},
           flags={"present": ("Present, late or half day", Q(status__in=["PRESENT", "LATE", "HALF_DAY"]))}),
)}

AGGREGATIONS = {"count": "Count", "distinct": "Count distinct", "sum": "Sum", "avg": "Average"}
SCOPE_KEYS = ("department", "business_unit", "team", "user")


def catalogue() -> list[dict]:
    return [{"key": s.key, "label": s.label,
             "dates": [{"field": k, "label": v} for k, v in s.dates.items()],
             "filters": [{"field": k, "label": v} for k, v in s.filters.items()],
             "numbers": [{"field": k, "label": v} for k, v in s.numbers.items()],
             "distinct": [{"field": k, "label": v} for k, v in s.distinct.items()],
             "flags": [{"key": k, "label": v[0]} for k, v in s.flags.items()],
             "levels": [k for k in SCOPE_KEYS if k in s.scope]} for s in SOURCES.values()]
