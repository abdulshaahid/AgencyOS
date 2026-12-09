import csv
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Count, ProtectedError, Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.flags import feature_required
from apps.core.idempotency import idempotent
from apps.core.services import diff_instance, log_activity, snapshot
from apps.orgs.models import Department
from apps.rbac.drf import check_version, requires
from apps.rbac.engine import access_for
from apps.rbac.registry import ALL, DEPARTMENT

from . import ledger, reports, services
from .models import (Account, Bill, Budget, FinancialPeriod, Invoice, Item, JournalEntry, Payment, Receipt, TaxRate,
                     Vendor)
from .serializers import (AccountSerializer, BillSerializer, BudgetSerializer, InvoiceSerializer, ItemSerializer,
                          JournalSerializer, PaymentSerializer, PeriodSerializer, ReceiptSerializer,
                          TaxRateSerializer, VendorSerializer)

FIN = feature_required("finance")


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _date(v, field, default=None):
    if v in (None, ""):
        return default
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        raise ValidationError({field: "Use YYYY-MM-DD."})


def company_wide(user) -> bool:
    acc = access_for(user)
    return acc.superuser or acc.level("finance.view") >= ALL


def require_company(user):
    if not company_wide(user):
        raise PermissionDenied("This report covers the whole company; it needs company-wide finance access.")


def report_department(request):
    """The department a report is limited to: the one asked for (if the viewer covers it), or for viewers with
    department-scoped finance access, their own."""
    acc = access_for(request.user)
    dept_id = _int(request.query_params.get("department"))
    if acc.superuser or acc.level("finance.view") >= ALL:
        return Department.objects.filter(pk=dept_id).first() if dept_id else None
    if acc.level("finance.view") < DEPARTMENT:
        raise PermissionDenied("Reports need department-level finance access.")
    allowed = {d for g in acc.grants.get("finance.view", ()) for d in g.departments}
    pick = dept_id if dept_id in allowed else (request.user.department_id if request.user.department_id in allowed
                                               else next(iter(allowed), None))
    if pick is None:
        raise PermissionDenied("No department to report on.")
    return Department.objects.get(pk=pick)


class _Base:
    permission_classes = [FIN, requires("finance.view")]
    model = None

    @property
    def acc(self):
        return access_for(self.request.user)

    def scoped(self):
        return self.acc.filter(self.model.objects.all(), "view")

    def _need(self, code, obj=None):
        acc = self.acc
        if obj is not None:
            action = code.split(".")[1]
            if not acc.can(action, obj):
                raise PermissionDenied("You can't do that with this record.")
        elif not acc.has(code):
            raise PermissionDenied("You don't have permission for that.")

    def _period_filter(self, qs, field="date"):
        p = self.request.query_params
        if v := _date(p.get("from"), "from"):
            qs = qs.filter(**{f"{field}__gte": v})
        if v := _date(p.get("to"), "to"):
            qs = qs.filter(**{f"{field}__lte": v})
        if v := _int(p.get("department")):
            qs = qs.filter(department_id=v)
        return qs


