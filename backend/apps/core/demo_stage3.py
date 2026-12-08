"""Stage 3 demo data (Job Consultancy, Abroad Jobs, Study Abroad, India Education), called from ``seed_demo``.

As in Stages 1 and 2, records go through the services the API uses, so document checklists, eligibility gates,
numbering, receipts, audit entries and automation notifications are real. Each consultancy has its own head and
staff and cannot see the others' people:

* FJC (Imran, Lakshmi): domestic candidates from interview to placement with 7/30/90-day check-ins.
* FAJ (Rashid, Joseph): overseas candidates with eligibility checks, verified demand letters, visas and capped fees.
* SAC (Nandini, Reena): study-abroad students, partner universities, offers, student visas and service fees.
* IEC (Suresh, Fathima): admissions in India, with no visa step.
"""

from datetime import date, timedelta
from decimal import Decimal

from django.utils import timezone

from apps.admissions import services as edu
from apps.admissions.models import (AdmissionApplication, Applicant, ApplicantDocument, Institution, Program,
                                    StudentVisa)
from apps.core.models import FeatureFlag
from apps.core.numbering import next_code
from apps.crm import services as crm
from apps.crm.models import Lead
from apps.documents import services as docs
from apps.documents.defaults import load_preset
from apps.documents.models import ChecklistTemplate
from apps.recruitment import services as rec
from apps.recruitment.models import (Application, Candidate, CandidateDocument, Employer, Interview, JobCategory,
                                     PlacementCheckIn, RegistrationFee, Skill, Vacancy, VacancyRequirement,
                                     VisaCase)

FAR_EXPIRY = date(2032, 6, 30)

CATEGORIES = ["Electrical", "IT & software", "Accounts & finance", "Healthcare & nursing", "Sales & marketing",
              "Hospitality", "Construction"]
SKILLS = ["Industrial wiring", "PLC programming", "Python", "Django", "React", "Tally", "GST filing", "Field sales",
          "ICU nursing", "Patient care", "Welding", "HVAC"]


def _collect(owner_docs, by, *, skip=(), number="P", expires=FAR_EXPIRY):
    """Receive and verify the required documents (except ``skip`` codes)."""
    for i, d in enumerate(owner_docs.select_related("document_type")):
        t = d.document_type
        if not d.is_required or t.code in skip or d.status in (d.Status.VERIFIED, d.Status.WAIVED):
            continue
        data = {"received": True}
        if t.has_number:
            data["number"] = f"{number}{4417020 + i * 37}"
        if t.has_expiry:
            data["expires_on"] = expires
        docs.verify(docs.update_document(d, by, data), by)


def _person(by, dept, name, phone, *, lead=None, email=""):
    data = {"lead_id": lead.pk} if lead else {"name": name, "phone": phone, "email": email}
    return crm.person_from(by, data, department=dept, what="person")


def _interview_done(app, by, *, days_ago, title="Technical round", result=Interview.Result.PASSED, feedback=""):
    iv = rec.schedule_interview(app, by, {"scheduled_at": timezone.now() + timedelta(hours=2), "title": title,
                                          "interviewer": app.vacancy.employer.contact_name or "Hiring manager"})
    Interview.objects.filter(pk=iv.pk).update(scheduled_at=timezone.now() - timedelta(days=days_ago))
    iv.refresh_from_db()
    rec.close_interview(iv, by, status=Interview.Status.COMPLETED, result=result)
    if feedback:
        rec.add_feedback(iv, by, {"rating": 4, "recommendation": "STRONG_YES", "strengths": feedback,
                                  "given_by": app.vacancy.employer.contact_name})
    return iv


def seed(cmd, users, depts, bus) -> dict:
    u, today, now = users, cmd.today, cmd.now
    FeatureFlag.objects.filter(key__in=["recruitment", "admissions"]).update(enabled=True)
    fjc, faj, sac, iec = (depts[c] for c in ("FJC", "FAJ", "SAC", "IEC"))
    for dept, preset in ((fjc, "domestic_jobs"), (faj, "abroad_jobs"), (sac, "study_abroad"),
                         (iec, "india_education")):
        if not ChecklistTemplate.objects.filter(department=dept).exists():
            load_preset(dept, preset)

    cats = {n: JobCategory.objects.get_or_create(name=n)[0] for n in CATEGORIES}
    skills = {n: Skill.objects.get_or_create(name=n)[0] for n in SKILLS}
    stats = _recruitment(u, today, now, fjc, faj, cats, skills)
    stats.update(_admissions(u, today, now, sac, iec))
    from apps.automation.engine import run_scheduled

    run_scheduled()  # document expiry alerts and placement guarantees for the records above
    return stats


