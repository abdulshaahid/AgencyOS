from datetime import timedelta

from django.db.models import Avg, Count, F
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.accounts.models import User
from apps.core.flags import feature_required
from apps.core.services import diff_instance, log_activity, snapshot
from apps.crm.views import covers_unit
from apps.rbac.drf import requires
from apps.rbac.engine import access_for
from apps.rbac.registry import ALL

from . import services
from .models import SlaPolicy, SupportTicket
from .serializers import SlaPolicySerializer, TicketReplySerializer, TicketSerializer, TicketWriteSerializer

IT = feature_required("it-projects")
S = SupportTicket.Status


class TicketViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IT, requires("support.view")]
    serializer_class = TicketSerializer
    search_fields = ["subject", "number", "client__name", "requester_name"]
    ordering_fields = ["created_at", "updated_at", "resolution_due_at", "priority"]

    def get_queryset(self):
        p, user = self.request.query_params, self.request.user
        qs = services.visible_tickets(user).select_related(
            "client", "project", "contract", "sla_policy", "assignee", "owner", "department", "issue__project")
        if p.get("open") == "1":
            qs = qs.filter(status__in=SupportTicket.OPEN_STATUSES)
        for f in ("status", "priority", "category", "channel"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}__in": v.split(",")})
        for f in ("client", "project", "contract", "department"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}_id": v})
        if a := p.get("assignee"):
            qs = qs.filter(assignee=user) if a == "me" else qs.filter(assignee__isnull=True) if a == "none" \
                else qs.filter(assignee_id=a)
        if p.get("breached") == "1":
            qs = qs.filter(services.breached_q())
        if p.get("at_risk") == "1":  # open, running, due within 2 hours
            soon = timezone.now() + timedelta(hours=2)
            qs = qs.filter(status__in=[S.NEW, S.IN_PROGRESS], resolution_breached_at__isnull=True,
                           resolution_due_at__lte=soon)
        order = p.get("ordering")
        if not order:
            qs = qs.order_by(F("resolution_due_at").asc(nulls_last=True)) if p.get("open") == "1" \
                else qs.order_by("-created_at")
        return qs

    def _out(self, t, status=200):
        return Response(TicketSerializer(self.get_queryset().get(pk=t.pk), context={"request": self.request}).data,
                        status=status)

    def _edit(self):
        t = self.get_object()
        if not access_for(self.request.user).can("edit", t):
            raise PermissionDenied("You can't work on this ticket.")
        return t

    def create(self, request, *args, **kwargs):
        acc = access_for(request.user)
        if not acc.has("support.create"):
            raise PermissionDenied("You can't raise support tickets.")
        s = TicketWriteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        project, client = d.get("project_id"), d.get("client_id")
        if project is not None and not acc.can("view", project):
            raise ValidationError({"project_id": "Unknown project."})
        if client is not None and project is None and not acc.can("view", client):
            raise ValidationError({"client_id": "Unknown client."})
        if d.get("assignee_id") is not None and d["assignee_id"].pk != request.user.pk and not acc.has("support.assign"):
            raise PermissionDenied("You can't assign tickets to other people.")
        t = services.create_ticket(
            request.user, subject=d["subject"], description=d.get("description", ""), client=client, project=project,
            priority=d["priority"], category=d["category"], channel=d["channel"], assignee=d.get("assignee_id"),
            requester_name=d.get("requester_name", ""), requester_email=d.get("requester_email", ""),
            requester_phone=d.get("requester_phone", ""))
        return self._out(t, 201)

    def partial_update(self, request, pk=None):
        """Edit the subject and description (status, priority and assignee have their own actions)."""
        t = self._edit()
        before = snapshot(t)
        for f in ("subject", "description", "category", "requester_name", "requester_email", "requester_phone"):
            if f in request.data:
                setattr(t, f, str(request.data[f] or "")[:SupportTicket._meta.get_field(f).max_length or 10000])
        if not t.subject.strip():
            raise ValidationError({"subject": "Give the ticket a subject."})
        t.updated_by = request.user
        t.save()
        log_activity(request.user, "ticket.updated", t, label=t.number, changes=diff_instance(before, t))
        return self._out(t)

    @action(detail=True, methods=["get", "post"])
    def replies(self, request, pk=None):
        if request.method == "GET":
            t = self.get_object()
            return Response(TicketReplySerializer(t.replies.select_related("author"), many=True).data)
        t = self._edit()
        r = services.reply(t, request.user, request.data.get("body", ""), internal=bool(request.data.get("internal")))
        return Response(TicketReplySerializer(r).data, status=201)

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        return self._out(services.set_status(self._edit(), request.user, request.data.get("status", ""),
                                             request.data.get("note", "") or ""))

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        t = self._edit()
        if not access_for(request.user).has("support.assign"):
            raise PermissionDenied("You can't assign tickets.")
        uid = request.data.get("assignee_id")
        user = User.objects.filter(pk=uid, is_active=True).first() if uid else None
        if uid and user is None:
            raise ValidationError({"assignee_id": "Unknown person."})
        return self._out(services.assign(t, request.user, user))

    @action(detail=True, methods=["post"])
    def priority(self, request, pk=None):
        return self._out(services.change_priority(self._edit(), request.user, request.data.get("priority", "")))

    @action(detail=True, methods=["post"])
    def rate(self, request, pk=None):
        try:
            score = int(request.data.get("csat"))
        except (TypeError, ValueError):
            raise ValidationError({"csat": "Give a score from 1 to 5."})
        return self._out(services.rate(self._edit(), request.user, score, request.data.get("comment", "")))

    @action(detail=True, methods=["post"], url_path="raise-bug")
    def raise_bug(self, request, pk=None):
        t = self._edit()
        services.raise_issue(t, request.user, severity=request.data.get("severity", "MAJOR"))
        return self._out(t)

    @action(detail=False, methods=["get"])
    def summary(self, request):
        qs = services.visible_tickets(request.user)
        open_ = qs.filter(status__in=SupportTicket.OPEN_STATUSES)
        since = timezone.now() - timedelta(days=30)
        recent = qs.filter(created_at__gte=since)
        responded = recent.filter(first_responded_at__isnull=False)
        resolved = qs.filter(resolved_at__gte=since)
        met = resolved.filter(resolution_breached_at__isnull=True, resolved_at__lte=F("resolution_due_at"))
        avg = responded.annotate(gap=F("first_responded_at") - F("created_at")).aggregate(a=Avg("gap"))["a"]
        return Response({
            "open": open_.count(), "unassigned": open_.filter(assignee__isnull=True).count(),
            "mine": open_.filter(assignee=request.user).count(),
            "breached": open_.filter(services.breached_q()).count(),
            "waiting": open_.filter(status=S.WAITING).count(),
            "by_priority": {r["priority"]: r["n"] for r in open_.values("priority").annotate(n=Count("pk"))},
            "last_30_days": {
                "created": recent.count(), "resolved": resolved.count(),
                "resolution_sla_met": round(100 * met.count() / resolved.count()) if resolved.exists() else None,
                "avg_first_response_minutes": round(avg.total_seconds() / 60) if avg else None,
                "csat": round(float(resolved.exclude(csat__isnull=True).aggregate(a=Avg("csat"))["a"] or 0), 1)
                or None,
            },
        })


