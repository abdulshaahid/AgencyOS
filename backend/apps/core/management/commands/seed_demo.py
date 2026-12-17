"""Populate a realistic FyndBiz Global demo workspace with data for every role.

Usage: python manage.py seed_demo [--reset] [--light]

--light keeps two weeks of attendance, time and timesheet history instead of six (a smaller demo database).

Demo logins (password ``Agency@2026``):
    admin@agencyos.dev    Administrator          — everything, including roles, settings and the audit log
    ceo@agencyos.dev      CEO                    — company-wide, read-mostly
    coo@agencyos.dev      COO                    — all operating departments
    hr@agencyos.dev       HR Executive           — people, attendance, leave
    sara@agencyos.dev     Department Head        — FyndAds Digital Marketing (Agency + Academy)
    arjun@agencyos.dev    Department Head        — Fynd Tech (IT projects + Fynd Tech Academy)
    rohan@agencyos.dev    Team Leader / PM       — FyndAds brand & design team
    rahul@agencyos.dev    Developer              — own tasks in every workflow state, time, leave
    nisha@agencyos.dev    Counsellor             — FyndAds Academy only
    aisha@agencyos.dev    Sales Executive        — own FyndAds Agency leads (manager: Leela)
    kabir@agencyos.dev    Central Sales Head     — campaigns, lead routing, view-only on divisions' leads
    divya@agencyos.dev    Business Unit Head     — FyndAds Academy (courses, batches, fees, approvals)
    manoj@agencyos.dev    Trainer                — own batches: timetable, attendance, marks
    tanvi@agencyos.dev    Business Unit Head     — Fynd Tech Academy only (no IT project records)
    sanjay@agencyos.dev   Sales Executive        — Fynd Tech IT: quotations and contracts
    sneha@agencyos.dev    Developer (QA)         — tests Fynd Tech work, verifies bugs
    deepak@agencyos.dev   Accounts Executive     — project payment schedules and receipts
    imran@agencyos.dev    Department Head        — FyndBiz Job Consultancy (domestic placements)
    lakshmi@agencyos.dev  Recruitment Executive  — own domestic candidates, interviews, placements
    rashid@agencyos.dev   Department Head        — Abroad Job Consultancy (demand letters, visas)
    joseph@agencyos.dev   Recruitment Executive  — own overseas candidates, eligibility, visas, fees
    nandini@agencyos.dev  Department Head        — Study Abroad Consultancy
    reena@agencyos.dev    Counsellor             — own study-abroad students, offers, student visas
    suresh@agencyos.dev   Department Head        — India Education Consultancy
    fathima@agencyos.dev  Counsellor             — own India-admission students

Privileged roles must enrol in two-factor authentication on first sign-in (set
MFA_REQUIRED_FOR_PRIVILEGED=false to skip this in a local demo).
"""

import random
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import EmploymentType, Role, User
from apps.attendance.models import AttendanceRecord, LeaveRequest
from apps.clients.models import Client
from apps.core.audit import allow_purge
from apps.core.models import ActivityLog, Attachment, CustomFieldDefinition, Notification
from apps.orgs.models import BusinessUnit, Department, Organisation, Team
from apps.rbac.models import RecordShare, Role as AccessRole, UserDepartmentAccess, UserRole
from apps.projects.models import ChecklistItem, Comment, Project, Task
from apps.timesheets.models import TimeEntry, Timesheet, week_start_for

from apps.core import demo_stage1, demo_stage2, demo_stage3, demo_stage4, demo_stage6

PASSWORD = "Agency@2026"
HISTORY_DAYS = 42  # six weeks of attendance and time
LIGHT_HISTORY_DAYS = 14  # --light: two weeks

# SRS §2.2. code, name, kind, description, business units [(code, name, kind)]
DEPARTMENTS = [
    ("FAD", "FyndAds Digital Marketing", "OPERATING", "Digital marketing agency and its academy",
     [("FADAG", "FyndAds Agency", "SERVICE"), ("FADAC", "FyndAds Academy", "ACADEMY")]),
    ("FT", "Fynd Tech", "OPERATING", "IT & software solutions and its academy",
     [("FTIT", "IT & Software Solutions", "SERVICE"), ("FTAC", "Fynd Tech Academy", "ACADEMY")]),
    ("FJC", "FyndBiz Job Consultancy", "OPERATING", "Domestic placements", []),
    ("FAJ", "FyndBiz Abroad Job Consultancy", "OPERATING", "Overseas placements and visas", []),
    ("SAC", "Study Abroad Consultancy", "OPERATING", "University admissions abroad", []),
    ("IEC", "India Education Consultancy", "OPERATING", "Admissions in India", []),
    ("CSM", "Central Sales & Marketing", "CENTRAL", "Campaigns and lead distribution for every division", []),
    ("FIN", "Finance & Accounts", "CENTRAL", "Accounts, invoicing, GST and payroll", []),
    ("HRA", "HR & Administration", "CENTRAL", "People, attendance, leave and administration", []),
]
# The legacy Agency OS department codes the projects and people below use → (department, business unit).
PLACEMENT = {"ENG": ("FT", "FTIT"), "DES": ("FAD", "FADAG"), "MKT": ("FAD", "FADAG"), "CS": ("FAD", "FADAG"),
             "HR": ("HRA", None), "EXEC": (None, None), "FIN": ("FIN", None), "CSM": ("CSM", None),
             "FADAC": ("FAD", "FADAC"), "FTAC": ("FT", "FTAC"), "FJC": ("FJC", None), "FTIT": ("FT", "FTIT"),
             "FAJ": ("FAJ", None), "SAC": ("SAC", None), "IEC": ("IEC", None)}
TEAMS = [
    # department, business unit, name, lead, members' legacy dept
    ("FT", "FTIT", "Product Engineering", "arjun", "ENG"),
    ("FAD", "FADAG", "Performance & SEO", "sara", "MKT"),
    ("FAD", "FADAG", "Brand & Design", "rohan", "DES"),
    ("FAD", "FADAG", "Client Services", "leela", "CS"),
]
# handle → [(role code, anchor department, anchor business unit)]
ROLES = {
    "admin": [("administrator", None, None)],
    "ceo": [("ceo", None, None)],
    "coo": [("coo", None, None)],
    "director": [("director", None, None)],
    "hr": [("hr_executive", None, None)],
    "farah": [("hr_executive", None, None)],
    "arjun": [("department_head", "FT", None), ("project_manager", None, None)],
    "sara": [("department_head", "FAD", None), ("project_manager", None, None)],
    "rohan": [("team_leader", None, None), ("project_manager", None, None)],
    "leela": [("team_leader", None, None), ("project_manager", None, None)],
    "kabir": [("central_sales_head", "CSM", None)],
    "anita": [("finance_head", "FIN", None)],
    "deepak": [("accounts_executive", None, None)],
    "nisha": [("counsellor", "FAD", "FADAC")],
    "manoj": [("trainer", "FAD", "FADAC")],
    "pooja": [("trainer", "FT", "FTAC")],
    "imran": [("department_head", "FJC", None)],
    "lakshmi": [("recruitment_executive", None, None)],
    "yash": [("sales_executive", None, None)],
    "aisha": [("sales_executive", None, None)],
    "arun": [("sales_executive", None, None)],
    "sanjay": [("sales_executive", None, None)],
    "farhan": [("counsellor", "FT", "FTAC")],
    "divya": [("business_unit_head", "FAD", "FADAC")],
    "tanvi": [("business_unit_head", "FT", "FTAC")],
    "rashid": [("department_head", "FAJ", None)],
    "joseph": [("recruitment_executive", None, None)],
    "nandini": [("department_head", "SAC", None)],
    "reena": [("counsellor", "SAC", None)],
    "suresh": [("department_head", "IEC", None)],
    "fathima": [("counsellor", "IEC", None)],
}
DEVELOPERS = {"rahul", "neha", "kiran", "aditya", "sneha", "zoya"}

