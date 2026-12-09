"""Finance documents: invoices and notes, receipts, supplier bills, payment vouchers, manual journals, budgets."""

from datetime import date, timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.approvals import engine as approvals
from apps.approvals.models import Kind as ApprovalKind
from apps.core.models import SystemSetting
from apps.core.numbering import financial_year, next_code
from apps.core.services import log_activity
from apps.orgs.models import BusinessUnit, Department, Organisation

from . import ledger
from .ledger import ZERO, Draft, money
from .models import (Account, Bill, BillLine, Budget, EntryKind, Invoice, InvoiceLine, Item, JournalEntry,
                     JournalLine, Payment, PaymentAllocation, Receipt, ReceiptAllocation, Vendor)

I = Invoice.Status  # noqa: E741


def _fy(day: date) -> str:
    return financial_year(day, Organisation.default().fy_start_month or 4)


def _day(v, field, default=None) -> date | None:
    if v in (None, ""):
        return default
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        raise ValidationError({field: "Use YYYY-MM-DD."})


def _dec(v, field, *, allow_zero=True, default=None) -> Decimal:
    if v in (None, "") and default is not None:
        return default
    try:
        d = money(v)
    except Exception:
        raise ValidationError({field: "Enter a number."})
    if d < 0 or (d == 0 and not allow_zero):
        raise ValidationError({field: "Enter an amount above zero." if not allow_zero else "Can't be negative."})
    return d


def _pk(model, v, field, *, qs=None):
    if v in (None, ""):
        return None
    try:
        return (qs if qs is not None else model.objects).get(pk=int(v))
    except (ValueError, TypeError, model.DoesNotExist):
        raise ValidationError({field: "Not found."})


def placement(data, by):
    dept = _pk(Department, data.get("department_id"), "department_id") or by.department
    bu = _pk(BusinessUnit, data.get("business_unit_id"), "business_unit_id")
    if bu is not None and dept is not None and bu.department_id != dept.pk:
        raise ValidationError({"business_unit_id": "That unit belongs to another department."})
    return dept, bu


def party_of(doc) -> tuple:
    if getattr(doc, "client_id", None):
        return ("client", doc.client_id, doc.client.name)
    if getattr(doc, "contact_id", None):
        return ("contact", doc.contact_id, doc.contact.name)
    if getattr(doc, "vendor_id", None):
        return ("vendor", doc.vendor_id, doc.vendor.name)
    return ()


# =============================================================================================== invoices
def _due_days() -> int:
    return int(SystemSetting.get("finance.invoice_due_days", 15) or 15)


def save_invoice(inv: Invoice | None, data: dict, by) -> Invoice:
    """Create or update a draft invoice/note with its lines; GST and totals are computed here."""
    from apps.clients.models import Client
    from apps.crm.models import Contact

    if inv is not None and inv.status != I.DRAFT:
        raise ValidationError("Issued documents can't be edited. Raise a credit or debit note instead.")
    new = inv is None
    inv = inv or Invoice(owner=by, created_by=by)
    kind = data.get("kind", inv.kind or Invoice.Kind.INVOICE)
    if kind not in Invoice.Kind.values:
        raise ValidationError({"kind": "Unknown document type."})
    inv.kind = kind
    against = _pk(Invoice, data.get("against_id"), "against_id") if "against_id" in data else inv.against
    if kind != Invoice.Kind.INVOICE:
        if against is None or against.kind != Invoice.Kind.INVOICE or against.status in (I.DRAFT, I.CANCELLED):
            raise ValidationError({"against_id": "Choose the issued invoice this note adjusts."})
    else:
        against = None
    inv.against = against
    if "client_id" in data or "contact_id" in data or new:
        client = _pk(Client, data.get("client_id"), "client_id")
        contact = _pk(Contact, data.get("contact_id"), "contact_id", qs=Contact.all_objects
                      if hasattr(Contact, "all_objects") else None)
        if against is not None:
            client, contact = against.client, against.contact
        if not client and not contact:
            raise ValidationError({"client_id": "Choose the customer."})
        inv.client, inv.contact = client, (None if client else contact)
    c = inv.client or inv.contact
    inv.bill_to_name = (data.get("bill_to_name") or inv.bill_to_name or getattr(c, "name", ""))[:160]
    inv.bill_to_address = data.get("bill_to_address", inv.bill_to_address or getattr(c, "address", "") or "")
    inv.bill_to_gstin = (data.get("bill_to_gstin", inv.bill_to_gstin or getattr(inv.client, "gstin", "") or "")
                         or "").strip().upper()[:15]
    inv.bill_to_email = data.get("bill_to_email", inv.bill_to_email or getattr(inv.client, "contact_email", "")
                                 or getattr(inv.contact, "email", "") or "")
    if inv.bill_to_gstin and len(inv.bill_to_gstin) != 15:
        raise ValidationError({"bill_to_gstin": "A GSTIN has 15 characters."})
    default_pos = (inv.bill_to_gstin[:2] if inv.bill_to_gstin else getattr(inv.client, "state_code", "")) \
        or ledger.org_state()
    inv.place_of_supply = (data.get("place_of_supply") or inv.place_of_supply or default_pos or "")[:2]
    if against is not None:
        inv.place_of_supply = against.place_of_supply
    if not inv.place_of_supply:
        raise ValidationError({"place_of_supply": "Choose the place of supply (state)."})
    inv.date = _day(data.get("date"), "date", inv.date or timezone.localdate())
    inv.due_date = _day(data.get("due_date"), "due_date", inv.due_date or inv.date + timedelta(days=_due_days()))
    if inv.due_date < inv.date:
        raise ValidationError({"due_date": "The due date can't be before the invoice date."})
    inv.notes = data.get("notes", inv.notes or "")
    inv.terms = data.get("terms", inv.terms or "")
    if new or "department_id" in data:
        inv.department, inv.business_unit = placement(data, by) if against is None else \
            (against.department, against.business_unit)
    for f in ("source_type", "source_id", "source_label"):
        if f in data:
            setattr(inv, f, data[f])
    inv.updated_by = by
    lines = data.get("lines")
    if new and not lines:
        raise ValidationError({"lines": "Add at least one line."})
    with transaction.atomic():
        inv.save()
        if lines is not None:
            _set_lines(inv, lines)
        _totals(inv)
    log_activity(by, "invoice.created" if new else "invoice.updated", inv, label=inv.bill_to_name,
                 total=str(inv.total))
    return inv