class SlaPolicyViewSet(viewsets.ModelViewSet):
    """SLA targets. Everyone with support access reads them; department-wide support editors change their
    department's policies, organisation-wide editors the shared ones."""

    permission_classes = [IT, requires("support.view")]
    serializer_class = SlaPolicySerializer
    pagination_class = None

    def get_queryset(self):
        return SlaPolicy.objects.select_related("department").annotate(contract_count=Count("contracts"))

    def _guard(self, department):
        acc = access_for(self.request.user)
        ok = acc.level("support.edit") >= ALL if department is None else covers_unit(acc, "support.edit", department)
        if not ok:
            raise PermissionDenied("You can't change SLA policies here.")

    def _single_default(self, policy):
        if policy.is_default:
            SlaPolicy.objects.filter(department=policy.department, is_default=True).exclude(pk=policy.pk) \
                .update(is_default=False)

    def perform_create(self, serializer):
        self._guard(serializer.validated_data.get("department"))
        p = serializer.save()
        self._single_default(p)
        log_activity(self.request.user, "sla_policy.created", p, label=p.name)

    def perform_update(self, serializer):
        self._guard(serializer.instance.department)
        if "department" in serializer.validated_data:
            self._guard(serializer.validated_data["department"])
        before = snapshot(serializer.instance)
        p = serializer.save()
        self._single_default(p)
        log_activity(self.request.user, "sla_policy.updated", p, label=p.name, changes=diff_instance(before, p))

    def perform_destroy(self, instance):
        self._guard(instance.department)
        if instance.contracts.exists():
            raise ValidationError("Contracts use this policy; switch it off instead.")
        log_activity(self.request.user, "sla_policy.deleted", instance, label=instance.name)
        instance.delete()

