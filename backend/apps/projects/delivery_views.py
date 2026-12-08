"""API for IT project extensions: milestones, deliverables, bugs, payments and expenses (Stage 2)."""

from datetime import date

from django.db import transaction
from django.db.models import Count, Max, Q
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.core.flags import feature_required
from apps.core.idempotency import idempotent
from apps.core.models import ActivityLog
from apps.core.serializers import ActivityLogSerializer
from apps.core.services import diff_instance, log_activity, snapshot
from apps.rbac.drf import requires
from apps.rbac.engine import access_for

from . import billing, delivery
from .access import can_manage_project, visible_projects
from .models import Deliverable, Issue, Milestone, ProjectExpense, ProjectPayment
from .serializers import (DeliverableSerializer, ExpenseSerializer, IssueSerializer, IssueWriteSerializer,
                          MilestoneSerializer, PaymentSerializer, ReceiptSerializer)

IT = feature_required("it-projects")


def _date(value, field):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ValidationError({field: "Use YYYY-MM-DD."})


def _project_param(request, required=False):
    pid = request.query_params.get("project")
    if not pid:
        if required:
            raise ValidationError({"project": "Pass ?project=<id>."})
        return None
    try:
        return int(pid)
    except ValueError:
        raise ValidationError({"project": "Not a project id."})


class _Child(viewsets.ModelViewSet):
    """Scoped by the parent project; writes need the project manager."""

    permission_classes = [IT, requires("projects.view")]
    model = None
    verb = ""

    def base(self):
        return access_for(self.request.user).filter(self.model.objects.all(), "view")

    def get_queryset(self):
        qs = self.base()
        if pid := _project_param(self.request):
            qs = qs.filter(project_id=pid)
        return qs

    def _check_project(self, project):
        if not visible_projects(self.request.user).filter(pk=project.pk).exists():
            raise ValidationError({"project_id": "Unknown project."})
        delivery.require_manager(self.request.user, project)

    def perform_create(self, serializer):
        self._check_project(serializer.validated_data["project"])
        obj = serializer.save(**({"created_by": self.request.user}
                                 if hasattr(self.model, "created_by_id") else {}))
        log_activity(self.request.user, f"{self.verb}.created", obj, project=obj.project, label=str(obj))
        return obj

    def perform_update(self, serializer):
        delivery.require_manager(self.request.user, serializer.instance.project)
        before = snapshot(serializer.instance)
        obj = serializer.save()
        log_activity(self.request.user, f"{self.verb}.updated", obj, project=obj.project, label=str(obj),
                     changes=diff_instance(before, obj))

    def perform_destroy(self, instance):
        delivery.require_manager(self.request.user, instance.project)
        log_activity(self.request.user, f"{self.verb}.deleted", instance, project=instance.project, label=str(instance))
        instance.delete()


class MilestoneViewSet(_Child):
    serializer_class = MilestoneSerializer
    model, verb = Milestone, "milestone"
    pagination_class = None

    def get_queryset(self):
        return super().get_queryset().select_related("project").annotate(
            task_total=Count("tasks", distinct=True),
            task_done=Count("tasks", filter=Q(tasks__status="DONE"), distinct=True),
            deliverable_total=Count("deliverables", distinct=True),
            deliverable_approved=Count("deliverables", filter=Q(deliverables__status="APPROVED"), distinct=True),
            open_issues=Count("issues", filter=Q(issues__status__in=Issue.OPEN_STATUSES), distinct=True))

    def perform_create(self, serializer):
        project = serializer.validated_data["project"]
        if "position" not in serializer.validated_data:
            top = project.milestones.aggregate(m=Max("position"))["m"]
            serializer.validated_data["position"] = 0 if top is None else top + 1
        super().perform_create(serializer)

    def perform_destroy(self, instance):
        if instance.status == Milestone.Status.COMPLETED:
            raise ValidationError("A completed milestone can't be deleted.")
        if instance.payments.exclude(received_amount=0).exists():
            raise ValidationError("Money has been received against this milestone.")
        super().perform_destroy(instance)

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        m = delivery.complete_milestone(self.get_object(), request.user, _date(request.data.get("completed_on"),
                                                                                "completed_on"))
        return Response(self.get_serializer(self.get_queryset().get(pk=m.pk)).data)

    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):
        m = delivery.reopen_milestone(self.get_object(), request.user)
        return Response(self.get_serializer(self.get_queryset().get(pk=m.pk)).data)

    @action(detail=False, methods=["post"])
    def reorder(self, request):
        pid = request.data.get("project_id")
        project = visible_projects(request.user).filter(pk=pid).first() if str(pid).isdigit() else None
        if project is None:
            raise ValidationError({"project_id": "Unknown project."})
        delivery.require_manager(request.user, project)
        ids = [int(i) for i in request.data.get("ids", [])]
        with transaction.atomic():
            for pos, mid in enumerate(ids):
                Milestone.objects.filter(project=project, pk=mid).update(position=pos)
        return Response(status=204)