def _set_lines(inv: Invoice, rows) -> None:
    if not isinstance(rows, list) or not rows:
        raise ValidationError({"lines": "Add at least one line."})
    if len(rows) > 100:
        raise ValidationError({"lines": "At most 100 lines."})
    interstate = inv.place_of_supply != ledger.org_state()
    default_income = ledger.income_account_for(inv.department, inv.business_unit)
    inv.lines.all().delete()
    out = []
    for n, r in enumerate(rows):
        item = _pk(Item, r.get("item_id"), f"lines[{n}].item_id")
        desc = (r.get("description") or (item.name if item else "")).strip()
        if not desc:
            raise ValidationError({"lines": f"Line {n + 1}: describe the item or service."})
        qty = _dec(r.get("quantity"), "quantity", default=Decimal("1"))
        rate = _dec(r.get("rate", item.unit_price if item else None), "rate")
        disc = _dec(r.get("discount"), "discount", default=ZERO)
        tax_rate = Decimal(str(r.get("tax_rate", item.tax_rate if item else 18)))
        if tax_rate not in (Decimal(0), Decimal(5), Decimal(12), Decimal(18), Decimal(28), Decimal("0.25"),
                            Decimal(3)):
            raise ValidationError({"lines": f"Line {n + 1}: {tax_rate}% isn't a GST rate."})
        taxable = money(qty * rate - disc)
        if taxable <= 0:
            raise ValidationError({"lines": f"Line {n + 1}: the amount must be above zero."})
        cgst, sgst, igst = ledger.split_gst(taxable, tax_rate, interstate)
        acct = _pk(Account, r.get("income_account_id"), "income_account_id") or (
            item.income_account if item and item.income_account_id else default_income)
        if acct.type != "INCOME":
            raise ValidationError({"lines": f"Line {n + 1}: choose an income account."})
        out.append(InvoiceLine(invoice=inv, item=item, description=desc[:255],
                               hsn_sac=(r.get("hsn_sac") or (item.hsn_sac if item else ""))[:8], quantity=qty,
                               rate=rate, discount=disc, taxable_value=taxable, tax_rate=tax_rate, cgst=cgst,
                               sgst=sgst, igst=igst, amount=taxable + cgst + sgst + igst, income_account=acct,
                               position=n))
    InvoiceLine.objects.bulk_create(out)


def _totals(inv: Invoice) -> None:
    lines = list(inv.lines.all())
    inv.subtotal = sum((money(ln.quantity * ln.rate) for ln in lines), ZERO)
    inv.discount = sum((ln.discount for ln in lines), ZERO)
    inv.taxable_value = sum((ln.taxable_value for ln in lines), ZERO)
    inv.cgst = sum((ln.cgst for ln in lines), ZERO)
    inv.sgst = sum((ln.sgst for ln in lines), ZERO)
    inv.igst = sum((ln.igst for ln in lines), ZERO)
    exact = inv.taxable_value + inv.cgst + inv.sgst + inv.igst
    inv.total = exact.quantize(Decimal("1"))
    inv.round_off = inv.total - exact
    Invoice.objects.filter(pk=inv.pk).update(subtotal=inv.subtotal, discount=inv.discount,
                                             taxable_value=inv.taxable_value, cgst=inv.cgst, sgst=inv.sgst,
                                             igst=inv.igst, total=inv.total, round_off=inv.round_off)


PREFIX = {Invoice.Kind.INVOICE: "INV", Invoice.Kind.CREDIT_NOTE: "CN", Invoice.Kind.DEBIT_NOTE: "DN"}