# ====================================================================== recruitment
def _employer(dept, owner, name, **kw):
    return Employer.objects.create(
        code=next_code(f"employer:{dept.code}", f"{dept.code}-E-", 4), department=dept, owner=owner,
        name=name, status=Employer.Status.ACTIVE, is_verified=True, verified_at=timezone.now(), verified_by=owner,
        verification_note=kw.pop("verification_note", "Company registration and GST checked"),
        created_by=owner, updated_by=owner, **kw)


def _vacancy(dept, owner, employer, title, *, recruiters=(), reqs=(), status=Vacancy.Status.OPEN, **kw):
    v = Vacancy.objects.create(
        code=next_code(f"vacancy:{dept.code}", f"{dept.code}-V-", 4), department=dept, owner=owner,
        employer=employer, title=title, status=Vacancy.Status.DRAFT, created_by=owner, updated_by=owner, **kw)
    v.recruiters.set(recruiters)
    for skill, mandatory, weight in reqs:
        VacancyRequirement.objects.create(vacancy=v, skill=skill, is_mandatory=mandatory, weight=weight)
    if status == Vacancy.Status.OPEN:
        rec.open_vacancy(v, owner)
    return v


def _candidate(by, dept, name, phone, *, cats=(), skills=(), lead=None, docs_ready=True, verify=True,
               consent=True, **fields):
    contact, lead = _person(by, dept, name, phone, lead=lead)
    c = rec.register(by, contact=contact, lead=lead, department=dept, owner=by, fields=fields)
    c.categories.set(cats)
    c.skills.set(skills)
    if docs_ready:
        _collect(CandidateDocument.objects.filter(candidate=c), by, number="N")
    if verify:
        resume = CandidateDocument.objects.filter(candidate=c, document_type__code="resume").first()
        if resume is not None and resume.status == resume.Status.PENDING:
            docs.update_document(resume, by, {"received": True})
        rec.verify_profile(c, by)
        rec.approve_resume(c, by)
    if consent:
        rec.set_consent(c, by, True)
    c.refresh_from_db()
    return c


