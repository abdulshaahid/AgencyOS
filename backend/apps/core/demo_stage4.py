"""Stage 4 demo data: finance (opening balances, customer invoices, receipts, supplier bills, expenses, budgets)
plus everything the divisions already collected, posted to the ledger; HR records, shifts, salaries, two payroll
runs, reviews, separations and joining documents. KPI data is added as that part is built."""

from datetime import date, timedelta
from decimal import Decimal

from django.db import connection
from django.utils import timezone

D = Decimal


def purge() -> None:
    """Delete Stage 4 data. Posted journals are locked by a database trigger; the demo reset runs inside
    ``allow_purge()``, which lifts that lock for its own transaction only."""
    from apps.finance import models as F
    from apps.hr import models as H

    if connection.vendor == "postgresql":  # SQLite: allow_purge() already set the connection flag
        with connection.cursor() as cur:
            cur.execute("SET LOCAL fb360.allow_audit_purge = 'on'")
    from apps.commissions import models as CM
    from apps.kpi.models import KPIDefinition, KPIEntry
    from apps.marketing.models import SalesTarget
    from apps.portal.models import PortalAccount

    PortalAccount.objects.all().delete()
    for m in (CM.Commission, CM.Referral, CM.Partner, CM.CommissionPlan, F.Reminder, F.PaymentLink, F.GatewayEvent):
        m.objects.all().delete()
    SalesTarget.objects.filter(kpi__isnull=False).delete()
    KPIEntry.objects.all().delete()
    KPIDefinition.objects.all().delete()
    for m in (H.Payslip, H.PayrollRun, H.SalaryStructure, H.Review, H.ClearanceItem, H.Separation,
              H.EmployeeDocument, H.EmployeeProfile, H.Shift):
        m.objects.all().delete()
    F.ReceiptAllocation.objects.all().delete()
    F.PaymentAllocation.objects.all().delete()
    F.Receipt.objects.all().delete()
    F.Payment.objects.all().delete()
    F.Bill.objects.all().delete()
    F.Invoice.objects.filter(against__isnull=False).delete()
    F.Invoice.objects.all().delete()
    F.Budget.objects.all().delete()
    F.JournalEntry.objects.filter(reverses__isnull=False).delete()
    F.JournalEntry.objects.all().delete()
    F.FinancialPeriod.objects.all().delete()
    F.Vendor.objects.all().delete()
    F.Item.objects.all().delete()
    F.TaxRate.objects.all().delete()
    F.Account.objects.filter(parent__isnull=False).delete()
    F.Account.objects.all().delete()




def _approve_all(req):
    from apps.approvals import engine as approvals

    for _ in range(6):
        req.refresh_from_db()
        if req.status != "PENDING":
            return
        approver = req.pending_approvers.order_by("pk").first()
        if approver is None:
            return
        approvals.decide(req, approver, "APPROVED", "Seeded approval")