def issue_invoice(inv: Invoice, by) -> Invoice:
    if inv.status != I.DRAFT:
        raise ValidationError("Only a draft can be issued.")
    if not inv.lines.exists() or inv.total <= 0:
        raise ValidationError("Add lines before issuing.")
    if inv.kind == Invoice.Kind.CREDIT_NOTE and inv.against and inv.total > inv.against.total:
        raise ValidationError({"lines": "A credit note can't exceed the invoice it adjusts."})
    ledger.check_open(inv.date)
    with transaction.atomic():
        inv = Invoice.objects.select_for_update().get(pk=inv.pk)
        fy = _fy(inv.date)
        prefix = PREFIX[inv.kind]
        inv.number = next_code(f"{prefix.lower()}:{fy}", f"{prefix}/{fy}/", 5)
        inv.status, inv.issued_at, inv.updated_by = I.ISSUED, timezone.now(), by
        inv.save()
        inv.journal = _post_invoice(inv, by)
        Invoice.objects.filter(pk=inv.pk).update(journal=inv.journal)
        if inv.kind == Invoice.Kind.CREDIT_NOTE and inv.against_id:
            target = Invoice.objects.select_for_update().get(pk=inv.against_id)
            applied = min(inv.total, target.balance)
            if applied > 0:
                _apply(target, applied)
                _apply(inv, applied)
    log_activity(by, "invoice.issued", inv, label=inv.number, total=str(inv.total))
    return inv


def _post_invoice(inv: Invoice, by) -> JournalEntry:
    sign = -1 if inv.kind == Invoice.Kind.CREDIT_NOTE else 1
    d = Draft(date=inv.date, kind={Invoice.Kind.INVOICE: EntryKind.INVOICE, Invoice.Kind.CREDIT_NOTE:
                                   EntryKind.CREDIT_NOTE, Invoice.Kind.DEBIT_NOTE: EntryKind.DEBIT_NOTE}[inv.kind],
              narration=f"{inv.get_kind_display()} {inv.number} · {inv.bill_to_name}", department=inv.department,
              business_unit=inv.business_unit, source=inv, source_purpose="issue", source_label=inv.number,
              source_link=f"/finance/invoices/{inv.pk}")
    party = party_of(inv)
    d.dr(ledger.account("ar"), sign * inv.total, party=party, description=inv.number)
    for ln in inv.lines.select_related("income_account"):
        d.cr(ln.income_account, sign * ln.taxable_value, description=ln.description)
    d.cr(ledger.account("cgst_out"), sign * inv.cgst)
    d.cr(ledger.account("sgst_out"), sign * inv.sgst)
    d.cr(ledger.account("igst_out"), sign * inv.igst)
    d.cr(ledger.account("round_off"), sign * inv.round_off)
    return ledger.post(d, by)


def _apply(inv: Invoice, amount: Decimal) -> None:
    inv.paid_amount = money(inv.paid_amount + amount)
    inv.status = I.PAID if inv.paid_amount >= inv.total else I.PARTIAL if inv.paid_amount > 0 else I.ISSUED
    Invoice.objects.filter(pk=inv.pk).update(paid_amount=inv.paid_amount, status=inv.status)


def cancel_invoice(inv: Invoice, by, reason: str) -> Invoice:
    if not (reason or "").strip():
        raise ValidationError({"reason": "Say why it's being cancelled."})
    if inv.status == I.DRAFT:
        raise ValidationError("Delete the draft instead.")
    if inv.status == I.CANCELLED:
        raise ValidationError("Already cancelled.")
    if inv.kind == Invoice.Kind.INVOICE and (inv.allocations.exists() or inv.adjustments.exclude(status=I.CANCELLED).exists()):
        raise ValidationError("Payments or notes are recorded against this invoice. Raise a credit note instead.")
    if inv.kind == Invoice.Kind.CREDIT_NOTE and PaymentAllocation.objects.filter(invoice=inv).exists():
        raise ValidationError("This credit note has been refunded.")
    with transaction.atomic():
        ledger.reverse(inv.journal, by, reason=f"{inv.number} cancelled: {reason}")
        if inv.kind == Invoice.Kind.CREDIT_NOTE and inv.against_id and inv.paid_amount:
            target = Invoice.objects.select_for_update().get(pk=inv.against_id)
            _apply(target, -inv.paid_amount)
        Invoice.objects.filter(pk=inv.pk).update(status=I.CANCELLED, cancelled_reason=reason[:300], updated_by=by)
    inv.refresh_from_db()
    log_activity(by, "invoice.cancelled", inv, label=inv.number, reason=reason)
    return inv


def invoice_from_project_payment(pay, by) -> Invoice:
    """Raise a draft tax invoice for a project payment milestone (amounts in the schedule are before GST)."""
    existing = Invoice.objects.filter(source_type="projects.projectpayment", source_id=pay.pk).exclude(
        status=I.CANCELLED).first()
    if existing:
        raise ValidationError(f"Invoice {existing.number or 'draft'} already exists for this payment.")
    p = pay.project
    rate = ledger.source_gst_rate("projects")
    return save_invoice(None, {
        "client_id": p.client_id, "department_id": p.department_id, "business_unit_id": p.business_unit_id,
        "due_date": pay.due_date.isoformat() if pay.due_date and pay.due_date >= timezone.localdate() else None,
        "source_type": "projects.projectpayment", "source_id": pay.pk, "source_label": f"{p.name} · {pay.label}",
        "lines": [{"description": f"{p.name}: {pay.label}", "hsn_sac": "998314", "rate": str(pay.amount),
                   "tax_rate": str(rate), "income_account_id": ledger.income_account_for(p.department,
                                                                                         p.business_unit).pk}],
    }, by)


