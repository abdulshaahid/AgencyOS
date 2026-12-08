from datetime import date

from django.db import transaction
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.accounts.models import User
from apps.core.flags import feature_required
from apps.core.services import diff_instance, log_activity, snapshot
from apps.crm.views import covers_unit
from apps.rbac.drf import check_version, requires
from apps.rbac.engine import access_for

from . import services
from .models import Contract, Quotation
from .serializers import ContractSerializer, QuotationListSerializer, QuotationSerializer

IT = feature_required("it-projects")


def _date(value, field):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ValidationError({field: "Use YYYY-MM-DD."})


class _SalesViewSet(viewsets.ModelViewSet):
    permission_classes = [IT, requires("sales.view")]
    model = None
    verb = ""

    @property
    def acc(self):
        return access_for(self.request.user)

    def scoped(self):
        return self.acc.filter(self.model.objects.all(), "view")

    def _need_edit(self, obj):
        if not self.acc.can("edit", obj):
            raise PermissionDenied("You can't change this.")

    def _place(self, d: dict) -> None:
        """Department/unit default from the linked lead, project or client, else the creator's own."""
        for src in ("lead", "project", "client"):
            linked = d.get(src)
            if linked is not None and d.get("department") is None:
                d["department"] = linked.department
                d["business_unit"] = d.get("business_unit") or linked.business_unit
        if d.get("department") is None:
            d["department"] = self.request.user.department
            d["business_unit"] = d.get("business_unit") or self.request.user.business_unit
        acc = self.acc
        if not acc.has("sales.create"):
            raise PermissionDenied("You can't create quotations or contracts.")
        own = d["department"] is not None and d["department"].pk == self.request.user.department_id
        if not own and not covers_unit(acc, "sales.edit", d["department"], d.get("business_unit")):
            raise PermissionDenied(f"You can't create these for {d['department'].name}.")
        for src in ("lead", "project", "client"):
            linked = d.get(src)
            if linked is not None and not acc.can("view", linked):
                raise ValidationError({f"{src}_id": f"Unknown {src}."})

    def perform_destroy(self, instance):
        self._need_edit(instance)
        if instance.status != "DRAFT":
            raise ValidationError("Only drafts can be deleted; cancel it instead.")
        log_activity(self.request.user, f"{self.verb}.deleted", instance, label=instance.number)
        instance.delete()


class QuotationViewSet(_SalesViewSet):
    model, verb = Quotation, "quotation"
    search_fields = ["title", "number", "client__name", "lead__name", "lead__company"]
    ordering_fields = ["created_at", "total", "issue_date", "valid_until"]

    def get_serializer_class(self):
        return QuotationListSerializer if self.action == "list" else QuotationSerializer

    def get_queryset(self):
        p = self.request.query_params
        qs = self.scoped().select_related("department", "business_unit", "owner", "client", "lead", "contact",
                                          "project", "previous")
        if self.action != "list":
            qs = qs.prefetch_related("lines")
        for f in ("status",):
            if v := p.get(f):
                qs = qs.filter(status__in=v.split(","))
        for f in ("lead", "client", "project", "department", "business_unit"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}_id": v})
        if p.get("mine") == "1":
            qs = qs.filter(owner=self.request.user)
        if p.get("open") == "1":
            qs = qs.filter(status__in=Quotation.OPEN)
        return qs

    def _out(self, q, status=200):
        return Response(QuotationSerializer(self.get_queryset().get(pk=q.pk), context={"request": self.request}).data,
                        status=status)

    def create(self, request, *args, **kwargs):
        s = QuotationSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        d = dict(s.validated_data)
        self._place(d)
        if d.get("lead") is not None and d.get("client") is None and d["lead"].account_id:
            d["client"] = d["lead"].account
        d["payment_plan"] = services.validate_plan(d.get("payment_plan"))
        with transaction.atomic():
            q = Quotation.objects.create(number=services.quotation_number(d["department"]), owner=request.user,
                                         created_by=request.user, updated_by=request.user, **d)
            services.set_lines(q, request.data.get("lines") or [])
            services.recalc(q)
        log_activity(request.user, "quotation.created", q, label=q.number)
        return self._out(q, 201)

    def update(self, request, *args, **kwargs):
        q = self.get_object()
        self._need_edit(q)
        if q.status not in Quotation.EDITABLE:
            raise ValidationError("Only drafts can be edited. Revise the quotation to change it.")
        check_version(request, q)
        s = QuotationSerializer(q, data=request.data, partial=True, context={"request": request})
        s.is_valid(raise_exception=True)
        if "department" in s.validated_data and s.validated_data["department"] != q.department:
            raise ValidationError({"department_id": "A quotation can't move to another department."})
        before = snapshot(q)
        with transaction.atomic():
            if "payment_plan" in s.validated_data:
                s.validated_data["payment_plan"] = services.validate_plan(s.validated_data["payment_plan"])
            q = s.save(updated_by=request.user)
            if "lines" in request.data:
                services.set_lines(q, request.data.get("lines") or [])
            services.recalc(q)
        log_activity(request.user, "quotation.updated", q, label=q.number, changes=diff_instance(before, q))
        return self._out(q)

    def _act(self, fn, *args, **kwargs):
        q = self.get_object()
        self._need_edit(q)
        return self._out(fn(q, self.request.user, *args, **kwargs))

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        return self._act(services.submit_quotation)

    @action(detail=True, methods=["post"])
    def send(self, request, pk=None):
        return self._act(services.send_quotation)

    @action(detail=True, methods=["post"])
    def decide(self, request, pk=None):
        decision = request.data.get("decision")
        if decision not in ("ACCEPTED", "DECLINED"):
            raise ValidationError({"decision": "Use ACCEPTED or DECLINED."})
        return self._act(services.decide_quotation, accepted=decision == "ACCEPTED", note=request.data.get("note", ""))

    @action(detail=True, methods=["post"])
    def revise(self, request, pk=None):
        q = self.get_object()
        self._need_edit(q)
        return self._out(services.revise_quotation(q, request.user), 201)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return self._act(services.cancel_quotation, request.data.get("note", ""))

    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        q = self.get_object()
        resp = HttpResponse(services.quotation_pdf(q), content_type="application/pdf")
        resp["Content-Disposition"] = f'inline; filename="{q.number.replace("/", "-")}.pdf"'
        log_activity(request.user, "quotation.downloaded", q, label=q.number)
        return resp

    @action(detail=True, methods=["post"], url_path="start-project")
    def start_project(self, request, pk=None):
        q = self.get_object()
        self._need_edit(q)
        acc = self.acc
        if not acc.has("projects.create"):
            raise PermissionDenied("You can't create projects.")
        manager = request.user
        if mid := request.data.get("manager_id"):
            if not acc.has("projects.assign"):
                raise PermissionDenied("You can't choose another project manager.")
            manager = User.objects.with_permission("projects.edit").filter(pk=mid, is_active=True).first()
            if manager is None:
                raise ValidationError({"manager_id": "That person can't manage projects."})
        project = services.start_project(
            q, request.user, name=request.data.get("name", ""), key=request.data.get("key", ""), manager=manager,
            start_date=_date(request.data.get("start_date"), "start_date"),
            due_date=_date(request.data.get("due_date"), "due_date"),
            member_ids=[int(i) for i in request.data.get("member_ids", []) if str(i).isdigit()])
        return Response({"project_id": project.pk}, status=201)

    @action(detail=False, methods=["get"])
    def summary(self, request):
        qs = self.get_queryset()
        rows = qs.values("status").annotate(n=Count("pk"), value=Sum("total"))
        by = {r["status"]: {"count": r["n"], "value": str(r["value"] or 0)} for r in rows}
        sent = qs.filter(status__in=["SENT", "ACCEPTED", "DECLINED", "EXPIRED"])
        accepted = qs.filter(status="ACCEPTED")
        return Response({"by_status": by,
                         "win_rate": round(100 * accepted.count() / sent.count()) if sent.exists() else None,
                         "accepted_value": str(accepted.aggregate(t=Sum("total"))["t"] or 0)})


