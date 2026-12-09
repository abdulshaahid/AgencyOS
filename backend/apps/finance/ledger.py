"""The general ledger: chart of accounts, posting, reversal, period lock and balances.

``post()`` is the only way an entry becomes POSTED. It checks the period is open and the lines balance; the
database checks the balance again and then refuses any change to the entry or its lines (migration 0002).
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.core.models import SystemSetting
from apps.core.numbering import financial_year, next_code
from apps.core.services import log_activity
from apps.orgs.models import Organisation

from . import defaults
from .models import DEBIT_NORMAL, Account, EntryKind, FinancialPeriod, JournalEntry, JournalLine, TaxRate

ZERO = Decimal("0.00")
CENT = Decimal("0.01")


def money(v) -> Decimal:
    return Decimal(str(v or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


# ------------------------------------------------------------------------------------------------ chart
def ensure_chart() -> None:
    """Load the default chart of accounts, tax rates and items the first time finance is used."""
    if Account.objects.filter(system_key="ar").exists():
        return
    from apps.orgs.models import Department

    from .models import Item

    depts = {d.code: d for d in Department.objects.all()}
    with transaction.atomic():
        for code, name, typ, kind, group, key, dept in defaults.CHART:
            Account.objects.get_or_create(code=code, defaults=dict(
                name=name, type=typ, kind=kind, group=group, system_key=key, department=depts.get(dept)))
        for name, rate in defaults.TAX_RATES:
            TaxRate.objects.get_or_create(name=name, defaults={"rate": Decimal(rate)})
        accounts = {a.system_key: a for a in Account.objects.exclude(system_key="")}
        for name, sac, rate, key, dept in defaults.ITEMS:
            Item.objects.get_or_create(name=name, defaults=dict(hsn_sac=sac, tax_rate=Decimal(rate),
                                                                income_account=accounts.get(key),
                                                                department=depts.get(dept)))


def account(key: str) -> Account:
    ensure_chart()
    a = Account.objects.filter(system_key=key).first()
    if a is None:  # added to the default chart after this install loaded it
        row = next((r for r in defaults.CHART if r[5] == key), None)
        if row is not None and not Account.objects.filter(code=row[0]).exists():
            code, name, typ, kind, group, _, _dept = row
            a = Account.objects.create(code=code, name=name, type=typ, kind=kind, group=group, system_key=key)
    if a is None:
        raise ValidationError(f"The ledger account “{key}” is missing from the chart of accounts.")
    return a


def money_account(mode: str) -> Account:
    """Where money received or paid in ``mode`` sits: cash in hand for cash, the gateway for online, else bank."""
    mode = (mode or "").upper()
    return account("cash" if mode == "CASH" else "gateway" if mode == "ONLINE" else "bank")


def income_account_for(department=None, business_unit=None) -> Account:
    if business_unit is not None and getattr(business_unit, "kind", "") == "ACADEMY":
        return account("income_academy")
    key = defaults.DEPARTMENT_INCOME.get(getattr(department, "code", ""), "income_other")
    return account(key)


# ------------------------------------------------------------------------------------------------ periods
def _month(day: date) -> tuple[date, date]:
    start = day.replace(day=1)
    nxt = date(start.year + (start.month // 12), start.month % 12 + 1, 1)
    from datetime import timedelta

    return start, nxt - timedelta(days=1)


def period_for(day: date) -> FinancialPeriod:
    start, end = _month(day)
    p, _ = FinancialPeriod.objects.get_or_create(start=start, defaults={"end": end})
    return p


def check_open(day: date) -> None:
    p = FinancialPeriod.objects.filter(start__lte=day, end__gte=day).first()
    if p is not None and p.status == FinancialPeriod.Status.CLOSED:
        raise ValidationError({"date": f"The books for {day:%B %Y} are closed. Use a date in an open period, "
                                       f"or ask finance to reopen it."})


def close_period(p: FinancialPeriod, by, note: str = "") -> FinancialPeriod:
    if p.status == FinancialPeriod.Status.CLOSED:
        raise ValidationError("This period is already closed.")
    earlier_open = FinancialPeriod.objects.filter(start__lt=p.start, status=FinancialPeriod.Status.OPEN)
    if earlier_open.filter(start__gte=JournalEntry.objects.order_by("date").values("date")[:1]).exists():
        raise ValidationError("Close the earlier months first.")
    drafts = JournalEntry.objects.filter(status=JournalEntry.Status.DRAFT, date__gte=p.start, date__lte=p.end).count()
    if drafts:
        raise ValidationError(f"{drafts} draft journal{'s' if drafts > 1 else ''} in this month: post or delete them first.")
    p.status, p.closed_at, p.closed_by, p.note = FinancialPeriod.Status.CLOSED, timezone.now(), by, note[:255]
    p.save()
    log_activity(by, "finance.period_closed", p, label=f"{p.start:%b %Y}")
    return p


def reopen_period(p: FinancialPeriod, by, reason: str) -> FinancialPeriod:
    if not (reason or "").strip():
        raise ValidationError({"reason": "Say why the period is being reopened."})
    if FinancialPeriod.objects.filter(start__gt=p.start, status=FinancialPeriod.Status.CLOSED).exists():
        raise ValidationError("Reopen the later months first.")
    p.status, p.closed_at, p.closed_by, p.note = FinancialPeriod.Status.OPEN, None, None, reason[:255]
    p.save()
    log_activity(by, "finance.period_reopened", p, label=f"{p.start:%b %Y}", reason=reason)
    return p


# ------------------------------------------------------------------------------------------------ posting
@dataclass
class Line:
    account: Account
    debit: Decimal = ZERO
    credit: Decimal = ZERO
    department: object = None
    business_unit: object = None
    party: tuple = ()  # (type, id, name)
    description: str = ""


@dataclass
class Draft:
    date: date
    kind: str = EntryKind.JOURNAL
    narration: str = ""
    lines: list[Line] = field(default_factory=list)
    department: object = None
    business_unit: object = None
    source: object = None
    source_purpose: str = ""
    source_label: str = ""
    source_link: str = ""
    reverses: JournalEntry | None = None
    reason: str = ""
    source_type: str = ""
    source_id: int | None = None

    def dr(self, acct, amount, **kw):
        amount = money(amount)
        if amount > 0:
            self.lines.append(Line(acct, debit=amount, **self._defaults(kw)))
        elif amount < 0:
            self.lines.append(Line(acct, credit=-amount, **self._defaults(kw)))
        return self

    def cr(self, acct, amount, **kw):
        amount = money(amount)
        if amount > 0:
            self.lines.append(Line(acct, credit=amount, **self._defaults(kw)))
        elif amount < 0:
            self.lines.append(Line(acct, debit=-amount, **self._defaults(kw)))
        return self

    def _defaults(self, kw):
        kw.setdefault("department", self.department)
        kw.setdefault("business_unit", self.business_unit)
        return kw


def source_key(obj) -> tuple[str, int]:
    return f"{obj._meta.app_label}.{obj._meta.model_name}", obj.pk


def number_for(day: date) -> str:
    org = Organisation.default()
    fy = financial_year(day, org.fy_start_month or 4)
    return next_code(f"jv:{fy}", f"JV/{fy}/", 6)


def post(d: Draft, by) -> JournalEntry:
    """Validate, number and post. Raises ValidationError if the period is closed or the entry doesn't balance."""
    check_open(d.date)
    lines = [ln for ln in d.lines if ln.debit or ln.credit]
    debit = sum((ln.debit for ln in lines), ZERO)
    credit = sum((ln.credit for ln in lines), ZERO)
    if not lines or debit <= 0:
        raise ValidationError("A journal entry needs at least one debit and one credit.")
    if debit != credit:
        raise ValidationError(f"Debits (₹{debit:,.2f}) and credits (₹{credit:,.2f}) must be equal.")
    for ln in lines:
        if not ln.account.is_active:
            raise ValidationError(f"The account {ln.account} is inactive.")
    st, sid = source_key(d.source) if d.source is not None else (d.source_type, d.source_id)
    with transaction.atomic():
        period_for(d.date)
        e = JournalEntry.objects.create(
            number=number_for(d.date), date=d.date, kind=d.kind, narration=d.narration[:500], total=debit,
            department=d.department, business_unit=d.business_unit, owner=by, created_by=by, updated_by=by,
            source_type=st, source_id=sid, source_purpose=d.source_purpose, source_label=d.source_label[:160],
            source_link=d.source_link[:200], reverses=d.reverses, reason=d.reason[:300])
        JournalLine.objects.bulk_create([JournalLine(
            entry=e, account=ln.account, debit=ln.debit, credit=ln.credit, department=ln.department,
            business_unit=ln.business_unit, party_type=(ln.party[0] if ln.party else ""),
            party_id=(ln.party[1] if ln.party else None), party_name=(ln.party[2][:160] if ln.party else ""),
            description=ln.description[:255]) for ln in lines])
        JournalEntry.objects.filter(pk=e.pk).update(status=JournalEntry.Status.POSTED, posted_at=timezone.now(),
                                                    posted_by=by)
        e.refresh_from_db()
    log_activity(by, "journal.posted", e, label=e.number, kind=e.kind, amount=str(debit))
    return e