# =============================================================================================== receipts
def record_receipt(data: dict, by, *, source=None, number: str | None = None, sync_sources=True) -> Receipt:
    from apps.clients.models import Client
    from apps.crm.models import Contact

    amount = _dec(data.get("amount"), "amount", allow_zero=False)
    tds = _dec(data.get("tds_deducted"), "tds_deducted", default=ZERO)
    day = _day(data.get("date"), "date", timezone.localdate())
    if day > timezone.localdate():
        raise ValidationError({"date": "Can't be in the future."})
    mode = data.get("mode") or Receipt.Mode.BANK
    if mode not in Receipt.Mode.values:
        raise ValidationError({"mode": "Unknown payment mode."})
    deposit = _pk(Account, data.get("deposit_to_id"), "deposit_to_id") or ledger.money_account(mode)
    if not deposit.is_money:
        raise ValidationError({"deposit_to_id": "Choose a bank or cash account."})
    client = _pk(Client, data.get("client_id"), "client_id")
    contact = _pk(Contact, data.get("contact_id"), "contact_id")
    allocs = data.get("allocations") or []
    invoices = []
    for n, a in enumerate(allocs):
        inv = _pk(Invoice, a.get("invoice_id"), f"allocations[{n}]")
        amt = _dec(a.get("amount"), f"allocations[{n}].amount", allow_zero=False)
        invoices.append((inv, amt))
        if inv.kind == Invoice.Kind.CREDIT_NOTE or inv.status not in Invoice.OPEN:
            raise ValidationError({"allocations": f"{inv.number or 'That invoice'} isn't open for payment."})
        client = client or inv.client
        contact = contact or inv.contact
        if (inv.client_id and client and inv.client_id != client.pk) or (inv.contact_id and contact and
                                                                          inv.contact_id != contact.pk):
            raise ValidationError({"allocations": f"{inv.number} belongs to another customer."})
    if not client and not contact:
        raise ValidationError({"client_id": "Choose who paid."})
    allocated = sum((a for _, a in invoices), ZERO)
    if allocated > amount + tds:
        raise ValidationError({"allocations": "You've allocated more than was received."})
    dept, bu = (invoices[0][0].department, invoices[0][0].business_unit) if invoices else placement(data, by)
    fy = _fy(day)
    with transaction.atomic():
        for inv, amt in invoices:
            inv = Invoice.objects.select_for_update().get(pk=inv.pk)
            if amt > inv.balance:
                raise ValidationError({"allocations": f"{inv.number} has only ₹{inv.balance:,.2f} outstanding."})
        r = Receipt.objects.create(
            number=number or next_code(f"rct:{fy}", f"RCT/{fy}/", 5), date=day, client=client,
            contact=None if client else contact, party_name=(client or contact).name, amount=amount,
            tds_deducted=tds, mode=mode, deposit_to=deposit, reference=(data.get("reference") or "")[:80],
            notes=(data.get("notes") or "")[:300], department=dept, business_unit=bu, owner=by, created_by=by,
            updated_by=by, gateway_payment_id=(data.get("gateway_payment_id") or "")[:60])
        for inv, amt in invoices:
            ReceiptAllocation.objects.create(receipt=r, invoice=inv, amount=amt)
            _apply(Invoice.objects.get(pk=inv.pk), amt)
        party = party_of(r)
        d = Draft(date=day, kind=EntryKind.RECEIPT, narration=f"Receipt {r.number} from {r.party_name}",
                  department=dept, business_unit=bu, source=source or r, source_purpose="receipt",
                  source_label=r.number, source_link=f"/finance/receipts/{r.pk}")
        d.dr(deposit, amount, party=party, description=r.reference)
        d.dr(ledger.account("tds_receivable"), tds, party=party)
        d.cr(ledger.account("ar"), allocated, party=party)
        d.cr(ledger.account("customer_advances"), amount + tds - allocated, party=party)
        r.journal = ledger.post(d, by)
        Receipt.objects.filter(pk=r.pk).update(journal=r.journal)
    log_activity(by, "receipt.recorded", r, label=r.number, amount=str(amount))
    if sync_sources:
        _sync_sources(invoices, by)
    return r


def _sync_sources(invoices, by) -> None:
    """Payments on an invoice raised for a project payment count towards the project's schedule (pre-GST)."""
    from apps.projects.models import ProjectPayment

    for inv, amt in invoices:
        if inv.source_type == "projects.projectpayment" and inv.source_id and inv.total:
            pay = ProjectPayment.objects.filter(pk=inv.source_id).first()
            if pay is None:
                continue
            share = money(amt * inv.taxable_value / inv.total)
            from apps.projects.billing import refresh_status

            pay.received_amount = min(pay.amount, money(pay.received_amount + share))
            refresh_status(pay)
            pay.save(update_fields=["received_amount", "status", "updated_at"])


def cancel_receipt(r: Receipt, by, reason: str) -> Receipt:
    if r.is_cancelled:
        raise ValidationError("Already cancelled.")
    if not (reason or "").strip():
        raise ValidationError({"reason": "Say why (e.g. cheque bounced)."})
    with transaction.atomic():
        ledger.reverse(r.journal, by, reason=f"Receipt {r.number} cancelled: {reason}")
        for a in r.allocations.select_related("invoice"):
            _apply(Invoice.objects.select_for_update().get(pk=a.invoice_id), -a.amount)
        Receipt.objects.filter(pk=r.pk).update(is_cancelled=True, notes=f"Cancelled: {reason}"[:300])
    r.refresh_from_db()
    log_activity(by, "receipt.cancelled", r, label=r.number, reason=reason)
    return r


