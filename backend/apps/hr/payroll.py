"""The payroll engine (Part C.13): loss of pay, PF, ESI, professional tax, TDS, payslips, ledger posting and
Form 16 figures.

Statutory rules as implemented (see docs/assumptions.md A4.x for what is simplified):

* **LOP**: approved unpaid leave (working days, as booked) + days marked absent that aren't covered by leave, plus
  calendar days before joining / after the last working day. Pay is pro-rated by paid days / calendar days.
* **PF**: 12 % of earned basic, capped at a ₹15,000 wage ceiling, from the employee and 12 % from the employer.
* **ESI**: when the monthly gross is within ₹21,000: 0.75 % employee, 3.25 % employer, rounded up.
* **Professional tax** by the state in the profile (Kerala, Tamil Nadu: half-yearly slabs charged monthly;
  Karnataka, Maharashtra: monthly slabs with the February top-up). Other states: none.
* **TDS**: the year's tax on the projected annual salary under the employee's regime, divided by twelve, unless
  the salary structure fixes a monthly figure. New regime: ₹75,000 standard deduction, Budget 2025 slabs, the
  section 87A rebate up to ₹12 lakh with marginal relief, 4 % cess.
"""

import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.core.services import log_activity, notify

from .models import EmployeeProfile, PayrollRun, Payslip, SalaryStructure

ZERO = Decimal("0")
PF_RATE, PF_WAGE_CEILING = Decimal("0.12"), Decimal("15000")
ESI_LIMIT, ESI_EMPLOYEE, ESI_EMPLOYER = Decimal("21000"), Decimal("0.0075"), Decimal("0.0325")
CESS = Decimal("0.04")

# (upper bound of the slab or None, rate)
NEW_REGIME = ((400000, 0), (800000, 5), (1200000, 10), (1600000, 15), (2000000, 20), (2400000, 25), (None, 30))
OLD_REGIME = ((250000, 0), (500000, 5), (1000000, 20), (None, 30))
STANDARD_DEDUCTION = {"NEW": Decimal("75000"), "OLD": Decimal("50000")}
REBATE_LIMIT = {"NEW": Decimal("1200000"), "OLD": Decimal("500000")}
SECTION_80C_CAP = Decimal("150000")

# Half-yearly slabs: (half-year income from, tax for the half year)
PT_HALF_YEARLY = {
    "32": ((125000, 1250), (100000, 1250), (75000, 1250), (60000, 1000), (45000, 750), (30000, 600),
           (18000, 450), (12000, 320)),  # Kerala
    "33": ((75001, 1250), (60001, 1025), (45001, 930), (30001, 425), (21001, 180)),  # Tamil Nadu
}
STATE_NAMES = {"32": "Kerala", "33": "Tamil Nadu", "29": "Karnataka", "27": "Maharashtra"}


def rupee(v) -> Decimal:
    return Decimal(v).quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def rupee_up(v) -> Decimal:
    return Decimal(v).quantize(Decimal("1"), rounding=ROUND_CEILING)


def month_bounds(month: date) -> tuple[date, date]:
    first = month.replace(day=1)
    return first, first.replace(day=calendar.monthrange(first.year, first.month)[1])


# ------------------------------------------------------------------ statutory pieces
def pf(basic_earned: Decimal, enabled: bool) -> Decimal:
    return rupee(min(basic_earned, PF_WAGE_CEILING) * PF_RATE) if enabled else ZERO


def employer_pf_monthly(s: SalaryStructure) -> Decimal:
    return pf(s.basic, s.pf_enabled)


def esi(full_gross: Decimal, earned_gross: Decimal, enabled: bool) -> tuple[Decimal, Decimal]:
    if not enabled or full_gross > ESI_LIMIT or earned_gross <= 0:
        return ZERO, ZERO
    return rupee_up(earned_gross * ESI_EMPLOYEE), rupee_up(earned_gross * ESI_EMPLOYER)


def professional_tax(state: str, gross: Decimal, month: date) -> Decimal:
    if gross <= 0:
        return ZERO
    if state in PT_HALF_YEARLY:
        half = gross * 6
        for floor, tax in PT_HALF_YEARLY[state]:
            if half >= floor:
                return rupee(Decimal(tax) / 6)
        return ZERO
    feb = month.month == 2
    if state == "29":  # Karnataka
        return Decimal(300 if feb else 200) if gross >= 25000 else ZERO
    if state == "27":  # Maharashtra (men's slabs)
        if gross > 10000:
            return Decimal(300 if feb else 200)
        return Decimal(175) if gross > 7500 else ZERO
    return ZERO