def post_draft_entry(e: JournalEntry, by) -> JournalEntry:
    """Post a manually written draft journal (lines already saved)."""
    if e.status != JournalEntry.Status.DRAFT:
        raise ValidationError("Only a draft can be posted.")
    check_open(e.date)
    agg = e.lines.aggregate(d=Sum("debit"), c=Sum("credit"))
    d, c = agg["d"] or ZERO, agg["c"] or ZERO
    if d <= 0 or d != c:
        raise ValidationError(f"Debits (₹{d:,.2f}) and credits (₹{c:,.2f}) must be equal and more than zero.")
    with transaction.atomic():
        period_for(e.date)
        JournalEntry.objects.filter(pk=e.pk).update(status=JournalEntry.Status.POSTED, posted_at=timezone.now(),
                                                    posted_by=by, total=d)
        e.refresh_from_db()
    log_activity(by, "journal.posted", e, label=e.number, kind=e.kind, amount=str(d))
    return e


def reverse(e: JournalEntry, by, *, reason: str, on: date | None = None) -> JournalEntry:
    """Post the mirror image of a posted entry. The original stays as it was (SRS 5.9.9)."""
    if e.status != JournalEntry.Status.POSTED:
        raise ValidationError("Only posted entries can be reversed; delete a draft instead.")
    if e.reverses_id:
        raise ValidationError("This entry is itself a reversal.")
    if JournalEntry.objects.filter(reverses=e).exists():
        raise ValidationError("This entry has already been reversed.")
    if not (reason or "").strip():
        raise ValidationError({"reason": "Say why the entry is being reversed."})
    on = on or timezone.localdate()
    if on < e.date:
        on = e.date
    d = Draft(date=on, kind=EntryKind.REVERSAL, narration=f"Reversal of {e.number}: {reason}"[:500],
              department=e.department, business_unit=e.business_unit, reverses=e, reason=reason,
              source_label=e.source_label, source_link=e.source_link, source_type=e.source_type,
              source_id=e.source_id)
    for ln in e.lines.select_related("account", "department", "business_unit"):
        d.lines.append(Line(ln.account, debit=ln.credit, credit=ln.debit, department=ln.department,
                            business_unit=ln.business_unit,
                            party=(ln.party_type, ln.party_id, ln.party_name) if ln.party_type else (),
                            description=ln.description))
    r = post(d, by)
    log_activity(by, "journal.reversed", e, label=e.number, reversal=r.number, reason=reason)
    return r