# =============================================================================================== bills
def save_bill(bill: Bill | None, data: dict, by) -> Bill:
    if bill is not None and bill.status not in (Bill.Status.DRAFT, Bill.Status.REJECTED):
        raise ValidationError("Only draft or rejected bills can be edited.")
    new = bill is None
    vendor = _pk(Vendor, data.get("vendor_id"), "vendor_id") if "vendor_id" in data or new else bill.vendor
    if vendor is None:
        raise ValidationError({"vendor_id": "Choose the supplier."})
    bill = bill or Bill(owner=by, created_by=by, number=next_code(
        f"bill:{_fy(timezone.localdate())}", f"BILL/{_fy(timezone.localdate())}/", 5))
    bill.vendor = vendor
    bill.vendor_ref = (data.get("vendor_ref", bill.vendor_ref) or "")[:40]
    bill.date = _day(data.get("date"), "date", bill.date or timezone.localdate())
    bill.due_date = _day(data.get("due_date"), "due_date", bill.due_date or bill.date + timedelta(days=30))
    bill.place_of_supply = (data.get("place_of_supply") or vendor.state_code or ledger.org_state())[:2]
    bill.tds_section = (data.get("tds_section", bill.tds_section if not new else vendor.tds_section) or "")[:8]
    bill.tds_rate = _dec(data.get("tds_rate", bill.tds_rate if not new else vendor.tds_rate), "tds_rate",
                         default=ZERO)
    bill.notes = data.get("notes", bill.notes or "")
    if new or "department_id" in data:
        bill.department, bill.business_unit = placement(data, by)
    bill.status, bill.updated_by = Bill.Status.DRAFT, by
    rows = data.get("lines")
    if new and not rows:
        raise ValidationError({"lines": "Add at least one line."})
    with transaction.atomic():
        bill.save()
        if rows is not None:
            bill.lines.all().delete()
            for n, r in enumerate(rows):
                acct = _pk(Account, r.get("account_id"), f"lines[{n}].account_id") or vendor.expense_account
                if acct is None or acct.type not in ("EXPENSE", "ASSET"):
                    raise ValidationError({"lines": f"Line {n + 1}: choose an expense or asset account."})
                amt = _dec(r.get("amount"), "amount", allow_zero=False)
                BillLine.objects.create(bill=bill, description=(r.get("description") or acct.name)[:255],
                                        hsn_sac=(r.get("hsn_sac") or "")[:8], account=acct, amount=amt,
                                        tax_rate=Decimal(str(r.get("tax_rate") or 0)),
                                        itc_eligible=bool(r.get("itc_eligible", True)), position=n)
        _bill_totals(bill)
    log_activity(by, "bill.saved", bill, label=bill.number, total=str(bill.total))
    return bill


def _bill_totals(bill: Bill) -> None:
    interstate = bill.place_of_supply != ledger.org_state()
    t = c = s = i = ZERO
    for ln in bill.lines.all():
        cg, sg, ig = ledger.split_gst(ln.amount, ln.tax_rate, interstate)
        t, c, s, i = t + ln.amount, c + cg, s + sg, i + ig
    bill.taxable_value, bill.cgst, bill.sgst, bill.igst = t, c, s, i
    bill.total = t + c + s + i
    bill.tds_amount = money(t * bill.tds_rate / 100)
    bill.payable = bill.total - bill.tds_amount
    Bill.objects.filter(pk=bill.pk).update(taxable_value=t, cgst=c, sgst=s, igst=i, total=bill.total,
                                           tds_amount=bill.tds_amount, payable=bill.payable)


def submit_bill(bill: Bill, by) -> Bill:
    if bill.status not in (Bill.Status.DRAFT, Bill.Status.REJECTED):
        raise ValidationError("This bill was already submitted.")
    if not bill.lines.exists():
        raise ValidationError("Add lines first.")
    ledger.check_open(bill.date)
    Bill.objects.filter(pk=bill.pk).update(status=Bill.Status.PENDING)
    req = approvals.submit(ApprovalKind.PURCHASE, requester=by, title=f"Bill {bill.number} · {bill.vendor.name}",
                           subject=bill, amount=bill.total, department=bill.department,
                           business_unit=bill.business_unit, subject_label=bill.number,
                           subject_link=f"/finance/bills/{bill.pk}", description=bill.notes[:500])
    Bill.objects.filter(pk=bill.pk).update(approval=req)
    bill.refresh_from_db()
    return bill