def seed_finance(cmd, users, depts, bus) -> dict:
    from apps.clients.models import Client
    from apps.core.models import FeatureFlag
    from apps.finance import ledger, posting, services
    from apps.finance.models import Account, Bill, Invoice, ReceiptAllocation
    from apps.projects.models import ProjectPayment

    FeatureFlag.objects.filter(key="finance").update(enabled=True)
    ledger.ensure_chart()
    anita, deepak = users["anita"], users["deepak"]
    today = timezone.localdate()
    fy_start = date(today.year if today.month >= 4 else today.year - 1, 4, 1)
    A = ledger.account

    # Bank and petty cash details.
    Account.objects.filter(system_key="bank").update(name="HDFC Bank: current account", bank_name="HDFC Bank",
                                                     account_last4="4821", ifsc="HDFC0000521")
    Account.objects.filter(system_key="petty_cash").update(custodian=deepak)

    # Opening balances on the first day of the financial year.
    services.save_journal(None, {"date": fy_start.isoformat(), "kind": "OPENING", "department_id": depts["FIN"].pk,
                                 "narration": "Opening balances brought forward", "lines": [
                                     {"account_id": A("bank").pk, "debit": "4500000"},
                                     {"account_id": A("cash").pk, "debit": "60000"},
                                     {"account_id": A("petty_cash").pk, "debit": "15000"},
                                     {"account_id": Account.objects.get(code="1500").pk, "debit": "850000"},
                                     {"account_id": A("share_capital").pk, "credit": "2500000"},
                                     {"account_id": A("retained_earnings").pk, "credit": "2925000"}]}, anita)
    from apps.finance.models import JournalEntry

    ledger.post_draft_entry(JournalEntry.objects.get(kind="OPENING"), anita)

    # Everything the divisions collected before the ledger existed.
    backfilled = posting.backfill(anita)

    # GST details for Indian clients; foreign clients are exports (zero-rated under LUT).
    gst = {"Greenleaf Foods": ("29AAGCG4521K1Z3", "29"), "Saffron Hotels": ("27AAKCS9012M1Z8", "27"),
           "Pulse Fitness": ("", "32")}
    for name, (gstin, state) in gst.items():
        Client.objects.filter(name=name).update(gstin=gstin, state_code=state)
    Client.objects.exclude(name__in=gst).update(state_code="96")

    # Suppliers
    V = {}
    for name, gstin, state, sec, rate, acct, dept in (
        ("Kochi Workspace LLP", "32AAKFK7781Q1Z4", "32", "194I", "10", "rent", "FIN"),
        ("Cloudnine Hosting Pvt Ltd", "29AACCC6612H1Z1", "29", "", "0", "hosting", "FT"),
        ("Pixel Print House", "32ABZPP3301L1Z9", "32", "194C", "1", "marketing", "FAD"),
        ("Meera Nair (freelance trainer)", "", "32", "194J", "10", "trainer_fees", "FAD"),
        ("KSEB", "", "32", "", "0", "utilities", "FIN"),
    ):
        v = services.Vendor.objects.create(name=name, gstin=gstin, state_code=state, tds_section=sec,
                                           tds_rate=D(rate), expense_account=A(acct), department=depts[dept],
                                           owner=deepak, created_by=deepak, updated_by=deepak,
                                           pan=(gstin[2:12] if gstin else ""))
        V[name.split()[0]] = v

    def bill(vendor, day, lines, dept, ref, approve=True, pay=False):
        b = services.save_bill(None, {"vendor_id": vendor.pk, "vendor_ref": ref, "date": day.isoformat(),
                                      "due_date": (day + timedelta(days=15)).isoformat(), "department_id": dept.pk,
                                      "lines": lines}, deepak)
        services.submit_bill(b, deepak)
        b.refresh_from_db()
        if approve:
            _approve_all(b.approval)
            b.refresh_from_db()
        if pay and b.status == Bill.Status.APPROVED:
            services.record_payment({"kind": "VENDOR", "vendor_id": vendor.pk, "amount": str(b.payable),
                                     "date": min(today, day + timedelta(days=7)).isoformat(), "mode": "BANK",
                                     "allocations": [{"bill_id": b.pk, "amount": str(b.payable)}],
                                     "department_id": dept.pk}, deepak)
        return b

    months = sorted({(fy_start + timedelta(days=31 * i)).replace(day=1) for i in range(12)
                     if (fy_start + timedelta(days=31 * i)).replace(day=1) <= today.replace(day=1)})
    bills = 0
    for m in months:
        last = m == today.replace(day=1)
        bill(V["Kochi"], min(today, m + timedelta(days=1)), [{"description": f"Office rent {m:%b %Y}", "account_id": A("rent").pk,
                                                  "amount": "180000", "tax_rate": "18"}], depts["FIN"],
             f"KW/{m:%y%m}", pay=not last)
        bill(V["Cloudnine"], min(today, m + timedelta(days=3)), [{"description": f"Cloud servers {m:%b %Y}", "account_id":
                                                      A("hosting").pk, "amount": "42000", "tax_rate": "18"}],
             depts["FT"], f"C9-{m:%y%m}", pay=not last)
        bills += 2
    bill(V["Pixel"], today - timedelta(days=20), [{"description": "Brochures and standees", "account_id":
                                                    A("marketing").pk, "amount": "38000", "tax_rate": "12"}],
         depts["FAD"], "PPH/221")
    bill(V["Meera"], today - timedelta(days=4), [{"description": "Guest sessions: Meta ads masterclass",
                                                   "account_id": A("trainer_fees").pk, "amount": "60000",
                                                   "tax_rate": "0", "itc_eligible": False}], depts["FAD"],
         "MN-07", approve=False)
    bills += 2

    # Petty cash and transfers
    services.record_payment({"kind": "TRANSFER", "amount": "20000", "date": (today - timedelta(days=40)).isoformat(),
                             "pay_from_id": A("bank").pk, "expense_account_id": A("petty_cash").pk,
                             "department_id": depts["FIN"].pk, "notes": "Petty cash top-up"}, deepak)
    for days, payee, amt, acct, dept, note in (
        (35, "Kerala Courier Co", "1450", "office", "FIN", "Document couriers"),
        (21, "Cafe Coffee Day", "2200", "misc_expense", "FAD", "Client meeting"),
        (12, "Ola Cabs", "1800", "travel", "FT", "Client visit"),
        (5, "Amazon", "3600", "office", "FIN", "Printer cartridges"),
        (3, "KSEB", "26800", "utilities", "FIN", "Electricity bill"),
    ):
        services.record_payment({"kind": "EXPENSE", "payee": payee, "amount": amt, "mode": "CASH" if
                                 D(amt) < 5000 else "BANK", "pay_from_id": A("petty_cash" if D(amt) < 5000
                                                                             else "bank").pk,
                                 "expense_account_id": A(acct).pk, "date": (today - timedelta(days=days)).isoformat(),
                                 "department_id": depts[dept].pk, "notes": note}, deepak)

    # Customer invoices: agency retainers, an export invoice, an IT milestone, a credit note.
    invoices = 0
    agency = bus["FADAG"]
    for name, amt, days_ago, paid in (("Greenleaf Foods", "180000", 70, "full"), ("Greenleaf Foods", "180000", 40,
                                                                                  "full"),
                                      ("Greenleaf Foods", "180000", 10, None), ("Pulse Fitness", "140000", 50,
                                                                                "part"),
                                      ("Saffron Hotels", "220000", 48, None), ("Northwind Retail", "450000", 25,
                                                                               "full")):
        c = Client.objects.get(name=name)
        day = today - timedelta(days=days_ago)
        inv = services.save_invoice(None, {
            "client_id": c.pk, "department_id": depts["FAD"].pk, "business_unit_id": agency.pk,
            "date": day.isoformat(), "due_date": (day + timedelta(days=15)).isoformat(),
            "lines": [{"description": f"Digital marketing retainer: {day:%B %Y}", "hsn_sac": "998361", "rate": amt,
                       "tax_rate": "0" if c.state_code == "96" else "18"}],
            "terms": "Payment within 15 days by bank transfer to HDFC Bank 50200004821, IFSC HDFC0000521."}, deepak)
        services.issue_invoice(inv, deepak)
        inv.refresh_from_db()
        invoices += 1
        if paid:
            amount = inv.total if paid == "full" else D("80000")
            tds = (inv.taxable_value * D("0.02")).quantize(D("1")) if paid == "full" and c.gstin else D("0")
            services.record_receipt({"client_id": c.pk, "amount": str(amount - tds), "tds_deducted": str(tds),
                                     "mode": "BANK", "date": min(today, day + timedelta(days=12)).isoformat(),
                                     "reference": f"NEFT {inv.number}", "allocations": [
                                         {"invoice_id": inv.pk, "amount": str(amount)}]}, deepak)
    # A credit note for a missed deliverable on Saffron's retainer.
    saffron = Invoice.objects.filter(client__name="Saffron Hotels", kind="INVOICE").first()
    cn = services.save_invoice(None, {"kind": "CREDIT_NOTE", "against_id": saffron.pk, "date": (
        today - timedelta(days=30)).isoformat(), "lines": [{"description": "Credit: two reels not delivered",
                                                            "hsn_sac": "998361", "rate": "20000", "tax_rate": "18"}]},
        deepak)
    services.issue_invoice(cn, deepak)
    invoices += 1
    # An IT milestone invoiced through Finance (raised, issued, awaiting payment).
    pay = ProjectPayment.objects.filter(status="PENDING", received_amount=0, project__client__isnull=False).order_by(
        "due_date").first()
    if pay is not None:
        inv = services.invoice_from_project_payment(pay, deepak)
        services.issue_invoice(inv, deepak)
        invoices += 1
    # A draft waiting to be issued.
    services.save_invoice(None, {"client_id": Client.objects.get(name="Atlas Logistics").pk, "department_id":
                                 depts["FAD"].pk, "business_unit_id": agency.pk,
                                 "lines": [{"description": "Performance marketing: December", "hsn_sac": "998361",
                                            "rate": "250000", "tax_rate": "0"}]}, deepak)

    # Budgets for the year
    fy = f"{fy_start.year}-{str(fy_start.year + 1)[-2:]}"
    budgets = 0
    for key, dept, amount in (("rent", "FIN", "2400000"), ("hosting", "FT", "540000"),
                              ("marketing", "FAD", "600000"), ("trainer_fees", "FAD", "480000"),
                              ("utilities", "FIN", "300000"), ("travel", "FT", "120000"),
                              ("income_agency", "FAD", "24000000"), ("income_it", "FT", "36000000"),
                              ("income_academy", "FAD", "6000000"), ("income_recruitment", "FJC", "1800000"),
                              ("income_admissions", "SAC", "1500000")):
        services.save_budget(None, {"financial_year": fy, "account_id": A(key).pk, "amount": amount,
                                    "department_id": depts[dept].pk}, anita)
        budgets += 1
    return {"invoices": invoices, "bills": bills, "budgets": budgets, "backfilled": sum(backfilled.values()),
            "receipts": ReceiptAllocation.objects.count()}


