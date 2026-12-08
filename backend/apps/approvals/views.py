from decimal import Decimal

from django.db.models import Q
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.core.services import diff_instance, log_activity, snapshot
from apps.rbac.drf import requires
from apps.rbac.engine import access_for
from apps.rbac.registry import ALL

from . import engine
from .models import ApprovalAction, ApprovalDelegation, ApprovalPolicy, ApprovalRequest, Kind
from .serializers import DelegationSerializer, PolicySerializer, RequestSerializer

# Requests anyone may raise by hand (the rest are raised by their modules).
MANUAL_KINDS = {Kind.EXPENSE, Kind.PURCHASE, Kind.FINANCIAL_ADJUSTMENT}


class ApprovalRequestViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                             viewsets.GenericViewSet):
    serializer_class = RequestSerializer

    def get_queryset(self):
        user = self.request.user
        acc = access_for(user)
        base = ApprovalRequest.objects.select_related("requester", "department", "policy").prefetch_related(
            "pending_approvers", "actions__actor", "actions__on_behalf_of")
        # Waiting for me / my own requests are always visible; oversight needs approvals.view scope.
        qs = base.filter(pk__in=acc.filter(ApprovalRequest.objects.all(), "view").values("pk")) \
            if acc.has("approvals.view") else base.filter(Q(requester=user) | Q(pending_approvers=user)).distinct()
        p = self.request.query_params
        box = p.get("box")
        if box == "pending":
            qs = qs.filter(status=ApprovalRequest.Status.PENDING, pending_approvers=user)
        elif box == "mine":
            qs = qs.filter(requester=user)
        elif box == "decided":
            qs = qs.filter(actions__actor=user, actions__decision__in=[ApprovalAction.Decision.APPROVED,
                                                                      ApprovalAction.Decision.REJECTED]).distinct()
        if p.get("kind"):
            qs = qs.filter(kind__in=p["kind"].split(","))
        if p.get("status"):
            qs = qs.filter(status__in=p["status"].split(","))
        return qs.order_by("-created_at")

    def create(self, request, *args, **kwargs):
        kind = request.data.get("kind")
        if kind not in MANUAL_KINDS:
            raise ValidationError({"kind": "Raise this type of request from its own module."})
        title = (request.data.get("title") or "").strip()
        if not title:
            raise ValidationError({"title": "Give the request a title."})
        try:
            amount = request.data.get("amount")
            amount = None if amount in (None, "") else Decimal(str(amount))
        except Exception:  # noqa: BLE001
            raise ValidationError({"amount": "Enter an amount."})
        if amount is None or amount <= 0:
            raise ValidationError({"amount": "Enter an amount above zero."})
        req = engine.submit(kind, requester=request.user, title=title, amount=amount,
                            description=request.data.get("description", ""))
        return Response(self.get_serializer(req).data, status=201)

    def _decide(self, request, decision):
        req = self.get_object()
        req = engine.decide(req, request.user, decision, request.data.get("comment", ""))
        return Response(self.get_serializer(self.get_queryset().get(pk=req.pk)).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._decide(request, ApprovalAction.Decision.APPROVED)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._decide(request, ApprovalAction.Decision.REJECTED)

    @action(detail=True, methods=["post"])
    def comment(self, request, pk=None):
        return self._decide(request, ApprovalAction.Decision.COMMENTED)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        req = engine.cancel(self.get_object(), request.user, request.data.get("comment", ""))
        return Response(self.get_serializer(req).data)

    @action(detail=False, methods=["get"])
    def counts(self, request):
        user = request.user
        return Response({"pending": ApprovalRequest.objects.filter(status=ApprovalRequest.Status.PENDING,
                                                                   pending_approvers=user).count()})


class ApprovalPolicyViewSet(viewsets.ModelViewSet):
    serializer_class = PolicySerializer
    permission_classes = [requires("approvals.view", "approvals.edit")]
    pagination_class = None

    def get_queryset(self):
        qs = ApprovalPolicy.objects.select_related("department").prefetch_related("steps__role", "steps__user")
        if k := self.request.query_params.get("kind"):
            qs = qs.filter(kind=k)
        return qs

    def _need(self):
        if not access_for(self.request.user).has("approvals.edit", ALL):
            raise PermissionDenied("Only management can change the delegation of authority.")

    def perform_create(self, serializer):
        self._need()
        p = serializer.save(updated_by=self.request.user)
        log_activity(self.request.user, "approval_policy.created", p, label=p.name)

    def perform_update(self, serializer):
        self._need()
        before = snapshot(serializer.instance)
        p = serializer.save(updated_by=self.request.user)
        log_activity(self.request.user, "approval_policy.updated", p, changes=diff_instance(before, p),
                     steps=[{"type": s.approver_type, "role": s.role_id, "user": s.user_id} for s in p.steps.all()])

    def perform_destroy(self, p):
        self._need()
        log_activity(self.request.user, "approval_policy.deleted", p, label=p.name)
        p.delete()

    @action(detail=False, methods=["get"])
    def catalogue(self, request):
        from .models import ApprovalStep

        return Response({"kinds": [{"value": v, "label": l, "manual": v in MANUAL_KINDS} for v, l in Kind.choices],
                         "approver_types": [{"value": v, "label": l} for v, l in ApprovalStep.Approver.choices]})


class ApprovalDelegationViewSet(viewsets.ModelViewSet):
    serializer_class = DelegationSerializer
    pagination_class = None

    def _admin(self):
        return access_for(self.request.user).has("approvals.edit", ALL)

    def get_queryset(self):
        qs = ApprovalDelegation.objects.select_related("user", "delegate")
        if self._admin() and self.request.query_params.get("all") == "1":
            return qs
        u = self.request.user
        return qs.filter(Q(user=u) | Q(delegate=u))

    def perform_create(self, serializer):
        user = serializer.validated_data.get("user") or self.request.user
        if user.pk != self.request.user.pk and not self._admin():
            raise PermissionDenied("You can only delegate your own approvals.")
        if serializer.validated_data["delegate"].pk == user.pk:
            raise ValidationError({"delegate_id": "Choose someone else."})
        d = serializer.save(user=user, created_by=self.request.user)
        engine.refresh_delegates()
        log_activity(self.request.user, "approval.delegated", d, label=f"{user.full_name} → {d.delegate.full_name}")

    def perform_update(self, serializer):
        if serializer.instance.user_id != self.request.user.pk and not self._admin():
            raise PermissionDenied("You can only change your own delegations.")
        serializer.save()
        engine.refresh_delegates()

    def perform_destroy(self, d):
        if d.user_id != self.request.user.pk and not self._admin():
            raise PermissionDenied("You can only remove your own delegations.")
        d.delete()
        engine.refresh_delegates()