def _recruitment(u, today, now, fjc, faj, cats, skills) -> dict:
    imran, lakshmi, rashid, joseph = u["imran"], u["lakshmi"], u["rashid"], u["joseph"]
    S = skills

    # ---------- employers & vacancies ----------
    voltline = _employer(fjc, imran, "Voltline Industries", industry="Electrical manufacturing", city="Kochi",
                         contact_name="Suresh Menon", contact_email="hr@voltline.example", fee_basis="PERCENT",
                         fee_value=Decimal("8.33"), replacement_days=90)
    kfs = _employer(fjc, imran, "Kerala Fintech Services", industry="Financial software", city="Kochi",
                    contact_name="Neethu Paul", contact_email="talent@kfs.example", fee_basis="FIXED",
                    fee_value=Decimal("40000"), replacement_days=60)
    malabar = _employer(fjc, imran, "Malabar Retail Group", industry="Retail", city="Kozhikode",
                        contact_name="Abdul Kareem", contact_email="jobs@malabar.example", fee_basis="PERCENT",
                        fee_value=Decimal("7"), replacement_days=45)
    gulf = _employer(faj, rashid, "Gulf Power Contracting LLC", industry="MEP contracting", country="United Arab Emirates",
                     city="Dubai", contact_name="Hamid Al Suwaidi", contact_email="recruit@gulfpower.example",
                     fee_basis="FIXED", fee_value=Decimal("60000"), replacement_days=90,
                     verification_note="Trade licence and MEA-attested demand letter checked")
    alnoor = _employer(faj, rashid, "Al Noor Specialist Hospital", industry="Healthcare", country="Saudi Arabia",
                       city="Riyadh", contact_name="Dr. Lina Haddad", contact_email="nursing@alnoor.example",
                       fee_basis="FIXED", fee_value=Decimal("75000"), replacement_days=180,
                       verification_note="MoH licence and demand letter checked")
    thames = _employer(faj, rashid, "Thames Valley Care Homes", industry="Elder care", country="United Kingdom",
                       city="Reading", contact_name="Emma Clarke", contact_email="people@thamescare.example",
                       fee_basis="NONE", fee_value=Decimal("0"), replacement_days=0)
    Employer.objects.filter(pk=thames.pk).update(status=Employer.Status.PROSPECT, is_verified=False,
                                                 verification_note="")

    v_elec = _vacancy(fjc, imran, voltline, "Electrical maintenance technician", recruiters=[lakshmi],
                      category=cats["Electrical"], location="Kochi", openings=2, experience_min=2, experience_max=6,
                      qualification_min="ITI", salary_min=240000, salary_max=360000,
                      reqs=[(S["Industrial wiring"], True, 5), (S["PLC programming"], False, 3)],
                      description="Maintain HT/LT panels and plant wiring across two shifts.")
    v_dev = _vacancy(fjc, imran, kfs, "Python / Django developer", recruiters=[lakshmi], category=cats["IT & software"],
                     location="Kochi", openings=1, experience_min=2, experience_max=5, qualification_min="GRADUATE",
                     salary_min=600000, salary_max=900000,
                     reqs=[(S["Python"], True, 5), (S["Django"], False, 4), (S["React"], False, 2)])
    v_acc = _vacancy(fjc, imran, malabar, "Accounts executive", recruiters=[lakshmi],
                     category=cats["Accounts & finance"], location="Kozhikode", openings=2, experience_min=1,
                     experience_max=4, qualification_min="GRADUATE", salary_min=240000, salary_max=330000,
                     reqs=[(S["Tally"], True, 4), (S["GST filing"], False, 3)])
    _vacancy(fjc, imran, malabar, "Store manager", status=Vacancy.Status.DRAFT, category=cats["Sales & marketing"],
             location="Thrissur", experience_min=5, qualification_min="GRADUATE", salary_min=420000,
             salary_max=540000)
    v_gulf = _vacancy(faj, rashid, gulf, "Industrial electrician", recruiters=[joseph], category=cats["Electrical"],
                      location="Dubai", country="United Arab Emirates", openings=5, experience_min=3,
                      experience_max=10, qualification_min="ITI", salary_min=2500, salary_max=3500,
                      salary_currency="AED", salary_period="MONTH", is_verified=True,
                      benefits="Shared accommodation, transport, annual air ticket, medical insurance",
                      reqs=[(S["Industrial wiring"], True, 5)])
    v_nurse = _vacancy(faj, rashid, alnoor, "Staff nurse (ICU)", recruiters=[joseph],
                       category=cats["Healthcare & nursing"], location="Riyadh", country="Saudi Arabia", openings=4,
                       experience_min=2, qualification_min="GRADUATE", salary_min=6000, salary_max=8000,
                       salary_currency="SAR", salary_period="MONTH", is_verified=True,
                       benefits="Furnished accommodation, 30 days' leave, annual ticket",
                       reqs=[(S["ICU nursing"], True, 5), (S["Patient care"], False, 3)])
    _vacancy(faj, rashid, thames, "Senior care assistant", recruiters=[joseph], category=cats["Healthcare & nursing"],
             location="Reading", country="United Kingdom", openings=6, experience_min=1, qualification_min="CLASS_12",
             salary_min=24000, salary_max=27000, salary_currency="GBP", salary_period="YEAR",
             reqs=[(S["Patient care"], True, 4)])  # demand letter not yet verified: can't submit candidates

    # ---------- domestic candidates (FJC, Lakshmi) ----------
    fjc_lead = Lead.objects.filter(department=fjc, owner=lakshmi).order_by("created_at").first()
    ravi = _candidate(lakshmi, fjc, "Ravi Shankar", "+91 98470 31001", lead=fjc_lead,
                      cats=[cats["Electrical"]], skills=[S["Industrial wiring"], S["PLC programming"]],
                      headline="Electrician · 4 years in process plants", experience_years=4,
                      highest_qualification="ITI", preferred_locations=["Kochi", "Thrissur"],
                      expected_salary=Decimal("300000"), languages=["Malayalam", "English", "Hindi"])
    anjali = _candidate(lakshmi, fjc, "Anjali Mohan", "+91 98470 31002", cats=[cats["IT & software"]],
                        skills=[S["Python"], S["Django"]], headline="Backend developer · Django, PostgreSQL",
                        experience_years=3, highest_qualification="GRADUATE", preferred_locations=["Kochi"],
                        expected_salary=Decimal("750000"), current_salary=Decimal("560000"), notice_period_days=30)
    arvind = _candidate(lakshmi, fjc, "Arvind Nair", "+91 98470 31003", cats=[cats["IT & software"]],
                        skills=[S["Python"], S["Django"], S["React"]], headline="Full-stack developer",
                        experience_years=5, highest_qualification="POSTGRADUATE", preferred_locations=["Kochi"],
                        expected_salary=Decimal("880000"))
    faisal = _candidate(lakshmi, fjc, "Faisal Rahman", "+91 98470 31004", cats=[cats["Accounts & finance"]],
                        skills=[S["Tally"], S["GST filing"]], headline="Accounts assistant · Tally, GST returns",
                        experience_years=2, highest_qualification="GRADUATE", preferred_locations=["Kozhikode"],
                        expected_salary=Decimal("280000"))
    zainab = _candidate(lakshmi, fjc, "Zainab Ali", "+91 98470 31005", cats=[cats["Accounts & finance"]],
                        skills=[S["Tally"]], headline="Accountant", experience_years=3,
                        highest_qualification="GRADUATE", preferred_locations=["Kozhikode"],
                        expected_salary=Decimal("400000"))
    nikhil = _candidate(lakshmi, fjc, "Nikhil Varma", "+91 98470 31006", cats=[cats["Electrical"]],
                        skills=[S["Industrial wiring"]], headline="Electrician trainee", experience_years=1,
                        highest_qualification="ITI", preferred_locations=["Kochi"], expected_salary=Decimal("220000"))
    _candidate(lakshmi, fjc, "Lekha Raj", "+91 98470 31007", cats=[cats["Accounts & finance"]],
               headline="B.Com fresher", experience_years=0, highest_qualification="GRADUATE", docs_ready=False,
               verify=False, consent=False, next_follow_up_on=today + timedelta(days=2))

    # Ravi: interviewed, selected, joined 40 days ago; the 7- and 30-day check-ins are done.
    app = rec.shortlist(lakshmi, ravi, v_elec)
    rec.move(app, lakshmi, "SUBMITTED")
    _interview_done(app, lakshmi, days_ago=55, feedback="Strong on panel maintenance and safety practice.")
    rec.move(app, lakshmi, "SELECTED")
    rec.make_offer(app, lakshmi, {"salary": "324000", "salary_period": "YEAR", "offered_on": today - timedelta(days=50),
                                  "joining_date": today - timedelta(days=40)})
    rec.respond_offer(app, lakshmi, accepted=True)
    placed = rec.record_joining(app, lakshmi, joined_on=today - timedelta(days=40))
    for ci in placed.check_ins.filter(due_on__lt=today).order_by("due_on"):
        rec.complete_check_in(ci, lakshmi, outcome=PlacementCheckIn.Outcome.SETTLED)
    # Nikhil: below the experience bar, put forward with a reason.
    rec.shortlist(lakshmi, nikhil, v_elec, override_reason="Strong ITI record; employer open to trainees")
    # Anjali: Imran fixes her first interview for tomorrow; Lakshmi, her recruiter, is notified.
    app = rec.shortlist(lakshmi, anjali, v_dev)
    rec.move(app, lakshmi, "SUBMITTED")
    rec.schedule_interview(app, imran, {"scheduled_at": now + timedelta(days=1, hours=2), "title": "Technical round",
                                        "mode": "VIDEO", "interviewer": "Neethu Paul"})
    # Arvind: selected and offered, awaiting his reply.
    app = rec.shortlist(lakshmi, arvind, v_dev)
    rec.move(app, lakshmi, "SUBMITTED")
    _interview_done(app, lakshmi, days_ago=6, feedback="Good system design; knows the Django ORM well.")
    rec.move(app, lakshmi, "SELECTED")
    rec.make_offer(app, lakshmi, {"salary": "860000", "salary_period": "YEAR", "respond_by": today + timedelta(days=4),
                                  "joining_date": today + timedelta(days=30)})
    # Faisal submitted; Zainab rejected on salary.
    app = rec.shortlist(lakshmi, faisal, v_acc)
    rec.move(app, lakshmi, "SUBMITTED")
    app = rec.shortlist(lakshmi, zainab, v_acc)
    rec.move(app, lakshmi, "REJECTED", "Salary expectation above the employer's budget")

    for c, paid in ((ravi, True), (anjali, True), (faisal, False)):
        rec.add_fee(lakshmi, c, {"kind": "REGISTRATION", "amount": "500", "acknowledged": True,
                                 "description": "Registration", "paid": paid, "mode": "UPI"})

    # ---------- overseas candidates (FAJ, Joseph) ----------
    shaji = _candidate(joseph, faj, "Shaji Varghese", "+91 98470 32001", cats=[cats["Electrical"]],
                       skills=[S["Industrial wiring"], S["HVAC"]], headline="Industrial electrician · 7 years",
                       experience_years=7, highest_qualification="ITI", preferred_locations=["UAE", "Qatar"],
                       languages=["Malayalam", "English", "Hindi", "Arabic (basic)"])
    mini = _candidate(joseph, faj, "Mini Joseph", "+91 98470 32002", cats=[cats["Healthcare & nursing"]],
                      skills=[S["ICU nursing"], S["Patient care"]], headline="ICU staff nurse · 4 years",
                      experience_years=4, highest_qualification="GRADUATE",
                      preferred_locations=["Saudi Arabia", "UAE"])
    sunil = _candidate(joseph, faj, "Sunil Kumar", "+91 98470 32003", cats=[cats["Electrical"]],
                       skills=[S["Industrial wiring"]], headline="Electrician · 3 years", experience_years=3,
                       highest_qualification="ITI", preferred_locations=["UAE"])
    reshma = _candidate(joseph, faj, "Reshma Babu", "+91 98470 32004", cats=[cats["Healthcare & nursing"]],
                        skills=[S["Patient care"]], headline="Staff nurse · 2 years", experience_years=2,
                        highest_qualification="GRADUATE", preferred_locations=["Saudi Arabia"], docs_ready=False,
                        verify=False)
    for c in (shaji, mini, sunil):
        rec.check_eligibility(c, joseph, eligible=True)
    # Reshma's passport runs out within six months, so she isn't eligible yet (and the expiry alert fires).
    passport = CandidateDocument.objects.get(candidate=reshma, document_type__code="passport")
    docs.update_document(passport, joseph, {"received": True, "number": "R7714032",
                                            "expires_on": today + timedelta(days=25)})
    rec.check_eligibility(reshma, joseph, eligible=False, note="Passport expires in under six months; renewal applied")

    # Shaji: selected, visa approved, travelled and joined.
    app = rec.shortlist(joseph, shaji, v_gulf)
    rec.move(app, joseph, "SUBMITTED")
    _interview_done(app, joseph, days_ago=70, title="Trade test (Kochi)", feedback="Passed the trade test.")
    rec.move(app, joseph, "SELECTED")
    rec.make_offer(app, joseph, {"salary": "3200", "salary_currency": "AED", "salary_period": "MONTH",
                                 "offered_on": today - timedelta(days=65)})
    rec.respond_offer(app, joseph, accepted=True)
    visa = _visa(VisaCase, "candidate", shaji, app, joseph, "United Arab Emirates", "EMPLOYMENT")
    for status, extra in (("SUBMITTED", {"reference_number": "UAE-EV-55120"}), ("UNDER_REVIEW", {}),
                          ("APPROVED", {"valid_until": today + timedelta(days=700),
                                        "decision_on": today - timedelta(days=20)})):
        docs.move_visa(visa, joseph, status, extra, missing_docs=[],
                       context={"assignee": joseph, "person": shaji.contact.name, "link": f"/recruitment/candidates/{shaji.pk}"})
    docs.record_travel(visa, joseph, {"travel_date": today - timedelta(days=10), "arrived_on": today - timedelta(days=10),
                                      "travel_details": "EK 531 COK→DXB"})
    rec.record_joining(app, joseph, joined_on=today - timedelta(days=8))
    # Mini: offer accepted, visa submitted.
    app = rec.shortlist(joseph, mini, v_nurse)
    rec.move(app, joseph, "SUBMITTED")
    _interview_done(app, joseph, days_ago=21, title="Video interview with the nursing director")
    rec.move(app, joseph, "SELECTED")
    rec.make_offer(app, joseph, {"salary": "7200", "salary_currency": "SAR", "salary_period": "MONTH"})
    rec.respond_offer(app, joseph, accepted=True)
    visa = _visa(VisaCase, "candidate", mini, app, joseph, "Saudi Arabia", "EMPLOYMENT")
    docs.move_visa(visa, joseph, "SUBMITTED", {"reference_number": "KSA-W-88213"}, missing_docs=[])
    # Sunil: interview in two days.
    app = rec.shortlist(joseph, sunil, v_gulf)
    rec.move(app, joseph, "SUBMITTED")
    rec.schedule_interview(app, rashid, {"scheduled_at": now + timedelta(days=2, hours=3),
                                         "title": "Trade test (Kochi)", "mode": "IN_PERSON",
                                         "location": "FyndBiz office, Kochi"})

    for c, kind, amount, paid in ((shaji, "SERVICE", "25000", True), (mini, "REGISTRATION", "2000", True),
                                  (mini, "SERVICE", "20000", False), (sunil, "REGISTRATION", "2000", True)):
        rec.add_fee(joseph, c, {"kind": kind, "amount": amount, "acknowledged": True, "paid": paid, "mode": "BANK"})

    return {"candidates": Candidate.objects.count(), "vacancies": Vacancy.objects.count(),
            "placements": Application.objects.filter(stage="JOINED").count(),
            "candidate_fees": RegistrationFee.objects.count()}


