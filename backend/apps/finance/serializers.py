from rest_framework import serializers

from apps.accounts.serializers import UserMiniSerializer

from .models import (Account, Bill, BillLine, Budget, FinancialPeriod, Invoice, InvoiceLine, Item, JournalEntry,
                     JournalLine, Payment, Receipt, TaxRate, Vendor)


def _ref(obj, field):
    o = getattr(obj, field, None)
    if o is None:
        return None
    return {"id": o.pk, "name": getattr(o, "name", str(o)), **({"code": o.code} if hasattr(o, "code") else {})}


class _Placed(serializers.Serializer):
    department = serializers.SerializerMethodField()
    business_unit = serializers.SerializerMethodField()

    def get_department(self, obj):
        return _ref(obj, "department")

    def get_business_unit(self, obj):
        return _ref(obj, "business_unit")


class AccountSerializer(serializers.ModelSerializer):
    parent_id = serializers.PrimaryKeyRelatedField(source="parent", queryset=Account.objects.all(), allow_null=True,
                                                   required=False)
    department_id = serializers.IntegerField(allow_null=True, required=False)
    account_number = serializers.CharField(write_only=True, required=False, allow_blank=True)
    balance = serializers.SerializerMethodField()
    custodian = UserMiniSerializer(read_only=True)

    class Meta:
        model = Account
        fields = ["id", "code", "name", "type", "kind", "group", "parent_id", "system_key", "department_id",
                  "description", "bank_name", "account_number", "account_last4", "ifsc", "custodian", "is_active",
                  "balance"]
        read_only_fields = ["system_key", "account_last4"]

    def get_balance(self, obj):
        b = self.context.get("balances")
        if b is None:
            return None
        return str(b.get(obj.pk, "0.00"))

    def validate_code(self, v):
        v = v.strip()
        if not v.isdigit() or not 3 <= len(v) <= 6:
            raise serializers.ValidationError("Use a 3–6 digit code.")
        qs = Account.objects.filter(code=v)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("That code is taken.")
        return v

    def validate(self, attrs):
        if self.instance and self.instance.system_key and "type" in attrs and attrs["type"] != self.instance.type:
            raise serializers.ValidationError({"type": "System accounts keep their type."})
        num = attrs.get("account_number")
        if num:
            attrs["account_last4"] = num.strip()[-4:]
        if attrs.get("ifsc") and len(attrs["ifsc"].strip()) != 11:
            raise serializers.ValidationError({"ifsc": "An IFSC has 11 characters."})
        return attrs


class PeriodSerializer(serializers.ModelSerializer):
    closed_by = UserMiniSerializer(read_only=True)
    entries = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = FinancialPeriod
        fields = ["id", "start", "end", "status", "closed_at", "closed_by", "note", "entries"]


class JournalLineSerializer(serializers.ModelSerializer):
    account = serializers.SerializerMethodField()
    department = serializers.SerializerMethodField()

    class Meta:
        model = JournalLine
        fields = ["id", "account", "debit", "credit", "department", "party_type", "party_id", "party_name",
                  "description"]

    def get_account(self, obj):
        return {"id": obj.account_id, "code": obj.account.code, "name": obj.account.name, "type": obj.account.type}

    def get_department(self, obj):
        return _ref(obj, "department")


class JournalSerializer(_Placed, serializers.ModelSerializer):
    lines = serializers.SerializerMethodField()
    posted_by = UserMiniSerializer(read_only=True)
    created_by = UserMiniSerializer(read_only=True)
    reverses = serializers.SerializerMethodField()
    reversed_by = serializers.SerializerMethodField()
    approval_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = JournalEntry
        fields = ["id", "number", "date", "kind", "status", "narration", "total", "posted_at", "posted_by",
                  "created_by", "department", "business_unit", "reverses", "reversed_by", "reason", "source_type",
                  "source_label", "source_link", "approval_id", "lines", "created_at"]

    def get_lines(self, obj):
        if not self.context.get("with_lines"):
            return None
        return JournalLineSerializer(obj.lines.select_related("account", "department"), many=True).data

    def get_reverses(self, obj):
        return {"id": obj.reverses_id, "number": obj.reverses.number} if obj.reverses_id else None

    def get_reversed_by(self, obj):
        r = getattr(obj, "reversal", None) if obj.status == JournalEntry.Status.POSTED else None
        try:
            return {"id": r.pk, "number": r.number} if r else None
        except JournalEntry.DoesNotExist:  # pragma: no cover
            return None