def _slab_tax(taxable: Decimal, slabs) -> Decimal:
    tax, lower = ZERO, ZERO
    for upper, rate in slabs:
        if taxable <= lower:
            break
        top = taxable if upper is None else min(taxable, Decimal(upper))
        tax += (top - lower) * Decimal(rate) / 100
        if upper is None:
            break
        lower = Decimal(upper)
    return tax


def annual_tax(annual_gross: Decimal, regime: str = "NEW", *, employee_pf: Decimal = ZERO,
               professional_tax_paid: Decimal = ZERO) -> dict:
    """Income tax for the year on salary income, with the deductions payroll can see."""
    regime = regime if regime in STANDARD_DEDUCTION else "NEW"
    deductions = STANDARD_DEDUCTION[regime]
    if regime == "OLD":
        deductions += min(employee_pf, SECTION_80C_CAP) + professional_tax_paid
    taxable = max(ZERO, annual_gross - deductions)
    tax = _slab_tax(taxable, NEW_REGIME if regime == "NEW" else OLD_REGIME)
    rebate = ZERO
    if taxable <= REBATE_LIMIT[regime]:
        rebate = tax
    elif regime == "NEW":  # marginal relief: tax can't exceed the income above the rebate limit
        rebate = max(ZERO, tax - (taxable - REBATE_LIMIT[regime]))
    tax -= rebate
    cess = tax * CESS
    return {"regime": regime, "gross": rupee(annual_gross), "deductions": rupee(deductions),
            "taxable": rupee(taxable), "tax": rupee(tax + rebate), "rebate": rupee(rebate), "cess": rupee(cess),
            "total": rupee(tax + cess)}


# ------------------------------------------------------------------ one payslip
def structure_for(profile: EmployeeProfile, month_end: date) -> SalaryStructure | None:
    return (profile.salaries.filter(status__in=[SalaryStructure.Status.ACTIVE, SalaryStructure.Status.SUPERSEDED],
                                    effective_from__lte=month_end)
            .order_by("-effective_from", "-id").first())


def _business_days(a: date, b: date) -> list[date]:
    out, d = [], a
    while d <= b:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def loss_of_pay(profile: EmployeeProfile, first: date, last: date) -> tuple[Decimal, list[str]]:
    from apps.attendance.models import AttendanceRecord, LeaveRequest

    user, notes, lop = profile.user, [], ZERO
    joined, left = user.joined_on, profile.last_working_day
    if joined and joined > first:
        days = (min(joined, last + timedelta(days=1)) - first).days
        lop += days
        notes.append(f"Joined {joined:%d %b}: {days} day(s) before joining unpaid")
    if left and left < last:
        days = (last - max(left, first - timedelta(days=1))).days
        lop += days
        notes.append(f"Last working day {left:%d %b}: {days} day(s) after it unpaid")
    leave_days: set[date] = set()
    unpaid = ZERO
    for lv in LeaveRequest.objects.filter(user=user, status=LeaveRequest.Status.APPROVED, start_date__lte=last,
                                          end_date__gte=first):
        days = _business_days(max(lv.start_date, first), min(lv.end_date, last))
        leave_days.update(days)
        if lv.leave_type == LeaveRequest.Type.UNPAID:
            unpaid += Decimal("0.5") if lv.half_day else Decimal(len(days))
    if unpaid:
        lop += unpaid
        notes.append(f"Unpaid leave: {unpaid.normalize()} day(s)")
    absent = AttendanceRecord.objects.filter(user=user, date__range=(first, last),
                                             status=AttendanceRecord.Status.ABSENT).exclude(date__in=leave_days)
    if joined:
        absent = absent.filter(date__gte=joined)
    if left:
        absent = absent.filter(date__lte=left)
    n_absent = absent.count()
    half = AttendanceRecord.objects.filter(user=user, date__range=(first, last),
                                           status=AttendanceRecord.Status.HALF_DAY).exclude(date__in=leave_days).count()
    if n_absent:
        lop += n_absent
        notes.append(f"Absent without leave: {n_absent} day(s)")
    if half:
        lop += Decimal("0.5") * half
        notes.append(f"Half days: {half} × 0.5 day")
    return lop, notes


