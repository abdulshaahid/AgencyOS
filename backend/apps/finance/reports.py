"""Financial statements and registers, computed from posted journal lines so they always reconcile with the ledger
(SRS 5.9.7, 5.11.4, 5.11.8, criterion 17). Department and business-unit filters apply to journal lines."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone

from apps.core.numbering import financial_year
from apps.orgs.models import Department, Organisation

from . import ledger
from .ledger import ZERO
from .models import DEBIT_NORMAL, Account, AccountType, Bill, Budget, EntryKind, Invoice, JournalEntry, JournalLine

POSTED = JournalEntry.Status.POSTED


def fy_bounds(fy: str | None = None, day: date | None = None) -> tuple[date, date]:
    org = Organisation.default()
    start_month = org.fy_start_month or 4
    if not fy:
        fy = financial_year(day or timezone.localdate(), start_month)
    first = int(fy[:4])
    start = date(first, start_month, 1)
    end = date(first + 1, start_month, 1) - timedelta(days=1)
    return start, end


def _lines(start=None, end=None, department=None, business_unit=None):
    qs = JournalLine.objects.filter(entry__status=POSTED)
    if start:
        qs = qs.filter(entry__date__gte=start)
    if end:
        qs = qs.filter(entry__date__lte=end)
    if department is not None:
        qs = qs.filter(department=department)
    if business_unit is not None:
        qs = qs.filter(business_unit=business_unit)
    return qs


def _acct(a: Account) -> dict:
    return {"id": a.pk, "code": a.code, "name": a.name, "type": a.type, "group": a.group, "kind": a.kind}


def _f(v: Decimal) -> str:
    return str((v or ZERO).quantize(Decimal("0.01")))


# ------------------------------------------------------------------------------------------------ trial balance
def trial_balance(*, end: date, start: date | None = None, department=None, business_unit=None) -> dict:
    """Closing balances per account at ``end`` (or movements between ``start`` and ``end``)."""
    rows, td, tc = [], ZERO, ZERO
    agg = {r["account_id"]: (r["d"] or ZERO, r["c"] or ZERO) for r in _lines(start, end, department, business_unit)
           .values("account_id").annotate(d=Sum("debit"), c=Sum("credit"))}
    for a in Account.objects.filter(pk__in=agg.keys()).order_by("code"):
        d, c = agg[a.pk]
        net = d - c
        dr, cr = (net, ZERO) if net > 0 else (ZERO, -net)
        if dr == cr == ZERO and d == ZERO:
            continue
        rows.append({**_acct(a), "debit": _f(dr), "credit": _f(cr), "total_debit": _f(d), "total_credit": _f(c)})
        td, tc = td + dr, tc + cr
    return {"start": start, "end": end, "rows": rows, "total_debit": _f(td), "total_credit": _f(tc),
            "balanced": td == tc}


# ------------------------------------------------------------------------------------------------ P&L
def profit_and_loss(*, start: date, end: date, department=None, business_unit=None, by_department=False) -> dict:
    qs = _lines(start, end, department, business_unit).filter(account__type__in=[AccountType.INCOME,
                                                                               AccountType.EXPENSE])
    keys = ["account_id"] + (["department_id"] if by_department else [])
    agg = list(qs.values(*keys).annotate(d=Sum("debit"), c=Sum("credit")))
    accounts = {a.pk: a for a in Account.objects.filter(pk__in={r["account_id"] for r in agg})}
    depts = {d.pk: d for d in Department.objects.all()} if by_department else {}

    def section(typ):
        groups = defaultdict(lambda: {"rows": [], "total": ZERO})
        cols = defaultdict(lambda: ZERO)
        by_acct = defaultdict(lambda: {"amount": ZERO, "departments": defaultdict(lambda: ZERO)})
        for r in agg:
            a = accounts[r["account_id"]]
            if a.type != typ:
                continue
            amt = ledger.signed(a, r["d"] or ZERO, r["c"] or ZERO)
            by_acct[a.pk]["amount"] += amt
            if by_department:
                by_acct[a.pk]["departments"][r.get("department_id")] += amt
                cols[r.get("department_id")] += amt
        for aid, v in sorted(by_acct.items(), key=lambda kv: accounts[kv[0]].code):
            a = accounts[aid]
            g = groups[a.group or a.get_type_display()]
            row = {**_acct(a), "amount": _f(v["amount"])}
            if by_department:
                row["departments"] = {str(k or 0): _f(x) for k, x in v["departments"].items()}
            g["rows"].append(row)
            g["total"] += v["amount"]
        total = sum((g["total"] for g in groups.values()), ZERO)
        return {"groups": [{"name": k, "rows": g["rows"], "total": _f(g["total"])} for k, g in groups.items()],
                "total": _f(total), "_total": total, "_cols": cols}

    inc, exp = section(AccountType.INCOME), section(AccountType.EXPENSE)
    out = {"start": start, "end": end, "income": {k: v for k, v in inc.items() if not k.startswith("_")},
           "expenses": {k: v for k, v in exp.items() if not k.startswith("_")},
           "net_profit": _f(inc["_total"] - exp["_total"])}
    if by_department:
        ids = sorted(set(inc["_cols"]) | set(exp["_cols"]), key=lambda k: (k is None, depts[k].position if k in depts else 0))
        out["departments"] = [{"id": k or 0, "name": depts[k].name if k in depts else "Unassigned",
                               "code": depts[k].code if k in depts else "",
                               "income": _f(inc["_cols"][k]), "expenses": _f(exp["_cols"][k]),
                               "net": _f(inc["_cols"][k] - exp["_cols"][k])} for k in ids]
    return out


# ------------------------------------------------------------------------------------------------ balance sheet
def balance_sheet(*, end: date) -> dict:
    agg = {r["account_id"]: (r["d"] or ZERO, r["c"] or ZERO) for r in _lines(None, end)
           .values("account_id").annotate(d=Sum("debit"), c=Sum("credit"))}
    accounts = Account.objects.filter(pk__in=agg.keys()).order_by("code")
    sections = {t: defaultdict(list) for t in (AccountType.ASSET, AccountType.LIABILITY, AccountType.EQUITY)}
    totals = defaultdict(lambda: ZERO)
    profit = ZERO
    for a in accounts:
        bal = ledger.signed(a, *agg[a.pk])
        if a.type in (AccountType.INCOME, AccountType.EXPENSE):
            profit += bal if a.type == AccountType.INCOME else -bal
            continue
        if bal == 0:
            continue
        sections[a.type][a.group or a.get_type_display()].append({**_acct(a), "amount": _f(bal)})
        totals[a.type] += bal

    def fmt(t, extra=None):
        groups = [{"name": k, "rows": v, "total": _f(sum((Decimal(r["amount"]) for r in v), ZERO))}
                  for k, v in sections[t].items()]
        if extra:
            groups.append(extra)
        return groups

    equity_total = totals[AccountType.EQUITY] + profit
    return {
        "end": end,
        "assets": {"groups": fmt(AccountType.ASSET), "total": _f(totals[AccountType.ASSET])},
        "liabilities": {"groups": fmt(AccountType.LIABILITY), "total": _f(totals[AccountType.LIABILITY])},
        "equity": {"groups": fmt(AccountType.EQUITY, {"name": "Profit and loss", "rows": [
            {"id": 0, "code": "", "name": "Profit / (loss) to date", "amount": _f(profit)}], "total": _f(profit)}),
            "total": _f(equity_total)},
        "balanced": totals[AccountType.ASSET] == totals[AccountType.LIABILITY] + equity_total,
    }


# ------------------------------------------------------------------------------------------------ cash flow
CASH_KINDS = (Account.Kind.BANK, Account.Kind.CASH, Account.Kind.PETTY_CASH)


def cash_flow(*, start: date, end: date, department=None) -> dict:
    """Direct method: every movement on bank and cash accounts, classed by what was on the other side of the entry."""
    cash_ids = set(Account.objects.filter(kind__in=CASH_KINDS).values_list("pk", flat=True))
    opening = sum((ledger.signed(a, *v) for a, v in (
        (Account.objects.get(pk=k), v) for k, v in ledger.balances(upto=start - timedelta(days=1),
                                                                    accounts=list(cash_ids)).items())), ZERO)
    entries = JournalEntry.objects.filter(status=POSTED, date__gte=start, date__lte=end,
                                          lines__account_id__in=cash_ids).distinct().prefetch_related("lines__account")
    if department is not None:
        entries = entries.filter(department=department)
    cats = defaultdict(lambda: {"in": ZERO, "out": ZERO})
    labels = {
        "customers": ("operating", "Received from customers and students"),
        "suppliers": ("operating", "Paid to suppliers and for expenses"),
        "salaries": ("operating", "Salaries and statutory dues"),
        "taxes": ("operating", "Taxes (GST, TDS)"),
        "refunds": ("operating", "Refunds to customers"),
        "investing": ("investing", "Fixed assets"),
        "financing": ("financing", "Capital and loans"),
        "transfers": ("internal", "Transfers between bank and cash"),
        "other": ("operating", "Other"),
    }
    for e in entries:
        lines = list(e.lines.all())
        cash = sum(((ln.debit - ln.credit) for ln in lines if ln.account_id in cash_ids), ZERO)
        others = [ln for ln in lines if ln.account_id not in cash_ids]
        if not others:
            key = "transfers"
        else:
            a = max(others, key=lambda ln: ln.debit + ln.credit).account
            sk = a.system_key
            if e.kind in (EntryKind.REFUND,):
                key = "refunds"
            elif a.type == AccountType.INCOME or sk in ("ar", "customer_advances", "tds_receivable"):
                key = "customers"
            elif sk in ("salary_payable", "pf_payable", "esi_payable", "pt_payable", "tds_salary_payable",
                        "salary_expense", "reimbursements_payable", "employee_advances"):
                key = "salaries"
            elif a.kind == Account.Kind.TAX:
                key = "taxes"
            elif a.type == AccountType.EQUITY or (a.type == AccountType.LIABILITY and a.group == "Loans"):
                key = "financing"
            elif a.type == AccountType.ASSET and a.group == "Fixed assets":
                key = "investing"
            elif a.type == AccountType.EXPENSE or sk in ("ap", "supplier_advances"):
                key = "suppliers"
            else:
                key = "other"
        if cash > 0:
            cats[key]["in"] += cash
        else:
            cats[key]["out"] += -cash
    sections = defaultdict(list)
    net = ZERO
    for key, (section, label) in labels.items():
        if key not in cats:
            continue
        v = cats[key]
        sections[section].append({"key": key, "label": label, "in": _f(v["in"]), "out": _f(v["out"]),
                                  "net": _f(v["in"] - v["out"])})
        net += v["in"] - v["out"]
    return {"start": start, "end": end, "opening": _f(opening), "net_change": _f(net), "closing": _f(opening + net),
            "sections": [{"name": s, "rows": rows, "net": _f(sum((Decimal(r["net"]) for r in rows), ZERO))}
                         for s, rows in sections.items()]}


def cash_position(upto: date | None = None) -> list[dict]:
    accounts = Account.objects.filter(kind__in=CASH_KINDS, is_active=True).order_by("code")
    bal = ledger.balances(upto=upto, accounts=list(accounts))
    return [{**_acct(a), "bank_name": a.bank_name, "account_last4": a.account_last4,
             "balance": _f(ledger.signed(a, *bal.get(a.pk, (ZERO, ZERO))))} for a in accounts]


# ------------------------------------------------------------------------------------------------ ageing
BUCKETS = [("current", "Not yet due", None, 0), ("d30", "1–30 days", 1, 30), ("d60", "31–60 days", 31, 60),
           ("d90", "61–90 days", 61, 90), ("d90p", "Over 90 days", 91, None)]


def _bucket(days_overdue: int) -> str:
    for key, _, lo, hi in BUCKETS:
        if lo is None and days_overdue <= 0:
            return key
        if lo is not None and days_overdue >= lo and (hi is None or days_overdue <= hi):
            return key
    return "d90p"


def receivables(*, on: date | None = None, invoices=None) -> dict:
    on = on or timezone.localdate()
    qs = (invoices if invoices is not None else Invoice.objects.all()).filter(
        kind__in=[Invoice.Kind.INVOICE, Invoice.Kind.DEBIT_NOTE], status__in=Invoice.OPEN).select_related("department")
    parties = defaultdict(lambda: {"name": "", "buckets": defaultdict(lambda: ZERO), "total": ZERO, "invoices": 0})
    totals = defaultdict(lambda: ZERO)
    rows = []
    for inv in qs.order_by("due_date"):
        bal = inv.balance
        overdue = (on - (inv.due_date or inv.date)).days
        b = _bucket(overdue)
        key = ("client", inv.client_id) if inv.client_id else ("contact", inv.contact_id)
        p = parties[key]
        p["name"], p["total"], p["invoices"] = inv.bill_to_name, p["total"] + bal, p["invoices"] + 1
        p["buckets"][b] += bal
        totals[b] += bal
        rows.append({"id": inv.pk, "number": inv.number, "party": inv.bill_to_name, "date": inv.date,
                     "due_date": inv.due_date, "total": _f(inv.total), "balance": _f(bal),
                     "days_overdue": max(0, overdue), "bucket": b,
                     "department": inv.department.name if inv.department_id else ""})
    return {"on": on, "buckets": [{"key": k, "label": label} for k, label, _, _ in BUCKETS],
            "parties": sorted([{"type": k[0], "id": k[1], "name": v["name"], "invoices": v["invoices"],
                                "total": _f(v["total"]), **{b: _f(v["buckets"][b]) for b, *_ in BUCKETS}}
                               for k, v in parties.items()], key=lambda r: -Decimal(r["total"])),
            "invoices": rows, "totals": {b: _f(totals[b]) for b, *_ in BUCKETS},
            "total": _f(sum(totals.values(), ZERO))}


def payables(*, on: date | None = None) -> dict:
    on = on or timezone.localdate()
    parties = defaultdict(lambda: {"name": "", "buckets": defaultdict(lambda: ZERO), "total": ZERO, "bills": 0})
    totals = defaultdict(lambda: ZERO)
    rows = []
    for b in Bill.objects.filter(status__in=Bill.OPEN).select_related("vendor").order_by("due_date"):
        bal = b.balance
        overdue = (on - (b.due_date or b.date)).days
        k = _bucket(overdue)
        p = parties[b.vendor_id]
        p["name"], p["total"], p["bills"] = b.vendor.name, p["total"] + bal, p["bills"] + 1
        p["buckets"][k] += bal
        totals[k] += bal
        rows.append({"id": b.pk, "number": b.number, "vendor_ref": b.vendor_ref, "party": b.vendor.name,
                     "date": b.date, "due_date": b.due_date, "total": _f(b.payable), "balance": _f(bal),
                     "days_overdue": max(0, overdue), "bucket": k})
    return {"on": on, "buckets": [{"key": k, "label": label} for k, label, _, _ in BUCKETS],
            "parties": sorted([{"id": k, "name": v["name"], "bills": v["bills"], "total": _f(v["total"]),
                                **{b: _f(v["buckets"][b]) for b, *_ in BUCKETS}} for k, v in parties.items()],
                              key=lambda r: -Decimal(r["total"])),
            "bills": rows, "totals": {b: _f(totals[b]) for b, *_ in BUCKETS}, "total": _f(sum(totals.values(), ZERO))}


# ------------------------------------------------------------------------------------------------ collections
def collections(*, start: date, end: date, department=None) -> dict:
    """Money received (all receipt-type entries), by department and by source, against what fell due."""
    cash_ids = list(Account.objects.filter(kind__in=CASH_KINDS).values_list("pk", flat=True))
    qs = _lines(start, end, department).filter(account_id__in=cash_ids, debit__gt=0,
                                               entry__kind=EntryKind.RECEIPT)
    by_dept = {r["department_id"]: r["t"] for r in qs.values("department_id").annotate(t=Sum("debit"))}
    by_source = defaultdict(lambda: ZERO)
    for r in qs.values("entry__source_type").annotate(t=Sum("debit")):
        by_source[_source_label(r["entry__source_type"])] += r["t"] or ZERO
    by_mode = {r["account__name"]: r["t"] for r in qs.values("account__name").annotate(t=Sum("debit"))}
    depts = {d.pk: d for d in Department.objects.all()}
    collected = sum((v or ZERO for v in by_dept.values()), ZERO)
    due = due_in_period(start, end, department)
    return {
        "start": start, "end": end, "collected": _f(collected), "due": _f(due),
        "efficiency": round(float(collected / due * 100), 1) if due else None,
        "by_department": [{"id": k or 0, "name": depts[k].name if k in depts else "Unassigned",
                           "amount": _f(v)} for k, v in sorted(by_dept.items(), key=lambda kv: -(kv[1] or 0))],
        "by_source": [{"label": k, "amount": _f(v)} for k, v in sorted(by_source.items(), key=lambda kv: -kv[1])],
        "by_account": [{"label": k, "amount": _f(v)} for k, v in by_mode.items()],
    }


SOURCE_LABELS = {"academy.feepayment": "Academy fees", "projects.projectreceipt": "IT project payments",
                 "recruitment.registrationfee": "Candidate fees", "admissions.servicefeepayment": "Education service fees",
                 "finance.receipt": "Invoice receipts", "": "Other"}


def _source_label(st: str) -> str:
    return SOURCE_LABELS.get(st or "", st)


def due_in_period(start: date, end: date, department=None) -> Decimal:
    """What customers owed in the period: invoices, academy instalments, project payments and service fees due."""
    from apps.academy.models import FeeInstallment
    from apps.admissions.models import ServiceFee
    from apps.projects.models import ProjectPayment

    def f(qs, field="department"):
        return qs.filter(**{field: department}) if department is not None else qs

    total = ZERO
    total += f(Invoice.objects.filter(kind=Invoice.Kind.INVOICE, due_date__gte=start, due_date__lte=end)
               .exclude(status__in=[Invoice.Status.DRAFT, Invoice.Status.CANCELLED])
               .exclude(source_type="projects.projectpayment")).aggregate(t=Sum("total"))["t"] or ZERO
    total += f(FeeInstallment.objects.filter(due_date__gte=start, due_date__lte=end).exclude(status="WAIVED"),
               "enrolment__department").aggregate(t=Sum("amount"))["t"] or ZERO
    total += f(ProjectPayment.objects.filter(due_date__gte=start, due_date__lte=end).exclude(status="CANCELLED"),
               "project__department").aggregate(t=Sum("amount"))["t"] or ZERO
    total += f(ServiceFee.objects.filter(due_on__gte=start, due_on__lte=end).exclude(status="WAIVED")
               ).aggregate(t=Sum("amount"))["t"] or ZERO
    return total


# ------------------------------------------------------------------------------------------------ budgets
def budget_vs_actual(*, fy: str, department=None, upto: date | None = None) -> dict:
    start, end = fy_bounds(fy)
    upto = min(upto or timezone.localdate(), end)
    months_elapsed = max(0, min(12, (upto.year - start.year) * 12 + upto.month - start.month + 1))
    budgets = Budget.objects.filter(financial_year=fy).select_related("account", "department")
    if department is not None:
        budgets = budgets.filter(department=department)
    rows = []
    tot = defaultdict(lambda: ZERO)
    for b in budgets.order_by("account__code"):
        lines = _lines(start, upto, b.department, b.business_unit).filter(account=b.account)
        agg = lines.aggregate(d=Sum("debit"), c=Sum("credit"))
        actual = ledger.signed(b.account, agg["d"] or ZERO, agg["c"] or ZERO)
        to_date = sum((Decimal(m) for m in b.months[:months_elapsed]), ZERO)
        variance = (actual - to_date) if b.account.type == AccountType.INCOME else (to_date - actual)
        rows.append({"id": b.pk, "account": _acct(b.account), "department": b.department.name if b.department_id
                     else "Company", "department_id": b.department_id, "annual": _f(b.amount), "to_date": _f(to_date),
                     "actual": _f(actual), "variance": _f(variance),
                     "used_percent": round(float(actual / to_date * 100), 1) if to_date else None,
                     "favourable": variance >= 0})
        k = "income" if b.account.type == AccountType.INCOME else "expense"
        tot[f"{k}_budget"] += to_date
        tot[f"{k}_actual"] += actual
    return {"financial_year": fy, "upto": upto, "rows": rows, "totals": {k: _f(v) for k, v in tot.items()}}


# ------------------------------------------------------------------------------------------------ registers
def account_ledger(acct: Account, *, start: date, end: date, party: tuple | None = None) -> dict:
    qs = JournalLine.objects.filter(account=acct, entry__status=POSTED)
    if party:
        qs = qs.filter(party_type=party[0], party_id=party[1])
    before = qs.filter(entry__date__lt=start).aggregate(d=Sum("debit"), c=Sum("credit"))
    opening = ledger.signed(acct, before["d"] or ZERO, before["c"] or ZERO)
    run = opening
    rows = []
    for ln in qs.filter(entry__date__gte=start, entry__date__lte=end).select_related("entry", "department") \
            .order_by("entry__date", "entry_id", "id")[:2000]:
        run += ledger.signed(acct, ln.debit, ln.credit)
        rows.append({"entry_id": ln.entry_id, "number": ln.entry.number, "date": ln.entry.date,
                     "kind": ln.entry.kind, "narration": ln.description or ln.entry.narration,
                     "party": ln.party_name, "department": ln.department.code if ln.department_id else "",
                     "debit": _f(ln.debit), "credit": _f(ln.credit), "balance": _f(run),
                     "source_link": ln.entry.source_link})
    return {"account": _acct(acct), "start": start, "end": end, "opening": _f(opening), "closing": _f(run),
            "debit_normal": acct.type in DEBIT_NORMAL, "rows": rows}


# ------------------------------------------------------------------------------------------------ GST returns
def _gst_docs(start, end):
    return Invoice.objects.filter(date__gte=start, date__lte=end).exclude(
        status__in=[Invoice.Status.DRAFT, Invoice.Status.CANCELLED]).prefetch_related("lines")


def gstr1(*, start: date, end: date) -> dict:
    """GSTR-1 sections: B2B (registered buyers), B2CS (consumers, by state and rate), CDNR (notes to registered
    buyers), and the HSN/SAC summary. Amounts are taxable value and tax per rate."""
    b2b, cdnr = [], []
    b2cs = defaultdict(lambda: {"taxable": ZERO, "cgst": ZERO, "sgst": ZERO, "igst": ZERO})
    hsn = defaultdict(lambda: {"qty": ZERO, "taxable": ZERO, "cgst": ZERO, "sgst": ZERO, "igst": ZERO})
    for inv in _gst_docs(start, end):
        sign = -1 if inv.kind == Invoice.Kind.CREDIT_NOTE else 1
        by_rate = defaultdict(lambda: {"taxable": ZERO, "cgst": ZERO, "sgst": ZERO, "igst": ZERO})
        for ln in inv.lines.all():
            r = by_rate[str(ln.tax_rate.normalize())]
            for k, v in (("taxable", ln.taxable_value), ("cgst", ln.cgst), ("sgst", ln.sgst), ("igst", ln.igst)):
                r[k] += v
            h = hsn[(ln.hsn_sac or "—", str(ln.tax_rate.normalize()))]
            h["qty"] += ln.quantity * sign
            for k, v in (("taxable", ln.taxable_value), ("cgst", ln.cgst), ("sgst", ln.sgst), ("igst", ln.igst)):
                h[k] += v * sign
        rates = [{"rate": k, **{x: _f(y) for x, y in v.items()}} for k, v in by_rate.items()]
        if inv.bill_to_gstin:
            row = {"gstin": inv.bill_to_gstin, "name": inv.bill_to_name, "number": inv.number, "date": inv.date,
                   "value": _f(inv.total), "place_of_supply": inv.place_of_supply,
                   "reverse_charge": inv.reverse_charge, "rates": rates}
            if inv.kind == Invoice.Kind.INVOICE:
                b2b.append(row)
            else:
                cdnr.append({**row, "note_type": "C" if inv.kind == Invoice.Kind.CREDIT_NOTE else "D",
                             "against": inv.against.number if inv.against_id else ""})
        else:
            for k, v in by_rate.items():
                s = b2cs[(inv.place_of_supply, k)]
                for x, y in v.items():
                    s[x] += y * sign
    return {
        "start": start, "end": end, "gstin": Organisation.default().gstin,
        "b2b": b2b, "cdnr": cdnr,
        "b2cs": [{"place_of_supply": pos, "rate": rate, "type": "OE", **{k: _f(v) for k, v in vals.items()}}
                 for (pos, rate), vals in sorted(b2cs.items())],
        "hsn": [{"hsn_sac": code, "rate": rate, "qty": _f(v["qty"]), **{k: _f(x) for k, x in v.items() if k != "qty"}}
                for (code, rate), v in sorted(hsn.items())],
        "documents": {"issued": _gst_docs(start, end).count(),
                      "cancelled": Invoice.objects.filter(date__gte=start, date__lte=end,
                                                          status=Invoice.Status.CANCELLED).count()},
    }


def gstr3b(*, start: date, end: date) -> dict:
    """GSTR-3B summary from the ledger: 3.1(a) outward taxable supplies and tax, 4(A) eligible input tax credit,
    and the net cash liability per tax head."""
    def mov(keys, side):
        accts = list(Account.objects.filter(system_key__in=keys))
        agg = _lines(start, end).filter(account__in=accts).aggregate(d=Sum("debit"), c=Sum("credit"))
        d, c = agg["d"] or ZERO, agg["c"] or ZERO
        return (c - d) if side == "credit" else (d - c)

    out_tax = {k: mov([f"{k}_out"], "credit") for k in ("igst", "cgst", "sgst")}
    itc = {k: mov([f"{k}_in"], "debit") for k in ("igst", "cgst", "sgst")}
    income = list(Account.objects.filter(type=AccountType.INCOME).exclude(system_key="round_off"))
    agg = _lines(start, end).filter(account__in=income).aggregate(d=Sum("debit"), c=Sum("credit"))
    taxable = (agg["c"] or ZERO) - (agg["d"] or ZERO)
    net = {k: out_tax[k] - itc[k] for k in out_tax}
    return {"start": start, "end": end, "outward_taxable": _f(taxable),
            "output_tax": {k: _f(v) for k, v in out_tax.items()}, "itc": {k: _f(v) for k, v in itc.items()},
            "net_payable": {k: _f(max(v, ZERO)) for k, v in net.items()},
            "carry_forward": {k: _f(max(-v, ZERO)) for k, v in net.items()},
            "tds_payable": _f(mov(["tds_payable"], "credit")),
            "note": "Set off IGST credit first, then CGST/SGST, under section 49 before paying the balance."}


# ------------------------------------------------------------------------------------------------ headline figures
def summary(*, start: date, end: date, department=None) -> dict:
    """Revenue, expenses, result, cash, receivables, payables and salary payable for dashboards (CEO §7.2)."""
    pl = profit_and_loss(start=start, end=end, department=department)
    ar = ledger.account("ar")
    keys = {"ap": "payables", "salary_payable": "salary_payable"}
    bal = {}
    for k, label in keys.items():
        bal[label] = ledger.balance_of(ledger.account(k))
    cash = sum((Decimal(r["balance"]) for r in cash_position()), ZERO)
    return {"revenue": pl["income"]["total"], "expenses": pl["expenses"]["total"], "net_profit": pl["net_profit"],
            "cash_and_bank": _f(cash), "receivables": _f(ledger.balance_of(ar)), "payables": _f(bal["payables"]),
            "salary_payable": _f(bal["salary_payable"])}