# The first five keep their historical ids (the login page shows them by id).
PEOPLE = [
    # email-handle, first, last, role, dept, title, manager-handle, employment
    ("admin", "Maya", "Kapoor", Role.ADMIN, "CS", "Managing Director", None, "FT"),
    ("hr", "Priya", "Nair", Role.HR, "HR", "People Operations Lead", "admin", "FT"),
    ("arjun", "Arjun", "Mehta", Role.MANAGER, "ENG", "Head of Engineering", "admin", "FT"),
    ("sara", "Sara", "Thomas", Role.MANAGER, "MKT", "Marketing Director", "admin", "FT"),
    ("rahul", "Rahul", "Verma", Role.EMPLOYEE, "ENG", "Senior Frontend Engineer", "arjun", "FT"),
    ("neha", "Neha", "Iyer", Role.EMPLOYEE, "ENG", "Backend Engineer", "arjun", "FT"),
    ("kiran", "Kiran", "Das", Role.EMPLOYEE, "ENG", "Mobile Engineer", "arjun", "FT"),
    ("ananya", "Ananya", "Rao", Role.EMPLOYEE, "DES", "Product Designer", "rohan", "FT"),
    ("vikram", "Vikram", "Singh", Role.EMPLOYEE, "MKT", "SEO Specialist", "sara", "FT"),
    ("meera", "Meera", "Joshi", Role.EMPLOYEE, "MKT", "Content Strategist", "sara", "FT"),
    ("dev", "Dev", "Patel", Role.EMPLOYEE, "MKT", "Performance Marketer", "sara", "FT"),
    ("isha", "Isha", "Ghosh", Role.EMPLOYEE, "DES", "Brand Designer", "rohan", "CONTRACT"),
    ("rohan", "Rohan", "Desai", Role.MANAGER, "DES", "Design Director", "admin", "FT"),
    ("leela", "Leela", "Menon", Role.MANAGER, "CS", "Client Services Manager", "admin", "FT"),
    ("farah", "Farah", "Khan", Role.HR, "HR", "HR Executive", "hr", "FT"),
    ("aditya", "Aditya", "Kulkarni", Role.EMPLOYEE, "ENG", "Full-stack Engineer", "arjun", "FT"),
    ("sneha", "Sneha", "Reddy", Role.EMPLOYEE, "ENG", "QA Engineer", "arjun", "FT"),
    ("zoya", "Zoya", "Sheikh", Role.EMPLOYEE, "ENG", "Frontend Intern", "rahul", "INTERN"),
    ("nikhil", "Nikhil", "Bose", Role.EMPLOYEE, "MKT", "Social Media Executive", "sara", "PT"),
    ("tara", "Tara", "Pillai", Role.EMPLOYEE, "DES", "Motion Designer", "rohan", "FT"),
    ("omkar", "Omkar", "Jain", Role.EMPLOYEE, "CS", "Account Executive", "leela", "FT"),
    ("riya", "Riya", "Chopra", Role.EMPLOYEE, "CS", "Project Coordinator", "leela", "FT"),
    # FyndBiz leadership and the other divisions (persona None: they don't log project time)
    ("ceo", "Vivek", "Raman", None, "EXEC", "Chief Executive Officer", None, "FT"),
    ("coo", "Shalini", "Gupta", None, "EXEC", "Chief Operating Officer", "ceo", "FT"),
    ("director", "Harish", "Menon", None, "EXEC", "Director", None, "FT"),
    ("kabir", "Kabir", "Sethi", None, "CSM", "Central Sales Head", "coo", "FT"),
    ("yash", "Yash", "Arora", None, "CSM", "Sales Executive", "kabir", "FT"),
    ("anita", "Anita", "Bhat", None, "FIN", "Finance Head", "coo", "FT"),
    ("deepak", "Deepak", "Nambiar", None, "FIN", "Accounts Executive", "anita", "FT"),
    ("nisha", "Nisha", "Varghese", None, "FADAC", "Academy Counsellor", "divya", "FT"),
    ("manoj", "Manoj", "Pillai", None, "FADAC", "Digital Marketing Trainer", "divya", "FT"),
    ("pooja", "Pooja", "Krishnan", None, "FTAC", "Full-stack Trainer", "arjun", "FT"),
    ("imran", "Imran", "Qureshi", None, "FJC", "Head of Job Consultancy", "coo", "FT"),
    ("lakshmi", "Lakshmi", "Iyer", None, "FJC", "Recruitment Executive", "imran", "FT"),
    # Stage 1: sales and academy staff
    ("aisha", "Aisha", "Rahman", None, "CS", "Sales Executive", "leela", "FT"),
    ("arun", "Arun", "Kumar", None, "CS", "Sales Executive", "leela", "FT"),
    ("sanjay", "Sanjay", "Pillai", None, "FTIT", "Business Development Executive", "arjun", "FT"),
    ("farhan", "Farhan", "Ali", None, "FTAC", "Academy Counsellor", "arjun", "FT"),
    ("divya", "Divya", "Menon", None, "FADAC", "Head, FyndAds Academy", "sara", "FT"),
    # Stage 2: Fynd Tech Academy gets its own head, separate from the IT business
    ("tanvi", "Tanvi", "Shah", None, "FTAC", "Head, Fynd Tech Academy", "arjun", "FT"),
    # Stage 3: the abroad-jobs and education consultancies get their own heads and staff
    ("rashid", "Rashid", "Khan", None, "FAJ", "Head of Abroad Job Consultancy", "coo", "FT"),
    ("joseph", "Joseph", "Mathew", None, "FAJ", "Overseas Recruitment Executive", "rashid", "FT"),
    ("nandini", "Nandini", "Das", None, "SAC", "Head of Study Abroad", "coo", "FT"),
    ("reena", "Reena", "Thomas", None, "SAC", "Study Abroad Counsellor", "nandini", "FT"),
    ("suresh", "Suresh", "Rao", None, "IEC", "Head of India Education", "coo", "FT"),
    ("fathima", "Fathima", "Beevi", None, "IEC", "Admissions Counsellor", "suresh", "FT"),
]
EMPLOYMENT = {"FT": EmploymentType.FULL_TIME, "PT": EmploymentType.PART_TIME,
              "CONTRACT": EmploymentType.CONTRACT, "INTERN": EmploymentType.INTERN}

