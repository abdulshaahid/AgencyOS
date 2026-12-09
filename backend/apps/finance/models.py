"""Finance and accounts (SRS §5 Module 9, §6.2.11, Part C GST/TDS/period close).

A double-entry general ledger: the chart of accounts, journal entries whose lines must balance, and the business
documents that post to it — customer invoices and credit/debit notes (GST), receipts, supplier bills (input GST,
TDS), payment vouchers, refunds and petty cash. Every line carries its department and business unit, and every entry
its source record.

**Posted entries are immutable.** A database trigger (migration 0002) refuses to change or delete a posted entry or
its lines and refuses to post an entry whose debits and credits differ, so the trial balance always balances.
Corrections are reversal or adjustment entries.
"""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.base import OrgOwnedModel, TimeStampedModel, default_organisation_id
from apps.core.crypto import EncryptedTextField
from apps.rbac.scoping import ScopeSpec

ZERO = Decimal("0.00")


def _spec(owners=None) -> ScopeSpec:
    return ScopeSpec(module="finance", owners=owners or {"*": ("owner",)}, department="department",
                     business_unit="business_unit", organisation="organisation")


# --------------------------------------------------------------------------------------------- chart of accounts
class AccountType(models.TextChoices):
    ASSET = "ASSET", "Asset"
    LIABILITY = "LIABILITY", "Liability"
    EQUITY = "EQUITY", "Equity"
    INCOME = "INCOME", "Income"
    EXPENSE = "EXPENSE", "Expense"


DEBIT_NORMAL = {AccountType.ASSET, AccountType.EXPENSE}


class Account(TimeStampedModel):
    """A ledger account. Bank, cash and petty-cash accounts are ledger accounts with ``kind`` set."""

    class Kind(models.TextChoices):
        GENERAL = "GENERAL", "General"
        BANK = "BANK", "Bank account"
        CASH = "CASH", "Cash"
        PETTY_CASH = "PETTY_CASH", "Petty cash"
        RECEIVABLE = "RECEIVABLE", "Receivables"
        PAYABLE = "PAYABLE", "Payables"
        TAX = "TAX", "Tax"

    organisation = models.ForeignKey("orgs.Organisation", on_delete=models.PROTECT, related_name="+",
                                      default=default_organisation_id)
    code = models.CharField(max_length=10)
    name = models.CharField(max_length=120)
    type = models.CharField(max_length=9, choices=AccountType.choices)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.GENERAL)
    group = models.CharField(max_length=60, blank=True, help_text="Reporting group, e.g. Current assets, Direct income")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")
    system_key = models.CharField(max_length=40, blank=True, help_text="Used by automatic postings; can't be deleted")
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+", help_text="Default department for lines on this account")
    description = models.CharField(max_length=255, blank=True)
    # Bank and cash accounts
    bank_name = models.CharField(max_length=120, blank=True)
    account_number = EncryptedTextField(blank=True)
    account_last4 = models.CharField(max_length=4, blank=True)
    ifsc = models.CharField("IFSC", max_length=11, blank=True)
    custodian = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+", help_text="Petty cash holder")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["organisation", "code"], name="uniq_account_code"),
            models.UniqueConstraint(fields=["organisation", "system_key"], condition=~Q(system_key=""),
                                    name="uniq_account_system_key"),
        ]

    def __str__(self):
        return f"{self.code} {self.name}"

    @property
    def is_money(self) -> bool:
        return self.kind in (self.Kind.BANK, self.Kind.CASH, self.Kind.PETTY_CASH)


class FinancialPeriod(TimeStampedModel):
    """A calendar month. Closing it locks posting dates inside it (Part C.15)."""

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        CLOSED = "CLOSED", "Closed"

    organisation = models.ForeignKey("orgs.Organisation", on_delete=models.PROTECT, related_name="+",
                                     default=default_organisation_id)
    start = models.DateField()
    end = models.DateField()
    status = models.CharField(max_length=6, choices=Status.choices, default=Status.OPEN)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-start"]
        constraints = [models.UniqueConstraint(fields=["organisation", "start"], name="uniq_period_start")]


# --------------------------------------------------------------------------------------------- journal
class EntryKind(models.TextChoices):
    JOURNAL = "JOURNAL", "Journal"
    OPENING = "OPENING", "Opening balance"
    INVOICE = "INVOICE", "Sales invoice"
    CREDIT_NOTE = "CREDIT_NOTE", "Credit note"
    DEBIT_NOTE = "DEBIT_NOTE", "Debit note"
    RECEIPT = "RECEIPT", "Receipt"
    BILL = "BILL", "Supplier bill"
    PAYMENT = "PAYMENT", "Payment voucher"
    REFUND = "REFUND", "Refund"
    EXPENSE = "EXPENSE", "Expense"
    PAYROLL = "PAYROLL", "Payroll"
    TRANSFER = "TRANSFER", "Contra / transfer"
    ADJUSTMENT = "ADJUSTMENT", "Adjustment"
    REVERSAL = "REVERSAL", "Reversal"