def _visa(model, owner_field, owner, app, by, country, visa_type):
    dept = owner.department
    return model.objects.create(**{owner_field: owner}, application=app, country=country, visa_type=visa_type,
                                number=next_code(f"visa:{dept.code}", f"{dept.code}-VISA-", 5), department=dept,
                                business_unit=owner.business_unit, team=owner.team, owner=owner.owner,
                                created_by=by, updated_by=by)


# ====================================================================== admissions
def _institution(dept, owner, name, country, city, *, kind="UNIVERSITY", partner=True, commission="0"):
    return Institution.objects.create(name=name, country=country, city=city, kind=kind, is_partner=partner,
                                      commission_percent=Decimal(commission), department=dept, owner=owner,
                                      website=f"https://{name.split()[0].lower()}.example", created_by=owner,
                                      updated_by=owner)


def _program(inst, name, level, fee, currency, intakes, **kw):
    return Program.objects.create(institution=inst, name=name, level=level, tuition_fee=Decimal(fee),
                                  currency=currency, intakes=intakes, **kw)


def _student(by, dept, name, phone, *, lead=None, sessions=(), **fields):
    contact, lead = _person(by, dept, name, phone, lead=lead)
    a = edu.register(by, contact=contact, lead=lead, department=dept, owner=by, fields=fields)
    for days_ago, mode, summary in sessions:
        edu.log_session(a, by, {"summary": summary, "mode": mode, "held_at": timezone.now() - timedelta(days=days_ago),
                                "duration_minutes": 45})
    return a