CLIENTS = [
    # name, industry, contact, email, phone, retainer, status, account manager
    ("Northwind Retail", "E-commerce", "Laura Chen", "laura@northwind.example", "+44 20 7946 0101", 450000, "ACTIVE", "leela"),
    ("Bluepeak Health", "Healthcare", "Dr. Omar Aziz", "omar@bluepeak.example", "+971 4 555 0142", 320000, "ACTIVE", "arjun"),
    ("Lumen Fintech", "Financial services", "Hannah Wolfe", "hannah@lumen.example", "+1 415 555 0199", 600000, "ACTIVE", "sara"),
    ("Greenleaf Foods", "FMCG", "Ravi Shankar", "ravi@greenleaf.example", "+91 80 4567 1200", 180000, "ACTIVE", "sara"),
    ("Orbit Travel", "Travel", "Sofia Marquez", "sofia@orbit.example", "+34 91 555 0110", 0, "LEAD", "leela"),
    ("Atlas Logistics", "Logistics", "Tom Becker", "tom@atlas.example", "+49 30 5550 1234", 250000, "ACTIVE", "sara"),
    ("Saffron Hotels", "Hospitality", "Anjali Verma", "anjali@saffron.example", "+91 22 6655 9900", 220000, "PAUSED", "leela"),
    ("Kite EdTech", "Education", "Marcus Lee", "marcus@kite.example", "+65 6555 0188", 0, "CHURNED", "arjun"),
    ("Pulse Fitness", "Health & fitness", "Elena Rossi", "elena@pulse.example", "+39 02 5550 7788", 140000, "ACTIVE", "rohan"),
]

PROJECTS = [
    # name, key, client, manager, members, status, budget-hours, dept, due-offset-days
    ("Northwind storefront rebuild", "NWS", "Northwind Retail", "arjun", ["rahul", "neha", "ananya", "sneha"],
     Project.Status.ACTIVE, 640, "ENG", 24),
    ("Bluepeak patient app", "BPA", "Bluepeak Health", "arjun", ["kiran", "neha", "aditya", "rahul", "zoya"],
     Project.Status.ACTIVE, 900, "ENG", 55),
    ("Lumen growth retainer", "LUM", "Lumen Fintech", "sara", ["vikram", "meera", "dev", "nikhil"],
     Project.Status.ACTIVE, 480, "MKT", 70),
    ("Greenleaf brand refresh", "GLB", "Greenleaf Foods", "rohan", ["isha", "meera", "tara"],
     Project.Status.ACTIVE, 220, "DES", -4),
    ("Atlas SEO audit", "ATL", "Atlas Logistics", "sara", ["vikram"], Project.Status.PLANNING, 80, "MKT", 40),
    ("Lumen marketing site", "LMS", "Lumen Fintech", "arjun", ["rahul", "isha"], Project.Status.COMPLETED, 300, "ENG", -12),
    ("Pulse app onboarding UX", "PLS", "Pulse Fitness", "rohan", ["ananya", "tara", "aditya"],
     Project.Status.ACTIVE, 260, "DES", 30),
    ("Saffron booking engine", "SAF", "Saffron Hotels", "arjun", ["aditya", "sneha"], Project.Status.ON_HOLD, 520, "ENG", 90),
    ("Kite LMS migration", "KIT", "Kite EdTech", "arjun", ["neha"], Project.Status.CANCELLED, 400, "ENG", -30),
    ("Northwind holiday campaign", "NHC", "Northwind Retail", "sara", ["dev", "nikhil", "isha", "omkar"],
     Project.Status.ACTIVE, 180, "MKT", 12),
]

TASK_TEMPLATES = {
    "ENG": [
        "Set up CI pipeline", "Implement auth flow", "Product listing page", "Checkout integration",
        "Performance audit & fixes", "API rate limiting", "Push notification service", "Accessibility pass",
        "Analytics events", "Error monitoring setup", "Search with filters", "Release checklist",
        "Payment gateway retries", "Offline mode for app", "Image CDN migration", "Write E2E smoke tests",
    ],
    "MKT": [
        "Keyword research", "Landing page copy", "Paid social campaign", "Monthly performance report",
        "Technical SEO fixes", "Email nurture sequence", "Competitor analysis", "Blog content calendar",
        "Conversion tracking audit", "A/B test hero variants", "Influencer shortlist", "Retargeting audiences",
    ],
    "DES": [
        "Moodboard & direction", "Logo exploration", "Design system tokens", "Packaging mockups",
        "Social templates", "Brand guidelines doc", "Illustration set", "Onboarding flow wireframes",
        "Usability test round 1", "Motion principles",
    ],
}
LABELS = ["frontend", "backend", "client-ask", "seo", "content", "bug", "design", "quick-win"]
CHECKLIST = ["Draft", "Internal review", "Client feedback addressed", "Final QA", "Handover notes"]
COMMENTS = [
    "Pushed a first pass — feedback welcome.",
    "Client asked to keep the current colour palette.",
    "Blocked on API credentials, chasing with the client.",
    "Looks good, just a couple of spacing issues on mobile.",
    "Can we split this into two smaller tasks?",
    "Shared the preview link in the client channel.",
    "Estimates look tight — flagging the risk early.",
    "Done on staging, waiting for the client's sign-off.",
]
REVIEW_NOTES = [
    "Please tighten up the edge cases before we ship this.",
    "Copy needs one more pass against the brand voice guide.",
    "Mobile layout breaks below 360px — please fix and resubmit.",
]
LEAVE_REASONS = {
    "ANNUAL": ["Family wedding in Kochi", "Trip to the hills", "Visiting parents", "Long weekend break"],
    "SICK": ["Fever", "Migraine", "Dental procedure", "Food poisoning"],
    "CASUAL": ["Personal errand", "Bank and paperwork", "Moving house", "Child's school event"],
    "UNPAID": ["Extended travel"],
}


def backdate(obj, when):
    """auto_now_add fields can't be set on create; rewrite them afterwards."""
    type(obj).objects.filter(pk=obj.pk).update(created_at=when)