class JournalEntry(OrgOwnedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        POSTED = "POSTED", "Posted"

    number = models.CharField(max_length=32, unique=True)
    date = models.DateField(db_index=True)
    kind = models.CharField(max_length=11, choices=EntryKind.choices, default=EntryKind.JOURNAL, db_index=True)
    status = models.CharField(max_length=6, choices=Status.choices, default=Status.DRAFT, db_index=True)
    narration = models.CharField(max_length=500, blank=True)
    total = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    posted_at = models.DateTimeField(null=True, blank=True)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")
    reverses = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT,
                                    related_name="reversal", help_text="The posted entry this one reverses")
    reason = models.CharField(max_length=300, blank=True, help_text="Why it was reversed or adjusted")
    # Source record (SRS 5.9.8): what business event produced it.
    source_type = models.CharField(max_length=60, blank=True, db_index=True)
    source_id = models.PositiveBigIntegerField(null=True, blank=True)
    source_purpose = models.CharField(max_length=20, blank=True, help_text="Distinguishes several postings of one source")
    source_label = models.CharField(max_length=160, blank=True)
    source_link = models.CharField(max_length=200, blank=True)
    approval = models.ForeignKey("approvals.ApprovalRequest", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+")

    scope_spec = _spec({"*": ("owner", "created_by")})

    class Meta:
        ordering = ["-date", "-id"]
        verbose_name_plural = "journal entries"
        indexes = [models.Index(fields=["source_type", "source_id"])]
        constraints = [models.UniqueConstraint(
            fields=["source_type", "source_id", "source_purpose"],
            condition=Q(reverses__isnull=True) & ~Q(source_type=""), name="uniq_entry_per_source")]

    def __str__(self):
        return self.number


class JournalLine(models.Model):
    entry = models.ForeignKey(JournalEntry, on_delete=models.CASCADE, related_name="lines")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="lines")
    debit = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    credit = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="+")
    business_unit = models.ForeignKey("orgs.BusinessUnit", null=True, blank=True, on_delete=models.PROTECT,
                                      related_name="+")
    party_type = models.CharField(max_length=10, blank=True, help_text="client | contact | vendor | employee")
    party_id = models.PositiveBigIntegerField(null=True, blank=True)
    party_name = models.CharField(max_length=160, blank=True)
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["account", "entry"]), models.Index(fields=["party_type", "party_id"])]
        constraints = [models.CheckConstraint(
            condition=(Q(debit__gt=0, credit=0) | Q(credit__gt=0, debit=0)), name="journal_line_one_side")]