# ------------------------------------------------------------------------------------------------ chart
class AccountViewSet(_Base, viewsets.ModelViewSet):
    """Chart of accounts with balances. Reference data: anyone with finance access reads it; company-wide
    finance editors change it."""

    serializer_class = AccountSerializer
    pagination_class = None
    search_fields = ["code", "name"]

    def get_queryset(self):
        ledger.ensure_chart()
        p = self.request.query_params
        qs = Account.objects.select_related("custodian")
        if v := p.get("type"):
            qs = qs.filter(type__in=v.split(","))
        if v := p.get("kind"):
            qs = qs.filter(kind__in=v.split(","))
        if p.get("active") == "1":
            qs = qs.filter(is_active=True)
        return qs.order_by("code")

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if self.action in ("list", "retrieve") and company_wide(self.request.user):
            upto = _date(self.request.query_params.get("upto"), "upto")
            bal = ledger.balances(upto=upto)
            accounts = {a.pk: a for a in Account.objects.all()}
            ctx["balances"] = {k: ledger.signed(accounts[k], *v) for k, v in bal.items() if k in accounts}
        return ctx

    def _editor(self):
        if not (self.acc.superuser or self.acc.level("finance.edit") >= ALL):
            raise PermissionDenied("Only company-wide finance editors change the chart of accounts.")

    def perform_create(self, serializer):
        self._editor()
        a = serializer.save()
        log_activity(self.request.user, "account.created", a, label=str(a))

    def perform_update(self, serializer):
        self._editor()
        before = snapshot(serializer.instance)
        a = serializer.save()
        log_activity(self.request.user, "account.updated", a, label=str(a), changes=diff_instance(before, a))

    def perform_destroy(self, a):
        self._editor()
        if a.system_key:
            raise ValidationError("Automatic postings use this account; mark it inactive instead.")
        if a.lines.exists():
            raise ValidationError("This account has entries; mark it inactive instead.")
        log_activity(self.request.user, "account.deleted", a, label=str(a))
        try:
            a.delete()
        except ProtectedError:
            raise ValidationError("Other records use this account; mark it inactive instead.")

    @action(detail=True, methods=["get"])
    def ledger(self, request, pk=None):
        a = self.get_object()
        require_company(request.user)
        end = _date(request.query_params.get("to"), "to", timezone.localdate())
        start = _date(request.query_params.get("from"), "from", reports.fy_bounds(day=end)[0])
        party = None
        if (pt := request.query_params.get("party_type")) and (pid := _int(request.query_params.get("party_id"))):
            party = (pt, pid)
        return Response(reports.account_ledger(a, start=start, end=end, party=party))


