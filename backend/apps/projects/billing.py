"""Project money (SRS Module 7: advance payments and profitability). All amounts exclude GST.

* The payment schedule (advance, milestone, final…) is set by whoever may edit project revenue; finance staff
  and revenue editors record receipts against it.
* Expenses are claimed by project members and count once approved through the approval engine (kind EXPENSE).
* Profitability = revenue − labour cost (hours × each person's hourly cost) − approved expenses.
"""

from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.approvals import engine as approvals
from apps.approvals.models import Kind as ApprovalKind
from apps.core.models import Notification
from apps.core.numbering import financial_year, next_code
from apps.core.services import log_activity, notify
from apps.rbac.engine import access_for

from .access import can_manage_project, is_member
from .models import Project, ProjectExpense, ProjectPayment, ProjectReceipt

ZERO = Decimal("0")
P = ProjectPayment.Status
REVENUE = "projects.revenue"


def money(v) -> Decimal:
    return Decimal(str(v or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def sees_money(user) -> bool:
    return access_for(user).can_view_field(REVENUE)


def can_plan(user, project: Project) -> bool:
    """Set contract value and the payment schedule."""
    acc = access_for(user)
    return acc.can_edit_field(REVENUE) and (acc.can("edit", project) or acc.has("finance.create"))


def can_collect(user, project: Project) -> bool:
    """Record a client receipt."""
    acc = access_for(user)
    if not acc.can_view_field(REVENUE) or not acc.can("view", project):
        return False
    return acc.can_edit_field(REVENUE) or acc.has("finance.create")


def require_plan(user, project):
    if not can_plan(user, project):
        raise PermissionDenied("You can't change this project's billing.")


def refresh_status(pay: ProjectPayment) -> None:
    if pay.status == P.CANCELLED:
        return
    today = timezone.localdate()
    if pay.received_amount >= pay.amount:
        pay.status = P.PAID
    elif pay.due_date and pay.due_date < today:
        pay.status = P.OVERDUE
    elif pay.received_amount > 0:
        pay.status = P.PARTIAL
    else:
        pay.status = P.PENDING


@transaction.atomic
def record_receipt(pay: ProjectPayment, by, *, amount, received_on=None, mode="BANK",
                   reference: str = "") -> ProjectReceipt:
    project = pay.project
    if not can_collect(by, project):
        raise PermissionDenied("You can't record payments for this project.")
    pay = ProjectPayment.objects.select_for_update().get(pk=pay.pk)
    if pay.status in (P.PAID, P.CANCELLED):
        raise ValidationError("Nothing is outstanding on this payment.")
    amount = money(amount)
    if amount <= 0 or amount > pay.outstanding:
        raise ValidationError({"amount": f"Enter an amount up to ₹{pay.outstanding:,.2f}."})
    received_on = received_on or timezone.localdate()
    if received_on > timezone.localdate():
        raise ValidationError({"received_on": "The date can't be in the future."})
    if mode not in ProjectReceipt.Mode.values:
        raise ValidationError({"mode": "Unknown payment mode."})
    prefix = project.department.code if project.department_id else "FB"
    fy = financial_year(received_on)
    receipt = ProjectReceipt.objects.create(
        project=project, payment=pay, amount=amount, received_on=received_on, mode=mode, reference=reference[:120],
        recorded_by=by, number=next_code(f"receipt:{prefix}:{fy}", f"RCPT/{prefix}/{fy}/", 5))
    pay.received_amount = money(pay.received_amount + amount)
    refresh_status(pay)
    pay.save(update_fields=["received_amount", "status", "updated_at"])
    log_activity(by, "project.payment_received", project, project=project, label=receipt.number,
                 amount=str(amount), payment=pay.label)
    from apps.finance import posting

    posting.project_receipt(receipt, by)
    if project.manager_id != by.pk:
        notify(project.manager, actor=by, kind=Notification.Kind.PAYMENT, link=f"/projects/{project.pk}?view=finance",
               title=f"₹{amount:,.0f} received from {project.client.name}", body=f"{project.name} · {pay.label}")
    return receipt


# ------------------------------------------------------------------ expenses
@transaction.atomic
def claim_expense(project: Project, by, *, date, category, description: str, amount, vendor: str = "") -> ProjectExpense:
    if not is_member(by, project):
        raise PermissionDenied("Only people on this project can claim its expenses.")
    amount = money(amount)
    if amount <= 0:
        raise ValidationError({"amount": "Enter an amount."})
    if date > timezone.localdate():
        raise ValidationError({"date": "The date can't be in the future."})
    if not description.strip():
        raise ValidationError({"description": "Describe the expense."})
    exp = ProjectExpense.objects.create(project=project, date=date, category=category, description=description.strip(),
                                        vendor=vendor.strip(), amount=amount, submitted_by=by)
    req = approvals.submit(
        ApprovalKind.EXPENSE, requester=by, subject=exp, amount=amount, department=project.department,
        business_unit=project.business_unit, title=f"{project.key} expense: {exp.description}"[:200],
        description=f"{exp.get_category_display()}" + (f" · {exp.vendor}" if exp.vendor else ""),
        subject_label=f"{project.name} · {exp.description}"[:200], subject_link=f"/projects/{project.pk}?view=finance")
    ProjectExpense.objects.filter(pk=exp.pk).update(approval=req)
    exp.refresh_from_db()
    log_activity(by, "project.expense_claimed", project, project=project, label=exp.description, amount=str(amount))
    return exp


def expense_approved(request, exp: ProjectExpense | None, approver):
    if exp is not None and exp.status == ProjectExpense.Status.PENDING:
        exp.status, exp.decided_at = ProjectExpense.Status.APPROVED, timezone.now()
        exp.save(update_fields=["status", "decided_at", "updated_at"])
        from apps.finance import posting

        posting.project_expense(exp, approver)


def expense_rejected(request, exp: ProjectExpense | None, approver):
    if exp is not None and exp.status == ProjectExpense.Status.PENDING:
        exp.status, exp.decided_at = ProjectExpense.Status.REJECTED, timezone.now()
        exp.save(update_fields=["status", "decided_at", "updated_at"])


# ------------------------------------------------------------------ profitability
def _hours(minutes) -> Decimal:
    return (Decimal(minutes or 0) / 60).quantize(Decimal("0.01"))


def profitability(project: Project, *, people_costs: bool = False) -> dict:
    from apps.timesheets.models import TimeEntry

    entries = TimeEntry.objects.filter(project=project).select_related("user")
    by_person: dict[int, dict] = {}
    by_month: dict[str, dict] = defaultdict(lambda: {"labour": ZERO, "expenses": ZERO, "received": ZERO})
    labour, billable_minutes, minutes = ZERO, 0, 0
    for e in entries:
        cost = money(Decimal(e.minutes) / 60 * (e.user.hourly_cost or ZERO))
        labour += cost
        minutes += e.minutes
        billable_minutes += e.minutes if e.billable else 0
        row = by_person.setdefault(e.user_id, {"user": {"id": e.user_id, "full_name": e.user.full_name,
                                                        "initials": e.user.initials}, "minutes": 0, "cost": ZERO})
        row["minutes"] += e.minutes
        row["cost"] += cost
        by_month[f"{e.date:%Y-%m}"]["labour"] += cost
    expenses = project.expenses.filter(status=ProjectExpense.Status.APPROVED)
    expense_total = money(expenses.aggregate(t=Sum("amount"))["t"])
    for x in expenses:
        by_month[f"{x.date:%Y-%m}"]["expenses"] += x.amount
    received = money(project.receipts.aggregate(t=Sum("amount"))["t"])
    for r in project.receipts.all():
        by_month[f"{r.received_on:%Y-%m}"]["received"] += r.amount
    if project.billing_type == Project.Billing.TIME_AND_MATERIALS and project.hourly_rate:
        revenue = money(Decimal(billable_minutes) / 60 * project.hourly_rate)
        basis = "Billable hours × hourly rate"
    elif project.billing_type == Project.Billing.NON_BILLABLE:
        revenue, basis = ZERO, "Non-billable project"
    else:
        revenue = money(project.contract_value)
        basis = "Contract value" if project.billing_type == Project.Billing.FIXED else "Retainer value"
    scheduled = money(project.payments.exclude(status=P.CANCELLED).aggregate(t=Sum("amount"))["t"])
    outstanding = money(sum((p.outstanding for p in project.payments.all()), ZERO))
    overdue = money(sum((p.outstanding for p in project.payments.filter(status=P.OVERDUE)), ZERO))
    cost = labour + expense_total
    margin = revenue - cost
    budget_minutes = int((project.budget_hours or 0) * 60)
    out = {
        "basis": basis, "billing_type": project.billing_type,
        "revenue": str(revenue), "labour_cost": str(money(labour)), "expenses": str(expense_total),
        "total_cost": str(money(cost)), "margin": str(money(margin)),
        "margin_pct": round(float(margin / revenue * 100), 1) if revenue else None,
        "scheduled": str(scheduled), "received": str(received), "outstanding": str(outstanding),
        "overdue": str(overdue), "cash_position": str(money(received - cost)),
        "hours": {"logged": str(_hours(minutes)), "billable": str(_hours(billable_minutes)),
                  "budget": str(project.budget_hours), "burn_pct": round(100 * minutes / budget_minutes)
                  if budget_minutes else None},
        "pending_expenses": str(money(project.expenses.filter(status=ProjectExpense.Status.PENDING)
                                      .aggregate(t=Sum("amount"))["t"])),
        "monthly": [{"month": k, **{f: str(money(v)) for f, v in row.items()}} for k, row in sorted(by_month.items())],
        "people": [{"user": r["user"], "hours": str(_hours(r["minutes"])), "cost": str(money(r["cost"]))}
                   for r in sorted(by_person.values(), key=lambda r: -r["minutes"])],
    }
    if not people_costs:  # hours stay visible; per-person cost reveals individual rates
        for r in out["people"]:
            r.pop("cost")
    return out


def portfolio(projects, user) -> dict:
    """One row per project with delivery health and, for revenue viewers, money."""
    from .delivery import delivery_stats, health

    money_ok = sees_money(user)
    rows, totals = [], defaultdict(lambda: ZERO)
    on_time_hits = on_time_total = 0
    ratings = []
    for p in projects:
        stats = delivery_stats(p)
        row = {"id": p.pk, "name": p.name, "key": p.key, "color": p.color, "status": p.status,
               "client": {"id": p.client_id, "name": p.client.name}, "due_date": p.due_date,
               "manager": {"id": p.manager_id, "full_name": p.manager.full_name, "initials": p.manager.initials},
               "health": health(p, stats), **stats,
               "open_tickets": p.tickets.filter(status__in=["NEW", "IN_PROGRESS", "WAITING"]).count(),
               "breached_tickets": p.tickets.filter(status__in=["NEW", "IN_PROGRESS", "WAITING"]).exclude(
                   response_breached_at__isnull=True, resolution_breached_at__isnull=True).count()}
        m = p.milestones.filter(status="COMPLETED").exclude(due_date__isnull=True).exclude(completed_on__isnull=True)
        on_time_total += m.count()
        on_time_hits += sum(1 for x in m if x.completed_on <= x.due_date)
        if stats["client_rating"]:
            ratings.append(stats["client_rating"])
        if money_ok:
            f = profitability(p)
            row["finance"] = {k: f[k] for k in ("revenue", "total_cost", "margin", "margin_pct", "received",
                                                "outstanding", "overdue")}
            for k in ("revenue", "total_cost", "margin", "received", "outstanding", "overdue"):
                totals[k] += Decimal(f[k])
        rows.append(row)
    summary = {
        "projects": len(rows), "active": sum(1 for r in rows if r["status"] == "ACTIVE"),
        "off_track": sum(1 for r in rows if r["health"] == "OFF_TRACK"),
        "at_risk": sum(1 for r in rows if r["health"] == "AT_RISK"),
        "on_time_rate": round(100 * on_time_hits / on_time_total) if on_time_total else None,
        "client_rating": round(sum(ratings) / len(ratings), 1) if ratings else None,
        "open_bugs": sum(r["issues"]["open"] for r in rows),
        "open_tickets": sum(r["open_tickets"] for r in rows),
        "breached_tickets": sum(r["breached_tickets"] for r in rows),
    }
    if money_ok:
        summary["finance"] = {k: str(money(v)) for k, v in totals.items()}
        rev = totals["revenue"]
        summary["finance"]["margin_pct"] = round(float(totals["margin"] / rev * 100), 1) if rev else None
    return {"summary": summary, "results": rows}


def can_manage(user, project) -> bool:
    return can_manage_project(user, project)