def bill_approved(req, bill: Bill, actor) -> None:
    if bill is None or bill.status != Bill.Status.PENDING:
        return
    with transaction.atomic():
        d = Draft(date=bill.date, kind=EntryKind.BILL, narration=f"Bill {bill.number} · {bill.vendor.name}"
                  + (f" ({bill.vendor_ref})" if bill.vendor_ref else ""), department=bill.department,
                  business_unit=bill.business_unit, source=bill, source_purpose="bill", source_label=bill.number,
                  source_link=f"/finance/bills/{bill.pk}")
        interstate = bill.place_of_supply != ledger.org_state()
        party = party_of(bill)
        for ln in bill.lines.select_related("account"):
            cg, sg, ig = ledger.split_gst(ln.amount, ln.tax_rate, interstate)
            if ln.itc_eligible:
                d.dr(ln.account, ln.amount, description=ln.description)
                d.dr(ledger.account("cgst_in"), cg)
                d.dr(ledger.account("sgst_in"), sg)
                d.dr(ledger.account("igst_in"), ig)
            else:
                d.dr(ln.account, ln.amount + cg + sg + ig, description=ln.description)
        d.cr(ledger.account("ap"), bill.payable, party=party)
        d.cr(ledger.account("tds_payable"), bill.tds_amount, party=party,
             description=f"TDS u/s {bill.tds_section}" if bill.tds_section else "")
        e = ledger.post(d, actor)
        Bill.objects.filter(pk=bill.pk).update(status=Bill.Status.APPROVED, journal=e)
    log_activity(actor, "bill.approved", bill, label=bill.number)


def bill_rejected(req, bill: Bill, actor) -> None:
    if bill is not None and bill.status == Bill.Status.PENDING:
        Bill.objects.filter(pk=bill.pk).update(status=Bill.Status.REJECTED)


def cancel_bill(bill: Bill, by, reason: str) -> Bill:
    if not (reason or "").strip():
        raise ValidationError({"reason": "Say why."})
    if bill.allocations.exists():
        raise ValidationError("Payments are recorded against this bill.")
    if bill.status == Bill.Status.CANCELLED:
        raise ValidationError("Already cancelled.")
    with transaction.atomic():
        if bill.journal_id:
            ledger.reverse(bill.journal, by, reason=f"Bill {bill.number} cancelled: {reason}")
        Bill.objects.filter(pk=bill.pk).update(status=Bill.Status.CANCELLED, notes=f"{bill.notes}\nCancelled: {reason}")
    bill.refresh_from_db()
    log_activity(by, "bill.cancelled", bill, label=bill.number, reason=reason)
    return bill


# =============================================================================================== payments
def _expense_threshold() -> Decimal:
    return Decimal(str(SystemSetting.get("finance.expense_approval_above", 5000) or 5000))


def record_payment(data: dict, by) -> Payment:
    from apps.clients.models import Client
    from apps.crm.models import Contact

    kind = data.get("kind") or Payment.Kind.VENDOR
    if kind not in Payment.Kind.values:
        raise ValidationError({"kind": "Unknown payment type."})
    amount = _dec(data.get("amount"), "amount", allow_zero=False)
    day = _day(data.get("date"), "date", timezone.localdate())
    if day > timezone.localdate():
        raise ValidationError({"date": "Can't be in the future."})
    mode = data.get("mode") or Receipt.Mode.BANK
    pay_from = _pk(Account, data.get("pay_from_id"), "pay_from_id") or ledger.money_account(mode)
    if not pay_from.is_money:
        raise ValidationError({"pay_from_id": "Choose a bank or cash account."})
    ledger.check_open(day)
    vendor = _pk(Vendor, data.get("vendor_id"), "vendor_id")
    client = _pk(Client, data.get("client_id"), "client_id")
    contact = _pk(Contact, data.get("contact_id"), "contact_id")
    expense = _pk(Account, data.get("expense_account_id"), "expense_account_id")
    allocs = []
    if kind == Payment.Kind.VENDOR:
        if vendor is None:
            raise ValidationError({"vendor_id": "Choose the supplier."})
        for n, a in enumerate(data.get("allocations") or []):
            bill = _pk(Bill, a.get("bill_id"), f"allocations[{n}]")
            amt = _dec(a.get("amount"), "amount", allow_zero=False)
            if bill.vendor_id != vendor.pk or bill.status not in Bill.OPEN:
                raise ValidationError({"allocations": f"{bill.number} isn't an open bill from this supplier."})
            allocs.append((bill, amt))
        if sum((a for _, a in allocs), ZERO) > amount:
            raise ValidationError({"allocations": "You've allocated more than you're paying."})
        payee = vendor.name
    elif kind == Payment.Kind.EXPENSE:
        if expense is None or expense.type not in ("EXPENSE", "ASSET"):
            raise ValidationError({"expense_account_id": "Choose what the money was spent on."})
        payee = (data.get("payee") or (vendor.name if vendor else "")).strip()
        if not payee:
            raise ValidationError({"payee": "Who was paid?"})
    elif kind == Payment.Kind.REFUND:
        note = _pk(Invoice, data.get("credit_note_id"), "credit_note_id")
        if note is not None:
            if note.kind != Invoice.Kind.CREDIT_NOTE or note.status == I.CANCELLED:
                raise ValidationError({"credit_note_id": "Choose an issued credit note."})
            unapplied = note.total - note.paid_amount
            if amount > unapplied:
                raise ValidationError({"amount": f"Only ₹{unapplied:,.2f} of this credit note is unapplied."})
            client, contact = note.client, note.contact
            allocs.append((note, amount))
        if not client and not contact:
            raise ValidationError({"client_id": "Choose who is being refunded."})
        payee = (client or contact).name
    else:  # TRANSFER
        if expense is None or not expense.is_money or expense.pk == pay_from.pk:
            raise ValidationError({"expense_account_id": "Choose the bank or cash account receiving the money."})
        payee = expense.name
    dept, bu = placement(data, by)
    fy = _fy(day)
    needs_approval = kind == Payment.Kind.EXPENSE and amount > _expense_threshold()
    with transaction.atomic():
        p = Payment.objects.create(
            number=next_code(f"pv:{fy}", f"PV/{fy}/", 5), kind=kind, date=day, vendor=vendor,
            client=client, contact=None if client else contact, payee=payee[:160], amount=amount,
            pay_from=pay_from, expense_account=expense, mode=mode, reference=(data.get("reference") or "")[:80],
            notes=(data.get("notes") or "")[:300], department=dept, business_unit=bu, owner=by, created_by=by,
            updated_by=by, status=Payment.Status.PENDING if needs_approval else Payment.Status.POSTED)
        for target, amt in allocs:
            if isinstance(target, Bill):
                b = Bill.objects.select_for_update().get(pk=target.pk)
                if amt > b.balance:
                    raise ValidationError({"allocations": f"{b.number} has only ₹{b.balance:,.2f} to pay."})
                PaymentAllocation.objects.create(payment=p, bill=b, amount=amt)
            else:
                PaymentAllocation.objects.create(payment=p, invoice=target, amount=amt)
        if needs_approval:
            req = approvals.submit(ApprovalKind.EXPENSE, requester=by, title=f"Expense {p.number} · {payee}",
                                   subject=p, amount=amount, department=dept, business_unit=bu,
                                   subject_label=p.number, subject_link=f"/finance/payments/{p.pk}",
                                   description=p.notes)
            Payment.objects.filter(pk=p.pk).update(approval=req)
        else:
            _post_payment(p, by)
    p.refresh_from_db()
    log_activity(by, "payment.recorded", p, label=p.number, amount=str(amount), kind=kind)
    return p