def compute(profile: EmployeeProfile, structure: SalaryStructure, month: date) -> dict:
    """The figures of one payslip (not saved)."""
    first, last = month_bounds(month)
    dim = Decimal(last.day)
    lop, notes = loss_of_pay(profile, first, last)
    lop = min(lop, dim)
    paid = dim - lop
    ratio = paid / dim

    def earn(v):
        return rupee(v * ratio)

    basic, hra = earn(structure.basic), earn(structure.hra)
    special, other = earn(structure.special_allowance), earn(structure.other_allowances)
    gross = basic + hra + special + other
    pf_emp = pf(basic, structure.pf_enabled)
    esi_emp, esi_er = esi(structure.gross, gross, structure.esi_enabled)
    pt = professional_tax(profile.pt_state, gross, first)
    if structure.monthly_tds is not None:
        tds = rupee(structure.monthly_tds) if gross > 0 else ZERO
        notes.append("TDS fixed in the salary structure")
    else:
        t = annual_tax(structure.gross * 12, profile.tax_regime, employee_pf=pf(structure.basic, structure.pf_enabled) * 12,
                       professional_tax_paid=professional_tax(profile.pt_state, structure.gross, first) * 12)
        tds = rupee(t["total"] / 12) if gross > 0 else ZERO
        if t["total"]:
            notes.append(f"TDS: {t['regime'].lower()} regime, projected tax ₹{t['total']:,} for the year ÷ 12")
    other_ded = min(structure.other_deductions, gross) if gross > 0 else ZERO
    deductions = pf_emp + esi_emp + pt + tds + other_ded
    if deductions > gross:  # never a negative salary: drop TDS first, then the rest stays as is
        tds = max(ZERO, tds - (deductions - gross))
        deductions = pf_emp + esi_emp + pt + tds + other_ded
    return dict(days_in_month=last.day, lop_days=lop, paid_days=paid, basic=basic, hra=hra,
                special_allowance=special, other_allowances=other, gross=gross, pf_employee=pf_emp,
                esi_employee=esi_emp, professional_tax=pt, tds=tds, other_deductions=other_ded,
                total_deductions=deductions, net_pay=gross - deductions,
                pf_employer=pf(basic, structure.pf_enabled), esi_employer=esi_er, notes=notes)


# ------------------------------------------------------------------ runs
def eligible(first: date, last: date):
    return (EmployeeProfile.objects.select_related("user", "user__department", "user__business_unit")
            .filter(user__joined_on__lte=last)
            .filter(Q(last_working_day__isnull=True) | Q(last_working_day__gte=first))
            .exclude(Q(status=EmployeeProfile.Status.SEPARATED) & Q(last_working_day__lt=first)))


def _parse_month(value) -> date:
    if isinstance(value, date):
        return value.replace(day=1)
    try:
        y, m = str(value)[:7].split("-")
        return date(int(y), int(m), 1)
    except (ValueError, TypeError):
        raise ValidationError({"month": "Use YYYY-MM."})


@transaction.atomic
def prepare_run(month, by) -> tuple[PayrollRun, list[str]]:
    """Create the month's run, or recompute a draft/rejected one. Returns the run and who was skipped."""
    first = _parse_month(month)
    first, last = month_bounds(first)
    if first > timezone.localdate().replace(day=1):
        raise ValidationError({"month": "Payroll can't be run for a future month."})
    run = PayrollRun.objects.select_for_update().filter(month=first).first()
    if run is None:
        run = PayrollRun.objects.create(month=first, created_by=by, updated_by=by)
    elif run.status not in (PayrollRun.Status.DRAFT, PayrollRun.Status.REJECTED):
        raise ValidationError(f"{run} is already {run.get_status_display().lower()}.")
    run.payslips.all().delete()
    skipped, rows = [], []
    for profile in eligible(first, last):
        s = structure_for(profile, last)
        if s is None:
            skipped.append(profile.user.full_name)
            continue
        figures = compute(profile, s, first)
        if figures["paid_days"] <= 0:
            skipped.append(f"{profile.user.full_name} (no paid days)")
            continue
        code = profile.user.employee_code or f"E{profile.user_id}"
        rows.append(Payslip(run=run, employee=profile, structure=s, number=f"PS/{first:%Y-%m}/{code}"[:24],
                            department=profile.user.department, business_unit=profile.user.business_unit, **figures))
    Payslip.objects.bulk_create(rows)
    _totals(run)
    run.status = PayrollRun.Status.DRAFT
    run.note = (f"Skipped (no salary structure): {', '.join(skipped)}" if skipped else "")[:300]
    run.updated_by = by
    run.save()
    log_activity(by, "payroll.prepared", run, label=str(run), employees=len(rows), net=str(run.net))
    return run, skipped