def _advance(app, by, steps):
    for status, data in steps:
        edu.move(app, by, status, data)
    app.refresh_from_db()
    return app


def _admissions(u, today, now, sac, iec) -> dict:
    nandini, reena, suresh, fathima = u["nandini"], u["reena"], u["suresh"], u["fathima"]

    # ---------- Study Abroad (SAC) ----------
    leeds = _institution(sac, nandini, "University of Leeds", "United Kingdom", "Leeds", commission="12")
    ucd = _institution(sac, nandini, "University College Dublin", "Ireland", "Dublin", commission="10")
    conestoga = _institution(sac, nandini, "Conestoga College", "Canada", "Kitchener", kind="COLLEGE",
                             commission="15")
    deakin = _institution(sac, nandini, "Deakin University", "Australia", "Melbourne", commission="12")
    msc_ds = _program(leeds, "MSc Data Science and Analytics", "PG", "31000", "GBP", ["Sep 2027"],
                      discipline="Data science", english_requirement="IELTS 6.5 (no band below 6.0)")
    msc_ba = _program(ucd, "MSc Business Analytics", "PG", "28500", "EUR", ["Sep 2027"], discipline="Analytics",
                      english_requirement="IELTS 6.5")
    pgd_pm = _program(conestoga, "Graduate Certificate in Project Management", "DIPLOMA", "17200", "CAD",
                      ["Jan 2027", "Sep 2027"], duration_months=12, discipline="Management")
    nursing = _program(deakin, "Master of Nursing Practice", "PG", "36400", "AUD", ["Mar 2027", "Jul 2027"],
                       duration_months=24, discipline="Nursing", english_requirement="IELTS 7.0 each band")

    sa_lead = Lead.objects.filter(department=sac, owner=reena).order_by("created_at").first()
    aditi = _student(reena, sac, "Aditi Krishnan", "+91 98470 41001", lead=sa_lead, level_sought="PG",
                     preferred_countries=["United Kingdom", "Ireland"], preferred_fields=["Data science"],
                     target_intake="Sep 2027", highest_qualification="GRADUATE", academic_score="CGPA 8.4",
                     english_test="IELTS", english_score="7.0", budget=Decimal("3500000"),
                     sessions=[(40, "IN_PERSON", "Shortlisted UK and Ireland for data science; IELTS plan agreed."),
                               (25, "VIDEO", "SOP review; Leeds first choice, UCD as backup.")])
    rohit = _student(reena, sac, "Rohit Menon", "+91 98470 41002", level_sought="DIPLOMA",
                     preferred_countries=["Canada", "Ireland"], target_intake="Jan 2027",
                     highest_qualification="GRADUATE", academic_score="68%", english_test="IELTS",
                     english_score="6.5", sessions=[(18, "IN_PERSON", "Canada PG certificate route and costs.")])
    fiza = _student(reena, sac, "Fiza Hussain", "+91 98470 41003", level_sought="PG",
                    preferred_countries=["Australia"], preferred_fields=["Nursing"], target_intake="Jul 2027",
                    highest_qualification="GRADUATE", academic_score="74%",
                    sessions=[(6, "PHONE", "Nursing registration pathway in Australia; IELTS 7 needed.")])
    _student(reena, sac, "Kevin Thomas", "+91 98470 41004", level_sought="UG", preferred_countries=["Germany"],
             highest_qualification="CLASS_12", next_follow_up_on=today + timedelta(days=1),
             sessions=[(3, "VIDEO", "Exploring public universities in Germany; needs a language plan.")])

    # Aditi: confirmed at Leeds with an approved student visa; flies in September. UCD withdrawn automatically.
    _collect(ApplicantDocument.objects.filter(applicant=aditi), reena, number="S")
    app = edu.add_application(reena, aditi, msc_ds, "Sep 2027")
    backup = edu.add_application(reena, aditi, msc_ba, "Sep 2027")
    _collect(ApplicantDocument.objects.filter(applicant=aditi), reena, number="S")  # the UK/Ireland extras
    _advance(backup, reena, [("SUBMITTED", {"reference": "UCD-24410"})])
    _advance(app, reena, [("SUBMITTED", {"reference": "LEEDS-77310", "submitted_on": today - timedelta(days=30)}),
                          ("CONDITIONAL_OFFER", {"offer_conditions": "Final transcript showing CGPA 8.0+"}),
                          ("OFFER", {}), ("ACCEPTED", {}),
                          ("FEE_PAID", {"fee_amount": "5000", "fee_currency": "GBP"})])
    visa = _visa(StudentVisa, "applicant", aditi, app, reena, "United Kingdom", "STUDENT")
    for status, extra in (("SUBMITTED", {"reference_number": "GWF0441872"}), ("BIOMETRICS", {}),
                          ("APPROVED", {"valid_until": today + timedelta(days=520)})):
        docs.move_visa(visa, reena, status, extra, missing_docs=[],
                       context={"assignee": reena, "person": aditi.contact.name, "link": f"/admissions/students/{aditi.pk}"})
    edu.move(app, reena, "CONFIRMED", {})
    docs.record_travel(visa, reena, {"travel_date": today + timedelta(days=60), "travel_details": "BA 256 BOM→LHR"})
    # Rohit: conditional offer from Conestoga; UCD submitted.
    _collect(ApplicantDocument.objects.filter(applicant=rohit), reena, number="S")
    app = edu.add_application(reena, rohit, pgd_pm, "Jan 2027")
    second = edu.add_application(reena, rohit, msc_ba, "Sep 2027")
    _collect(ApplicantDocument.objects.filter(applicant=rohit), reena, number="S")
    _advance(app, reena, [("SUBMITTED", {}), ("CONDITIONAL_OFFER", {"offer_conditions": "Proof of funds (GIC)"})])
    _advance(second, reena, [("SUBMITTED", {})])
    # Fiza: shortlisted, documents still being collected.
    edu.add_application(reena, fiza, nursing, "Jul 2027")

    for a, amount, parts in ((aditi, "45000", ["20000", "25000"]), (rohit, "30000", ["15000"]), (fiza, "30000", [])):
        fee = edu.add_fee(reena, a, {"description": "Study abroad service package", "amount": amount,
                                     "due_on": today + timedelta(days=14)})
        for part in parts:
            edu.pay(fee, reena, {"amount": part, "mode": "UPI"})

    # ---------- India Education (IEC) ----------
    christ = _institution(iec, suresh, "Christ University", "India", "Bengaluru", commission="5")
    mahe = _institution(iec, suresh, "Manipal Academy of Higher Education", "India", "Manipal", commission="6")
    amrita = _institution(iec, suresh, "Amrita Vishwa Vidyapeetham", "India", "Kochi", partner=False)
    bba = _program(christ, "BBA (Honours)", "UG", "300000", "INR", ["Jun 2027"], duration_months=48)
    btech = _program(mahe, "B.Tech Computer Science", "UG", "450000", "INR", ["Aug 2027"], duration_months=48)
    mba = _program(amrita, "MBA", "PG", "600000", "INR", ["Jul 2027"], duration_months=24)

    sidharth = _student(fathima, iec, "Sidharth Pillai", "+91 98470 42001", level_sought="UG",
                        highest_qualification="CLASS_12", academic_score="91%", entrance_exam="JEE Main",
                        entrance_score="96.2 percentile", guardian_name="Rajesh Pillai",
                        guardian_phone="+91 98470 42901",
                        sessions=[(30, "IN_PERSON", "Engineering options in Karnataka; Manipal first choice.")])
    gayathri = _student(fathima, iec, "Gayathri Nair", "+91 98470 42002", level_sought="PG",
                        highest_qualification="GRADUATE", academic_score="CGPA 7.9", entrance_exam="CAT",
                        entrance_score="88 percentile",
                        sessions=[(12, "VIDEO", "MBA shortlist and interview preparation.")])
    hari = _student(fathima, iec, "Hari Prasad", "+91 98470 42003", level_sought="UG",
                    highest_qualification="CLASS_12", academic_score="84%", entrance_exam="CUET",
                    sessions=[(4, "PHONE", "BBA programmes in Bengaluru.")])

    _collect(ApplicantDocument.objects.filter(applicant=sidharth), fathima, number="I")
    app = edu.add_application(fathima, sidharth, btech, "Aug 2027")
    _advance(app, fathima, [("SUBMITTED", {}), ("OFFER", {}), ("ACCEPTED", {}),
                            ("FEE_PAID", {"fee_amount": "225000"}), ("CONFIRMED", {})])
    edu.mark_joined(Applicant.objects.get(pk=sidharth.pk), fathima)
    _collect(ApplicantDocument.objects.filter(applicant=gayathri), fathima, number="I")
    _advance(edu.add_application(fathima, gayathri, mba, "Jul 2027"), fathima, [("SUBMITTED", {}), ("OFFER", {})])
    _collect(ApplicantDocument.objects.filter(applicant=hari), fathima, number="I")
    _advance(edu.add_application(fathima, hari, bba, "Jun 2027"), fathima, [("SUBMITTED", {})])

    for a, amount, parts in ((sidharth, "25000", ["25000"]), (gayathri, "20000", ["10000"]), (hari, "15000", [])):
        fee = edu.add_fee(fathima, a, {"description": "Admission counselling package", "amount": amount})
        for part in parts:
            edu.pay(fee, fathima, {"amount": part, "mode": "CASH" if part == "10000" else "UPI"})

    return {"applicants": Applicant.objects.count(), "institutions": Institution.objects.count(),
            "admissions": AdmissionApplication.objects.count(),
            "confirmed": AdmissionApplication.objects.filter(status="CONFIRMED").count()}


def reset_models():
    """Stage 3 tables in delete order (children first). Checklists and document types are configuration and stay,
    but the demo's checklists are reloaded per department, so they go too."""
    from apps.admissions import models as E
    from apps.documents import models as D
    from apps.recruitment import models as R

    return [E.StudentVisa, E.ApplicantDocument, E.ServiceFeePayment, E.ServiceFee, E.CounsellingSession,
            E.AdmissionApplication, E.Applicant, E.Program, E.Institution,
            R.VisaCase, R.CandidateDocument, R.RegistrationFee, R.PlacementCheckIn, R.Placement, R.Offer,
            R.InterviewFeedback, R.Interview, R.Application, R.VacancyRequirement, R.Vacancy, R.Employer,
            R.CandidateQualification, R.CandidateExperience, R.Candidate, R.Skill, R.JobCategory,
            D.ChecklistItem, D.ChecklistTemplate]
