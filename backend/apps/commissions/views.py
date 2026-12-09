from datetime import date

from django.db import transaction
from django.db.models import Count, Sum
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.flags import feature_required
from apps.core.services import log_activity
from apps.rbac.drf import requires
from apps.rbac.engine import access_for

from . import services
from .models import Commission, CommissionPlan, Partner, Referral

FIN = feature_required("finance")


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _date(v, field):
    if v in (None, ""):
        return None
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        raise ValidationError({field: "Use YYYY-MM-DD."})


def _approver(user):
    acc = access_for(user)
    if not (acc.superuser or acc.has("finance.approve")):
        raise PermissionDenied("Only finance approvers can do this.")


# ------------------------------------------------------------------ plans
class PlanSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True, default=None)
    business_unit_name = serializers.CharField(source="business_unit.name", read_only=True, default=None)

    class Meta:
        model = CommissionPlan
        fields = ["id", "name", "department", "department_name", "business_unit", "business_unit_name", "basis",
                  "rate", "min_amount", "effective_from", "effective_to", "is_active", "created_at"]

    def validate(self, data):
        bu, dept = data.get("business_unit"), data.get("department")
        if bu and dept and bu.department_id != dept.pk:
            raise ValidationError({"business_unit": "This business unit is in another department."})
        if bu and not dept:
            data["department"] = bu.department
        f, t = data.get("effective_from"), data.get("effective_to")
        if f and t and t < f:
            raise ValidationError({"effective_to": "The end date is before the start."})
        return data


class PlanViewSet(viewsets.ModelViewSet):
    serializer_class = PlanSerializer
    permission_classes = [FIN, requires("finance.view")]
    queryset = CommissionPlan.objects.select_related("department", "business_unit")

    def perform_create(self, s):
        _approver(self.request.user)
        p = s.save(created_by=self.request.user)
        log_activity(self.request.user, "commission_plan.created", p, rate=str(p.rate))

    def perform_update(self, s):
        _approver(self.request.user)
        p = s.save()
        log_activity(self.request.user, "commission_plan.updated", p, rate=str(p.rate))

    def perform_destroy(self, p):
        _approver(self.request.user)
        if Commission.objects.filter(plan=p).exists():
            raise ValidationError("Commissions were earned under this plan; switch it off instead.")
        log_activity(self.request.user, "commission_plan.deleted", p)
        p.delete()


# ------------------------------------------------------------------ partners & referrals
class PartnerSerializer(serializers.ModelSerializer):
    referrals = serializers.IntegerField(read_only=True, source="n_referrals", default=0)
    owner_name = serializers.CharField(source="owner.full_name", read_only=True, default=None)

    class Meta:
        model = Partner
        fields = ["id", "name", "kind", "email", "phone", "department", "rate", "is_active", "notes", "owner",
                  "owner_name", "referrals", "created_at"]
        read_only_fields = ["owner"]


class PartnerViewSet(viewsets.ModelViewSet):
    serializer_class = PartnerSerializer
    permission_classes = [IsAuthenticated, requires("leads.view")]
    search_fields = ["name", "email", "phone"]

    def get_queryset(self):
        qs = access_for(self.request.user).filter(Partner.objects.all(), "view").select_related("owner").annotate(
            n_referrals=Count("referrals", distinct=True))
        if self.request.query_params.get("active") == "1":
            qs = qs.filter(is_active=True)
        return qs

    def _rate_guard(self, s, before=None):
        rate = s.validated_data.get("rate")
        if rate is not None and rate != (before.rate if before else 0):
            _approver(self.request.user)

    def perform_create(self, s):
        if not access_for(self.request.user).has("leads.create"):
            raise PermissionDenied("You can't add partners.")
        self._rate_guard(s)
        dept = s.validated_data.get("department") or self.request.user.department
        p = s.save(owner=self.request.user, department=dept)
        log_activity(self.request.user, "partner.created", p)

    def perform_update(self, s):
        if not access_for(self.request.user).can("edit", s.instance):
            raise PermissionDenied("You can't change this partner.")
        self._rate_guard(s, s.instance)
        p = s.save()
        log_activity(self.request.user, "partner.updated", p)

    def perform_destroy(self, p):
        if not access_for(self.request.user).can("delete", p):
            raise PermissionDenied("You can't delete this partner.")
        if p.referrals.exists() or p.commissions.exists():
            raise ValidationError("This partner has referrals; mark them inactive instead.")
        log_activity(self.request.user, "partner.deleted", p)
        p.delete()


class ReferralSerializer(serializers.ModelSerializer):
    partner_name = serializers.CharField(source="partner.name", read_only=True)
    contact_name = serializers.CharField(source="contact.name", read_only=True)

    class Meta:
        model = Referral
        fields = ["id", "partner", "partner_name", "contact", "contact_name", "lead", "department", "note",
                  "created_at"]
        read_only_fields = ["department"]


