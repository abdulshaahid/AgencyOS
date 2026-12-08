"""Stage 1 demo data (CRM, Central Sales, academies, approvals), called from ``seed_demo``.

Everything goes through the same services the API uses, so stage history, assignments, automation runs, audit
entries and notifications are all real.
"""

from datetime import date, time, timedelta
from decimal import Decimal


from apps.academy import services as academy
from apps.academy.models import (
    Academy, AcademyExpense, Assessment, Batch, Course, CourseCategory, CourseModule, Enrolment, Placement, Session,
    Trainer,
)
from apps.approvals import engine as approvals
from apps.approvals.models import ApprovalDelegation
from apps.core.models import FeatureFlag, SavedView
from apps.crm import services as crm
from apps.crm.models import Activity, Lead, LeadSource, LostReason, Pipeline, Tag
from apps.crm.templates import TEMPLATES, create_pipeline
from apps.marketing.distribution import pick_owner
from apps.marketing.models import Campaign, DistributionRule, SalesTarget
from apps.orgs.models import Holiday

FIRST = ["Aarav", "Diya", "Kabir", "Anika", "Rohit", "Sneha", "Arjun", "Meera", "Vivaan", "Isha", "Aditya", "Nandini",
         "Farhan", "Lakshmi", "Joel", "Fathima", "Siddharth", "Anjali", "Rahul", "Neha", "Gautham", "Shreya", "Varun",
         "Ayesha", "Nikhil", "Pooja", "Harish", "Sana", "Kiran", "Divya", "Manu", "Reshma", "Tejas", "Aparna"]
LAST = ["Menon", "Nair", "Sharma", "Iyer", "Pillai", "Reddy", "Khan", "Thomas", "Joseph", "George", "Kurian",
        "Varma", "Das", "Bose", "Shetty", "Rao", "Mathew", "Hegde", "Kapoor", "Jacob"]
CITIES = ["Kochi", "Thiruvananthapuram", "Kozhikode", "Bengaluru", "Chennai", "Thrissur", "Mumbai", "Pune"]
COMPANIES = ["Malabar Spices", "Coastal Realty", "Trident Motors", "Bloom Bakery", "Zenith Clinics", "Kerala Craft Co.",
             "Harbour Cafe", "NovaFit Gyms", "Silverline Tours", "Lotus Interiors"]
HOLIDAYS = [(12, 25, "Christmas"), (1, 1, "New Year's Day"), (1, 26, "Republic Day"), (8, 15, "Independence Day"),
            (8, 28, "Thiruvonam"), (10, 2, "Gandhi Jayanti")]

# pipeline key → (number of leads, interest choices, revenue band)
VOLUME = {
    "fyndads_agency": (16, ["SEO retainer", "Google Ads management", "Social media management", "Website redesign",
                            "Performance marketing"], (40000, 400000)),
    "fyndads_academy": (16, ["Advanced Digital Marketing", "Performance Marketing", "SEO Masterclass"], (15000, 35000)),
    "fyndtech_it": (8, ["E-commerce app", "Custom CRM", "Booking website", "Mobile app MVP"], (150000, 1200000)),
    "fyndtech_academy": (10, ["Full-stack Web Development", "Python & Data Analytics"], (40000, 55000)),
    "job_consultancy": (4, ["Accounts executive role", "Sales roles in Kochi"], (5000, 25000)),
    "abroad_jobs": (4, ["Nursing in the UK", "Electrician in the UAE"], (40000, 150000)),
    "study_abroad": (5, ["MSc in Ireland", "MBA in Canada", "Nursing in Australia"], (50000, 200000)),
    "india_education": (4, ["MBA admission", "B.Tech admission"], (20000, 80000)),
}