# ------------------------------------------------------------------------------------------------ source postings
def _postings(source, purpose: str):
    st, sid = source_key(source)
    return JournalEntry.objects.filter(source_type=st, source_id=sid, reverses__isnull=True).filter(
        Q(source_purpose=purpose) | Q(source_purpose__startswith=f"{purpose}#"))


def is_live(e: JournalEntry | None) -> bool:
    return e is not None and not JournalEntry.objects.filter(reverses=e).exists()


def live_posting(source, purpose: str = "") -> JournalEntry | None:
    for e in _postings(source, purpose).order_by("-id"):
        if is_live(e):
            return e
    return None


def _next_purpose(source, purpose: str) -> str:
    n = _postings(source, purpose).count()
    return (purpose if n == 0 else f"{purpose}#{n + 1}")[:20]


def post_once(source, purpose: str, build, by) -> JournalEntry | None:
    """Post ``build()`` for this source unless a live posting exists. ``build`` returns a Draft or None.
    After a reversal the source can post again (under ``purpose#2`` …)."""
    existing = live_posting(source, purpose)
    if existing is not None:
        return existing
    d = build()
    if d is None:
        return None
    d.source, d.source_purpose = source, _next_purpose(source, purpose)
    return post(d, by)


def unpost(source, by, *, reason: str, purpose: str = "") -> JournalEntry | None:
    """Reverse the live posting of a source that was cancelled."""
    e = live_posting(source, purpose)
    return reverse(e, by, reason=reason) if e is not None else None


