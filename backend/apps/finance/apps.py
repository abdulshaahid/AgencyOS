from django.apps import AppConfig


class FinanceConfig(AppConfig):
    name = "apps.finance"
    label = "finance"
    verbose_name = "Finance and accounts"

    def ready(self):
        from django.db.models import Q

        from apps.approvals import engine as approvals
        from apps.approvals.models import Kind
        from apps.core import entities, search

        from . import services
        from .models import Bill, Invoice, JournalEntry, Payment, Receipt, Vendor

        approvals.register(Kind.PURCHASE, on_approved=services.bill_approved, on_rejected=services.bill_rejected,
                           model=Bill)
        approvals.register(Kind.EXPENSE, on_approved=services.payment_approved,
                           on_rejected=services.payment_rejected, model=Payment)
        approvals.register(Kind.FINANCIAL_ADJUSTMENT, on_approved=services.journal_approved, model=JournalEntry)

        entities.register("finance.invoice", Invoice, label="Invoice", href="/finance/invoices/{id}")
        entities.register("finance.receipt", Receipt, label="Receipt", href="/finance/receipts/{id}")
        entities.register("finance.bill", Bill, label="Supplier bill", href="/finance/bills/{id}")
        entities.register("finance.payment", Payment, label="Payment voucher", href="/finance/payments/{id}")
        entities.register("finance.journal", JournalEntry, label="Journal entry", href="/finance/journals/{id}")
        entities.register("finance.vendor", Vendor, label="Supplier", href="/finance/vendors")

        search.register(search.Provider(
            features=("finance",),
            type="invoice", label="Invoices", model=Invoice, fields=("bill_to_name",),
            extra_q=lambda q: Q(number__iexact=q.strip()),
            to_result=lambda i: {"title": f"{i.number or 'Draft'} · {i.bill_to_name}",
                                 "subtitle": f"{i.get_kind_display()} · ₹{i.total:,.0f} · {i.get_status_display()}",
                                 "href": f"/finance/invoices/{i.pk}"},
        ))
        search.register(search.Provider(
            features=("finance",),
            type="vendor", label="Suppliers", model=Vendor, fields=("name",),
            extra_q=lambda q: Q(gstin__iexact=q.strip()),
            to_result=lambda v: {"title": v.name, "subtitle": v.gstin or "Supplier", "href": "/finance/vendors"},
        ))