# ------------------------------------------------------------------ HR and payroll
SENIOR = ("Chief", "Director", "Head", "Managing")
LEAD = ("Lead", "Manager", "Senior")


def _monthly_gross(user, rnd) -> int:
    title = user.job_title or ""
    if title.startswith(("Chief Executive", "Managing")):
        return 250000
    if any(w in title for w in SENIOR):
        return rnd.choice([110000, 125000, 140000])
    if any(w in title for w in LEAD):
        return rnd.choice([65000, 75000, 85000])
    if "Intern" in title:
        return 15000
    return rnd.choice([18000, 26000, 32000, 38000, 45000, 52000])


def seed_hr(cmd, users, depts, bus) -> dict:
    from apps.accounts.models import User
    from apps.core.models import FeatureFlag
    from apps.documents import services as docs
    from apps.documents.defaults import load_preset
    from apps.documents.models import DocStatus
    from apps.finance import ledger
    from apps.hr import payroll, services
    from apps.hr.models import (ClearanceItem, EmployeeDocument, EmployeeProfile, PayrollRun, Review, SalaryStructure,
                                Separation, Shift)
    from apps.orgs.models import Department

    rnd = cmd.rnd
    FeatureFlag.objects.filter(key__in=["hr", "payroll"]).update(enabled=True)
    today = timezone.localdate()
    hr, anita = users["hr"], users["anita"]

    general = Shift.objects.create(name="General", start_time="09:30", end_time="18:30", grace_minutes=10,
                                   weekly_offs=[6], is_default=True)
    early = Shift.objects.create(name="Early (support)", start_time="08:00", end_time="17:00", grace_minutes=10,
                                 weekly_offs=[6])
    evening = Shift.objects.create(name="Evening batches", start_time="13:00", end_time="21:00", grace_minutes=15,
                                   weekly_offs=[0])
    services.ensure_profiles()
    letters = "ABCDEFGHJKLMNPRSTUVWXYZ"
    banks = [("HDFC Bank", "HDFC0000521"), ("State Bank of India", "SBIN0070093"), ("Federal Bank", "FDRL0001234"),
             ("ICICI Bank", "ICIC0000456")]
    structures = 0
    for p in EmployeeProfile.objects.select_related("user"):
        u = p.user
        confirmed = (today - u.joined_on).days > 180
        p.status = EmployeeProfile.Status.CONFIRMED if confirmed else EmployeeProfile.Status.PROBATION
        p.probation_end = u.joined_on + timedelta(days=180)
        p.confirmed_on = p.probation_end if confirmed else None
        p.shift = evening if "Trainer" in (u.job_title or "") else early if "Account Executive" in (u.job_title or "") \
            else general
        p.date_of_birth = date(rnd.randint(1975, 2002), rnd.randint(1, 12), rnd.randint(1, 28))
        p.gender = rnd.choice(["Female", "Male"])
        p.emergency_contact = f"{rnd.choice(['Spouse', 'Parent', 'Sibling'])}: +91 94{rnd.randint(10000000, 99999999)}"
        p.address = rnd.choice(["Kakkanad, Kochi", "Edappally, Kochi", "Kowdiar, Thiruvananthapuram",
                                "Indiranagar, Bengaluru", "Calicut Beach Road, Kozhikode"])
        p.pt_state = "29" if "Bengaluru" in p.address else "32"
        services.set_secret(p, "pan", "".join(rnd.choice(letters) for _ in range(3)) + "P"
                            + (u.last_name or "X")[0].upper() + f"{rnd.randint(1000, 9999)}" + rnd.choice(letters))
        bank, ifsc = rnd.choice(banks)
        p.bank_name, p.bank_ifsc = bank, ifsc
        services.set_secret(p, "bank_account", f"{rnd.randint(10, 99)}{rnd.randint(10**9, 10**10 - 1)}")
        p.uan = f"10{rnd.randint(10**9, 10**10 - 1)}"
        p.save()
        if not u.is_active:
            continue
        gross = _monthly_gross(u, rnd)
        basic = D(gross) * D("0.5")
        hra = basic * D("0.4")
        SalaryStructure.objects.create(
            employee=p, effective_from=max(u.joined_on, date(2024, 4, 1)), status=SalaryStructure.Status.ACTIVE,
            basic=basic, hra=hra, special_allowance=D(gross) - basic - hra, pf_enabled=gross <= 140000,
            esi_enabled=True, created_by=hr, updated_by=hr, note="Seeded")
        structures += 1

    # A raise waiting for approval.
    rahul = users["rahul"].hr_profile
    cur = services.current_structure(rahul)
    raise_ = services.save_structure(rahul, {"effective_from": today.replace(day=1), "basic": cur.basic * D("1.12"),
                                             "hra": cur.hra * D("1.12"), "special_allowance": cur.special_allowance,
                                             "note": "Annual increment: 12 % on basic"}, hr)
    services.submit_structure(raise_, hr)

    # Payroll: two months back paid, last month approved and waiting for payment.
    first = today.replace(day=1)
    m1 = (first - timedelta(days=1)).replace(day=1)
    m2 = (m1 - timedelta(days=1)).replace(day=1)
    runs = []
    for month in (m2, m1):
        run, _ = payroll.prepare_run(month, hr)
        run = payroll.submit_run(run, hr)
        _approve_all(run.approval)
        run.refresh_from_db()
        runs.append(run)
    if runs[0].status == PayrollRun.Status.APPROVED:
        payroll.pay_run(runs[0], anita, pay_from=ledger.account("bank"),
                        paid_on=min(today, payroll.month_bounds(m1)[0] + timedelta(days=1)), reference="NEFT batch")

    # Reviews.
    period_start = date(today.year if today.month >= 4 else today.year - 1, 4, 1)
    period_end = period_start.replace(month=9, day=30)
    for handle, rating, status in (("rahul", 4, "ACKNOWLEDGED"), ("neha", 5, "SHARED"), ("kiran", 3, "DRAFT"),
                                   ("vikram", 4, "SHARED"), ("meera", 3, "ACKNOWLEDGED")):
        u = users[handle]
        r = Review.objects.create(employee=u.hr_profile, reviewer=u.manager, period=f"FY {period_start.year}-"
                                  f"{str(period_start.year + 1)[-2:]} H1", period_start=period_start,
                                  period_end=period_end, rating=rating, strengths="Reliable delivery; good ownership.",
                                  improvements="Write things down earlier; share progress before deadlines.",
                                  goals="Lead one client project end to end.", created_by=u.manager)
        if status != "DRAFT":
            services.share_review(r, u.manager)
        if status == "ACKNOWLEDGED":
            services.acknowledge_review(r, u, "Thanks, agreed on the goals.")

    # Separations: Karan left last year; Nikhil has resigned and is serving notice.
    karan = users["karan"]
    sep = Separation.objects.create(employee=karan.hr_profile, kind=Separation.Kind.RESIGNATION,
                                    status=Separation.Status.COMPLETED, notice_date=today - timedelta(days=60),
                                    last_working_day=today - timedelta(days=30), reason="Higher studies",
                                    accepted_by=hr, accepted_at=timezone.now() - timedelta(days=58),
                                    completed_at=timezone.now() - timedelta(days=29), exit_interview="Positive.")
    ClearanceItem.objects.bulk_create([ClearanceItem(separation=sep, area=a, item=i, position=n, done=True,
                                                     done_by=hr, done_at=timezone.now() - timedelta(days=30))
                                       for n, (a, i) in enumerate(services.DEFAULT_CLEARANCE)])
    EmployeeProfile.objects.filter(pk=karan.hr_profile.pk).update(status=EmployeeProfile.Status.SEPARATED,
                                                                  last_working_day=today - timedelta(days=30))
    nik = services.start_separation(users["nikhil"].hr_profile, {
        "notice_date": today - timedelta(days=10), "reason": "Moving to Bengaluru"}, users["nikhil"])
    services.accept_separation(nik, hr)
    for item in nik.clearance.all()[:3]:
        services.tick_clearance(item, hr, True)

    # Joining documents: the recommended checklist in every department, collected for most people.
    for d in Department.objects.all():
        load_preset(d, "employee_onboarding")
    collected = 0
    for p in EmployeeProfile.objects.select_related("user", "user__department").filter(user__is_active=True):
        if not p.user.department_id:
            continue
        docs.apply_checklist(p, doc_model=EmployeeDocument, owner_field="employee", department=p.user.department,
                             applies_to="EMPLOYEE")
        for doc in p.documents.all():
            if rnd.random() < 0.8:
                doc.status = DocStatus.VERIFIED if rnd.random() < 0.7 else DocStatus.RECEIVED
                doc.received_at = timezone.now() - timedelta(days=rnd.randint(10, 300))
                if doc.document_type.has_number:
                    doc.number = f"{rnd.randint(10**7, 10**8 - 1)}"
                doc.save()
                collected += 1
    return {"profiles": EmployeeProfile.objects.count(), "structures": structures,
            "payslips": sum(r.employees for r in runs), "runs": [r.status for r in runs], "documents": collected,
            "users": User.objects.count()}