class TaxRateViewSet(_Base, mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = TaxRateSerializer
    pagination_class = None

    def get_queryset(self):
        ledger.ensure_chart()
        return TaxRate.objects.filter(is_active=True)


class ItemViewSet(_Base, viewsets.ModelViewSet):
    serializer_class = ItemSerializer
    pagination_class = None

    def get_queryset(self):
        ledger.ensure_chart()
        qs = Item.objects.all()
        if self.request.query_params.get("active") == "1":
            qs = qs.filter(is_active=True)
        return qs

    def perform_create(self, serializer):
        self._need("finance.edit")
        serializer.save()

    def perform_update(self, serializer):
        self._need("finance.edit")
        serializer.save()

    def perform_destroy(self, obj):
        self._need("finance.delete")
        obj.is_active = False
        obj.save(update_fields=["is_active", "updated_at"])


class PeriodViewSet(_Base, mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = PeriodSerializer
    pagination_class = None

    def get_queryset(self):
        today = timezone.localdate()
        for i in range(12):  # make sure the last year of months exists so they can be closed
            y, m = divmod(today.year * 12 + today.month - 1 - i, 12)
            ledger.period_for(date(y, m + 1, 1))
        out = list(FinancialPeriod.objects.select_related("closed_by").order_by("-start")[:36])
        counts = {(r["date__year"], r["date__month"]): r["n"] for r in JournalEntry.objects.filter(
            status=JournalEntry.Status.POSTED).values("date__year", "date__month").annotate(n=Count("id"))}
        for p in out:
            p.entries = counts.get((p.start.year, p.start.month), 0)
        return out

    def _approver(self):
        if not (self.acc.superuser or (self.acc.has("finance.approve") and self.acc.level("finance.view") >= ALL)):
            raise PermissionDenied("Only the finance head can close or reopen books.")

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        self._approver()
        p = FinancialPeriod.objects.get(pk=pk)
        ledger.close_period(p, request.user, request.data.get("note", ""))
        return Response(PeriodSerializer(p).data)

    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):
        self._approver()
        p = FinancialPeriod.objects.get(pk=pk)
        ledger.reopen_period(p, request.user, request.data.get("reason", ""))
        return Response(PeriodSerializer(p).data)


# ------------------------------------------------------------------------------------------------ journals
class JournalViewSet(_Base, viewsets.ModelViewSet):
    model = JournalEntry
    serializer_class = JournalSerializer
    search_fields = ["number", "narration", "source_label"]

    def get_queryset(self):
        p = self.request.query_params
        qs = self._period_filter(self.scoped()).select_related(
            "department", "business_unit", "posted_by", "created_by", "reverses")
        if v := p.get("kind"):
            qs = qs.filter(kind__in=v.split(","))
        if v := p.get("status"):
            qs = qs.filter(status=v)
        if v := _int(p.get("account")):
            qs = qs.filter(lines__account_id=v).distinct()
        if v := p.get("source_type"):
            qs = qs.filter(source_type=v)
        if v := _int(p.get("source_id")):
            qs = qs.filter(source_id=v)
        return qs.order_by("-date", "-id")

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "with_lines": self.action != "list"}

    def create(self, request, *args, **kwargs):
        self._need("finance.create")
        with transaction.atomic():
            e = services.save_journal(None, request.data, request.user)
        return Response(self.get_serializer(e).data, status=201)

    def update(self, request, *args, **kwargs):
        e = self.get_object()
        self._need("finance.edit", e)
        with transaction.atomic():
            e = services.save_journal(e, request.data, request.user)
        return Response(self.get_serializer(e).data)

    def perform_destroy(self, e):
        self._need("finance.delete", e)
        if e.status != JournalEntry.Status.DRAFT:
            raise ValidationError("Posted entries are permanent. Reverse it instead.")
        log_activity(self.request.user, "journal.deleted", e, label=e.number)
        e.delete()

    @action(detail=True, methods=["post"])
    def post(self, request, pk=None):
        e = self.get_object()
        if self.acc.has("finance.approve"):
            ledger.post_draft_entry(e, request.user)
        else:
            self._need("finance.edit", e)
            services.submit_journal(e, request.user)
        e.refresh_from_db()
        return Response(self.get_serializer(e).data)

    @action(detail=True, methods=["post"])
    def reverse(self, request, pk=None):
        e = self.get_object()
        services.require_approver(self.acc)
        r = ledger.reverse(e, request.user, reason=request.data.get("reason", ""),
                           on=_date(request.data.get("date"), "date"))
        return Response(self.get_serializer(r).data, status=201)


# ------------------------------------------------------------------------------------------------ parties
class VendorViewSet(_Base, viewsets.ModelViewSet):
    model = Vendor
    serializer_class = VendorSerializer
    search_fields = ["name", "gstin", "pan"]

    def get_queryset(self):
        qs = Vendor.objects.filter(Q(pk__in=self.scoped().values("pk")) | Q(department__isnull=True)) \
            if self.acc.has("finance.view") else Vendor.objects.none()
        qs = qs.select_related("department", "business_unit").annotate(
            outstanding=Sum("bills__payable", filter=Q(bills__status__in=Bill.OPEN))
            - Sum("bills__paid_amount", filter=Q(bills__status__in=Bill.OPEN)))
        if self.request.query_params.get("active") == "1":
            qs = qs.filter(is_active=True)
        return qs.order_by("name")

    def perform_create(self, serializer):
        self._need("finance.create")
        dept, bu = services.placement(self.request.data, self.request.user)
        v = serializer.save(owner=self.request.user, created_by=self.request.user, updated_by=self.request.user,
                            department=dept, business_unit=bu)
        log_activity(self.request.user, "vendor.created", v, label=v.name)

    def perform_update(self, serializer):
        self._need("finance.edit", serializer.instance)
        check_version(self.request, serializer.instance)
        before = snapshot(serializer.instance)
        v = serializer.save(updated_by=self.request.user)
        log_activity(self.request.user, "vendor.updated", v, label=v.name, changes=diff_instance(before, v))

    def perform_destroy(self, v):
        self._need("finance.delete", v)
        if v.bills.exists() or v.payments.exists():
            raise ValidationError("This supplier has bills or payments; mark it inactive instead.")
        log_activity(self.request.user, "vendor.deleted", v, label=v.name)
        v.delete()


