"""Reference data: the document types every install starts with, and recommended checklists per kind of
consultancy (loaded per department from Settings → Document checklists, and by the demo seed)."""

# code, name, category, has_number, has_expiry, is_identity, description
DOCUMENT_TYPES = (
    ("passport", "Passport", "IDENTITY", True, True, True, "Bio page and last page"),
    ("aadhaar", "Aadhaar card", "IDENTITY", True, False, True, ""),
    ("pan", "PAN card", "IDENTITY", True, False, True, ""),
    ("photo", "Passport-size photographs", "IDENTITY", False, False, False, "White background, 35×45 mm"),
    ("resume", "Resume / CV", "EMPLOYMENT", False, False, False, "Latest, in PDF"),
    ("experience_letter", "Experience / relieving letters", "EMPLOYMENT", False, False, False, ""),
    ("payslips", "Last three payslips", "EMPLOYMENT", False, False, False, ""),
    ("trade_certificate", "Trade certificate (ITI / NCVT)", "EDUCATION", True, False, False, ""),
    ("marksheet_10", "Class 10 marksheet", "EDUCATION", False, False, False, ""),
    ("marksheet_12", "Class 12 marksheet", "EDUCATION", False, False, False, ""),
    ("degree", "Degree certificate", "EDUCATION", False, False, False, ""),
    ("transcripts", "Academic transcripts", "EDUCATION", False, False, False, "All semesters"),
    ("transfer_certificate", "Transfer / migration certificate", "EDUCATION", False, False, False, ""),
    ("entrance_scorecard", "Entrance exam scorecard", "EDUCATION", True, False, False, "NEET, JEE, CAT, CUET…"),
    ("category_certificate", "Category / caste certificate", "LEGAL", True, False, False, "Only if claiming a quota"),
    ("english_test", "English test score (IELTS / TOEFL / PTE)", "LANGUAGE", True, True, False,
     "Valid two years from the test date"),
    ("sop", "Statement of purpose", "APPLICATION", False, False, False, ""),
    ("lor", "Letters of recommendation", "APPLICATION", False, False, False, "Two academic or professional"),
    ("bank_statement", "Bank statement / proof of funds", "FINANCIAL", False, True, False, "Not older than 3 months"),
    ("education_loan", "Education loan sanction letter", "FINANCIAL", False, False, False, ""),
    ("offer_letter", "Offer / admission letter", "APPLICATION", False, False, False, ""),
    ("employment_contract", "Employment contract", "EMPLOYMENT", False, False, False, "Signed by the employer"),
    ("pcc", "Police clearance certificate", "LEGAL", True, True, False, "From the passport office"),
    ("medical", "Medical fitness certificate", "MEDICAL", False, True, False, "GAMCA or the employer's panel"),
    ("emigration_clearance", "Emigration clearance (eMigrate)", "LEGAL", True, True, False,
     "For ECR passport holders going to ECR countries"),
)

# preset key -> (label, applies_to, track, [(code, required, min_validity_months)])
PRESETS = {
    "domestic_jobs": ("Domestic job registration", "CANDIDATE", "DOMESTIC", [
        ("resume", True, 0), ("aadhaar", True, 0), ("pan", False, 0), ("photo", True, 0),
        ("degree", False, 0), ("experience_letter", False, 0), ("payslips", False, 0)]),
    "abroad_jobs": ("Overseas job file", "CANDIDATE", "ABROAD", [
        ("passport", True, 6), ("resume", True, 0), ("photo", True, 0), ("experience_letter", True, 0),
        ("trade_certificate", False, 0), ("degree", False, 0), ("pcc", True, 1), ("medical", True, 1),
        ("employment_contract", False, 0), ("emigration_clearance", False, 0)]),
    "study_abroad": ("Study abroad application file", "APPLICANT", "ABROAD", [
        ("passport", True, 6), ("transcripts", True, 0), ("marksheet_10", True, 0), ("marksheet_12", True, 0),
        ("english_test", True, 0), ("sop", True, 0), ("lor", True, 0), ("resume", False, 0),
        ("bank_statement", True, 0), ("education_loan", False, 0), ("photo", True, 0), ("offer_letter", False, 0)]),
    "india_education": ("India admission file", "APPLICANT", "INDIA", [
        ("marksheet_10", True, 0), ("marksheet_12", True, 0), ("transfer_certificate", True, 0),
        ("entrance_scorecard", False, 0), ("aadhaar", True, 0), ("photo", True, 0),
        ("category_certificate", False, 0), ("offer_letter", False, 0)]),
    "employee_onboarding": ("Employee joining file", "EMPLOYEE", "", [
        ("pan", True, 0), ("aadhaar", True, 0), ("photo", True, 0), ("resume", False, 0), ("degree", False, 0),
        ("experience_letter", False, 0), ("payslips", False, 0), ("employment_contract", True, 0)]),
}


def ensure_document_types(DocumentType=None) -> None:
    if DocumentType is None:
        from .models import DocumentType
    for code, name, cat, num, exp, ident, desc in DOCUMENT_TYPES:
        DocumentType.objects.get_or_create(code=code, defaults=dict(
            name=name, category=cat, has_number=num, has_expiry=exp, is_identity=ident, description=desc))


def load_preset(department, key: str):
    """Create (or refresh the items of) the department's checklist for ``key``."""
    from .models import ChecklistItem, ChecklistTemplate, DocumentType

    ensure_document_types()
    label, applies_to, track, items = PRESETS[key]
    tpl, _ = ChecklistTemplate.objects.get_or_create(department=department, applies_to=applies_to, track=track,
                                                     country="", name=label)
    types = {t.code: t for t in DocumentType.objects.filter(code__in=[c for c, *_ in items])}
    for n, (code, required, months) in enumerate(items):
        ChecklistItem.objects.update_or_create(template=tpl, document_type=types[code], defaults=dict(
            is_required=required, min_validity_months=months, position=n,
            instructions=types[code].description))
    return tpl
