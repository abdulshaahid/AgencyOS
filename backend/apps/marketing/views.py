from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.core.flags import feature_required
from apps.core.services import diff_instance, log_activity, snapshot
from apps.crm.views import covers_unit
from apps.rbac.drf import check_version, requires
from apps.rbac.engine import access_for

from . import distribution, metrics
from .models import Campaign, DistributionRule, SalesTarget
from .serializers import CampaignSerializer, DistributionRuleSerializer, SalesTargetSerializer


class _Scoped(viewsets.ModelViewSet):
    module = ""
    model = None
    verb = ""

    def base(self):
        return self.model.objects.select_related("department", "business_unit", "owner")

    def get_queryset(self):
        return access_for(self.request.user).filter(self.base(), "view")

    def create(self, request, *args, **kwargs):
        if not access_for(request.user).has(f"{self.module}.create"):
            raise PermissionDenied("You don't have permission to create this.")
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        if not access_for(request.user).has(f"{self.module}.edit"):
            raise PermissionDenied("You don't have permission to edit this.")
        return super().update(request, *args, **kwargs)

    def _covers(self, data, action_name, instance=None):
        acc = access_for(self.request.user)
        if not acc.has(f"{self.module}.{action_name}"):
            raise PermissionDenied(f"You don't have permission to {action_name} this.")
        if instance is not None and not acc.can(action_name, instance):
            raise PermissionDenied(f"You don't have permission to {action_name} this.")
        dept = data.get("department", getattr(instance, "department", None))
        bu = data.get("business_unit", getattr(instance, "business_unit", None))
        if dept is not None and not covers_unit(acc, f"{self.module}.{action_name if action_name != 'create' else 'edit'}",
                                                dept, bu) and not (
                instance is None and dept.pk == self.request.user.department_id):
            raise PermissionDenied(f"You can't manage this for {dept.name}.")

    def perform_create(self, serializer):
        d = serializer.validated_data
        if d.get("department") is None and "department" in [f.name for f in self.model._meta.fields]:
            d["department"] = self.request.user.department
        self._covers(d, "create")
        try:
            with transaction.atomic():
                obj = serializer.save(owner=self.request.user, created_by=self.request.user,
                                      updated_by=self.request.user)
        except IntegrityError:
            raise ValidationError("A record like this already exists.")
        log_activity(self.request.user, f"{self.verb}.created", obj, label=str(obj))

    def perform_update(self, serializer):
        self._covers(serializer.validated_data, "edit", serializer.instance)
        check_version(self.request, serializer.instance)
        before = snapshot(serializer.instance)
        obj = serializer.save(updated_by=self.request.user)
        log_activity(self.request.user, f"{self.verb}.updated", obj, changes=diff_instance(before, obj))

    def perform_destroy(self, obj):
        acc = access_for(self.request.user)
        if not (acc.has(f"{self.module}.delete") or acc.has(f"{self.module}.edit")) or not acc.can("edit", obj):
            raise PermissionDenied("You can't delete this.")
        log_activity(self.request.user, f"{self.verb}.deleted", obj, label=str(obj))
        obj.delete()


class CampaignViewSet(_Scoped):
    serializer_class = CampaignSerializer
    permission_classes = [feature_required("central-sales", "crm"), requires("marketing.view")]
    module, model, verb = "marketing", Campaign, "campaign"

    def get_queryset(self):
        qs = super().get_queryset().prefetch_related("target_departments")
        p = self.request.query_params
        if p.get("status"):
            qs = qs.filter(status__in=p["status"].split(","))
        if p.get("channel"):
            qs = qs.filter(channel__in=p["channel"].split(","))
        if q := p.get("q", "").strip():
            qs = qs.filter(name__icontains=q)
        return qs.distinct()

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if self.action in ("list", "retrieve"):
            page_qs = self.get_queryset()
            ctx["stats"] = metrics.campaign_stats(list(page_qs[:500]))
        return ctx

    def perform_destroy(self, obj):
        if obj.leads.exists():
            raise ValidationError("Leads came from this campaign; mark it completed instead.")
        super().perform_destroy(obj)


class DistributionRuleViewSet(_Scoped):
    serializer_class = DistributionRuleSerializer
    permission_classes = [feature_required("central-sales", "crm"), requires("marketing.view", "leads.assign")]
    module, model, verb = "marketing", DistributionRule, "distribution_rule"
    pagination_class = None

    def get_queryset(self):
        acc = access_for(self.request.user)
        qs = self.base().prefetch_related("members").select_related("last_assigned")
        if acc.has("marketing.view"):
            return acc.filter(qs, "view")
        # Lead assigners (e.g. department heads) see the rules that route into their departments.
        depts = {d for g in acc.grants.get("leads.assign", ()) for d in g.departments}
        return qs.filter(department_id__in=depts)

    @action(detail=False, methods=["post"])
    def test(self, request):
        """Dry run: which rule and person would get a lead like this? (Does not move the round-robin pointer.)"""
        from apps.crm.models import LeadSource
        from apps.orgs.models import BusinessUnit, Department

        d = request.data
        data = {"department": Department.objects.filter(pk=d.get("department_id")).first(),
                "business_unit": BusinessUnit.objects.filter(pk=d.get("business_unit_id")).first(),
                "source": LeadSource.objects.filter(pk=d.get("source_id")).first(),
                "campaign": Campaign.objects.filter(pk=d.get("campaign_id")).first(),
                "city": d.get("city", ""), "interest": d.get("interest", ""), "utm": d.get("utm") or {}}
        for rule in DistributionRule.objects.filter(is_active=True).order_by("position", "pk"):
            if distribution.matches(rule, data):
                user = distribution.choose(rule)
                return Response({"rule": {"id": rule.pk, "name": rule.name},
                                 "user": {"id": user.pk, "full_name": user.full_name} if user else None})
        return Response({"rule": None, "user": None})


class SalesTargetViewSet(_Scoped):
    serializer_class = SalesTargetSerializer
    permission_classes = [feature_required("crm", "central-sales", "academy"), requires("kpi.view")]
    module, model, verb = "kpi", SalesTarget, "target"

    def base(self):
        return SalesTarget.objects.select_related("department", "business_unit", "team", "user", "owner")

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get("period_start"):
            qs = qs.filter(period_start=p["period_start"])
        if p.get("current") == "1":
            today = timezone.localdate()
            month = today.replace(day=1)
            q_month = today.replace(day=1, month=((today.month - 1) // 3) * 3 + 1)
            qs = qs.filter(period_start__in=[month, q_month])
        if p.get("mine") == "1":
            qs = qs.filter(user=self.request.user)
        if p.get("level"):
            lvl = p["level"]
            qs = qs.filter(user__isnull=lvl != "user")
            if lvl == "team":
                qs = qs.filter(team__isnull=False)
            elif lvl == "business_unit":
                qs = qs.filter(team__isnull=True, business_unit__isnull=False)
            elif lvl == "department":
                qs = qs.filter(team__isnull=True, business_unit__isnull=True)
        return qs