def repost(source, purpose: str, build, by, *, reason: str) -> JournalEntry | None:
    """Reverse the current posting (if any) and post the corrected figures."""
    e = live_posting(source, purpose)
    if e is not None:
        reverse(e, by, reason=reason)
    d = build()
    if d is None:
        return None
    d.source, d.source_purpose = source, _next_purpose(source, purpose)
    return post(d, by)


# ------------------------------------------------------------------------------------------------ GST helpers
def org_state() -> str:
    return Organisation.default().state_code or ""


def split_gst(taxable: Decimal, rate: Decimal, interstate: bool) -> tuple[Decimal, Decimal, Decimal]:
    """(cgst, sgst, igst) on a taxable value."""
    tax = money(taxable * Decimal(rate) / 100)
    if interstate:
        return ZERO, ZERO, tax
    half = money(tax / 2)
    return half, tax - half, ZERO


def inclusive_split(gross: Decimal, rate) -> tuple[Decimal, Decimal, Decimal]:
    """Split a GST-inclusive amount (intra-state): (taxable, cgst, sgst)."""
    rate = Decimal(str(rate or 0))
    if rate <= 0:
        return money(gross), ZERO, ZERO
    taxable = money(gross * 100 / (100 + rate))
    tax = money(gross) - taxable
    half = money(tax / 2)
    return taxable, half, tax - half


def source_gst_rate(module: str) -> Decimal:
    rates = {**defaults.SOURCE_GST, **(SystemSetting.get("finance.source_gst", {}) or {})}
    return Decimal(str(rates.get(module, 0)))


# ------------------------------------------------------------------------------------------------ balances
def balances(*, upto: date | None = None, since: date | None = None, department=None, business_unit=None,
             accounts=None) -> dict[int, tuple[Decimal, Decimal]]:
    """account id → (debits, credits) over posted lines."""
    qs = JournalLine.objects.filter(entry__status=JournalEntry.Status.POSTED)
    if upto:
        qs = qs.filter(entry__date__lte=upto)
    if since:
        qs = qs.filter(entry__date__gte=since)
    if department is not None:
        qs = qs.filter(department=department)
    if business_unit is not None:
        qs = qs.filter(business_unit=business_unit)
    if accounts is not None:
        qs = qs.filter(account__in=accounts)
    out = {}
    for row in qs.values("account_id").annotate(d=Sum("debit"), c=Sum("credit")):
        out[row["account_id"]] = (row["d"] or ZERO, row["c"] or ZERO)
    return out


def signed(acct: Account, d: Decimal, c: Decimal) -> Decimal:
    """Balance in the account's natural direction (assets/expenses debit-positive)."""
    return (d - c) if acct.type in DEBIT_NORMAL else (c - d)


def balance_of(acct: Account, upto: date | None = None) -> Decimal:
    d, c = balances(upto=upto, accounts=[acct]).get(acct.pk, (ZERO, ZERO))
    return signed(acct, d, c)


def party_filter(party_type: str, party_id: int) -> Q:
    return Q(party_type=party_type, party_id=party_id)
