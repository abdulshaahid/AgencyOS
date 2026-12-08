"""Stage 2 demo data (Fynd Tech IT delivery, quotations, contracts, support), called from ``seed_demo``.

As in Stage 1, records go through the services the API uses, so approvals, audit entries, notifications,
numbering and SLA clocks are real. Fynd Tech Academy keeps its own head (Tanvi) and stays separate from the IT
projects; Arjun, as head of Fynd Tech, sees both.
"""

from datetime import timedelta
from decimal import Decimal


from apps.approvals import engine as approvals
from apps.approvals.models import ApprovalRequest
from apps.core.models import FeatureFlag
from apps.crm.models import Lead
from apps.projects import billing, delivery
from apps.projects.models import Deliverable, Issue, Milestone, Project, ProjectPayment, Task
from apps.sales import services as sales
from apps.sales.models import Contract, Quotation
from apps.support import services as support
from apps.support.models import SlaPolicy, SupportTicket


def _approve_all(req: ApprovalRequest) -> None:
    req.refresh_from_db()
    while req.status == ApprovalRequest.Status.PENDING:
        approver = req.pending_approvers.exclude(pk=req.requester_id).first()
        approvals.decide(req, approver, "APPROVED", "")
        req.refresh_from_db()


def _milestones(p, by, plan, today):
    """plan: [(name, start offset, due offset, amount, state)] with state done / awaiting / active / planned."""
    out = []
    for pos, (name, start, due, amount, state) in enumerate(plan):
        m = Milestone.objects.create(project=p, name=name, position=pos, start_date=today + timedelta(days=start),
                                     due_date=today + timedelta(days=due), amount=amount, created_by=by,
                                     status=Milestone.Status.IN_PROGRESS if state in ("active", "awaiting", "done")
                                     else Milestone.Status.PLANNED)
        out.append((m, state))
    return out


def _deliver(m, by, title, *, state, client, today, changes_first=False):
    d = Deliverable.objects.create(project=m.project, milestone=m, title=title, due_date=m.due_date)
    if state in ("planned", "active"):
        return d
    if changes_first:
        delivery.submit_deliverable(d, by)
        delivery.record_decision(d, by, approved=False, client_name=client, decided_on=today - timedelta(days=6),
                                 note="Use the brand's teal on primary buttons; tighten the onboarding copy.")
    delivery.submit_deliverable(d, by)
    if state == "done":
        delivery.record_decision(d, by, approved=True, client_name=client, rating=5 if not changes_first else 4,
                                 decided_on=today - timedelta(days=2))
    return d


