"""The eight pipelines of SRS Module 2, stage names verbatim.

The SRS lists end in a combined "Won / Lost" only for the agency pipeline; the others describe a lifecycle that
continues after the sale. So each template names the stage from which a lead counts as **converted** (stages
from there on are "won" stages the record keeps moving through), and every pipeline gets a terminal "Lost"
stage. Both are editable per pipeline (``docs/assumptions.md`` A1.3).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Template:
    key: str
    name: str
    kind: str
    stages: tuple[str, ...]
    won_from: str
    department_code: str
    business_unit_code: str | None = None
    required: dict | None = None  # stage → required lead fields


TEMPLATES: tuple[Template, ...] = (
    Template("fyndads_agency", "FyndAds Agency Pipeline", "SALES",
             ("New Lead", "Assigned", "Contacted", "Requirement Discussion", "Meeting", "Proposal", "Negotiation",
              "Agreement", "Client Onboarding", "Campaign Active", "Review", "Renewal / Upsell", "Won"),
             won_from="Won", department_code="FAD", business_unit_code="FADAG",
             required={"Proposal": ["expected_revenue"], "Negotiation": ["expected_revenue"]}),
    Template("fyndads_academy", "FyndAds Academy Pipeline", "ACADEMY",
             ("New Enquiry", "Assigned", "Contacted", "Counselling", "Course Selected", "Fee Shared", "Follow-up",
              "Registered", "Payment Pending", "Payment Completed", "Admission Confirmed", "Batch Allocated",
              "Training", "Assessment", "Course Completed", "Certificate Issued", "Alumni Follow-up"),
             won_from="Admission Confirmed", department_code="FAD", business_unit_code="FADAC",
             required={"Course Selected": ["interest"], "Fee Shared": ["expected_revenue"]}),
    Template("fyndtech_it", "Fynd Tech IT & Software Pipeline", "IT",
             ("New Lead", "Contacted", "Requirement Analysis", "Technical Discussion", "Feasibility Review",
              "Proposal", "Negotiation", "Agreement", "Advance Payment", "Project Assigned", "Development", "Testing",
              "Client Review", "Delivery", "Final Payment", "Closed", "Support"),
             won_from="Advance Payment", department_code="FT", business_unit_code="FTIT",
             required={"Proposal": ["expected_revenue"]}),
    Template("fyndtech_academy", "Fynd Tech Academy Pipeline", "ACADEMY",
             ("New Enquiry", "Assigned", "Contacted", "Counselling", "Course Selected", "Syllabus / Fee Shared",
              "Registration", "Payment Pending", "Payment Completed", "Admission Confirmed", "Batch Allocation",
              "Trainer Allocation", "Training", "Assessment / Project", "Course Completed", "Certificate Issued",
              "Placement Assistance"),
             won_from="Admission Confirmed", department_code="FT", business_unit_code="FTAC",
             required={"Course Selected": ["interest"]}),
    Template("job_consultancy", "FyndBiz Job Consultancy Pipeline", "RECRUITMENT",
             ("Candidate Enquiry", "Contacted", "Registered", "Registration Fee Status", "Profile Verification",
              "Resume Approved", "Job Matching", "Employer Shortlisting", "Interview Scheduled",
              "Interview Attended", "Selected / Rejected", "Offer", "Joining", "Placement Follow-up"),
             won_from="Registered", department_code="FJC"),
    Template("abroad_jobs", "FyndBiz Abroad Job Consultancy Pipeline", "RECRUITMENT",
             ("Candidate Enquiry", "Contacted", "Registered", "Profile Verification", "Document Collection",
              "Eligibility Check", "Vacancy Matching", "Employer Submission", "Interview", "Selection",
              "Offer Letter", "Documentation", "Visa Process", "Visa Decision", "Travel / Joining", "Follow-up"),
             won_from="Registered", department_code="FAJ"),
    Template("study_abroad", "Study Abroad Consultancy Pipeline", "STUDY_ABROAD",
             ("New Enquiry", "Contacted", "Counselling", "Country Selection", "Course Selection",
              "Institution Selection", "Document Collection", "Application Submitted", "Application Follow-up",
              "Offer Letter", "Fee Payment", "Visa Application", "Visa Decision", "Admission Confirmed",
              "Pre-departure", "Student Follow-up"),
             won_from="Fee Payment", department_code="SAC"),
    Template("india_education", "India Education Consultancy Pipeline", "EDUCATION",
             ("New Enquiry", "Contacted", "Counselling", "Course Selection", "Institution Selection",
              "Eligibility Check", "Document Collection", "Application Submitted", "Application Follow-up",
              "Admission Offer", "Fee Payment", "Admission Confirmed", "Student Onboarding", "Follow-up"),
             won_from="Fee Payment", department_code="IEC"),
)
BY_KEY = {t.key: t for t in TEMPLATES}

COLORS = ("gray", "brown", "orange", "yellow", "blue", "purple", "pink")


def stage_rows(t: Template) -> list[dict]:
    """Stage definitions: open stages ramp 5→90 % probability; converted stages are 100 %; then "Lost"."""
    won_at = t.stages.index(t.won_from)
    open_count = max(won_at, 1)
    rows = []
    for i, name in enumerate(t.stages):
        won = i >= won_at
        rows.append(dict(
            name=name, position=i, kind="WON" if won else "OPEN",
            probability=100 if won else min(90, 5 + round(85 * i / max(open_count - 1, 1))),
            color="green" if won else COLORS[min(i * len(COLORS) // open_count, len(COLORS) - 1)],
            required_fields=(t.required or {}).get(name, []),
        ))
    rows.append(dict(name="Lost", position=len(t.stages), kind="LOST", probability=0, color="red",
                     required_fields=["lost_reason"]))
    return rows


def create_pipeline(template: Template, department, business_unit=None, *, name: str | None = None,
                    is_default: bool = True):
    from .models import Pipeline, PipelineStage

    p = Pipeline.objects.create(department=department, business_unit=business_unit, name=name or template.name,
                                kind=template.kind, is_default=is_default,
                                description=f"Seeded from SRS Module 2 ({template.name}).")
    PipelineStage.objects.bulk_create([PipelineStage(pipeline=p, **row) for row in stage_rows(template)])
    return p


DEFAULT_SOURCES = (
    ("Website enquiry", "WEBSITE"), ("Google Ads", "PAID_ADS"), ("Meta (Facebook / Instagram) ads", "PAID_ADS"),
    ("Instagram / social organic", "SOCIAL"), ("LinkedIn", "SOCIAL"), ("Referral", "REFERRAL"),
    ("Walk-in", "WALK_IN"), ("Phone enquiry", "PHONE"), ("Email enquiry", "EMAIL"), ("Seminar / event", "EVENT"),
    ("Partner / agent", "PARTNER"), ("Spreadsheet import", "IMPORT"), ("Other", "OTHER"),
)
DEFAULT_LOST_REASONS = (
    "Price too high", "Chose a competitor", "No response after follow-ups", "Not interested any more",
    "Budget not approved", "Timing — maybe later", "Not eligible", "Location / mode not suitable",
    "Duplicate enquiry", "Invalid contact details", "Other",
)