class ContractViewSet(_SalesViewSet):
    model, verb = Contract, "contract"
    serializer_class = ContractSerializer
    search_fields = ["title", "number", "client__name"]
    ordering_fields = ["created_at", "value", "start_date", "end_date"]

    def get_queryset(self):
        p = self.request.query_params
        qs = self.scoped().select_related("department", "business_unit", "owner", "client", "project", "quotation",
                                          "sla_policy").annotate(ticket_count=Count("tickets", distinct=True))
        for f in ("status", "kind"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}__in": v.split(",")})
        for f in ("client", "project", "department"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}_id": v})
        if p.get("current") == "1":
            qs = qs.filter(status="ACTIVE").exclude(end_date__lt=timezone.localdate())
        return qs.order_by("-created_at", "-id")  # the ticket count's GROUP BY drops Meta.ordering

    def perform_create(self, serializer):
        d = serializer.validated_data
        self._place(d)
        q = d.get("quotation")
        if q is not None:
            if not self.acc.can("view", q):
                raise ValidationError({"quotation_id": "Unknown quotation."})
            d.setdefault("value", q.taxable)
            d.setdefault("project", q.project)
        c = serializer.save(number=services.contract_number(d["department"]), owner=self.request.user,
                            created_by=self.request.user, updated_by=self.request.user)
        log_activity(self.request.user, "contract.created", c, label=c.number)

    def perform_update(self, serializer):
        c = serializer.instance
        self._need_edit(c)
        if c.status != Contract.Status.DRAFT:
            editable = {"end_date", "sla_policy", "support_hours_per_month", "payment_terms", "scope", "project"}
            changed = {k for k, v in serializer.validated_data.items() if getattr(c, k) != v}
            if changed - editable:
                raise ValidationError("Only drafts can change their value, client or dates. Renewals and SLA "
                                      "changes are allowed on approved contracts.")
        check_version(self.request, c)
        before = snapshot(c)
        c = serializer.save(updated_by=self.request.user)
        log_activity(self.request.user, "contract.updated", c, label=c.number, changes=diff_instance(before, c))

    def _act(self, fn, **kwargs):
        c = self.get_object()
        self._need_edit(c)
        c = fn(c, self.request.user, **kwargs)
        return Response(ContractSerializer(self.get_queryset().get(pk=c.pk), context={"request": self.request}).data)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        return self._act(services.submit_contract)

    @action(detail=True, methods=["post"])
    def sign(self, request, pk=None):
        signed_on = _date(request.data.get("signed_on"), "signed_on") or timezone.localdate()
        return self._act(services.sign_contract, signed_on=signed_on, signatory=request.data.get("signatory", ""))

    @action(detail=True, methods=["post"])
    def end(self, request, pk=None):
        return self._act(services.end_contract, completed=request.data.get("outcome") == "COMPLETED",
                         reason=request.data.get("reason", ""))