class Command(BaseCommand):
    help = "Seed a demo workspace with realistic data for every role."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing data first")
        parser.add_argument("--light", action="store_true",
                            help=f"Only {LIGHT_HISTORY_DAYS} days of attendance and time history (smaller database)")

    @transaction.atomic
    def handle(self, *args, reset=False, light=False, **opts):
        self.rnd = rnd = random.Random(42)
        self.history_days = LIGHT_HISTORY_DAYS if light else HISTORY_DAYS
        with allow_purge():  # the audit log is append-only; seeding backdates and resets it
            self._handle(rnd, reset)

    def _handle(self, rnd, reset):
        if reset:
            demo_stage6.purge()
            demo_stage4.purge()
            for m in demo_stage3.reset_models() + demo_stage2.reset_models() + demo_stage1.reset_models():
                m._base_manager.all().delete()
            for m in (Notification, ActivityLog, Attachment, RecordShare, UserDepartmentAccess, TimeEntry, Timesheet,
                      AttendanceRecord, LeaveRequest, Comment, ChecklistItem, Task, Project, Client,
                      CustomFieldDefinition):
                m.objects.all().delete()
            Team.objects.all().delete()
            User.objects.all().delete()
            BusinessUnit.objects.all().delete()
            Department.objects.all().delete()
        elif User.objects.exists():
            self.stdout.write(self.style.WARNING("Data already exists. Use --reset to re-seed."))
            return

        self.now = timezone.now()
        self.today = today = timezone.localdate()

        # ---------- Organisation ----------
        org = Organisation.default()
        Organisation.objects.filter(pk=org.pk).update(
            name="FyndBiz Global", legal_name="FyndBiz Global Private Limited", code="FBG", state_code="32",
            gstin="32AAACF1234A1Z5", timezone="Asia/Kolkata", currency="INR", fy_start_month=4)
        depts, bus = {}, {}
        for pos, (code, name, kind, desc, units) in enumerate(DEPARTMENTS):
            depts[code] = Department.objects.create(name=name, code=code, kind=kind, description=desc, position=pos,
                                                    settings={"first_contact_minutes": 30})
            for upos, (bcode, bname, bkind) in enumerate(units):
                bus[bcode] = BusinessUnit.objects.create(department=depts[code], name=bname, code=bcode, kind=bkind,
                                                         position=upos)

        def place(legacy):
            d, b = PLACEMENT[legacy]
            return (depts[d] if d else None), (bus[b] if b else None)

        users: dict[str, User] = {}
        self.persona: dict[int, str | None] = {}
        for i, (handle, first, last, role, dept, title, _mgr, emp) in enumerate(PEOPLE, start=1):
            d, b = place(dept)
            users[handle] = User.objects.create_user(
                email=f"{handle}@agencyos.dev", password=PASSWORD, first_name=first, last_name=last,
                department=d, business_unit=b, job_title=title, employee_code=f"FBG-{i:03d}",
                phone=f"+91 98{rnd.randint(10000000, 99999999)}", employment_type=EMPLOYMENT[emp],
                weekly_capacity_hours=20 if emp == "PT" else 40,
                hourly_cost=Decimal(rnd.choice([600, 900, 1200, 1500, 1800, 2500]) if emp != "INTERN" else 400),
                joined_on=today - timedelta(days=rnd.randint(45, 1500)),
                is_staff=role == Role.ADMIN, is_superuser=role == Role.ADMIN,
            )
            self.persona[users[handle].pk] = role
        for handle, *_rest in PEOPLE:  # managers are set once everyone exists
            mgr = dict((p[0], p[6]) for p in PEOPLE)[handle]
            if mgr:
                User.objects.filter(pk=users[handle].pk).update(manager=users[mgr])
                users[handle].manager = users[mgr]
        # A deactivated ex-employee, so HR/admin can see the filter in action.
        users["karan"] = User.objects.create_user(
            email="karan@agencyos.dev", password=PASSWORD, first_name="Karan", last_name="Malhotra",
            department=depts["FT"], business_unit=bus["FTIT"], job_title="Backend Engineer", employee_code="FBG-099",
            manager=users["arjun"], joined_on=today - timedelta(days=900), is_active=False,
        )
        for code, head in (("FT", "arjun"), ("FAD", "sara"), ("HRA", "hr"), ("CSM", "kabir"), ("FIN", "anita"),
                           ("FJC", "imran"), ("FAJ", "rashid"), ("SAC", "nandini"), ("IEC", "suresh")):
            depts[code].head = users[head]
            depts[code].save()
        for code, head in (("FADAG", "sara"), ("FADAC", "divya"), ("FTIT", "arjun"), ("FTAC", "tanvi")):
            bus[code].head = users[head]
            bus[code].save()

        # Teams: led by the manager, members are the people from that legacy department reporting into them.
        teams = {}
        for d, b, name, lead, legacy in TEAMS:
            teams[name] = Team.objects.create(department=depts[d], business_unit=bus[b], name=name, lead=users[lead])
            members = [users[p[0]].pk for p in PEOPLE if p[4] == legacy]
            User.objects.filter(pk__in=members).update(team=teams[name])

        # Access roles (RBAC). Everyone else is a developer (engineering) or an employee.
        role_by_code = {r.code: r for r in AccessRole.objects.all()}
        for handle, u in users.items():
            grants = ROLES.get(handle) or [("developer" if handle in DEVELOPERS else "employee", None, None)]
            for code, d, b in grants:
                UserRole.objects.create(user=u, role=role_by_code[code], department=depts[d] if d else None,
                                        business_unit=bus[b] if b else None, granted_by=users.get("admin"))
        UserRole.objects.create(user=users["karan"], role=role_by_code["developer"])
        # A time-boxed cross-department grant (SRS §4.4): Kabir may see Study Abroad during a campaign.
        UserDepartmentAccess.objects.create(user=users["kabir"], department=depts["SAC"], granted_by=users["admin"],
                                            reason="Spring admissions campaign", expires_at=self.now + timedelta(days=30))
        self.users = users
        active = [u for h, u in users.items() if u.is_active]

        # ---------- Clients & projects ----------
        clients = {}
        for name, industry, contact, email, phone, retainer, status, am in CLIENTS:
            c = Client.objects.create(
                department=users[am].department, business_unit=users[am].business_unit,
                name=name, industry=industry, contact_name=contact, contact_email=email, contact_phone=phone,
                website=f"https://{name.split()[0].lower()}.example", account_manager=users[am],
                monthly_retainer=retainer, created_by=users["admin"], status=status,
                address=rnd.choice(["Level 4, Tower B, Bengaluru", "12 Harbour Street, London", "Dubai Internet City, Bldg 9"]),
                notes={"PAUSED": "Paused until their new fiscal year (April). Keep in touch monthly.",
                       "CHURNED": "Moved in-house after the LMS migration was cancelled.",
                       "LEAD": "Intro call done — proposal for a booking revamp due next week."}.get(status, ""),
            )
            backdate(c, self.now - timedelta(days=rnd.randint(90, 700)))
            self.log(users["admin"], "client.created", c, label=name, days_ago=rnd.randint(60, 200))
            clients[name] = c

        tasks: list[Task] = []
        for name, key, client, mgr, members, status, budget, dept, due in PROJECTS:
            p = Project.objects.create(
                name=name, key=key, client=clients[client], manager=users[mgr], status=status,
                color=rnd.choice(["#6366f1", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6"]),
                budget_hours=budget, department=place(dept)[0], business_unit=place(dept)[1], start_date=today - timedelta(days=rnd.randint(40, 110)),
                due_date=today + timedelta(days=due), priority=rnd.choice(["MEDIUM", "HIGH", "HIGH", "URGENT"]),
                description=f"{client} engagement — {name.lower()}. Weekly check-ins on Tuesdays; "
                            f"status reports go to the client every Friday.",
                created_by=users["admin"],
            )
            p.members.set([users[m] for m in members])
            self.log(users[mgr], "project.created", p, project=p, days_ago=rnd.randint(40, 100))
            if status in (Project.Status.ON_HOLD, Project.Status.CANCELLED, Project.Status.COMPLETED):
                self.log(users[mgr], "project.updated", p, project=p, days_ago=rnd.randint(2, 20), to=status)
            tasks += self.make_tasks(p, [users[m] for m in members], users[mgr], dept)

        self.guarantee_employee_coverage(tasks)

        # ---------- Attendance, leave, time, timesheets ----------
        leave_days = self.make_leave(active)
        self.make_attendance(active, leave_days)
        self.make_time(active, tasks, leave_days)

        # ---------- Activity & notifications ----------
        for u in active:
            for _ in range(rnd.randint(2, 6)):
                self.log(u, "auth.login", u, label=u.full_name, days_ago=rnd.uniform(0, 14))
        self.log(users["hr"], "user.created", users["zoya"], label=users["zoya"].full_name, days_ago=50, role="developer")
        self.log(users["hr"], "user.updated", users["karan"], label=users["karan"].full_name, days_ago=25, fields=["is_active"])
        self.log(users["admin"], "department.updated", depts["FAD"], label=depts["FAD"].name, days_ago=33)
        # A record shared across departments (SRS §4.4): a Fynd Tech developer can view one FyndAds project.
        shared = Project.objects.get(key="NHC")
        from django.contrib.contenttypes.models import ContentType

        RecordShare.objects.create(content_type=ContentType.objects.get_for_model(Project), object_id=shared.pk,
                                   user=users["kiran"], access=RecordShare.Access.READ, shared_by=users["sara"],
                                   reason="Tracking pixels for the campaign app")
        CustomFieldDefinition.objects.create(entity="clients.client", key="industry", label="Industry",
                                             help_text="Sector the client works in", position=1)
        CustomFieldDefinition.objects.create(entity="clients.client", key="tier", label="Account tier",
                                             type=CustomFieldDefinition.Type.SELECT, options=["Gold", "Silver", "Bronze"],
                                             position=2)
        self.make_notifications()

        # ---------- Stage 1: CRM, Central Sales, academies, approvals ----------
        stage1 = demo_stage1.seed(self, users, depts, bus)

        # ---------- Stage 2: Fynd Tech IT delivery, quotations, contracts, support ----------
        stage2 = demo_stage2.seed(self, users, depts, bus)

        # ---------- Stage 3: recruitment (domestic and overseas), study abroad and India admissions ----------
        stage3 = demo_stage3.seed(self, users, depts, bus)

        # ---------- Stage 4: finance (ledger, invoices, bills, budgets), HR, payroll, KPIs ----------
        stage4 = demo_stage4.seed_finance(self, users, depts, bus)
        hr = demo_stage4.seed_hr(self, users, depts, bus)
        kpis = demo_stage4.seed_kpis(self, users, depts, bus)
        growth = demo_stage4.seed_growth(self, users, depts, bus)

        # ---------- Stage 6: privacy, MFA, remaining records, and every status/option ----------
        privacy = demo_stage6.seed_privacy(self, users)
        mfa = demo_stage6.seed_mfa(users)
        records = demo_stage6.seed_records(self, users, depts)
        fin6 = demo_stage6.seed_finance_options(users, depts)
        appr6 = demo_stage6.seed_approval_options(users, depts)
        rest6 = demo_stage6.seed_remaining_options(users, depts)
        options = demo_stage6.fill_options()
        period = demo_stage6.close_first_period(users)
        rest6_failed = {k: v for k, v in rest6.items() if v not in ("ok",) and k != "policy"}
        for name, why in {**fin6["skipped"], **options["failed"], **rest6_failed}.items():
            self.stdout.write(self.style.WARNING(f"  not seeded: {name}: {why}"))

        self.stdout.write(self.style.SUCCESS(
            f"Seeded {User.objects.count()} people, {Client.objects.count()} clients, {Project.objects.count()} projects, "
            f"{Task.objects.count()} tasks, {TimeEntry.objects.count()} time entries, "
            f"{AttendanceRecord.objects.count()} attendance records, {LeaveRequest.objects.count()} leave requests, "
            f"{Notification.objects.count()} notifications, {stage1['leads']} leads, {stage1['students']} students in "
            f"{stage1['batches']} batches, {stage2['milestones']} milestones, {stage2['quotations']} quotations, "
            f"{stage2['contracts']} contracts, {stage2['tickets']} support tickets, {stage2['bugs']} bugs, {stage3['candidates']} candidates, "
            f"{stage3['vacancies']} vacancies, {stage3['placements']} placements, {stage3['applicants']} education "
            f"students, {stage3['admissions']} admission applications, {stage4['invoices']} invoices, {stage4['bills']} "
            f"supplier bills, {stage4['budgets']} budget lines, {stage4['backfilled']} division collections posted to "
            f"the ledger, {hr['structures']} salary structures, {hr['payslips']} payslips, {kpis['kpis']} KPIs with "
            f"{kpis['targets']} targets, {growth['links']} payment links, {growth['commissions']} commissions, "
            f"{growth['referrals']} referrals, {privacy['requests']} privacy requests, {privacy['breaches']} breaches, "
            f"{privacy['consents']} consent records, {records['files']} files, {options['filled']} extra records so "
            f"every status and option appears; {period}; approvals {appr6}. Password for all accounts: {PASSWORD}. "
            f"{mfa} privileged accounts have an authenticator: in development the code is 000000."))

    # ------------------------------------------------------------------ helpers

    def log(self, actor, verb, target, *, project=None, label=None, days_ago=0.0, **meta):
        a = ActivityLog.objects.create(
            actor=actor, verb=verb, target_type=target._meta.model_name, target_id=target.pk,
            target_label=label if label is not None else str(getattr(target, "name", target)), project=project, meta=meta,
        )
        backdate(a, self.now - timedelta(days=days_ago, minutes=self.rnd.randint(0, 600)))
        return a

    def make_tasks(self, p, team, mgr, dept):
        rnd = self.rnd
        templates = TASK_TEMPLATES[dept]
        out = []
        n = {Project.Status.PLANNING: 5, Project.Status.CANCELLED: 4}.get(p.status, rnd.randint(9, 13))
        for j, title in enumerate(rnd.sample(templates, k=min(len(templates), n))):
            if p.status == Project.Status.COMPLETED:
                st = Task.Status.DONE
            elif p.status in (Project.Status.PLANNING, Project.Status.CANCELLED):
                st = rnd.choice([Task.Status.BACKLOG, Task.Status.TODO])
            elif p.status == Project.Status.ON_HOLD:
                st = rnd.choice([Task.Status.TODO, Task.Status.IN_PROGRESS, Task.Status.DONE])
            else:
                st = rnd.choices(Task.Status.values, weights=[1, 3, 4, 2, 1, 4])[0]
            out.append(self.make_task(p, title, st, rnd.choice(team) if st != Task.Status.BACKLOG or rnd.random() > .5 else None,
                                      mgr, team, position=(j + 1) * 1000))
        return out

    def make_task(self, p, title, st, assignee, mgr, team, *, position, due=None, priority=None):
        rnd, today = self.rnd, self.today
        created_days = rnd.randint(8, 45)
        t = Task.objects.create(
            project=p, title=title, status=st, priority=priority or rnd.choice(["LOW", "MEDIUM", "MEDIUM", "HIGH", "URGENT"]),
            assignee=assignee, reporter=mgr, position=position,
            estimate_hours=Decimal(rnd.choice([2, 4, 6, 8, 12, 16])),
            start_date=today - timedelta(days=rnd.randint(1, created_days)) if st != Task.Status.BACKLOG else None,
            due_date=today + timedelta(days=due if due is not None else rnd.randint(-8, 30)),
            description=f"Scope: {title.lower()} for {p.client.name}.\n\nAcceptance: reviewed by the project manager "
                        f"and signed off by the client contact.",
            labels=rnd.sample(LABELS, k=rnd.randint(0, 2)),
            submitted_at=self.now - timedelta(hours=rnd.randint(2, 40)) if st == Task.Status.IN_REVIEW else None,
            completed_at=self.now - timedelta(days=rnd.randint(0, 20)) if st == Task.Status.DONE else None,
        )
        touched = t.submitted_at or t.completed_at or self.now - timedelta(hours=rnd.randint(1, created_days * 24))
        Task.objects.filter(pk=t.pk).update(created_at=self.now - timedelta(days=created_days), updated_at=touched)
        for k, c in enumerate(CHECKLIST[:rnd.randint(0, 5)]):
            ChecklistItem.objects.create(task=t, title=c, position=k, is_done=st == Task.Status.DONE or rnd.random() > .5)
        for _ in range(rnd.choice([0, 0, 1, 1, 2, 3])):
            c = Comment.objects.create(task=t, author=rnd.choice(team + [mgr]), body=rnd.choice(COMMENTS))
            backdate(c, self.now - timedelta(days=rnd.uniform(0, created_days)))
        self.log(mgr, "task.created", t, project=p, label=t.code, days_ago=created_days)
        path = {
            Task.Status.IN_PROGRESS: ["TODO", "IN_PROGRESS"], Task.Status.IN_REVIEW: ["TODO", "IN_PROGRESS", "IN_REVIEW"],
            Task.Status.CHANGES_REQUESTED: ["TODO", "IN_PROGRESS", "IN_REVIEW", "CHANGES_REQUESTED"],
            Task.Status.DONE: ["TODO", "IN_PROGRESS", "IN_REVIEW", "DONE"],
        }.get(st, [])
        for i in range(1, len(path)):
            who = mgr if path[i] in ("DONE", "CHANGES_REQUESTED") else (assignee or mgr)
            self.log(who, "task.status_changed", t, project=p, label=t.code,
                     days_ago=created_days * (1 - i / len(path)), **{"from": path[i - 1], "to": path[i]})
        if st == Task.Status.CHANGES_REQUESTED:
            c = Comment.objects.create(task=t, author=mgr, kind=Comment.Kind.REVIEW, body=rnd.choice(REVIEW_NOTES))
            backdate(c, self.now - timedelta(hours=rnd.randint(3, 30)))
        return t

    def guarantee_employee_coverage(self, tasks):
        """Make sure the demo employee and managers see every workflow state."""
        u = self.users
        nws = Project.objects.get(key="NWS")
        bpa = Project.objects.get(key="BPA")
        team = list(nws.members.all())
        specs = [
            (nws, "Cart drawer animation polish", Task.Status.TODO, 0, "HIGH"),            # due today
            (nws, "Fix price rounding on PDP", Task.Status.IN_PROGRESS, -3, "URGENT"),    # overdue
            (nws, "Wishlist sync across devices", Task.Status.IN_PROGRESS, 6, "MEDIUM"),
            (nws, "Order confirmation emails", Task.Status.IN_REVIEW, 4, "HIGH"),
            (bpa, "Appointment reminder screen", Task.Status.CHANGES_REQUESTED, 2, "HIGH"),
            (bpa, "Dark mode for patient app", Task.Status.BACKLOG, 25, "LOW"),
            (bpa, "Doctor profile page", Task.Status.DONE, -2, "MEDIUM"),
            (nws, "Lighthouse score above 90", Task.Status.TODO, 9, "MEDIUM"),
        ]
        start = max(t.position for t in tasks) + 1000
        for i, (p, title, st, due, prio) in enumerate(specs):
            tasks.append(self.make_task(p, title, st, u["rahul"], p.manager, team, position=start + i * 1000,
                                        due=due, priority=prio))
        # Extra reviews so every manager has something waiting.
        for key, handle, title in (("LUM", "meera", "Q4 thought-leadership article"),
                                   ("PLS", "ananya", "Onboarding prototype v2"),
                                   ("NHC", "dev", "Holiday ad creatives set")):
            p = Project.objects.get(key=key)
            tasks.append(self.make_task(p, title, Task.Status.IN_REVIEW, u[handle], p.manager, list(p.members.all()),
                                        position=start + 20000, due=3, priority="HIGH"))

    def make_leave(self, people):
        """Leave history plus pending requests for every approver. Returns {user_id: {dates on leave}}."""
        rnd, today, u = self.rnd, self.today, self.users
        on_leave: dict[int, set] = {}

        def req(handle, kind, start, days, status, reviewer=None, note="", half=False, reason=None):
            s = today + timedelta(days=start)
            e = s + timedelta(days=max(0, days - 1))
            lr = LeaveRequest.objects.create(
                user=u[handle], leave_type=kind, start_date=s, end_date=e, half_day=half,
                days=Decimal("0.5") if half else days, reason=reason or rnd.choice(LEAVE_REASONS[kind]), status=status,
                reviewer=u[reviewer] if reviewer else None, review_note=note,
                reviewed_at=self.now - timedelta(days=max(0, -start) + 1) if reviewer else None,
            )
            backdate(lr, self.now - timedelta(days=max(2, -start + 3)))
            if status == "APPROVED":
                d = s
                while d <= e:
                    on_leave.setdefault(u[handle].pk, set()).add(d)
                    d += timedelta(days=1)
            if reviewer:
                self.log(u[reviewer], f"leave.{'approved' if status == 'APPROVED' else 'declined'}", lr,
                         label=f"{u[handle].full_name} · {kind.lower()} leave", days_ago=max(0, -start) + 1)
            return lr

        # Pending — waiting on managers (their reports) and on HR/admin (anyone).
        req("rahul", "ANNUAL", 9, 3, "PENDING", reason="Sister's wedding in Jaipur")
        req("neha", "ANNUAL", 6, 3, "PENDING", reason="Family wedding in Kochi")
        req("aditya", "SICK", 1, 1, "PENDING", reason="Doctor's appointment")
        req("meera", "CASUAL", 2, 1, "PENDING")
        req("nikhil", "CASUAL", 4, 1, "PENDING", half=True, reason="University exam")
        req("tara", "ANNUAL", 15, 5, "PENDING", reason="Trip to Ladakh")
        req("omkar", "CASUAL", 3, 1, "PENDING")
        req("sara", "ANNUAL", 20, 4, "PENDING", reason="Year-end holiday")
        req("farah", "SICK", 0, 1, "PENDING", reason="Migraine")
        # Approved — upcoming, today and past.
        req("kiran", "ANNUAL", 12, 5, "APPROVED", "arjun", reason="Vacation")
        req("isha", "ANNUAL", 0, 2, "APPROVED", "rohan", reason="Visiting parents")        # on leave today
        req("dev", "SICK", 0, 1, "APPROVED", "hr", reason="Fever")                       # on leave today
        req("vikram", "SICK", -9, 1, "APPROVED", "sara", reason="Fever")
        req("rahul", "CASUAL", -16, 1, "APPROVED", "arjun", reason="Bank and paperwork")
        req("rahul", "SICK", -30, 2, "APPROVED", "arjun", reason="Food poisoning")
        req("ananya", "ANNUAL", -22, 3, "APPROVED", "rohan")
        req("hr", "ANNUAL", 18, 2, "APPROVED", "admin", reason="Long weekend break")
        req("arjun", "CASUAL", -11, 1, "APPROVED", "admin")
        req("sneha", "SICK", -5, 1, "APPROVED", "hr")
        # Declined & cancelled.
        req("rahul", "ANNUAL", -3, 2, "REJECTED", "arjun",
            note="Release week for Northwind — can we move this to after the 20th?", reason="Short trip")
        req("zoya", "UNPAID", 30, 5, "REJECTED", "hr", note="Interns can't take unpaid leave in the first 90 days.")
        req("meera", "ANNUAL", -40, 2, "CANCELLED", reason="Plans changed")
        return on_leave

    def make_attendance(self, people, on_leave):
        rnd, today, u = self.rnd, self.today, self.users
        # The demo logins start "not checked in" so the check-in flow can be tried.
        not_in_today = {u[h].pk for h in ("admin", "hr", "arjun", "sara", "rahul", "leela")} | {u["kiran"].pk}
        for person in people:
            for back in range(self.history_days):
                day = today - timedelta(days=back)
                if day.weekday() >= 5 or day in on_leave.get(person.pk, ()):
                    continue
                if day == today and person.pk in not_in_today:
                    continue
                roll = rnd.random()
                if roll < 0.03:
                    AttendanceRecord.objects.create(user=person, date=day, status=AttendanceRecord.Status.ABSENT,
                                                    note="No show, no message")
                    continue
                late = roll > 0.86
                half = 0.03 <= roll < 0.06
                ci = timezone.make_aware(datetime.combine(day, time(10 if late else 9, rnd.randint(0, 29) if not late else rnd.randint(0, 50))))
                hours = 4 if half else 8
                co = None if day == today else ci + timedelta(hours=hours, minutes=rnd.randint(0, 80))
                AttendanceRecord.objects.create(
                    user=person, date=day, check_in=ci, check_out=co,
                    status=AttendanceRecord.Status.HALF_DAY if half and co else
                    AttendanceRecord.Status.LATE if late else AttendanceRecord.Status.PRESENT,
                    mode=AttendanceRecord.Mode.REMOTE if rnd.random() < .22 else AttendanceRecord.Mode.OFFICE,
                )
        # A correction HR made, visible on the employee's history and in the audit log.
        rec = AttendanceRecord.objects.filter(user=u["neha"], check_out__isnull=False).order_by("-date")[3]
        rec.check_out = rec.check_in + timedelta(hours=8, minutes=30)
        rec.note, rec.edited_by = "Forgot to check out — corrected from badge logs", u["hr"]
        rec.save()
        self.log(u["hr"], "attendance.corrected", rec, label=f"{u['neha'].full_name} · {rec.date:%d %b}", days_ago=6)

    def make_time(self, people, tasks, on_leave):
        rnd, today, u = self.rnd, self.today, self.users
        this_week = week_start_for(today)
        role_of = lambda p: self.persona.get(p.pk)
        loggers = [p for p in people if role_of(p) in (Role.EMPLOYEE, Role.MANAGER, Role.ADMIN)]
        for person in loggers:
            projects = list(Project.objects.filter(members=person)) + list(Project.objects.filter(manager=person))
            projects = [p for p in {p.pk: p for p in projects}.values()
                        if p.status not in (Project.Status.CANCELLED, Project.Status.PLANNING)]
            if role_of(person) == Role.ADMIN:
                projects = list(Project.objects.filter(status=Project.Status.ACTIVE)[:3])
            if not projects:
                continue
            daily = {Role.ADMIN: (60, 150), Role.MANAGER: (180, 330)}.get(role_of(person), (360, 480))
            if person.weekly_capacity_hours <= 20:
                daily = (180, 240)
            for back in range(1, self.history_days):
                day = today - timedelta(days=back)
                if day.weekday() >= 5 or day in on_leave.get(person.pk, ()):
                    continue
                if day > today - timedelta(days=3) and day < today and rnd.random() < .3:
                    continue  # a few gaps this week, like real life
                remaining = rnd.randint(*daily) // 30 * 30
                while remaining >= 30:
                    p = rnd.choice(projects)
                    mine = [t for t in tasks if t.project_id == p.pk and t.assignee_id == person.pk]
                    t = rnd.choice(mine) if mine and rnd.random() > .15 else None
                    m = min(remaining, rnd.choice([30, 60, 90, 120, 150, 180]))
                    desc = (f"Worked on {t.title.lower()}" if t else
                            rnd.choice(["Client call & follow-ups", "Sprint planning", "Internal review", "Project coordination"]))
                    TimeEntry.objects.create(user=person, project=p, task=t, date=day, minutes=m,
                                             billable=t is not None or rnd.random() > .5, description=desc)
                    remaining -= m
            # Timesheets: older weeks approved; last week mostly awaiting approval; one returned.
            approver = person.manager if person.manager and role_of(person.manager) in (Role.MANAGER, Role.ADMIN) else u["admin"]
            for w in range(1, min(6, self.history_days // 7 + 1)):
                ws = this_week - timedelta(weeks=w)
                if w > 2:
                    st = Timesheet.Status.APPROVED
                elif w == 2:
                    st = Timesheet.Status.APPROVED if rnd.random() > .15 else Timesheet.Status.SUBMITTED
                else:
                    st = rnd.choice([Timesheet.Status.SUBMITTED, Timesheet.Status.SUBMITTED, Timesheet.Status.DRAFT])
                note = ""
                if person.pk == u["rahul"].pk and w == 1:
                    st, note = Timesheet.Status.REJECTED, "Wednesday is missing the Bluepeak standup — please add it and resubmit."
                if role_of(person) == Role.ADMIN:
                    st = Timesheet.Status.APPROVED if w > 1 else Timesheet.Status.DRAFT
                sheet = Timesheet.objects.create(
                    user=person, week_start=ws, status=st, review_note=note,
                    submitted_at=self.now - timedelta(days=w * 7 - 5) if st != Timesheet.Status.DRAFT else None,
                    reviewer=approver if st in (Timesheet.Status.APPROVED, Timesheet.Status.REJECTED) else None,
                    reviewed_at=self.now - timedelta(days=w * 7 - 6) if st in (Timesheet.Status.APPROVED, Timesheet.Status.REJECTED) else None,
                )
                if st in (Timesheet.Status.APPROVED, Timesheet.Status.REJECTED) and w <= 3:
                    verb = "approved" if st == Timesheet.Status.APPROVED else "returned"
                    self.log(approver, f"timesheet.{verb}", sheet, label=f"{person.full_name} · week of {ws}", days_ago=w * 7 - 6)
                if st == Timesheet.Status.SUBMITTED:
                    self.log(person, "timesheet.submitted", sheet, label=f"Week of {ws}", days_ago=w * 7 - 5)
            Timesheet.objects.get_or_create(user=person, week_start=this_week)

    def make_notifications(self):
        u, rnd = self.users, self.rnd

        def note(to, kind, title, link, actor=None, body="", hours_ago=1.0, read=False):
            n = Notification.objects.create(recipient=u[to], kind=kind, title=title, body=body, link=link,
                                            actor=u[actor] if actor else None,
                                            read_at=self.now if read else None)
            backdate(n, self.now - timedelta(hours=hours_ago))

        def task(key, title):
            t = Task.objects.get(project__key=key, title=title)
            return f"/projects/{t.project_id}?task={t.pk}", t.code

        link, code = task("NWS", "Order confirmation emails")
        note("arjun", "REVIEW", f"Rahul submitted {code} for review", link, "rahul", "Order confirmation emails", 2)
        link, code = task("BPA", "Appointment reminder screen")
        note("rahul", "REVIEW", f"Changes requested on {code}", link, "arjun", "Please tighten up the edge cases before we ship this.", 5)
        link, code = task("NWS", "Fix price rounding on PDP")
        note("rahul", "TASK", f"Arjun assigned you {code}", link, "arjun", "Fix price rounding on PDP", 30)
        note("rahul", "COMMENT", "Neha commented on Wishlist sync across devices", task("NWS", "Wishlist sync across devices")[0],
             "neha", "Pushed a first pass — feedback welcome.", 3)
        note("rahul", "TIMESHEET", "Your timesheet for last week was returned", "/time", "arjun",
             "Wednesday is missing the Bluepeak standup — please add it and resubmit.", 20)
        note("rahul", "LEAVE", "Your casual leave was approved", "/leave", "arjun", hours_ago=24 * 15, read=True)
        note("rahul", "SYSTEM", "Welcome to Agency OS", "/dashboard", body="Your tasks, time and approvals now live in one place.",
             hours_ago=24 * 30, read=True)
        note("arjun", "LEAVE", "Neha requested 3 days of annual leave", "/approvals?tab=leave", "neha", "Family wedding in Kochi", 6)
        note("arjun", "LEAVE", "Rahul requested 3 days of annual leave", "/approvals?tab=leave", "rahul", "Sister's wedding in Jaipur", 9)
        note("arjun", "TIMESHEET", "4 timesheets are waiting for approval", "/approvals?tab=timesheets", hours_ago=26)
        note("arjun", "PROJECT", "Saffron booking engine was put on hold", f"/projects/{Project.objects.get(key='SAF').pk}",
             "admin", hours_ago=24 * 4, read=True)
        note("sara", "REVIEW", "Meera submitted a task for review", task("LUM", "Q4 thought-leadership article")[0], "meera", hours_ago=4)
        note("sara", "LEAVE", "Meera requested casual leave", "/approvals?tab=leave", "meera", hours_ago=8)
        note("sara", "LEAVE", "Your annual leave request is pending", "/leave", hours_ago=12, read=True)
        note("rohan", "REVIEW", "Ananya submitted Onboarding prototype v2", task("PLS", "Onboarding prototype v2")[0], "ananya", hours_ago=3)
        note("rohan", "LEAVE", "Tara requested 5 days of annual leave", "/approvals?tab=leave", "tara", hours_ago=7)
        for who, hrs in (("hr", 2), ("admin", 2)):
            note(who, "LEAVE", "Farah requested sick leave for today", "/approvals?tab=leave", "farah", "Migraine", hrs)
            note(who, "LEAVE", "Sara requested 4 days of annual leave", "/approvals?tab=leave", "sara", "Year-end holiday", hrs + 10)
        note("hr", "ATTENDANCE", "3 people checked in late today", "/attendance?view=team", hours_ago=1)
        note("hr", "SYSTEM", "Zoya Sheikh completes probation next week", f"/people/{u['zoya'].pk}", hours_ago=30)
        note("hr", "LEAVE", "Your annual leave was approved", "/leave", "admin", hours_ago=48, read=True)
        note("admin", "PROJECT", "Greenleaf brand refresh is past its due date", f"/projects/{Project.objects.get(key='GLB').pk}",
             hours_ago=5)
        note("admin", "TIMESHEET", "Timesheets for last week are waiting on you", "/approvals?tab=timesheets", hours_ago=28)
        note("admin", "SYSTEM", "Kite EdTech was marked as churned", f"/clients/{Client.objects.get(name='Kite EdTech').pk}",
             "leela", hours_ago=24 * 9, read=True)
        for h in ("neha", "kiran", "ananya", "vikram", "meera", "dev", "isha", "aditya", "sneha", "tara", "omkar", "riya", "nikhil", "zoya", "leela", "farah"):
            note(h, "SYSTEM", "Welcome to Agency OS", "/dashboard", body="Your tasks, time and approvals now live in one place.",
                 hours_ago=24 * rnd.randint(20, 40), read=True)