# ------------------------------------------------------------------ KPIs
def seed_kpis(cmd, users, depts, bus) -> dict:
    from apps.core.models import FeatureFlag
    from apps.kpi import engine
    from apps.kpi.defaults import ensure_kpis
    from apps.kpi.models import KPIDefinition, KPIEntry
    from apps.marketing.models import SalesTarget

    FeatureFlag.objects.filter(key="kpi").update(enabled=True)
    created = ensure_kpis()
    today = timezone.localdate()
    month, quarter = today.replace(day=1), engine.quarter_start(today)
    head = {"FAD": users["sara"], "FT": users["arjun"], "FJC": users["imran"], "FAJ": users["rashid"],
            "SAC": users["nandini"], "IEC": users["suresh"]}
    K = {k.key: k for k in KPIDefinition.objects.all()}
    targets = 0
    plan = (("agency_leads", "FAD", "FADAG", 40), ("agency_meetings", "FAD", "FADAG", 18),
            ("agency_proposals", "FAD", "FADAG", 8), ("agency_revenue", "FAD", "FADAG", 1500000),
            ("fad_academy_enquiries", "FAD", "FADAC", 60), ("fad_academy_admissions", "FAD", "FADAC", 15),
            ("fad_academy_fees", "FAD", "FADAC", 600000), ("fyndtech_leads", "FT", "FTIT", 25),
            ("fyndtech_won", "FT", "FTIT", 3), ("fyndtech_revenue", "FT", "FTIT", 2500000),
            ("ft_academy_admissions", "FT", "FTAC", 12), ("ft_academy_occupancy", "FT", "FTAC", 80),
            ("jobs_registrations", "FJC", None, 50), ("jobs_placements", "FJC", None, 6),
            ("abroad_jobs_joinings", "FAJ", None, 4), ("study_abroad_applications", "SAC", None, 20),
            ("study_abroad_confirmed", "SAC", None, 5), ("india_edu_confirmed", "IEC", None, 8))
    for key, dept, bu, value in plan:
        if key not in K or dept not in depts:
            continue
        SalesTarget.objects.create(period="MONTH", period_start=month, kpi=K[key], target_value=D(value),
                                   department=depts[dept], business_unit=bus.get(bu) if bu else None,
                                   is_baseline=key.startswith(("ft_academy", "abroad_jobs", "india_edu")),
                                   owner=head[dept], created_by=head[dept], notes="Seeded target")
        targets += 1
    for key, value in (("revenue", 9000000), ("lead_conversion_rate", 25), ("collection_efficiency", 85)):
        SalesTarget.objects.create(period="QUARTER", period_start=quarter, kpi=K[key], target_value=D(value),
                                   owner=users["ceo"], created_by=users["ceo"], notes="Company target")
        targets += 1
    nps = KPIDefinition.objects.create(key="fad_academy_nps", name="Student NPS (survey)", kind="MANUAL",
                                       unit="RATING", department=depts["FAD"], business_unit=bus["FADAC"],
                                       aggregation="avg", created_by=users["divya"], position=20)
    for i, v in enumerate(("8.1", "8.4", "8.7")):
        m = month
        for _ in range(2 - i):
            m = engine.previous("MONTH", m)
        KPIEntry.objects.create(kpi=nps, period_start=m, business_unit=bus["FADAC"], value=D(v),
                                note="Monthly survey", created_by=users["divya"])
    return {"kpis": KPIDefinition.objects.count(), "created": created, "targets": targets}