class DeliverableViewSet(_Child):
    serializer_class = DeliverableSerializer
    model, verb = Deliverable, "deliverable"
    pagination_class = None

    def get_queryset(self):
        return super().get_queryset().select_related("project", "milestone", "submitted_by", "recorded_by")

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        d = delivery.submit_deliverable(self.get_object(), request.user, request.data.get("note", ""))
        return Response(self.get_serializer(d).data)

    @action(detail=True, methods=["post"])
    def decide(self, request, pk=None):
        rating = request.data.get("rating")
        d = delivery.record_decision(
            self.get_object(), request.user, approved=request.data.get("decision") == "APPROVED",
            client_name=request.data.get("client_name", ""), note=request.data.get("note", ""),
            decided_on=_date(request.data.get("decided_on"), "decided_on"),
            rating=int(rating) if rating not in (None, "") else None)
        return Response(self.get_serializer(d).data)


class IssueViewSet(viewsets.ModelViewSet):
    permission_classes = [IT, requires("projects.view")]
    search_fields = ["title", "description"]
    ordering_fields = ["created_at", "updated_at", "severity"]

    def get_serializer_class(self):
        return IssueWriteSerializer if self.action in ("create", "update", "partial_update") else IssueSerializer

    def get_queryset(self):
        p, user = self.request.query_params, self.request.user
        qs = access_for(user).filter(Issue.objects.all(), "view").select_related(
            "project", "reported_by", "assignee", "task__project", "milestone", "fixed_by", "closed_by").annotate(
            ticket_count=Count("tickets", distinct=True))
        if pid := _project_param(self.request):
            qs = qs.filter(project_id=pid)
        if p.get("open") == "1":
            qs = qs.filter(status__in=Issue.OPEN_STATUSES)
        for f in ("status", "severity", "source"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}__in": v.split(",")})
        if a := p.get("assignee"):
            qs = qs.filter(assignee=user) if a == "me" else qs.filter(assignee__isnull=True) if a == "none" \
                else qs.filter(assignee_id=a)
        if m := p.get("milestone"):
            qs = qs.filter(milestone_id=m)
        return qs.order_by("-created_at")

    def _out(self, issue):
        return IssueSerializer(self.get_queryset().get(pk=issue.pk), context={"request": self.request}).data

    def create(self, request, *args, **kwargs):
        s = IssueWriteSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        project = s.validated_data["project"]
        if not visible_projects(request.user).filter(pk=project.pk).exists():
            raise ValidationError({"project_id": "Unknown project."})
        d = s.validated_data
        issue = delivery.report_issue(project, request.user, title=d["title"], description=d.get("description", ""),
                                      steps=d.get("steps", ""), severity=d.get("severity", "MAJOR"),
                                      source=d.get("source", "QA"), environment=d.get("environment", ""),
                                      assignee=d.get("assignee"), task=d.get("task"), milestone=d.get("milestone"))
        return Response(self._out(issue), status=201)

    def update(self, request, *args, **kwargs):
        issue = self.get_object()
        manage = can_manage_project(request.user, issue.project)
        if not (manage or issue.assignee_id == request.user.pk or issue.reported_by_id == request.user.pk):
            raise PermissionDenied("Only the project manager, the reporter or the assignee can edit this bug.")
        s = IssueWriteSerializer(issue, data=request.data, partial=True, context={"request": request})
        s.is_valid(raise_exception=True)
        if "assignee" in s.validated_data and s.validated_data["assignee"] != issue.assignee and not manage:
            raise PermissionDenied("Only the project manager can reassign bugs.")
        before = snapshot(issue)
        issue = s.save()
        log_activity(request.user, "issue.updated", issue, project=issue.project, label=issue.code,
                     changes=diff_instance(before, issue))
        return Response(self._out(issue))

    def destroy(self, request, *args, **kwargs):
        issue = self.get_object()
        delivery.require_manager(request.user, issue.project)
        if issue.tickets.exists():
            raise ValidationError("Support tickets point at this bug. Close it instead.")
        log_activity(request.user, "issue.deleted", issue, project=issue.project, label=issue.code)
        issue.delete()
        return Response(status=204)

    @action(detail=True, methods=["post"])
    def move(self, request, pk=None):
        issue = delivery.move_issue(self.get_object(), request.user, request.data.get("action", ""),
                                    request.data.get("note", ""))
        return Response(self._out(issue))

    @action(detail=True, methods=["get"])
    def activity(self, request, pk=None):
        issue = self.get_object()
        qs = ActivityLog.objects.filter(target_type="issue", target_id=issue.pk).select_related("actor")[:50]
        return Response(ActivityLogSerializer(qs, many=True).data)