def _totals(run: PayrollRun) -> None:
    slips = list(run.payslips.all())
    run.employees = len(slips)
    run.gross = sum((p.gross for p in slips), ZERO)
    run.deductions = sum((p.total_deductions for p in slips), ZERO)
    run.net = sum((p.net_pay for p in slips), ZERO)
    run.employer_cost = sum((p.pf_employer + p.esi_employer for p in slips), ZERO)


def submit_run(run: PayrollRun, by) -> PayrollRun:
    from apps.approvals import engine as approvals
    from apps.approvals.models import Kind
    from apps.finance import ledger

    if run.status not in (PayrollRun.Status.DRAFT, PayrollRun.Status.REJECTED):
        raise ValidationError("This payroll was already submitted.")
    if not run.payslips.exists():
        raise ValidationError("There are no payslips in this run.")
    ledger.check_open(month_bounds(run.month)[1])
    PayrollRun.objects.filter(pk=run.pk).update(status=PayrollRun.Status.PENDING)
    req = approvals.submit(Kind.SALARY, requester=by, title=f"{run} · {run.employees} employees", subject=run,
                           amount=run.net, subject_label=str(run), subject_link=f"/payroll/{run.pk}",
                           description=f"Gross ₹{run.gross:,} · deductions ₹{run.deductions:,} · net ₹{run.net:,}")
    PayrollRun.objects.filter(pk=run.pk).update(approval=req)
    run.refresh_from_db()
    return run


def _party(p: Payslip):
    return ("user", p.employee.user_id, p.employee.user.full_name)


def run_approved(req, run: PayrollRun, actor) -> None:
    from apps.finance import ledger
    from apps.finance.models import EntryKind

    if run is None or run.status != PayrollRun.Status.PENDING:
        return
    last = month_bounds(run.month)[1]
    slips = list(run.payslips.select_related("employee__user", "department", "business_unit"))

    def build():
        d = ledger.Draft(date=last, kind=EntryKind.PAYROLL, narration=f"Salaries for {run.month:%B %Y}",
                         source_label=str(run), source_link=f"/payroll/{run.pk}")
        cost = defaultdict(lambda: [ZERO, ZERO, ZERO])
        for p in slips:
            c = cost[(p.department, p.business_unit)]
            c[0] += p.gross
            c[1] += p.pf_employer
            c[2] += p.esi_employer
        for (dept, bu), (gross, pf_er, esi_er) in cost.items():
            d.dr(ledger.account("salary_expense"), gross, department=dept, business_unit=bu)
            d.dr(ledger.account("employer_pf"), pf_er, department=dept, business_unit=bu)
            d.dr(ledger.account("employer_esi"), esi_er, department=dept, business_unit=bu)
        for p in slips:
            d.cr(ledger.account("salary_payable"), p.net_pay, party=_party(p), department=p.department,
                 business_unit=p.business_unit, description=p.number)
            if p.other_deductions:
                d.cr(ledger.account("employee_advances"), p.other_deductions, party=_party(p),
                     department=p.department, business_unit=p.business_unit, description="Recovered from salary")
        tot = lambda f: sum((getattr(p, f) for p in slips), ZERO)  # noqa: E731
        d.cr(ledger.account("pf_payable"), tot("pf_employee") + tot("pf_employer"))
        d.cr(ledger.account("esi_payable"), tot("esi_employee") + tot("esi_employer"))
        d.cr(ledger.account("pt_payable"), tot("professional_tax"))
        d.cr(ledger.account("tds_salary_payable"), tot("tds"))
        return d

    with transaction.atomic():
        entry = ledger.post_once(run, "payroll", build, actor)
        PayrollRun.objects.filter(pk=run.pk).update(status=PayrollRun.Status.APPROVED, journal=entry)
    log_activity(actor, "payroll.approved", run, label=str(run), net=str(run.net))