def seed(cmd, users, depts, bus) -> dict:
    rnd, today, now = cmd.rnd, cmd.today, cmd.now
    u = users
    FeatureFlag.objects.filter(key="it-projects").update(enabled=True)
    arjun = u["arjun"]

    # ---------- Fynd Tech projects: commercial terms, QA ----------
    terms = {"NWS": (Project.Billing.FIXED, Decimal("1800000"), None),
             "BPA": (Project.Billing.FIXED, Decimal("2400000"), None),
             "LMS": (Project.Billing.FIXED, Decimal("650000"), None),
             "SAF": (Project.Billing.TIME_AND_MATERIALS, Decimal("0"), Decimal("2200")),
             "KIT": (Project.Billing.FIXED, Decimal("900000"), None)}
    for key, (billing_type, value, rate) in terms.items():
        Project.objects.filter(key=key).update(billing_type=billing_type, contract_value=value, hourly_rate=rate,
                                               qa_required=key in ("NWS", "BPA"))
    Project.objects.filter(key="LUM").update(billing_type=Project.Billing.RETAINER, contract_value=Decimal("320000"))
    Project.objects.filter(key="LMS").update(delivered_on=today - timedelta(days=14),
                                             maintenance_until=today + timedelta(days=351))
    nws, bpa, lms = (Project.objects.get(key=k) for k in ("NWS", "BPA", "LMS"))
    bpa.members.add(u["sneha"])
    # Work already done or in review on QA-gated projects has passed QA (Sneha tests it).
    for p in (nws, bpa):
        p.tasks.filter(status__in=[Task.Status.DONE, Task.Status.IN_REVIEW]).exclude(assignee=u["sneha"]).update(
            qa_status="PASSED", qa_by=u["sneha"],
            qa_at=now - timedelta(days=rnd.randint(1, 10)), qa_note="Checked on staging: Chrome, Safari, Android.")

    # ---------- Milestones, deliverables, payments ----------
    plans = {
        bpa: ("Dr. Omar Aziz", [("Discovery & UX", -50, -30, Decimal("480000"), "done"),
                                ("Beta release", -29, -1, Decimal("960000"), "awaiting"),
                                ("App store launch", 0, 40, Decimal("960000"), "planned")]),
        nws: ("Laura Chen", [("Design system & PLP", -60, -35, Decimal("540000"), "done"),
                             ("Checkout & payments", -34, -6, Decimal("720000"), "active"),
                             ("Go-live", -5, 24, Decimal("540000"), "planned")]),
    }
    stats = {"milestones": 0}
    for p, (client, plan) in plans.items():
        ms = _milestones(p, arjun, plan, today)
        stats["milestones"] += len(ms)
        advance = ProjectPayment.objects.create(project=p, kind="ADVANCE", label="Advance on signing",
                                                amount=Decimal(p.contract_value) * Decimal("0.2"),
                                                due_date=p.start_date, position=0, created_by=arjun)
        billing.record_receipt(advance, u["deepak"], amount=advance.amount, received_on=p.start_date + timedelta(days=3),
                               mode="BANK", reference=f"NEFT {rnd.randint(100000, 999999)}")
        for i, (m, state) in enumerate(ms):
            _deliver(m, arjun, f"{m.name} sign-off pack", state=state, client=client, today=today,
                     changes_first=state == "done" and p is nws)
            if state == "done":
                delivery.complete_milestone(m, arjun, completed_on=today - timedelta(days=2 if p is bpa else 30))
            amount = Decimal(m.amount) * Decimal("0.8")
            ProjectPayment.objects.create(project=p, milestone=m, kind="FINAL" if i == len(ms) - 1 else "MILESTONE",
                                          label=f"{m.name} ({'final' if i == len(ms) - 1 else 'milestone'})",
                                          amount=amount, position=i + 1, created_by=arjun,
                                          due_date=m.completed_on if state == "done" else None)
        # tasks move through the milestones
        open_ms = [m for m, s in ms if s != "done"] or [ms[-1][0]]
        for j, t in enumerate(p.tasks.order_by("id")):
            m = ms[0][0] if t.status == Task.Status.DONE else open_ms[j % len(open_ms)]
            Task.objects.filter(pk=t.pk).update(milestone=m)
    # NWS's first milestone was billed a month ago and is still unpaid → overdue (the scheduler raises the alert).
    # BPA's discovery payment came in, in two parts.
    for pay in ProjectPayment.objects.filter(milestone__status=Milestone.Status.COMPLETED):
        if pay.project_id == bpa.pk:
            billing.record_receipt(pay, u["deepak"], amount=pay.amount / 2, received_on=today - timedelta(days=1),
                                   mode="UPI", reference="Part payment")
        else:
            billing.refresh_status(pay)
            pay.save(update_fields=["status"])

    # ---------- Bugs ----------
    nws_tasks = list(nws.tasks.exclude(status=Task.Status.DONE).order_by("id"))
    for title, sev, src, who, assignee, action in (
            ("Cart total ignores coupon after login", "CRITICAL", "QA", "sneha", "neha", None),
            ("PLP filters reset on back navigation", "MAJOR", "QA", "sneha", "rahul", "start"),
            ("Product images blurry on retina", "MINOR", "CLIENT", "arjun", "rahul", "fix"),
            ("Typo on the shipping policy page", "TRIVIAL", "INTERNAL", "neha", "neha", "verify"),
    ):
        issue = delivery.report_issue(nws, u[who], title=title, severity=sev, source=src, assignee=u[assignee],
                                      environment="staging", task=nws_tasks[0] if sev == "CRITICAL" and nws_tasks else None,
                                      steps="1. Open the site\n2. Follow the flow\n3. See the problem")
        if action in ("start", "fix", "verify"):
            delivery.move_issue(issue, u[assignee], "start")
        if action in ("fix", "verify"):
            delivery.move_issue(issue, u[assignee], "fix")
        if action == "verify":
            delivery.move_issue(issue, u["sneha"], "verify")
    for title, sev, who, assignee in (("Push notifications arrive twice on Android 14", "MAJOR", "sneha", "kiran"),
                                      ("Appointment slots show in UTC", "CRITICAL", "aditya", "aditya")):
        delivery.report_issue(bpa, u[who], title=title, severity=sev, source="QA", assignee=u[assignee],
                              environment="beta")

    # ---------- Project expenses (approved by the claimant's manager) ----------
    e1 = billing.claim_expense(nws, u["rahul"], date=today - timedelta(days=12), category="SOFTWARE",
                               description="Figma seats for the client review", amount=Decimal("8400"),
                               vendor="Figma")
    _approve_all(e1.approval)
    billing.claim_expense(bpa, u["kiran"], date=today - timedelta(days=3), category="HARDWARE",
                          description="Test device: Pixel 8", amount=Decimal("52000"), vendor="Croma")
    e3 = billing.claim_expense(bpa, u["aditya"], date=today - timedelta(days=20), category="SOFTWARE",
                               description="Apple developer account", amount=Decimal("8700"), vendor="Apple")
    _approve_all(e3.approval)

    # ---------- Quotations (Sanjay, Fynd Tech BD) ----------
    ft, ftit = depts["FT"], bus["FTIT"]
    leads = list(Lead.objects.filter(business_unit=ftit).order_by("id"))
    plan = sales.validate_plan([{"label": "Advance", "kind": "ADVANCE", "percent": 30},
                                {"label": "Beta", "kind": "MILESTONE", "percent": 40},
                                {"label": "Go-live", "kind": "FINAL", "percent": 30}])
    quotes = []
    for i, (title, lines, discount, outcome) in enumerate((
            ("Booking website with payments", [("Booking website (Next.js)", 1, 280000), ("Payment gateway", 1, 45000),
                                               ("Admin panel", 1, 90000)], 15000, "ACCEPTED"),
            ("Custom CRM for the sales team", [("CRM build", 1, 650000), ("Data migration", 1, 60000)], 0, "SENT"),
            ("E-commerce app (iOS + Android)", [("Mobile apps", 2, 420000), ("Backend APIs", 1, 260000)], 40000,
             "PENDING"),
            ("Mobile app MVP", [("MVP build", 1, 380000)], 0, "DECLINED"),
            ("Inventory dashboard", [("Dashboard", 1, 150000), ("Barcode scanning", 1, 40000)], 0, "DRAFT"),
    )):
        lead = leads[i % len(leads)] if leads else None
        q = Quotation.objects.create(number=sales.quotation_number(ft), title=title, lead=lead, department=ft,
                                     business_unit=ftit, owner=u["sanjay"], created_by=u["sanjay"],
                                     updated_by=u["sanjay"], discount=Decimal(discount), payment_plan=plan,
                                     terms="Prices exclude GST. Hosting billed separately at cost.",
                                     issue_date=today - timedelta(days=12 - i * 2))
        sales.set_lines(q, [{"description": d, "quantity": n, "rate": r, "sac_code": "998314"} for d, n, r in lines])
        sales.recalc(q)
        if outcome != "DRAFT":
            sales.submit_quotation(q, u["sanjay"])
        if outcome in ("ACCEPTED", "SENT", "DECLINED"):
            _approve_all(Quotation.objects.get(pk=q.pk).approval)
            q.refresh_from_db()
            sales.send_quotation(q, u["sanjay"])
        if outcome == "ACCEPTED":
            sales.decide_quotation(q, u["sanjay"], accepted=True)
        elif outcome == "DECLINED":
            sales.decide_quotation(q, u["sanjay"], accepted=False, note="Went with an in-house developer.")
        quotes.append(q)

    # ---------- Contracts ----------
    premium = SlaPolicy.objects.filter(name__startswith="Premium").first()
    contracts = []
    for title, kind, project, value, start, end, sla, signed in (
            ("Bluepeak patient app: development", "DEVELOPMENT", bpa, bpa.contract_value, bpa.start_date,
             bpa.due_date, None, True),
            ("Lumen marketing site: annual maintenance", "MAINTENANCE", lms, Decimal("120000"),
             today - timedelta(days=14), today + timedelta(days=351), premium, True),
            ("Northwind storefront: support retainer", "SUPPORT", nws, Decimal("60000"), nws.due_date,
             nws.due_date + timedelta(days=365) if nws.due_date else None, None, False),
    ):
        c = Contract.objects.create(number=sales.contract_number(ft), title=title, kind=kind, client=project.client,
                                    project=project, value=value, start_date=start, end_date=end, sla_policy=sla,
                                    department=ft, business_unit=ftit, owner=u["sanjay"], created_by=u["sanjay"],
                                    updated_by=u["sanjay"], support_hours_per_month=Decimal("10") if sla else None,
                                    payment_terms="Quarterly in advance" if kind != "DEVELOPMENT" else "As per plan")
        sales.submit_contract(c, u["sanjay"])
        if signed:
            _approve_all(Contract.objects.get(pk=c.pk).approval)
            c.refresh_from_db()
            sales.sign_contract(c, u["sanjay"], signed_on=min(start, today), signatory=project.client.contact_name)
        contracts.append(c)

    # ---------- Support tickets ----------
    T = SupportTicket.Status
    tickets = [
        # project, raised by, subject, priority, category, hours ago, story
        (lms, "rahul", "Contact form emails not arriving", "CRITICAL", "BUG", 6, "breached"),
        (lms, "rahul", "Add a careers page", "LOW", "CHANGE", 2, "new"),
        (bpa, "kiran", "Beta testers can't log in with OTP", "HIGH", "BUG", 20, "waiting"),
        (nws, "neha", "Order export CSV has wrong dates", "MEDIUM", "BUG", 120, "resolved"),
        (nws, "rahul", "How do I add a new shipping zone?", "LOW", "QUESTION", 200, "closed"),
    ]
    for p, who, subject, priority, category, hours, story in tickets:
        t = support.create_ticket(u[who], subject=subject, project=p, priority=priority, category=category,
                                  channel="EMAIL", requester_name=p.client.contact_name,
                                  requester_email=p.client.contact_email,
                                  description="Reported by the client's team. Screenshots in the original email.")
        created = now - timedelta(hours=hours)
        SupportTicket.objects.filter(pk=t.pk).update(created_at=created)
        t.refresh_from_db()
        support.apply_sla(t, created)
        t.save(update_fields=["first_response_due_at", "resolution_due_at"])
        if story == "breached":
            continue  # nobody has answered: the scheduler records the breach and escalates
        if story == "new":
            continue
        support.reply(t, arjun, "Thanks, we're looking into it and will update you shortly.")
        if story == "waiting":
            support.set_status(t, arjun, T.WAITING, "Asked the client for the affected phone numbers.")
        if story in ("resolved", "closed"):
            support.set_status(t, arjun, T.RESOLVED, "Fixed the timezone conversion; deployed to production.")
            support.rate(t, arjun, 5 if story == "closed" else 4, "Quick turnaround, thanks!")
            if story == "closed":
                support.set_status(t, arjun, T.CLOSED)
    bug_ticket = SupportTicket.objects.filter(project=lms, priority="CRITICAL").first()
    if bug_ticket:
        support.raise_issue(bug_ticket, arjun, severity="CRITICAL")

    # ---------- Fynd Tech Academy: a placement (kept apart from the IT records) ----------
    from apps.academy.models import Academy, Enrolment, Placement

    fta = Academy.objects.filter(code="FTA").first()
    enr = Enrolment.objects.filter(course__academy=fta, status__in=["CONFIRMED", "IN_TRAINING", "COMPLETED"]).order_by("id").first() if fta else None
    if enr is not None:
        Placement.objects.create(academy=fta, student=enr.student, status=Placement.Status.PLACED,
                                 company="Trident Motors", role_title="Junior Full-stack Developer",
                                 annual_package=Decimal("420000"), placed_on=today - timedelta(days=4),
                                 owner=u["tanvi"], department=depts["FT"], business_unit=bus["FTAC"],
                                 created_by=u["tanvi"])

    # The scheduler's pass: overdue project payments and milestones, SLA breaches and escalations.
    from apps.automation.engine import run_scheduled

    run_scheduled()
    return {"milestones": stats["milestones"], "quotations": len(quotes), "contracts": len(contracts),
            "tickets": SupportTicket.objects.count(), "bugs": Issue.objects.count()}


def reset_models():
    """Stage 2 tables in delete order (children first)."""
    from apps.projects import models as P
    from apps.sales import models as S
    from apps.support import models as T

    return [T.TicketReply, T.SupportTicket, S.QuotationLine, S.Contract, S.Quotation, P.ProjectReceipt,
            P.ProjectPayment, P.ProjectExpense, P.Issue, P.Deliverable, P.Milestone]