class VendorSerializer(_Placed, serializers.ModelSerializer):
    expense_account_id = serializers.PrimaryKeyRelatedField(source="expense_account", queryset=Account.objects.all(),
                                                            allow_null=True, required=False)
    bank_details = serializers.CharField(write_only=True, required=False, allow_blank=True)
    has_bank_details = serializers.SerializerMethodField()
    outstanding = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True, default=None)

    class Meta:
        model = Vendor
        fields = ["id", "name", "gstin", "pan", "state_code", "email", "phone", "address", "tds_section", "tds_rate",
                  "expense_account_id", "bank_details", "has_bank_details", "is_active", "department",
                  "business_unit", "outstanding", "version", "created_at"]
        read_only_fields = ["version"]

    def get_has_bank_details(self, obj):
        return bool(obj.bank_details)

    def validate_gstin(self, v):
        v = (v or "").strip().upper()
        if v and len(v) != 15:
            raise serializers.ValidationError("A GSTIN has 15 characters.")
        return v

    def validate_pan(self, v):
        v = (v or "").strip().upper()
        if v and len(v) != 10:
            raise serializers.ValidationError("A PAN has 10 characters.")
        return v

    def validate(self, attrs):
        if attrs.get("gstin") and not attrs.get("state_code"):
            attrs["state_code"] = attrs["gstin"][:2]
        return attrs


class TaxRateSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaxRate
        fields = ["id", "name", "rate", "is_active"]


class ItemSerializer(serializers.ModelSerializer):
    income_account_id = serializers.PrimaryKeyRelatedField(source="income_account", queryset=Account.objects.filter(
        type="INCOME"), allow_null=True, required=False)
    department_id = serializers.IntegerField(allow_null=True, required=False)

    class Meta:
        model = Item
        fields = ["id", "name", "hsn_sac", "unit_price", "tax_rate", "income_account_id", "department_id",
                  "is_active"]


class InvoiceLineSerializer(serializers.ModelSerializer):
    income_account = serializers.SerializerMethodField()

    class Meta:
        model = InvoiceLine
        fields = ["id", "item_id", "description", "hsn_sac", "quantity", "rate", "discount", "taxable_value",
                  "tax_rate", "cgst", "sgst", "igst", "amount", "income_account"]

    def get_income_account(self, obj):
        return {"id": obj.income_account_id, "code": obj.income_account.code, "name": obj.income_account.name}


class InvoiceSerializer(_Placed, serializers.ModelSerializer):
    lines = serializers.SerializerMethodField()
    client = serializers.SerializerMethodField()
    contact = serializers.SerializerMethodField()
    against = serializers.SerializerMethodField()
    balance = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)
    owner = UserMiniSerializer(read_only=True)
    journal = serializers.SerializerMethodField()
    allocations = serializers.SerializerMethodField()
    overdue_days = serializers.SerializerMethodField()

    class Meta:
        model = Invoice
        fields = ["id", "kind", "number", "status", "date", "due_date", "against", "client", "contact",
                  "bill_to_name", "bill_to_address", "bill_to_gstin", "bill_to_email", "place_of_supply",
                  "reverse_charge", "subtotal", "discount", "taxable_value", "cgst", "sgst", "igst", "round_off",
                  "total", "paid_amount", "balance", "notes", "terms", "source_type", "source_id", "source_label",
                  "department", "business_unit", "owner", "journal", "issued_at", "cancelled_reason", "irn",
                  "payment_link_url", "reminders_sent", "last_reminder_on", "lines", "allocations", "overdue_days",
                  "created_at"]

    def get_lines(self, obj):
        if not self.context.get("with_lines"):
            return None
        return InvoiceLineSerializer(obj.lines.select_related("income_account"), many=True).data

    def get_client(self, obj):
        return {"id": obj.client_id, "name": obj.client.name} if obj.client_id else None

    def get_contact(self, obj):
        return {"id": obj.contact_id, "name": obj.contact.name} if obj.contact_id else None

    def get_against(self, obj):
        return {"id": obj.against_id, "number": obj.against.number} if obj.against_id else None

    def get_journal(self, obj):
        return {"id": obj.journal_id, "number": obj.journal.number} if obj.journal_id else None

    def get_allocations(self, obj):
        if not self.context.get("with_lines"):
            return None
        return [{"receipt_id": a.receipt_id, "number": a.receipt.number, "date": a.receipt.date,
                 "amount": str(a.amount), "cancelled": a.receipt.is_cancelled}
                for a in obj.allocations.select_related("receipt")]

    def get_overdue_days(self, obj):
        from django.utils import timezone

        if obj.status not in Invoice.OPEN or not obj.due_date:
            return 0
        return max(0, (timezone.localdate() - obj.due_date).days)