def seed_growth(cmd, users, depts, bus) -> dict:
    """Payment links (test mode), dunning reminders, portal logins, commission plans, partners and referrals."""
    from django.contrib.auth.hashers import make_password
    from django.test import override_settings

    from apps.academy.models import FeeInstallment
    from apps.commissions import services as commissions
    from apps.commissions.models import Commission, CommissionPlan, Partner, Referral
    from apps.core.models import FeatureFlag
    from apps.finance import dunning, gateway, ledger
    from apps.finance.models import Invoice
    from apps.portal.models import PortalAccount

    FeatureFlag.objects.filter(key="client-portal").update(enabled=True)
    today = timezone.localdate()
    anita = users["anita"]
    start = today - timedelta(days=120)

    # ---- commission plans and partners
    CommissionPlan.objects.create(name="Company default", rate=D("1"), effective_from=start, created_by=anita)
    CommissionPlan.objects.create(name="Fynd Tech IT services", department=depts["FT"], business_unit=bus["FTIT"],
                                  basis="INVOICES", rate=D("5"), effective_from=start, created_by=anita)
    CommissionPlan.objects.create(name="FyndAds agency retainers", department=depts["FAD"],
                                  business_unit=bus["FADAG"], basis="INVOICES", rate=D("4"), effective_from=start,
                                  created_by=anita)
    CommissionPlan.objects.create(name="Academy admissions", department=depts["FAD"], business_unit=bus["FADAC"],
                                  basis="FEES", rate=D("8"), min_amount=D("2000"), effective_from=start,
                                  created_by=anita)
    partners = [
        Partner.objects.create(name="Ravi Menon (alumnus)", kind="ALUMNUS", phone="+91 98470 11223",
                               department=depts["FAD"], rate=D("5"), owner=users.get("divya") or anita),
        Partner.objects.create(name="Global Pathways (sub-agent)", kind="SUB_AGENT", email="desk@globalpathways.test",
                               department=depts["SAC"], rate=D("10"), owner=users.get("nandini") or anita),
        Partner.objects.create(name="Kochi Tech Meetup", kind="REFERRER", department=depts["FT"], rate=D("3"),
                               owner=users.get("arjun") or anita),
    ]
    referrals = 0
    from apps.academy.models import Student

    for st in Student.objects.select_related("contact").order_by("pk")[:4]:
        if not Referral.objects.filter(contact=st.contact).exists():
            Referral.objects.create(partner=partners[0], contact=st.contact, department=st.department,
                                    owner=partners[0].owner, note="Referred by an alumnus")
            referrals += 1

    # ---- payment links, one paid online through the test gateway
    links = 0
    for inv in Invoice.objects.filter(kind="INVOICE", status__in=Invoice.OPEN).order_by("-date")[:3]:
        gateway.link_for_invoice(inv, inv.owner or anita)
        links += 1
    for inst in FeeInstallment.objects.filter(status__in=["PENDING", "OVERDUE"]).select_related(
            "enrolment__owner").order_by("due_date")[:3]:
        gateway.link_for_installment(inst, inst.enrolment.owner or anita)
        links += 1
    first = Invoice.objects.filter(kind="INVOICE", status__in=Invoice.OPEN, payment_links__status="CREATED").first()
    if first is not None:
        link = first.payment_links.get(status="CREATED")
        gateway.handle(*gateway.test_payment_payload(link))

    # ---- reminders (emails go nowhere during seeding)
    with override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"):
        reminders = sum(dunning.run(today - timedelta(days=n))["sent"] for n in range(35, -1, -1))

    # ---- portal logins: a student (active) and a client contact (invited)
    portal = 0
    st = Student.objects.select_related("contact").filter(enrolments__installments__isnull=False).first()
    if st is not None:
        c = st.contact
        if not c.email:
            c.email = "student.demo@example.com"
            c.save(update_fields=["email"])
        PortalAccount.objects.create(contact=c, email=c.email.lower(), password=make_password("Agency@2026"),
                                     status="ACTIVE", invited_by=users.get("divya") or anita)
        portal += 1
        cmd.stdout.write(f"  Portal demo login: {c.email} / Agency@2026 (at /portal)")

    # ---- commissions: accrue the last four months, approve older ones, pay the oldest
    commissions.accrue(start, today, anita)
    old = list(Commission.objects.filter(date__lt=today - timedelta(days=10), status="ACCRUED").exclude(user=anita)
               .select_related("user", "partner"))
    commissions.approve(old, anita)
    oldest = [c for c in Commission.objects.filter(date__lt=today - timedelta(days=30), status="APPROVED")
              .select_related("user", "partner")]
    commissions.pay(oldest, anita, pay_from=ledger.account("bank"), reference="NEFT batch")
    return {"links": links, "reminders": reminders, "portal": portal, "partners": len(partners),
            "referrals": referrals, "commissions": Commission.objects.count()}