def seed(cmd, users, depts, bus) -> dict:
    rnd = cmd.rnd
    now, today = cmd.now, cmd.today
    u = users

    # ---------- switches and calendar ----------
    for key in ("crm", "academy", "central-sales"):
        FeatureFlag.objects.filter(key=key).update(enabled=True)
    for year in (today.year, today.year + 1):
        for m, d, name in HOLIDAYS:
            Holiday.objects.get_or_create(date=date(year, m, d), department=None, defaults={"name": name})

    # ---------- pipelines (one per division, SRS §6) ----------
    pipelines: dict[str, Pipeline] = {}
    for t in TEMPLATES:
        pipelines[t.key] = create_pipeline(t, depts[t.department_code],
                                           bus.get(t.business_unit_code) if t.business_unit_code else None)
    tags = {n: Tag.objects.create(name=n, color=c) for n, c in
            (("Hot", "red"), ("Weekend batch", "blue"), ("Referral", "green"), ("Enterprise", "purple"),
             ("Price sensitive", "yellow"))}
    sources = list(LeadSource.objects.filter(is_active=True))
    reasons = list(LostReason.objects.filter(is_active=True))

    # ---------- Central Sales: campaigns, routing, targets ----------
    camp = {}
    for code, name, channel, depts_for, spend, start_days in (
            ("dm-course-dec", "Digital marketing course · December intake", "META_ADS", ["FAD"], 85000, 35),
            ("sme-growth", "SME growth packages", "GOOGLE_ADS", ["FAD"], 120000, 50),
            ("fullstack-jan", "Full-stack bootcamp · January batch", "GOOGLE_ADS", ["FT"], 60000, 20),
            ("study-abroad-fair", "Study abroad fair, Kochi", "EVENT", ["SAC", "IEC"], 45000, 12)):
        c = Campaign.objects.create(name=name, code=code, channel=channel, status=Campaign.Status.ACTIVE,
                                    department=depts["CSM"], owner=u["kabir"], spend=spend, budget=Decimal(spend) * Decimal("1.4"),
                                    start_date=today - timedelta(days=start_days),
                                    end_date=today + timedelta(days=30), utm_source="google" if "GOOGLE" in channel
                                    else "facebook" if "META" in channel else "", created_by=u["kabir"])
        c.target_departments.set([depts[d] for d in depts_for])
        camp[code] = c
    for pos, (name, dept, bu, method, members) in enumerate((
            ("FyndAds Agency · round robin", "FAD", "FADAG", "ROUND_ROBIN", ["aisha", "arun"]),
            ("FyndAds Academy enquiries", "FAD", "FADAC", "FIXED", ["nisha"]),
            ("Fynd Tech IT enquiries", "FT", "FTIT", "FIXED", ["sanjay"]),
            ("Fynd Tech Academy · lowest workload", "FT", "FTAC", "LOAD", ["farhan"]))):
        r = DistributionRule.objects.create(name=name, position=pos, department=depts[dept], business_unit=bus[bu],
                                            method=method, owner=u["kabir"], created_by=u["kabir"])
        r.members.set([u[m] for m in members])
    month = today.replace(day=1)
    for dept, bu, user, metric, value in (
            ("FAD", None, None, "NEW_LEADS", 40), ("FAD", None, None, "CONVERSIONS", 8),
            ("FAD", "FADAG", None, "REVENUE", 900000), ("FAD", "FADAC", None, "ADMISSIONS", 10),
            ("FAD", "FADAC", None, "FEE_COLLECTION", 300000), ("FT", "FTAC", None, "ADMISSIONS", 8),
            ("FAD", "FADAG", "aisha", "NEW_LEADS", 15), ("FAD", "FADAG", "aisha", "CALLS", 60),
            ("FAD", "FADAG", "arun", "NEW_LEADS", 15), ("FAD", "FADAC", "nisha", "ADMISSIONS", 6),
            ("CSM", None, None, "NEW_LEADS", 80)):
        SalesTarget.objects.create(period="MONTH", period_start=month, metric=metric, target_value=value,
                                   department=depts[dept], business_unit=bus[bu] if bu else None,
                                   user=u[user] if user else None, team=u[user].team if user else None,
                                   is_baseline=True, owner=u["coo"], created_by=u["coo"],
                                   notes="Provisional baseline; review after 30 days of data")

    # ---------- leads ----------
    owners = {"fyndads_agency": ["aisha", "arun"], "fyndads_academy": ["nisha"], "fyndtech_it": ["sanjay"],
              "fyndtech_academy": ["farhan"], "job_consultancy": ["lakshmi"],
              "abroad_jobs": ["joseph"], "study_abroad": ["reena"], "india_education": ["fathima"]}
    camp_for = {"fyndads_agency": "sme-growth", "fyndads_academy": "dm-course-dec", "fyndtech_academy": "fullstack-jan",
                "study_abroad": "study-abroad-fair", "india_education": "study-abroad-fair"}
    leads: dict[str, list[Lead]] = {}
    n = 0
    for key, (count, interests, (lo, hi)) in VOLUME.items():
        p = pipelines[key]
        stages = list(p.stages.filter(kind="OPEN").order_by("position"))
        won = p.stages.filter(kind="WON").order_by("position").first()
        lost = p.stages.get(kind="LOST")
        leads[key] = []
        for i in range(count):
            n += 1
            first, last = rnd.choice(FIRST), rnd.choice(LAST)
            via_central = key not in owners or i % 4 == 0
            creator = u["yash"] if via_central else u[rnd.choice(owners[key])]
            data = {"name": f"{first} {last}", "phone": f"+91 9{rnd.randint(100000000, 999999999)}",
                    "email": f"{first.lower()}.{last.lower()}{n}@example.com" if i % 3 else "",
                    "department": p.department, "business_unit": p.business_unit, "pipeline": p,
                    "city": rnd.choice(CITIES), "interest": rnd.choice(interests), "source": rnd.choice(sources),
                    "company": rnd.choice(COMPANIES) if key in ("fyndads_agency", "fyndtech_it") else "",
                    "expected_revenue": Decimal(rnd.randrange(lo, hi, 1000)),
                    "priority": rnd.choice(["LOW", "MEDIUM", "MEDIUM", "HIGH", "URGENT"])}
            if key in camp_for and i % 2 == 0:
                data["campaign"] = camp[camp_for[key]]
                data["utm"] = {"utm_source": camp[camp_for[key]].utm_source, "utm_campaign": camp_for[key]}
            method, assigned_by = crm.M.CREATED, None
            if via_central:
                data["origin_department"] = depts["CSM"]
                owner, rule_method = pick_owner(data)
                if owner is not None:
                    method, assigned_by = rule_method, creator
                data["owner"] = owner
            else:
                data["owner"] = creator
            lead = crm.create_lead(creator, data, method=method, assigned_by=assigned_by, allow_duplicate=True)
            created = now - timedelta(days=rnd.uniform(0.2, 40))
            Lead.objects.filter(pk=lead.pk).update(created_at=created, stage_entered_at=created,
                                                   first_contact_due_at=created + timedelta(minutes=30))
            lead.refresh_from_db()
            if i % 5 == 1:
                lead.tags.add(tags["Hot"])
            if key == "fyndads_academy" and i % 3 == 0:
                lead.tags.add(tags["Weekend batch"])
            actor = lead.owner or creator
            # Where each lead is now: a spread over the pipeline, a few won and lost.
            roll = rnd.random()
            if i == 0 and lead.owner_id is None:
                pass  # leave one fresh, unassigned and never contacted: it breaches the SLA
            elif roll < 0.12 and key not in ("fyndads_academy", "fyndtech_academy"):
                _touch(lead, actor, rnd, created)
                crm.move_stage(lead, won, actor)
            elif roll < 0.22:
                _touch(lead, actor, rnd, created)
                crm.move_stage(lead, lost, actor, lost_reason=rnd.choice(reasons), lost_note="Followed up twice.")
            elif roll > 0.3:
                _touch(lead, actor, rnd, created)
                target = stages[min(len(stages) - 1, rnd.randint(1, max(1, len(stages) - 2)))]
                crm.move_stage(lead, target, actor)
                lead.next_follow_up_at = now + timedelta(hours=rnd.choice([-30, -5, 2, 5, 26, 50, 75, 120]))
                lead.next_action = rnd.choice(["Call back with pricing", "Share proposal", "Book a demo class",
                                               "Confirm meeting", "Send brochure on WhatsApp", "Collect documents"])
                lead.save(update_fields=["next_follow_up_at", "next_action", "updated_at"])
                crm.sync_next_step(lead, actor)
            leads[key].append(lead)
    for d in (2, 3):  # a recent duplicate for the merge demo
        src = leads["fyndads_agency"][d]
        if src.is_open:
            crm.create_lead(u["arun"], {"name": src.name.split()[0] + " " + src.name.split()[-1][0] + ".",
                                        "phone": src.phone, "department": src.department,
                                        "business_unit": src.business_unit, "owner": u["arun"],
                                        "interest": src.interest}, allow_duplicate=True)
            break

    # ---------- academies ----------
    fa = Academy.objects.create(business_unit=bus["FADAC"], department=depts["FAD"], name="FyndAds Academy", code="FAA",
                                certificate_signatory="Divya Menon", certificate_signatory_title="Head, FyndAds Academy",
                                created_by=u["admin"])
    fta = Academy.objects.create(business_unit=bus["FTAC"], department=depts["FT"], name="Fynd Tech Academy",
                                 code="FTA", certificate_signatory="Tanvi Shah",
                                 certificate_signatory_title="Head, Fynd Tech Academy", created_by=u["admin"])
    Trainer.objects.create(academy=fa, user=u["manoj"], expertise="Performance marketing, SEO")
    Trainer.objects.create(academy=fta, user=u["pooja"], expertise="React, Django, Python")
    courses = {}
    for academy_obj, cat, code, name, fee, weeks, modules in (
            (fa, "Digital marketing", "ADM", "Advanced Digital Marketing", 35000, 12,
             ["Marketing foundations", "SEO", "Google Ads", "Meta ads", "Analytics", "Capstone project"]),
            (fa, "Digital marketing", "PM", "Performance Marketing", 22000, 8,
             ["Funnels", "Search ads", "Social ads", "Measurement"]),
            (fa, "Digital marketing", "SEO", "SEO Masterclass", 15000, 6, ["Technical SEO", "Content", "Links"]),
            (fta, "Software", "FSW", "Full-stack Web Development", 55000, 16,
             ["HTML & CSS", "JavaScript", "React", "Python & Django", "Databases", "Deployment", "Capstone"]),
            (fta, "Data", "PDA", "Python & Data Analytics", 40000, 10,
             ["Python basics", "Pandas", "Visualisation", "SQL", "Project"])):
        category, _ = CourseCategory.objects.get_or_create(academy=academy_obj, name=cat)
        c = Course(academy=academy_obj, category=category, code=code, name=name, fee=Decimal(fee),
                   duration_weeks=weeks, duration_hours=weeks * 6, pass_percentage=50, owner=u["admin"],
                   created_by=u["admin"])
        c._place(academy_obj)
        c.save()
        for pos, title in enumerate(modules):
            CourseModule.objects.create(course=c, title=title, hours=6, position=pos)
        courses[code] = c

    def batch(academy_obj, course, code, trainer, start, weeks, days, status):
        b = Batch(academy=academy_obj, course=course, code=code, name=f"{course.name} · {start:%b %Y}",
                  trainer=trainer, start_date=start, end_date=start + timedelta(weeks=weeks, days=-1), days=days,
                  start_time=time(10), end_time=time(12, 30), capacity=20, status=status, location="Kochi campus",
                  owner=u["admin"], created_by=u["admin"])
        b._place(academy_obj)
        b.save()
        academy.generate_sessions(b, u["admin"])
        return b

    b_adm = batch(fa, courses["ADM"], "FAA-ADM-2611", u["manoj"], today - timedelta(weeks=5), 12,
                  ["mon", "wed", "fri"], Batch.Status.ONGOING)
    b_adm_next = batch(fa, courses["ADM"], "FAA-ADM-2701", u["manoj"], today + timedelta(weeks=4), 12,
                       ["sat", "sun"], Batch.Status.PLANNED)
    b_pm_done = batch(fa, courses["PM"], "FAA-PM-2609", u["manoj"], today - timedelta(weeks=14), 8,
                      ["tue", "thu"], Batch.Status.ONGOING)  # closed once its students finish, below
    b_fsw = batch(fta, courses["FSW"], "FTA-FSW-2610", u["pooja"], today - timedelta(weeks=8), 16,
                  ["mon", "tue", "wed", "thu"], Batch.Status.ONGOING)
    b_pda = batch(fta, courses["PDA"], "FTA-PDA-2701", u["pooja"], today + timedelta(weeks=3), 10,
                  ["sat"], Batch.Status.PLANNED)

    def admit(by, academy_obj, course, b, *, lead=None, pay=1.0, installments=1, discount=0, reason="",
              first_due=None):
        if lead is not None:
            contact = None
        else:
            first, last = rnd.choice(FIRST), rnd.choice(LAST)
            from apps.crm import normalize
            from apps.crm.models import Contact

            phone = f"+91 8{rnd.randint(100000000, 999999999)}"
            contact = Contact.objects.create(name=f"{first} {last}", phone=phone,
                                             phone_normalized=normalize.phone(phone), city=rnd.choice(CITIES),
                                             owner=by, department=academy_obj.department,
                                             business_unit=academy_obj.business_unit, created_by=by)
        enr = academy.admit(by, academy=academy_obj, course=course, contact=contact, lead=lead, owner=by,
                            installment_count=installments, first_due=first_due or today - timedelta(days=20),
                            discount=discount, discount_reason=reason,
                            student_fields={"qualification": rnd.choice(["B.Com", "BBA", "B.Tech", "BA English",
                                                                         "MBA"])})
        if pay:
            amount = (enr.net_fee * Decimal(str(pay))).quantize(Decimal("1"))
            if amount > 0:
                academy.record_payment(by, enr, amount=amount, paid_on=today - timedelta(days=rnd.randint(1, 18)),
                                       mode=rnd.choice(["UPI", "UPI", "CARD", "BANK", "CASH"]))
        if b is not None:
            enr.refresh_from_db()
            academy.allocate_batch(enr, b, by)
        enr.refresh_from_db()
        return enr

    # Late-stage academy enquiries become paid admissions (the lead converts on first payment).
    adm_students = []
    for lead in leads["fyndads_academy"][:6]:
        if lead.is_open and lead.owner_id:
            adm_students.append(admit(lead.owner, fa, courses["ADM"], b_adm, lead=lead,
                                      pay=rnd.choice([1.0, 0.5, 0.34]), installments=rnd.choice([1, 2, 3])))
    for _ in range(5):
        adm_students.append(admit(u["nisha"], fa, courses["ADM"], b_adm, pay=rnd.choice([1.0, 0.5]), installments=2))
    pending = admit(u["nisha"], fa, courses["ADM"], b_adm_next, pay=0, installments=3,
                    first_due=today - timedelta(days=10))  # overdue first instalment
    discount = admit(u["nisha"], fa, courses["PM"], None, pay=0, discount=4000, reason="Alumni referral")
    pm_done = [admit(u["nisha"], fa, courses["PM"], b_pm_done, pay=1.0) for _ in range(4)]
    fsw = [admit(u["farhan"], fta, courses["FSW"], b_fsw, lead=lead, pay=1.0)
           for lead in leads["fyndtech_academy"][:4] if lead.is_open and lead.owner_id]
    fsw += [admit(u["farhan"], fta, courses["FSW"], b_fsw, pay=0.5, installments=2) for _ in range(4)]
    admit(u["farhan"], fta, courses["PDA"], b_pda, pay=0.25, installments=4)

    # Attendance on past sessions, results, completion and certificates.
    for b, enrolments in ((b_adm, adm_students), (b_fsw, fsw), (b_pm_done, pm_done)):
        ids = [e.pk for e in enrolments if e.batch_id == b.pk]
        for s in Session.objects.filter(batch=b, date__lt=today):
            academy.mark_attendance(s, {i: rnd.choices(["PRESENT", "LATE", "ABSENT"], [85, 8, 7])[0] for i in ids},
                                    b.trainer)
        for title, kind, due in (("Assignment 1", "ASSIGNMENT", b.start_date + timedelta(weeks=3)),
                                 ("Mid-term quiz", "QUIZ", b.start_date + timedelta(weeks=5))):
            if due >= today:
                continue
            a = Assessment.objects.create(batch=b, title=title, kind=kind, due_date=due, max_marks=100)
            academy.record_results(a, [{"enrolment_id": i, "marks": rnd.randint(48, 96)} for i in ids], b.trainer)
    final = Assessment.objects.create(batch=b_pm_done, title="Final project", kind="PROJECT", max_marks=100, weight=2,
                                      due_date=b_pm_done.end_date)
    academy.record_results(final, [{"enrolment_id": e.pk, "marks": rnd.randint(55, 92)} for e in pm_done],
                           u["manoj"])
    for e in pm_done:
        e.refresh_from_db()
        academy.complete(e, u["manoj"])
        e.refresh_from_db()
        academy.issue_certificate(e, u["manoj"])
    Batch.objects.filter(pk=b_pm_done.pk).update(status=Batch.Status.COMPLETED)
    Placement.objects.create(academy=fa, student=pm_done[0].student, status=Placement.Status.PLACED,
                             company="Coastal Realty", role_title="Performance Marketing Executive",
                             annual_package=Decimal("360000"), placed_on=today - timedelta(days=9), owner=u["nisha"],
                             department=depts["FAD"], business_unit=bus["FADAC"], created_by=u["nisha"])
    Placement.objects.create(academy=fa, student=pm_done[1].student, status=Placement.Status.INTERVIEWING,
                             company="Bloom Bakery", role_title="Social Media Executive", owner=u["nisha"],
                             department=depts["FAD"], business_unit=bus["FADAC"], created_by=u["nisha"])
    for academy_obj, b, cat, amount, desc in ((fa, b_adm, "TRAINER", 45000, "Guest session: Meta ads"),
                                              (fa, None, "MARKETING", 18000, "Instagram promotion"),
                                              (fta, b_fsw, "SOFTWARE", 12000, "Cloud credits for student projects")):
        AcademyExpense.objects.create(academy=academy_obj, batch=b, date=today - timedelta(days=rnd.randint(3, 25)),
                                      category=cat, amount=Decimal(amount), description=desc, owner=u["admin"],
                                      department=academy_obj.department, business_unit=academy_obj.business_unit,
                                      created_by=u["admin"])
    refund_enr = next((e for e in fsw if e.paid_total() > 0), None)
    if refund_enr is not None:
        academy.request_refund(u["farhan"], refund_enr, Decimal("5000"), "Relocating to Dubai; leaving after week 2")

    # ---------- approvals ----------
    approvals.submit("EXPENSE", requester=u["aisha"], title="Client lunch with Coastal Realty", amount=Decimal(3200),
                     department=depts["FAD"], business_unit=bus["FADAG"], description="Proposal walkthrough")
    approvals.submit("PURCHASE", requester=u["sara"], title="SEMrush annual licence", amount=Decimal(96000),
                     department=depts["FAD"], description="Renewal for the agency SEO team")
    done = approvals.submit("EXPENSE", requester=u["arun"], title="Travel to Thrissur client", amount=Decimal(1800),
                            department=depts["FAD"], business_unit=bus["FADAG"])
    approvals.decide(done, u["leela"], "APPROVED", "Approved, attach the bills")
    reassign = next((l for l in leads["fyndads_agency"] if l.is_open and l.owner_id == u["aisha"].pk), None)
    if reassign is not None:
        approvals.submit("LEAD_REASSIGNMENT", requester=u["aisha"], subject=reassign, department=reassign.department,
                         business_unit=reassign.business_unit, title=f"Reassign {reassign.code} {reassign.name} to "
                         f"{u['arun'].full_name}", description="Prefers a Malayalam-speaking executive",
                         subject_label=f"{reassign.code} {reassign.name}", subject_link=f"/leads/{reassign.pk}",
                         payload={"to_user_id": u["arun"].pk, "reason": "Prefers a Malayalam-speaking executive"})
    ApprovalDelegation.objects.create(user=u["sara"], delegate=u["leela"], start_date=today + timedelta(days=14),
                                      end_date=today + timedelta(days=21), reason="Annual leave",
                                      created_by=u["sara"])

    # ---------- saved views ----------
    SavedView.objects.create(owner=u["sara"], entity="crm.lead", name="Hot agency leads",
                             filters={"tag": str(tags["Hot"].pk), "business_unit": str(bus["FADAG"].pk), "open": "1"},
                             sort="priority", is_shared=True)
    SavedView.objects.create(owner=u["aisha"], entity="crm.lead", name="Overdue follow-ups",
                             filters={"mine": "1", "follow_up": "overdue"}, sort="follow_up")

    # A first pass of the scheduler: SLA breaches, overdue follow-ups and fees raise their alerts.
    from apps.automation.engine import run_scheduled

    run_scheduled()
    return {"leads": Lead.objects.count(), "students": Enrolment.objects.values("student").distinct().count(),
            "batches": Batch.objects.count(), "discount_pending": discount.pk, "pending_fee": pending.pk}