# --------------------------------------------------------------------------------------------- parties & tax
class Vendor(OrgOwnedModel):
    """A supplier: GSTIN for input credit, PAN and the default TDS section for payments."""

    name = models.CharField(max_length=160)
    gstin = models.CharField("GSTIN", max_length=15, blank=True)
    pan = models.CharField("PAN", max_length=10, blank=True)
    state_code = models.CharField(max_length=2, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=32, blank=True)
    address = models.TextField(blank=True)
    tds_section = models.CharField(max_length=8, blank=True, help_text="e.g. 194C, 194J")
    tds_rate = models.DecimalField(max_digits=5, decimal_places=2, default=ZERO)
    expense_account = models.ForeignKey(Account, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    bank_details = EncryptedTextField(blank=True)
    is_active = models.BooleanField(default=True)

    scope_spec = _spec()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class TaxRate(TimeStampedModel):
    organisation = models.ForeignKey("orgs.Organisation", on_delete=models.PROTECT, related_name="+",
                                     default=default_organisation_id)
    name = models.CharField(max_length=40)
    rate = models.DecimalField(max_digits=5, decimal_places=2)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["rate"]

    def __str__(self):
        return self.name


class Item(TimeStampedModel):
    """A product or service line with its HSN/SAC code, GST rate and income account."""

    organisation = models.ForeignKey("orgs.Organisation", on_delete=models.PROTECT, related_name="+",
                                     default=default_organisation_id)
    name = models.CharField(max_length=160)
    hsn_sac = models.CharField("HSN/SAC", max_length=8, blank=True)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("18.00"))
    income_account = models.ForeignKey(Account, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    department = models.ForeignKey("orgs.Department", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]


# --------------------------------------------------------------------------------------------- invoices
class Invoice(OrgOwnedModel):
    """Tax invoice, credit note or debit note (GST, Part C.12). GST is split CGST+SGST inside the state of supply
    and IGST across states. ``irn``/``ack``/``signed_qr`` hold the e-invoice reply once an IRP is integrated."""

    class Kind(models.TextChoices):
        INVOICE = "INVOICE", "Tax invoice"
        CREDIT_NOTE = "CREDIT_NOTE", "Credit note"
        DEBIT_NOTE = "DEBIT_NOTE", "Debit note"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        ISSUED = "ISSUED", "Issued"
        PARTIAL = "PARTIAL", "Part paid"
        PAID = "PAID", "Paid"
        CANCELLED = "CANCELLED", "Cancelled"

    OPEN = (Status.ISSUED, Status.PARTIAL)

    kind = models.CharField(max_length=11, choices=Kind.choices, default=Kind.INVOICE)
    number = models.CharField(max_length=32, unique=True, null=True, blank=True)
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.DRAFT, db_index=True)
    date = models.DateField(db_index=True)
    due_date = models.DateField(null=True, blank=True, db_index=True)
    against = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="adjustments",
                                help_text="The invoice a credit or debit note adjusts")
    # Customer: a business account or a person, with the billing details frozen on the document.
    client = models.ForeignKey("clients.Client", null=True, blank=True, on_delete=models.PROTECT, related_name="invoices")
    contact = models.ForeignKey("crm.Contact", null=True, blank=True, on_delete=models.PROTECT, related_name="invoices")
    bill_to_name = models.CharField(max_length=160)
    bill_to_address = models.TextField(blank=True)
    bill_to_gstin = models.CharField(max_length=15, blank=True)
    bill_to_email = models.EmailField(blank=True)
    place_of_supply = models.CharField(max_length=2, help_text="GST state code of the place of supply")
    reverse_charge = models.BooleanField(default=False)
    # Totals
    subtotal = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    discount = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    taxable_value = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    cgst = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    sgst = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    igst = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    round_off = models.DecimalField(max_digits=6, decimal_places=2, default=ZERO)
    total = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    paid_amount = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    notes = models.TextField(blank=True)
    terms = models.TextField(blank=True)
    # Source record (e.g. a project payment milestone)
    source_type = models.CharField(max_length=60, blank=True)
    source_id = models.PositiveBigIntegerField(null=True, blank=True)
    source_label = models.CharField(max_length=160, blank=True)
    journal = models.OneToOneField(JournalEntry, null=True, blank=True, on_delete=models.PROTECT, related_name="invoice")
    issued_at = models.DateTimeField(null=True, blank=True)
    cancelled_reason = models.CharField(max_length=300, blank=True)
    # E-invoice (IRN) and payment link
    irn = models.CharField(max_length=64, blank=True)
    ack_number = models.CharField(max_length=20, blank=True)
    signed_qr = models.TextField(blank=True)
    payment_link_url = models.URLField(blank=True)
    payment_link_id = models.CharField(max_length=60, blank=True)
    last_reminder_on = models.DateField(null=True, blank=True)
    reminders_sent = models.PositiveSmallIntegerField(default=0)

    scope_spec = _spec()

    class Meta:
        ordering = ["-date", "-id"]
        indexes = [models.Index(fields=["source_type", "source_id"])]

    def __str__(self):
        return self.number or f"Draft {self.pk}"

    @property
    def balance(self) -> Decimal:
        return max(ZERO, self.total - self.paid_amount)

    @property
    def is_interstate(self) -> bool:
        return bool(self.place_of_supply) and self.place_of_supply != (self.organisation.state_code or "")


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(Item, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    description = models.CharField(max_length=255)
    hsn_sac = models.CharField(max_length=8, blank=True)
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("1"))
    rate = models.DecimalField(max_digits=14, decimal_places=2)
    discount = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)
    taxable_value = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=ZERO)
    cgst = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    sgst = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    igst = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    amount = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    income_account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="+")
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]