class ReceiptSerializer(_Placed, serializers.ModelSerializer):
    allocations = serializers.SerializerMethodField()
    deposit_to = serializers.SerializerMethodField()
    journal = serializers.SerializerMethodField()
    created_by = UserMiniSerializer(read_only=True)

    class Meta:
        model = Receipt
        fields = ["id", "number", "date", "client_id", "contact_id", "party_name", "amount", "tds_deducted", "mode",
                  "deposit_to", "reference", "notes", "journal", "is_cancelled", "allocations", "department",
                  "business_unit", "created_by", "created_at"]

    def get_allocations(self, obj):
        return [{"invoice_id": a.invoice_id, "number": a.invoice.number, "amount": str(a.amount)}
                for a in obj.allocations.select_related("invoice")]

    def get_deposit_to(self, obj):
        return {"id": obj.deposit_to_id, "name": obj.deposit_to.name}

    def get_journal(self, obj):
        return {"id": obj.journal_id, "number": obj.journal.number} if obj.journal_id else None


class BillLineSerializer(serializers.ModelSerializer):
    account = serializers.SerializerMethodField()

    class Meta:
        model = BillLine
        fields = ["id", "description", "hsn_sac", "account", "amount", "tax_rate", "itc_eligible"]

    def get_account(self, obj):
        return {"id": obj.account_id, "code": obj.account.code, "name": obj.account.name}


class BillSerializer(_Placed, serializers.ModelSerializer):
    vendor = serializers.SerializerMethodField()
    lines = serializers.SerializerMethodField()
    balance = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)
    journal = serializers.SerializerMethodField()
    created_by = UserMiniSerializer(read_only=True)
    approval_id = serializers.IntegerField(read_only=True)
    payments = serializers.SerializerMethodField()

    class Meta:
        model = Bill
        fields = ["id", "number", "vendor", "vendor_ref", "date", "due_date", "place_of_supply", "status",
                  "taxable_value", "cgst", "sgst", "igst", "total", "tds_section", "tds_rate", "tds_amount", "payable",
                  "paid_amount", "balance", "notes", "approval_id", "journal", "lines", "payments", "department",
                  "business_unit", "created_by", "created_at"]

    def get_vendor(self, obj):
        return {"id": obj.vendor_id, "name": obj.vendor.name, "gstin": obj.vendor.gstin}

    def get_lines(self, obj):
        if not self.context.get("with_lines"):
            return None
        return BillLineSerializer(obj.lines.select_related("account"), many=True).data

    def get_payments(self, obj):
        if not self.context.get("with_lines"):
            return None
        return [{"payment_id": a.payment_id, "number": a.payment.number, "date": a.payment.date,
                 "amount": str(a.amount), "status": a.payment.status}
                for a in obj.allocations.select_related("payment")]

    def get_journal(self, obj):
        return {"id": obj.journal_id, "number": obj.journal.number} if obj.journal_id else None


class PaymentSerializer(_Placed, serializers.ModelSerializer):
    pay_from = serializers.SerializerMethodField()
    expense_account = serializers.SerializerMethodField()
    vendor = serializers.SerializerMethodField()
    allocations = serializers.SerializerMethodField()
    journal = serializers.SerializerMethodField()
    created_by = UserMiniSerializer(read_only=True)
    approval_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Payment
        fields = ["id", "number", "kind", "status", "date", "vendor", "client_id", "contact_id", "payee", "amount",
                  "pay_from", "expense_account", "mode", "reference", "notes", "approval_id", "journal",
                  "allocations", "department", "business_unit", "created_by", "created_at"]

    def get_pay_from(self, obj):
        return {"id": obj.pay_from_id, "name": obj.pay_from.name}

    def get_expense_account(self, obj):
        return {"id": obj.expense_account_id, "code": obj.expense_account.code, "name": obj.expense_account.name} \
            if obj.expense_account_id else None

    def get_vendor(self, obj):
        return {"id": obj.vendor_id, "name": obj.vendor.name} if obj.vendor_id else None

    def get_allocations(self, obj):
        out = []
        for a in obj.allocations.select_related("bill", "invoice"):
            doc = a.bill or a.invoice
            out.append({"bill_id": a.bill_id, "invoice_id": a.invoice_id, "number": doc.number if doc else "",
                        "amount": str(a.amount)})
        return out

    def get_journal(self, obj):
        return {"id": obj.journal_id, "number": obj.journal.number} if obj.journal_id else None


class BudgetSerializer(_Placed, serializers.ModelSerializer):
    account = serializers.SerializerMethodField()

    class Meta:
        model = Budget
        fields = ["id", "financial_year", "account", "months", "amount", "notes", "department", "business_unit"]

    def get_account(self, obj):
        return {"id": obj.account_id, "code": obj.account.code, "name": obj.account.name, "type": obj.account.type}