class ReferralViewSet(viewsets.ModelViewSet):
    serializer_class = ReferralSerializer
    permission_classes = [IsAuthenticated, requires("leads.view")]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        qs = access_for(self.request.user).filter(Referral.objects.all(), "view").select_related("partner", "contact")
        if v := _int(self.request.query_params.get("partner")):
            qs = qs.filter(partner_id=v)
        if v := _int(self.request.query_params.get("contact")):
            qs = qs.filter(contact_id=v)
        return qs

    def perform_create(self, s):
        acc = access_for(self.request.user)
        partner, contact = s.validated_data["partner"], s.validated_data["contact"]
        if not acc.can("view", partner):
            raise ValidationError({"partner": "Choose a partner you can see."})
        if not acc.can("edit", contact):
            raise ValidationError({"contact": "Choose a contact you manage."})
        if Referral.objects.filter(contact=contact).exists():
            raise ValidationError({"contact": "This contact is already credited to a partner."})
        s.save(owner=self.request.user, department=contact.department)
        log_activity(self.request.user, "referral.created", contact, label=contact.name, partner=partner.name)

    def perform_destroy(self, r):
        if not access_for(self.request.user).can("delete", r):
            raise PermissionDenied("You can't remove this referral.")
        if Commission.objects.filter(partner=r.partner, contact=r.contact, status__in=["APPROVED", "PAID"]).exists():
            raise ValidationError("Referral fees have been paid for this contact.")
        log_activity(self.request.user, "referral.removed", r.contact, label=r.contact.name)
        r.delete()


# ------------------------------------------------------------------ commissions
class CommissionSerializer(serializers.ModelSerializer):
    earner_name = serializers.CharField(read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True, default=None)
    plan_name = serializers.CharField(source="plan.name", read_only=True, default=None)
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Commission
        fields = ["id", "earner", "user", "partner", "earner_name", "plan", "plan_name", "source_type", "source_id",
                  "source_label", "source_link", "date", "department", "department_name", "base_amount", "rate",
                  "amount", "status", "status_label", "approved_at", "paid_on", "journal", "payment_journal", "note"]
        read_only_fields = fields


class CommissionViewSet(viewsets.ReadOnlyModelViewSet):
    """Finance sees commissions in its scope; a salesperson sees their own."""

    serializer_class = CommissionSerializer
    permission_classes = [FIN]

    def get_queryset(self):
        p = self.request.query_params
        qs = access_for(self.request.user).filter(Commission.objects.all(), "view").select_related(
            "user", "partner", "plan", "department")
        for key, field in (("status", "status__in"), ("earner", "earner__in")):
            if v := p.get(key):
                qs = qs.filter(**{field: v.split(",")})
        for key in ("user", "partner", "department"):
            if v := _int(p.get(key)):
                qs = qs.filter(**{f"{key}_id": v})
        if p.get("mine") == "1":
            qs = qs.filter(user=self.request.user)
        if v := _date(p.get("from"), "from"):
            qs = qs.filter(date__gte=v)
        if v := _date(p.get("to"), "to"):
            qs = qs.filter(date__lte=v)
        return qs

    def list(self, request, *args, **kwargs):
        resp = super().list(request, *args, **kwargs)
        totals = {r["status"]: r["t"] for r in self.filter_queryset(self.get_queryset()).order_by().values(
            "status").annotate(t=Sum("amount"))}
        resp.data["totals"] = {k: str(v) for k, v in totals.items()}
        return resp

    def _picked(self, request, *statuses):
        ids = [i for i in (_int(x) for x in request.data.get("ids") or []) if i]
        if not ids:
            raise ValidationError({"ids": "Pick at least one commission."})
        items = list(self.get_queryset().filter(pk__in=ids, status__in=statuses).select_related("user", "partner"))
        if not items:
            raise ValidationError({"ids": "None of those can be processed."})
        return items

    @action(detail=False, methods=["post"])
    def accrue(self, request):
        acc = access_for(request.user)
        if not (acc.superuser or acc.has("finance.create")):
            raise PermissionDenied("You can't calculate commissions.")
        start, end = _date(request.data.get("from"), "from"), _date(request.data.get("to"), "to")
        if not start or not end:
            raise ValidationError("Give the from and to dates.")
        with transaction.atomic():
            out = services.accrue(start, end, request.user)
        return Response(out)

    @action(detail=False, methods=["post"])
    def approve(self, request):
        _approver(request.user)
        items = self._picked(request, Commission.Status.ACCRUED)
        if any(c.user_id == request.user.pk for c in items):
            raise PermissionDenied("You can't approve your own commission.")
        return Response({"approved": services.approve(items, request.user)})

    @action(detail=False, methods=["post"])
    def pay(self, request):
        from apps.finance.models import Account

        _approver(request.user)
        if not access_for(request.user).has("finance.create"):
            raise PermissionDenied("You can't record payments.")
        items = self._picked(request, Commission.Status.APPROVED)
        acct = Account.objects.filter(pk=_int(request.data.get("pay_from_id"))).first()
        return Response({"paid": services.pay(items, request.user, pay_from=acct,
                                              paid_on=_date(request.data.get("paid_on"), "paid_on"),
                                              reference=str(request.data.get("reference") or "")[:80])})

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        _approver(request.user)
        c = services.cancel(self.get_object(), request.user, request.data.get("reason", ""))
        return Response(self.get_serializer(c).data)