def _post_payment(p: Payment, by) -> None:
    party = party_of(p)
    d = Draft(date=p.date, kind=EntryKind.REFUND if p.kind == Payment.Kind.REFUND else
              EntryKind.TRANSFER if p.kind == Payment.Kind.TRANSFER else
              EntryKind.EXPENSE if p.kind == Payment.Kind.EXPENSE else EntryKind.PAYMENT,
              narration=f"{p.get_kind_display()} {p.number} · {p.payee}", department=p.department,
              business_unit=p.business_unit, source=p, source_purpose="payment", source_label=p.number,
              source_link=f"/finance/payments/{p.pk}")
    if p.kind == Payment.Kind.VENDOR:
        allocated = sum((a.amount for a in p.allocations.all()), ZERO)
        d.dr(ledger.account("ap"), allocated, party=party)
        d.dr(ledger.account("supplier_advances"), p.amount - allocated, party=party)
    elif p.kind == Payment.Kind.EXPENSE:
        d.dr(p.expense_account, p.amount, party=party, description=p.notes)
    elif p.kind == Payment.Kind.REFUND:
        refunded = sum((a.amount for a in p.allocations.all()), ZERO)
        d.dr(ledger.account("ar"), refunded, party=party, description="Credit note refunded")
        d.dr(ledger.account("customer_advances"), p.amount - refunded, party=party)
    else:
        d.dr(p.expense_account, p.amount)
    d.cr(p.pay_from, p.amount, party=party, description=p.reference)
    e = ledger.post(d, by)
    Payment.objects.filter(pk=p.pk).update(journal=e, status=Payment.Status.POSTED)
    for a in p.allocations.select_related("bill", "invoice"):
        if a.bill_id:
            b = Bill.objects.select_for_update().get(pk=a.bill_id)
            b.paid_amount = money(b.paid_amount + a.amount)
            status = Bill.Status.PAID if b.paid_amount >= b.payable else Bill.Status.PARTIAL
            Bill.objects.filter(pk=b.pk).update(paid_amount=b.paid_amount, status=status)
        elif a.invoice_id:
            _apply(Invoice.objects.select_for_update().get(pk=a.invoice_id), a.amount)


def payment_approved(req, p: Payment, actor) -> None:
    if p is not None and p.status == Payment.Status.PENDING:
        with transaction.atomic():
            _post_payment(p, actor)


def payment_rejected(req, p: Payment, actor) -> None:
    if p is not None and p.status == Payment.Status.PENDING:
        Payment.objects.filter(pk=p.pk).update(status=Payment.Status.REJECTED)


def cancel_payment(p: Payment, by, reason: str) -> Payment:
    if not (reason or "").strip():
        raise ValidationError({"reason": "Say why."})
    if p.status != Payment.Status.POSTED:
        raise ValidationError("Only a recorded payment can be cancelled.")
    with transaction.atomic():
        ledger.reverse(p.journal, by, reason=f"{p.number} cancelled: {reason}")
        for a in p.allocations.all():
            if a.bill_id:
                b = Bill.objects.select_for_update().get(pk=a.bill_id)
                b.paid_amount = money(b.paid_amount - a.amount)
                status = Bill.Status.PARTIAL if b.paid_amount > 0 else Bill.Status.APPROVED
                Bill.objects.filter(pk=b.pk).update(paid_amount=b.paid_amount, status=status)
            elif a.invoice_id:
                _apply(Invoice.objects.select_for_update().get(pk=a.invoice_id), -a.amount)
        Payment.objects.filter(pk=p.pk).update(status=Payment.Status.CANCELLED, notes=f"Cancelled: {reason}"[:300])
    p.refresh_from_db()
    log_activity(by, "payment.cancelled", p, label=p.number, reason=reason)
    return p