def run_rejected(req, run: PayrollRun, actor) -> None:
    if run is not None and run.status == PayrollRun.Status.PENDING:
        PayrollRun.objects.filter(pk=run.pk).update(status=PayrollRun.Status.REJECTED)


def pay_run(run: PayrollRun, by, *, pay_from, paid_on: date | None = None, reference: str = "") -> PayrollRun:
    from apps.finance import ledger
    from apps.finance.models import EntryKind

    if run.status != PayrollRun.Status.APPROVED:
        raise ValidationError("Only an approved payroll can be paid.")
    if pay_from is None or not pay_from.is_money:
        raise ValidationError({"pay_from": "Choose the bank or cash account salaries are paid from."})
    paid_on = paid_on or timezone.localdate()
    if paid_on < run.month:
        raise ValidationError({"paid_on": "Salaries can't be paid before the month starts."})
    slips = list(run.payslips.select_related("employee__user", "department", "business_unit"))

    def build():
        d = ledger.Draft(date=paid_on, kind=EntryKind.PAYMENT,
                         narration=f"Salaries paid for {run.month:%B %Y}" + (f" · {reference}" if reference else ""),
                         source_label=str(run), source_link=f"/payroll/{run.pk}")
        for p in slips:
            d.dr(ledger.account("salary_payable"), p.net_pay, party=_party(p), department=p.department,
                 business_unit=p.business_unit, description=p.number)
        d.cr(pay_from, run.net)
        return d

    with transaction.atomic():
        entry = ledger.post_once(run, "salary_paid", build, by)
        PayrollRun.objects.filter(pk=run.pk).update(status=PayrollRun.Status.PAID, payment_journal=entry,
                                                    paid_on=paid_on, pay_from=pay_from, updated_by=by)
    run.refresh_from_db()
    log_activity(by, "payroll.paid", run, label=str(run), net=str(run.net))
    for p in slips:
        notify(p.employee.user, actor=by, kind="PAYMENT", link=f"/payroll/payslips?open={p.pk}",
               title=f"Your payslip for {run.month:%B %Y} is ready", body=f"Net pay ₹{p.net_pay:,}")
    return run


# ------------------------------------------------------------------ Form 16 (Part B figures)
def form16(profile: EmployeeProfile, fy: str) -> dict:
    """Salary, deductions and tax deducted in a financial year (``2026-27``), from approved payslips."""
    try:
        start_year = int(fy[:4])
    except (TypeError, ValueError):
        raise ValidationError({"fy": "Use the form 2026-27."})
    start, end = date(start_year, 4, 1), date(start_year + 1, 3, 31)
    slips = list(Payslip.objects.filter(employee=profile, run__month__range=(start, end),
                                        run__status__in=[PayrollRun.Status.APPROVED, PayrollRun.Status.PAID])
                 .select_related("run").order_by("run__month"))
    s = lambda f: sum((getattr(p, f) for p in slips), ZERO)  # noqa: E731
    gross, pf_emp, pt = s("gross"), s("pf_employee"), s("professional_tax")
    tax = annual_tax(gross, profile.tax_regime, employee_pf=pf_emp, professional_tax_paid=pt)
    return {
        "employee": {"id": profile.user_id, "name": profile.user.full_name, "code": profile.user.employee_code,
                     "pan_last4": profile.pan_last4, "regime": profile.tax_regime},
        "financial_year": fy, "assessment_year": f"{start_year + 1}-{str(start_year + 2)[-2:]}",
        "months": [{"month": p.run.month.isoformat(), "gross": str(p.gross), "pf": str(p.pf_employee),
                    "professional_tax": str(p.professional_tax), "tds": str(p.tds)} for p in slips],
        "gross_salary": str(gross), "standard_deduction": str(STANDARD_DEDUCTION[tax["regime"]]),
        "professional_tax": str(pt), "section_80c": str(min(pf_emp, SECTION_80C_CAP)) if tax["regime"] == "OLD" else "0",
        "taxable_income": str(tax["taxable"]), "tax_on_income": str(tax["tax"]), "rebate_87a": str(tax["rebate"]),
        "cess": str(tax["cess"]), "tax_payable": str(tax["total"]), "tds_deducted": str(s("tds")),
        "balance": str(tax["total"] - s("tds")),
    }