# --------------------------------------------------------------------------------------------- money in
class Receipt(OrgOwnedModel):
    """Money received from a customer, allocated to invoices; anything unallocated is an advance."""

    class Mode(models.TextChoices):
        CASH = "CASH", "Cash"
        UPI = "UPI", "UPI"
        BANK = "BANK", "Bank transfer"
        CHEQUE = "CHEQUE", "Cheque"
        CARD = "CARD", "Card"
        ONLINE = "ONLINE", "Online (payment link)"

    number = models.CharField(max_length=32, unique=True)
    date = models.DateField(db_index=True)
    client = models.ForeignKey("clients.Client", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    contact = models.ForeignKey("crm.Contact", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    party_name = models.CharField(max_length=160)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    tds_deducted = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO,
                                       help_text="TDS the customer deducted (claimable)")
    mode = models.CharField(max_length=6, choices=Mode.choices, default=Mode.BANK)
    deposit_to = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="+")
    reference = models.CharField(max_length=80, blank=True)
    notes = models.CharField(max_length=300, blank=True)
    journal = models.OneToOneField(JournalEntry, null=True, blank=True, on_delete=models.PROTECT, related_name="receipt")
    is_cancelled = models.BooleanField(default=False)
    gateway_payment_id = models.CharField(max_length=60, blank=True, db_index=True)

    scope_spec = _spec()

    class Meta:
        ordering = ["-date", "-id"]


class ReceiptAllocation(models.Model):
    receipt = models.ForeignKey(Receipt, on_delete=models.CASCADE, related_name="allocations")
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="allocations")
    amount = models.DecimalField(max_digits=16, decimal_places=2)