def _touch(lead, actor, rnd, created):
    """Record first contact (and maybe a meeting) shortly after the lead came in."""
    when = created + timedelta(minutes=rnd.randint(5, 240))
    act = crm.log_interaction(actor, lead, kind=rnd.choice(["CALL", "CALL", "WHATSAPP"]),
                              subject="Intro call", outcome=rnd.choice(["CONNECTED", "INTERESTED", "CALLBACK"]),
                              body=rnd.choice(["Shared the brochure.", "Asked for pricing.", "Wants a call next week.",
                                               "Comparing with two other providers."]), direction="OUT",
                              duration_minutes=rnd.randint(3, 20))
    Activity.objects.filter(pk=act.pk).update(completed_at=when, due_at=when, created_at=when)
    Lead.objects.filter(pk=lead.pk).update(first_contacted_at=when, last_contacted_at=when)
    lead.first_contacted_at = lead.last_contacted_at = when


def reset_models():
    """Stage 1 tables in delete order (children first)."""
    from apps.academy import models as A
    from apps.approvals import models as P
    from apps.automation.models import AutomationRun
    from apps.core.models import NotificationPreference, NumberSequence
    from apps.crm import models as C

    return [A.Certificate, A.AssessmentResult, A.Assessment, A.StudentAttendance, A.Session, A.Refund, A.FeePayment,
            A.FeeInstallment, A.Placement, A.AcademyExpense, A.Enrolment, A.Student, A.Batch, A.Trainer,
            A.CourseModule, A.Course, A.CourseCategory, A.Academy, P.ApprovalAction, P.ApprovalRequest,
            P.ApprovalDelegation, AutomationRun, C.Activity, C.LeadStageHistory, C.LeadAssignment, C.Lead,
            C.ImportJob, C.ContactRelationship, C.Contact, DistributionRule, SalesTarget, Campaign, C.PipelineStage,
            C.Pipeline, C.Tag, Holiday, SavedView, NotificationPreference, NumberSequence]