class PaymentViewSet(_Child):
    """The client payment schedule. Only revenue viewers see it."""

    serializer_class = PaymentSerializer
    model, verb = ProjectPayment, "project_payment"
    pagination_class = None

    def get_queryset(self):
        if not billing.sees_money(self.request.user):
            return ProjectPayment.objects.none()
        return super().get_queryset().select_related("project", "milestone").prefetch_related("receipts__recorded_by")

    def _check_project(self, project):
        if not visible_projects(self.request.user).filter(pk=project.pk).exists():
            raise ValidationError({"project_id": "Unknown project."})
        billing.require_plan(self.request.user, project)

    def perform_update(self, serializer):
        billing.require_plan(self.request.user, serializer.instance.project)
        if serializer.instance.status == ProjectPayment.Status.CANCELLED:
            raise ValidationError("This payment was cancelled.")
        before = snapshot(serializer.instance)
        pay = serializer.save()
        billing.refresh_status(pay)
        pay.save(update_fields=["status"])
        log_activity(self.request.user, "project_payment.updated", pay, project=pay.project, label=pay.label,
                     changes=diff_instance(before, pay))

    def perform_destroy(self, instance):
        billing.require_plan(self.request.user, instance.project)
        if instance.receipts.exists():
            raise ValidationError("Money has been received against this payment; cancel it instead.")
        log_activity(self.request.user, "project_payment.deleted", instance, project=instance.project,
                     label=instance.label)
        instance.delete()

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        pay = self.get_object()
        billing.require_plan(request.user, pay.project)
        if pay.receipts.exists():
            raise ValidationError("Money has been received against this payment.")
        pay.status = ProjectPayment.Status.CANCELLED
        pay.save(update_fields=["status", "updated_at"])
        log_activity(request.user, "project_payment.cancelled", pay, project=pay.project, label=pay.label)
        return Response(self.get_serializer(pay).data)

    @action(detail=True, methods=["post"])
    def receive(self, request, pk=None):
        pay = self.get_object()

        def run():
            r = billing.record_receipt(pay, request.user, amount=request.data.get("amount"),
                                       received_on=_date(request.data.get("received_on"), "received_on"),
                                       mode=request.data.get("mode", "BANK"),
                                       reference=request.data.get("reference", ""))
            return Response(ReceiptSerializer(r).data, status=201)

        return idempotent(request, f"project-payment:{pay.pk}:receive", run)


class ExpenseViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                     viewsets.GenericViewSet):
    """Project expense claims. Revenue viewers see every claim; others see their own."""

    permission_classes = [IT, requires("projects.view")]
    serializer_class = ExpenseSerializer
    pagination_class = None

    def get_queryset(self):
        user = self.request.user
        qs = access_for(user).filter(ProjectExpense.objects.all(), "view").select_related("submitted_by", "project")
        if not billing.sees_money(user):
            qs = qs.filter(submitted_by=user)
        if pid := _project_param(self.request):
            qs = qs.filter(project_id=pid)
        return qs

    def create(self, request, *args, **kwargs):
        pid = request.data.get("project_id")
        project = visible_projects(request.user).filter(pk=pid).first() if str(pid).isdigit() else None
        if project is None:
            raise ValidationError({"project_id": "Unknown project."})
        s = ExpenseSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        exp = billing.claim_expense(project, request.user, date=d["date"], category=d.get("category", "OTHER"),
                                    description=d["description"], amount=d["amount"], vendor=d.get("vendor", ""))
        return Response(ExpenseSerializer(exp).data, status=201)