# =============================================================================================== manual journals
def save_journal(e: JournalEntry | None, data: dict, by) -> JournalEntry:
    if e is not None and e.status != JournalEntry.Status.DRAFT:
        raise ValidationError("Posted entries can't be changed. Reverse it or post an adjustment.")
    rows = data.get("lines")
    if not isinstance(rows, list) or len(rows) < 2:
        raise ValidationError({"lines": "A journal needs at least two lines."})
    day = _day(data.get("date"), "date", timezone.localdate())
    kind = data.get("kind") or EntryKind.JOURNAL
    if kind not in (EntryKind.JOURNAL, EntryKind.ADJUSTMENT, EntryKind.OPENING, EntryKind.TRANSFER):
        raise ValidationError({"kind": "Choose journal, adjustment, opening balance or transfer."})
    narration = (data.get("narration") or "").strip()
    if not narration:
        raise ValidationError({"narration": "Explain the entry."})
    dept, bu = placement(data, by)
    with transaction.atomic():
        if e is None:
            e = JournalEntry(number=ledger.number_for(day), owner=by, created_by=by)
        e.date, e.kind, e.narration, e.department, e.business_unit, e.updated_by = day, kind, narration[:500], \
            dept, bu, by
        e.save()
        e.lines.all().delete()
        total = ZERO
        for n, r in enumerate(rows):
            acct = _pk(Account, r.get("account_id"), f"lines[{n}].account_id")
            if acct is None:
                raise ValidationError({"lines": f"Line {n + 1}: choose an account."})
            dr = _dec(r.get("debit"), "debit", default=ZERO)
            cr = _dec(r.get("credit"), "credit", default=ZERO)
            if (dr > 0) == (cr > 0):
                raise ValidationError({"lines": f"Line {n + 1}: enter either a debit or a credit."})
            ldept = _pk(Department, r.get("department_id"), "department_id") or dept
            JournalLine.objects.create(entry=e, account=acct, debit=dr, credit=cr, department=ldept,
                                       business_unit=bu if ldept == dept else None,
                                       description=(r.get("description") or "")[:255])
            total += dr
        JournalEntry.objects.filter(pk=e.pk).update(total=total)
    log_activity(by, "journal.saved", e, label=e.number)
    return e


def submit_journal(e: JournalEntry, by) -> JournalEntry:
    """Accountants without approval rights send adjustments to the finance head (SRS §9 financial adjustments)."""
    if e.status != JournalEntry.Status.DRAFT:
        raise ValidationError("Only a draft can be submitted.")
    agg_ok = sum((ln.debit for ln in e.lines.all()), ZERO) == sum((ln.credit for ln in e.lines.all()), ZERO)
    if not agg_ok:
        raise ValidationError("Debits and credits must be equal.")
    req = approvals.submit(ApprovalKind.FINANCIAL_ADJUSTMENT, requester=by, title=f"Journal {e.number}",
                           subject=e, amount=e.total, department=e.department, subject_label=e.number,
                           subject_link=f"/finance/journals/{e.pk}", description=e.narration)
    JournalEntry.objects.filter(pk=e.pk).update(approval=req)
    e.refresh_from_db()
    return e


def journal_approved(req, e: JournalEntry, actor) -> None:
    if e is not None and e.status == JournalEntry.Status.DRAFT:
        ledger.post_draft_entry(e, actor)


# =============================================================================================== budgets
def save_budget(b: Budget | None, data: dict, by) -> Budget:
    acct = _pk(Account, data.get("account_id"), "account_id") if "account_id" in data or b is None else b.account
    if acct is None or acct.type not in ("INCOME", "EXPENSE"):
        raise ValidationError({"account_id": "Budgets are set on income or expense accounts."})
    fy = (data.get("financial_year") or (b.financial_year if b else _fy(timezone.localdate())))[:7]
    months = data.get("months")
    if months is None and "amount" in data:
        total = _dec(data.get("amount"), "amount")
        base = money(total / 12)
        months = [str(base)] * 11 + [str(total - base * 11)]
    if months is None and b is not None:
        months = b.months
    if not isinstance(months, list) or len(months) != 12:
        raise ValidationError({"months": "Give twelve monthly amounts, April to March."})
    vals = [_dec(m, "months") for m in months]
    dept, bu = placement(data, by) if (b is None or "department_id" in data) else (b.department, b.business_unit)
    b = b or Budget(owner=by, created_by=by)
    b.financial_year, b.account, b.months, b.amount = fy, acct, [str(v) for v in vals], sum(vals, ZERO)
    b.department, b.business_unit, b.notes, b.updated_by = dept, bu, (data.get("notes") or "")[:255], by
    dup = Budget.objects.filter(financial_year=fy, account=acct, department=dept, business_unit=bu)
    if b.pk:
        dup = dup.exclude(pk=b.pk)
    if dup.exists():
        raise ValidationError({"account_id": "There's already a budget for this account and department."})
    b.save()
    log_activity(by, "budget.saved", b, label=f"{acct.name} {fy}", amount=str(b.amount))
    return b


def require_approver(acc) -> None:
    if not acc.has("finance.approve"):
        raise PermissionDenied("Only finance approvers can do this.")