# --------------------------------------------------------------------------------------------- money out
class Bill(OrgOwnedModel):
    """A supplier bill: expense lines, input GST (ITC) and TDS withheld; posts to payables."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PENDING = "PENDING", "Awaiting approval"
        APPROVED = "APPROVED", "Approved"
        PARTIAL = "PARTIAL", "Part paid"
        PAID = "PAID", "Paid"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"

    OPEN = (Status.APPROVED, Status.PARTIAL)

    number = models.CharField(max_length=32, unique=True)
    vendor = models.ForeignKey(Vendor, on_delete=models.PROTECT, related_name="bills")
    vendor_ref = models.CharField(max_length=40, blank=True, help_text="The supplier's invoice number")
    date = models.DateField(db_index=True)
    due_date = models.DateField(null=True, blank=True, db_index=True)
    place_of_supply = models.CharField(max_length=2, blank=True)
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.DRAFT, db_index=True)
    taxable_value = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    cgst = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    sgst = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    igst = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    total = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    tds_section = models.CharField(max_length=8, blank=True)
    tds_rate = models.DecimalField(max_digits=5, decimal_places=2, default=ZERO)
    tds_amount = models.DecimalField(max_digits=14, decimal_places=2, default=ZERO)
    payable = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO, help_text="Total less TDS")
    paid_amount = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    notes = models.TextField(blank=True)
    approval = models.ForeignKey("approvals.ApprovalRequest", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+")
    journal = models.OneToOneField(JournalEntry, null=True, blank=True, on_delete=models.PROTECT, related_name="bill")

    scope_spec = _spec({"*": ("owner", "created_by")})

    class Meta:
        ordering = ["-date", "-id"]

    @property
    def balance(self) -> Decimal:
        return max(ZERO, self.payable - self.paid_amount)


class BillLine(models.Model):
    bill = models.ForeignKey(Bill, on_delete=models.CASCADE, related_name="lines")
    description = models.CharField(max_length=255)
    hsn_sac = models.CharField(max_length=8, blank=True)
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="+")
    amount = models.DecimalField(max_digits=16, decimal_places=2, help_text="Taxable value")
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=ZERO)
    itc_eligible = models.BooleanField(default=True, help_text="Input tax credit can be claimed")
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]


class Payment(OrgOwnedModel):
    """Payment voucher: pays supplier bills, refunds a customer, or records a direct expense (petty cash)."""

    class Kind(models.TextChoices):
        VENDOR = "VENDOR", "Supplier payment"
        EXPENSE = "EXPENSE", "Direct expense"
        REFUND = "REFUND", "Customer refund"
        TRANSFER = "TRANSFER", "Transfer between accounts"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Awaiting approval"
        POSTED = "POSTED", "Paid"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"

    number = models.CharField(max_length=32, unique=True)
    kind = models.CharField(max_length=8, choices=Kind.choices, default=Kind.VENDOR)
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.POSTED, db_index=True)
    date = models.DateField(db_index=True)
    vendor = models.ForeignKey(Vendor, null=True, blank=True, on_delete=models.PROTECT, related_name="payments")
    client = models.ForeignKey("clients.Client", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    contact = models.ForeignKey("crm.Contact", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    payee = models.CharField(max_length=160)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    pay_from = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="+")
    expense_account = models.ForeignKey(Account, null=True, blank=True, on_delete=models.PROTECT, related_name="+",
                                        help_text="Direct expense / refund debit account, or the transfer target")
    mode = models.CharField(max_length=6, choices=Receipt.Mode.choices, default=Receipt.Mode.BANK)
    reference = models.CharField(max_length=80, blank=True)
    notes = models.CharField(max_length=300, blank=True)
    approval = models.ForeignKey("approvals.ApprovalRequest", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="+")
    journal = models.OneToOneField(JournalEntry, null=True, blank=True, on_delete=models.PROTECT, related_name="payment")

    scope_spec = _spec({"*": ("owner", "created_by")})

    class Meta:
        ordering = ["-date", "-id"]


class PaymentAllocation(models.Model):
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name="allocations")
    bill = models.ForeignKey(Bill, null=True, blank=True, on_delete=models.PROTECT, related_name="allocations")
    invoice = models.ForeignKey(Invoice, null=True, blank=True, on_delete=models.PROTECT, related_name="+",
                                help_text="For refunds: the credit note being paid out")
    amount = models.DecimalField(max_digits=16, decimal_places=2)


# --------------------------------------------------------------------------------------------- budgets
class Budget(OrgOwnedModel):
    """A budget line: one account for one financial year, split by month (April first)."""

    financial_year = models.CharField(max_length=7, help_text="e.g. 2026-27")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="budgets")
    months = models.JSONField(default=list, help_text="12 amounts, April to March")
    amount = models.DecimalField(max_digits=16, decimal_places=2, default=ZERO)
    notes = models.CharField(max_length=255, blank=True)

    scope_spec = _spec()

    class Meta:
        ordering = ["financial_year", "account__code"]
        constraints = [models.UniqueConstraint(fields=["financial_year", "account", "department", "business_unit"],
                                               name="uniq_budget_line", nulls_distinct=False)]


class PaymentLink(TimeStampedModel):
    """An online payment request for an invoice or a student fee instalment (Part C.20). Paid links are
    reconciled automatically from the gateway's webhook into a receipt / fee payment."""

    class Status(models.TextChoices):
        CREATED = "CREATED", "Waiting for payment"
        PAID = "PAID", "Paid"
        CANCELLED = "CANCELLED", "Cancelled"
        EXPIRED = "EXPIRED", "Expired"

    class Kind(models.TextChoices):
        INVOICE = "INVOICE", "Invoice"
        INSTALMENT = "INSTALMENT", "Fee instalment"

    token = models.CharField(max_length=32, unique=True)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    invoice = models.ForeignKey(Invoice, null=True, blank=True, on_delete=models.CASCADE, related_name="payment_links")
    installment = models.ForeignKey("academy.FeeInstallment", null=True, blank=True, on_delete=models.CASCADE,
                                    related_name="payment_links")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    description = models.CharField(max_length=200)
    customer_name = models.CharField(max_length=160)
    customer_email = models.EmailField(blank=True)
    customer_phone = models.CharField(max_length=32, blank=True)
    provider = models.CharField(max_length=12)
    provider_link_id = models.CharField(max_length=60, unique=True)
    url = models.URLField(max_length=300)
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.CREATED, db_index=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    provider_payment_id = models.CharField(max_length=60, blank=True)
    receipt = models.ForeignKey(Receipt, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    fee_payment = models.ForeignKey("academy.FeePayment", null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    error = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-created_at"]


class GatewayEvent(models.Model):
    """Every webhook delivery, kept for audit; ``event_id`` makes redelivery harmless."""

    provider = models.CharField(max_length=12)
    event_id = models.CharField(max_length=80, unique=True)
    event = models.CharField(max_length=60)
    payload = models.JSONField(default=dict)
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    outcome = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-received_at"]


class Reminder(models.Model):
    """One payment reminder sent for an invoice or a fee instalment (dunning, Part C.21)."""

    invoice = models.ForeignKey(Invoice, null=True, blank=True, on_delete=models.CASCADE, related_name="reminders")
    installment = models.ForeignKey("academy.FeeInstallment", null=True, blank=True, on_delete=models.CASCADE,
                                    related_name="reminders")
    level = models.SmallIntegerField(help_text="Days from the due date the step is for (negative = before)")
    due_date = models.DateField()
    sent_to = models.CharField(max_length=254, blank=True)
    escalated_to = models.CharField(max_length=200, blank=True)
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-sent_at"]
        constraints = [
            models.UniqueConstraint(fields=["invoice", "level", "due_date"], condition=models.Q(invoice__isnull=False),
                                    name="uniq_invoice_reminder"),
            models.UniqueConstraint(fields=["installment", "level", "due_date"],
                                    condition=models.Q(installment__isnull=False), name="uniq_instalment_reminder")]