# ------------------------------------------------------------------------------------------------ invoices
class InvoiceViewSet(_Base, viewsets.ModelViewSet):
    model = Invoice
    serializer_class = InvoiceSerializer
    search_fields = ["number", "bill_to_name", "bill_to_gstin"]

    def get_queryset(self):
        p = self.request.query_params
        qs = self._period_filter(self.scoped()).select_related(
            "client", "contact", "against", "journal", "department", "business_unit", "owner")
        if v := p.get("status"):
            qs = qs.filter(status__in=v.split(","))
        if v := p.get("kind"):
            qs = qs.filter(kind__in=v.split(","))
        if v := _int(p.get("client")):
            qs = qs.filter(client_id=v)
        if v := _int(p.get("contact")):
            qs = qs.filter(contact_id=v)
        if p.get("overdue") == "1":
            qs = qs.filter(status__in=Invoice.OPEN, due_date__lt=timezone.localdate())
        if (st := p.get("source_type")) and (sid := _int(p.get("source_id"))):
            qs = qs.filter(source_type=st, source_id=sid)
        return qs.order_by("-date", "-id")

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "with_lines": self.action != "list"}

    def create(self, request, *args, **kwargs):
        self._need("finance.create")
        with transaction.atomic():
            inv = services.save_invoice(None, request.data, request.user)
        return Response(self.get_serializer(Invoice.objects.get(pk=inv.pk)).data, status=201)

    def update(self, request, *args, **kwargs):
        inv = self.get_object()
        self._need("finance.edit", inv)
        check_version(request, inv)
        with transaction.atomic():
            services.save_invoice(inv, request.data, request.user)
        return Response(self.get_serializer(Invoice.objects.get(pk=inv.pk)).data)

    def perform_destroy(self, inv):
        self._need("finance.delete", inv)
        if inv.status != Invoice.Status.DRAFT:
            raise ValidationError("Issued documents can't be deleted. Cancel it or raise a credit note.")
        log_activity(self.request.user, "invoice.deleted", inv, label=inv.bill_to_name)
        inv.delete()

    @action(detail=True, methods=["post"])
    def issue(self, request, pk=None):
        inv = self.get_object()
        self._need("finance.edit", inv)
        services.issue_invoice(inv, request.user)
        return Response(self.get_serializer(Invoice.objects.get(pk=inv.pk)).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        inv = self.get_object()
        services.require_approver(self.acc)
        services.cancel_invoice(inv, request.user, request.data.get("reason", ""))
        return Response(self.get_serializer(Invoice.objects.get(pk=inv.pk)).data)

    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        from .pdf import invoice_pdf

        inv = self.get_object()
        if inv.status == Invoice.Status.DRAFT and request.query_params.get("preview") != "1":
            raise ValidationError("Issue the invoice first, or open the preview.")
        resp = HttpResponse(invoice_pdf(inv), content_type="application/pdf")
        name = (inv.number or f"draft-{inv.pk}").replace("/", "-")
        resp["Content-Disposition"] = f'inline; filename="{name}.pdf"'
        return resp

    @action(detail=False, methods=["post"], url_path="from-project-payment")
    def from_project_payment(self, request):
        from apps.projects.models import ProjectPayment

        self._need("finance.create")
        pay = ProjectPayment.objects.filter(pk=_int(request.data.get("payment_id"))).select_related("project").first()
        if pay is None or not access_for(request.user).can("view", pay.project):
            raise ValidationError({"payment_id": "Choose a project payment you can see."})
        with transaction.atomic():
            inv = services.invoice_from_project_payment(pay, request.user)
        return Response(self.get_serializer(Invoice.objects.get(pk=inv.pk)).data, status=201)


# ------------------------------------------------------------------------------------------------ receipts
class ReceiptViewSet(_Base, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    model = Receipt
    serializer_class = ReceiptSerializer
    search_fields = ["number", "party_name", "reference"]

    def get_queryset(self):
        p = self.request.query_params
        qs = self._period_filter(self.scoped()).select_related("deposit_to", "journal", "department",
                                                               "business_unit", "created_by")
        if v := _int(p.get("client")):
            qs = qs.filter(client_id=v)
        if v := _int(p.get("contact")):
            qs = qs.filter(contact_id=v)
        if v := p.get("mode"):
            qs = qs.filter(mode__in=v.split(","))
        return qs.order_by("-date", "-id")

    def create(self, request, *args, **kwargs):
        self._need("finance.create")

        def run():
            r = services.record_receipt(request.data, request.user)
            return Response(self.get_serializer(r).data, status=201)

        return idempotent(request, "finance-receipt", run)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        r = self.get_object()
        services.require_approver(self.acc)
        services.cancel_receipt(r, request.user, request.data.get("reason", ""))
        return Response(self.get_serializer(Receipt.objects.get(pk=r.pk)).data)


# ------------------------------------------------------------------------------------------------ bills & payments
class BillViewSet(_Base, viewsets.ModelViewSet):
    model = Bill
    serializer_class = BillSerializer
    search_fields = ["number", "vendor_ref", "vendor__name"]

    def get_queryset(self):
        p = self.request.query_params
        qs = self._period_filter(self.scoped()).select_related("vendor", "journal", "department", "business_unit",
                                                               "created_by")
        if v := p.get("status"):
            qs = qs.filter(status__in=v.split(","))
        if v := _int(p.get("vendor")):
            qs = qs.filter(vendor_id=v)
        if p.get("overdue") == "1":
            qs = qs.filter(status__in=Bill.OPEN, due_date__lt=timezone.localdate())
        return qs.order_by("-date", "-id")

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "with_lines": self.action != "list"}

    def create(self, request, *args, **kwargs):
        self._need("finance.create")
        with transaction.atomic():
            b = services.save_bill(None, request.data, request.user)
        return Response(self.get_serializer(Bill.objects.get(pk=b.pk)).data, status=201)

    def update(self, request, *args, **kwargs):
        b = self.get_object()
        self._need("finance.edit", b)
        with transaction.atomic():
            services.save_bill(b, request.data, request.user)
        return Response(self.get_serializer(Bill.objects.get(pk=b.pk)).data)

    def perform_destroy(self, b):
        self._need("finance.delete", b)
        if b.status not in (Bill.Status.DRAFT, Bill.Status.REJECTED):
            raise ValidationError("Only draft bills can be deleted; cancel it instead.")
        log_activity(self.request.user, "bill.deleted", b, label=b.number)
        b.delete()

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        b = self.get_object()
        self._need("finance.edit", b)
        with transaction.atomic():
            services.submit_bill(b, request.user)
        return Response(self.get_serializer(Bill.objects.get(pk=b.pk)).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        b = self.get_object()
        services.require_approver(self.acc)
        services.cancel_bill(b, request.user, request.data.get("reason", ""))
        return Response(self.get_serializer(Bill.objects.get(pk=b.pk)).data)


class PaymentViewSet(_Base, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    model = Payment
    serializer_class = PaymentSerializer
    search_fields = ["number", "payee", "reference"]

    def get_queryset(self):
        p = self.request.query_params
        qs = self._period_filter(self.scoped()).select_related("vendor", "pay_from", "expense_account", "journal",
                                                               "department", "business_unit", "created_by")
        if v := p.get("kind"):
            qs = qs.filter(kind__in=v.split(","))
        if v := p.get("status"):
            qs = qs.filter(status__in=v.split(","))
        if v := _int(p.get("vendor")):
            qs = qs.filter(vendor_id=v)
        if v := _int(p.get("account")):
            qs = qs.filter(Q(pay_from_id=v) | Q(expense_account_id=v))
        return qs.order_by("-date", "-id")

    def create(self, request, *args, **kwargs):
        self._need("finance.create")

        def run():
            p = services.record_payment(request.data, request.user)
            return Response(self.get_serializer(p).data, status=201)

        return idempotent(request, "finance-payment", run)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        p = self.get_object()
        services.require_approver(self.acc)
        services.cancel_payment(p, request.user, request.data.get("reason", ""))
        return Response(self.get_serializer(Payment.objects.get(pk=p.pk)).data)


class BudgetViewSet(_Base, viewsets.ModelViewSet):
    model = Budget
    serializer_class = BudgetSerializer
    pagination_class = None

    def get_queryset(self):
        qs = self.scoped().select_related("account", "department", "business_unit")
        if v := self.request.query_params.get("fy"):
            qs = qs.filter(financial_year=v)
        if v := _int(self.request.query_params.get("department")):
            qs = qs.filter(department_id=v)
        return qs.order_by("account__code")

    def create(self, request, *args, **kwargs):
        self._need("finance.create")
        b = services.save_budget(None, request.data, request.user)
        return Response(self.get_serializer(b).data, status=201)

    def update(self, request, *args, **kwargs):
        b = self.get_object()
        self._need("finance.edit", b)
        b = services.save_budget(b, request.data, request.user)
        return Response(self.get_serializer(b).data)

    def perform_destroy(self, b):
        self._need("finance.delete", b)
        log_activity(self.request.user, "budget.deleted", b, label=f"{b.account.name} {b.financial_year}")
        b.delete()


# ------------------------------------------------------------------------------------------------ reports
COMPANY_ONLY = {"trial-balance", "balance-sheet", "gstr1", "gstr3b", "payables", "cash-position"}


class ReportView(APIView):
    permission_classes = [FIN, requires("finance.view")]

    def get(self, request, name: str):
        p = request.query_params
        if name in COMPANY_ONLY:
            require_company(request.user)
            dept = None
        else:
            dept = report_department(request)
        today = timezone.localdate()
        end = _date(p.get("to"), "to", today)
        fy_start, fy_end = reports.fy_bounds(p.get("fy")) if p.get("fy") else reports.fy_bounds(day=end)
        start = _date(p.get("from"), "from", fy_start)
        if start > end:
            raise ValidationError({"from": "The start date is after the end date."})
        if name == "trial-balance":
            data = reports.trial_balance(end=end, start=_date(p.get("from"), "from"))
        elif name == "profit-and-loss":
            data = reports.profit_and_loss(start=start, end=end, department=dept,
                                           by_department=p.get("by") == "department" and dept is None)
        elif name == "balance-sheet":
            data = reports.balance_sheet(end=end)
        elif name == "cash-flow":
            data = reports.cash_flow(start=start, end=end, department=dept)
        elif name == "cash-position":
            data = {"accounts": reports.cash_position(end)}
        elif name == "receivables":
            inv = Invoice.objects.all() if dept is None else Invoice.objects.filter(department=dept)
            data = reports.receivables(on=end, invoices=inv)
        elif name == "payables":
            data = reports.payables(on=end)
        elif name == "collections":
            if not p.get("from"):
                start = end.replace(day=1)
            data = reports.collections(start=start, end=end, department=dept)
        elif name == "budget-vs-actual":
            data = reports.budget_vs_actual(fy=p.get("fy") or _fy_label(end), department=dept, upto=end)
        elif name in ("gstr1", "gstr3b"):
            if not p.get("from"):
                start = end.replace(day=1)
            data = (reports.gstr1 if name == "gstr1" else reports.gstr3b)(start=start, end=end)
        elif name == "summary":
            data = reports.summary(start=start, end=end, department=dept)
        else:
            raise ValidationError({"detail": "Unknown report."})
        if p.get("export") == "csv":
            return _csv(request, name, data)
        return Response(data)


def _fy_label(day: date) -> str:
    from apps.core.numbering import financial_year

    return financial_year(day)


def _csv(request, name: str, data: dict):
    if not access_for(request.user).has("finance.export"):
        raise PermissionDenied("You don't have permission to export finance reports.")
    log_activity(request.user, "report.exported", request.user, report=f"finance.{name}")
    resp = HttpResponse(content_type="text/csv")
    resp["Content-Disposition"] = f'attachment; filename="{name}-{timezone.localdate()}.csv"'
    w = csv.writer(resp)
    rows = data.get("rows") or data.get("invoices") or data.get("bills") or data.get("b2b") or []
    if name == "profit-and-loss":
        w.writerow(["Section", "Group", "Code", "Account", "Amount"])
        for sec in ("income", "expenses"):
            for g in data[sec]["groups"]:
                for r in g["rows"]:
                    w.writerow([sec.title(), g["name"], r["code"], r["name"], r["amount"]])
        w.writerow(["", "", "", "Net profit", data["net_profit"]])
        return resp
    if name == "gstr1":
        w.writerow(["Section", "GSTIN / POS", "Name", "Number", "Date", "Rate", "Taxable", "CGST", "SGST", "IGST"])
        for r in data["b2b"] + data["cdnr"]:
            for rate in r["rates"]:
                w.writerow(["CDNR" if "note_type" in r else "B2B", r["gstin"], r["name"], r["number"], r["date"],
                            rate["rate"], rate["taxable"], rate["cgst"], rate["sgst"], rate["igst"]])
        for r in data["b2cs"]:
            w.writerow(["B2CS", r["place_of_supply"], "", "", "", r["rate"], r["taxable"], r["cgst"], r["sgst"],
                        r["igst"]])
        for r in data["hsn"]:
            w.writerow(["HSN", r["hsn_sac"], "", "", "", r["rate"], r["taxable"], r["cgst"], r["sgst"], r["igst"]])
        return resp
    if rows and isinstance(rows[0], dict):
        keys = [k for k, v in rows[0].items() if not isinstance(v, (dict, list))]
        w.writerow(keys)
        for r in rows:
            w.writerow([r.get(k, "") for k in keys])
    return resp


class SummaryView(APIView):
    """Finance home: headline figures, cash position and what needs attention."""

    permission_classes = [FIN, requires("finance.view")]

    def get(self, request):
        dept = None if company_wide(request.user) else report_department(request)
        today = timezone.localdate()
        start, _ = reports.fy_bounds(day=today)
        month = today.replace(day=1)
        acc = access_for(request.user)
        inv = acc.filter(Invoice.objects.all(), "view")
        bills = acc.filter(Bill.objects.all(), "view")
        return Response({
            "year": reports.summary(start=start, end=today, department=dept),
            "month": reports.profit_and_loss(start=month, end=today, department=dept)["net_profit"],
            "cash": reports.cash_position() if dept is None else [],
            "overdue_invoices": inv.filter(status__in=Invoice.OPEN, due_date__lt=today).count(),
            "overdue_amount": str(sum((i.balance for i in inv.filter(status__in=Invoice.OPEN, due_date__lt=today)),
                                      ledger.ZERO)),
            "draft_invoices": inv.filter(status=Invoice.Status.DRAFT).count(),
            "bills_awaiting_approval": bills.filter(status=Bill.Status.PENDING).count(),
            "bills_due_week": bills.filter(status__in=Bill.OPEN, due_date__lte=today + timedelta(days=7)).count(),
            "company_wide": dept is None,
        })
