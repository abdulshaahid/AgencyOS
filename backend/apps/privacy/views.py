"""Privacy centre API: consents, data-principal requests, retention, breaches and the privacy notice."""

from datetime import timedelta

from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import (
    SAFE_METHODS,
    AllowAny,
    BasePermission,
    IsAuthenticated,
)
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.services import log_activity
from apps.crm.models import Contact
from apps.rbac.engine import access_for

from . import retention, services
from .models import (
    Breach,
    ConsentRecord,
    DataRequest,
    PrivacyNotice,
    Purpose,
)


class PrivacyAccess(BasePermission):
    """Reading needs ``privacy.view``; changing anything needs ``privacy.edit``."""

    message = "You don't have access to the privacy centre."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        acc = access_for(request.user)
        return acc.has("privacy.view") if request.method in SAFE_METHODS else acc.has("privacy.edit")


def _person(u):
    return {"id": u.pk, "full_name": u.full_name, "initials": u.initials} if u else None


def _visible_contact(user, pk, *, edit=False) -> Contact:
    """A contact the user may see (or change). Privacy staff reach every contact."""
    acc = access_for(user)
    qs = Contact.all_objects.all()
    if not acc.has("privacy.edit" if edit else "privacy.view"):
        qs = acc.filter(Contact.objects.all(), "edit" if edit else "view")
    try:
        return qs.get(pk=int(pk))
    except (TypeError, ValueError, Contact.DoesNotExist):
        raise ValidationError({"contact": "Choose a person you can see."})


# ------------------------------------------------------------------ consents
class ConsentSerializer(serializers.ModelSerializer):
    recorded_by = serializers.SerializerMethodField()
    purpose_label = serializers.CharField(source="get_purpose_display", read_only=True)
    method_label = serializers.CharField(source="get_method_display", read_only=True)

    class Meta:
        model = ConsentRecord
        fields = ["id", "contact", "purpose", "purpose_label", "granted", "method", "method_label", "notice_version",
                  "evidence", "recorded_by", "recorded_at"]

    def get_recorded_by(self, o):
        return _person(o.recorded_by)


class ConsentView(APIView):
    """``GET ?contact=`` the current state per purpose plus history; ``POST`` records a grant or withdrawal."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        contact = _visible_contact(request.user, request.query_params.get("contact"))
        history = list(contact.consents.select_related("recorded_by"))
        current = services.current_consents(contact)
        return Response({
            "current": [{"purpose": p, "label": Purpose(p).label,
                         "granted": bool(current[p] and current[p].granted),
                         "since": current[p].recorded_at if current[p] else None} for p in Purpose.values],
            "history": ConsentSerializer(history, many=True).data,
            "anonymised_at": contact.anonymised_at,
        })

    def post(self, request):
        d = request.data
        contact = _visible_contact(request.user, d.get("contact"), edit=True)
        if contact.anonymised_at:
            raise ValidationError({"contact": "This person's details have been erased."})
        purpose = d.get("purpose")
        if purpose not in Purpose.values:
            raise ValidationError({"purpose": "Choose a purpose."})
        method = d.get("method") or ConsentRecord.Method.VERBAL
        if method not in ConsentRecord.Method.values:
            raise ValidationError({"method": "Choose how the consent was given."})
        rec = services.record_consent(contact, purpose, bool(d.get("granted")), method=method, by=request.user,
                                      evidence=str(d.get("evidence") or ""))
        return Response(ConsentSerializer(rec).data, status=201)


# ------------------------------------------------------------------ data-principal requests
class DataRequestSerializer(serializers.ModelSerializer):
    contact_name = serializers.CharField(source="contact.name", read_only=True, default=None)
    assigned_to = serializers.SerializerMethodField()
    completed_by = serializers.SerializerMethodField()
    assigned_to_id = serializers.IntegerField(write_only=True, required=False, allow_null=True)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    has_export = serializers.SerializerMethodField()
    overdue = serializers.SerializerMethodField()

    class Meta:
        model = DataRequest
        fields = ["id", "number", "kind", "kind_label", "status", "status_label", "contact", "contact_name",
                  "requester_name", "requester_email", "requester_phone", "details", "identity_verified",
                  "received_at", "due_on", "overdue", "assigned_to", "assigned_to_id", "resolution", "completed_at",
                  "completed_by", "has_export", "created_at"]
        read_only_fields = ["number", "status", "due_on", "completed_at", "created_at"]

    def get_assigned_to(self, o):
        return _person(o.assigned_to)

    def get_completed_by(self, o):
        return _person(o.completed_by)

    def get_has_export(self, o):
        return bool(o.export_file)

    def get_overdue(self, o):
        return o.status in ("OPEN", "IN_PROGRESS") and o.due_on < timezone.localdate()

    def validate(self, attrs):
        if "assigned_to_id" in attrs:
            from apps.accounts.models import User

            uid = attrs.pop("assigned_to_id")
            attrs["assigned_to"] = User.objects.filter(pk=uid, is_active=True).first() if uid else None
        if self.instance is None and not attrs.get("contact") and not (
                attrs.get("requester_email") or attrs.get("requester_phone")):
            raise ValidationError({"requester_email": "Give an email or phone, or link the person's record."})
        return attrs


class DataRequestViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                         mixins.UpdateModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, PrivacyAccess]
    serializer_class = DataRequestSerializer

    def get_queryset(self):
        qs = DataRequest.objects.select_related("contact", "assigned_to", "completed_by")
        p = self.request.query_params
        if v := p.get("status"):
            qs = qs.filter(status__in=v.split(","))
        if v := p.get("kind"):
            qs = qs.filter(kind=v)
        if v := p.get("search"):
            qs = qs.filter(Q(number__icontains=v) | Q(requester_name__icontains=v) | Q(requester_email__icontains=v))
        return qs

    def perform_create(self, serializer):
        obj = serializer.save(number=services.next_number("DPR"), created_by=self.request.user)
        log_activity(self.request.user, "privacy.request_received", obj, label=obj.number, kind=obj.kind)

    def perform_update(self, serializer):
        if serializer.instance.status in ("COMPLETED", "REJECTED"):
            raise ValidationError({"status": "This request is closed."})
        obj = serializer.save()
        if obj.status == "OPEN":
            obj.status = "IN_PROGRESS"
            obj.save(update_fields=["status", "updated_at"])

    def _open(self):
        obj = self.get_object()
        if obj.status in ("COMPLETED", "REJECTED"):
            raise ValidationError({"status": "This request is closed."})
        return obj

    def _need_contact(self, obj):
        if not obj.contact_id:
            raise ValidationError({"contact": "Link the person's record first."})
        if not obj.identity_verified:
            raise ValidationError({"identity_verified": "Verify the requester's identity first."})
        return obj.contact

    @action(detail=True, methods=["get"])
    def preview(self, request, pk=None):
        obj = self.get_object()
        if not obj.contact_id:
            return Response({"contact": None})
        return Response(services.erasure_summary(obj.contact))

    @action(detail=True, methods=["post"])
    def export(self, request, pk=None):
        obj = self._open()
        services.attach_export(obj, self._need_contact(obj))
        if obj.status == "OPEN":
            obj.status = "IN_PROGRESS"
            obj.save(update_fields=["status", "updated_at"])
        log_activity(request.user, "privacy.export_built", obj, label=obj.number)
        return Response(self.get_serializer(obj).data)

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        obj = self.get_object()
        if not obj.export_file:
            raise ValidationError({"export": "No copy has been built for this request."})
        log_activity(request.user, "privacy.export_downloaded", obj, label=obj.number)
        return FileResponse(obj.export_file.open("rb"), as_attachment=True,
                            filename=f"{obj.number.replace('/', '-')}.json", content_type="application/json")

    @action(detail=True, methods=["post"])
    def erase(self, request, pk=None):
        obj = self._open()
        if obj.kind != "ERASURE":
            raise ValidationError({"kind": "Only an erasure request can erase a person's details."})
        result = services.anonymise_contact(self._need_contact(obj), by=request.user, reason=obj.number)
        obj.status, obj.completed_at, obj.completed_by = "COMPLETED", timezone.now(), request.user
        obj.resolution = obj.resolution or "Personal details erased. Tax records kept as the law requires."
        obj.save()
        return Response({**self.get_serializer(obj).data, "result": result})

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        obj = self._open()
        outcome = request.data.get("outcome")
        resolution = str(request.data.get("resolution") or "").strip()
        if outcome not in ("COMPLETED", "REJECTED"):
            raise ValidationError({"outcome": "Complete or reject the request."})
        if not resolution:
            raise ValidationError({"resolution": "Say what was done, or why it was rejected."})
        if outcome == "COMPLETED" and obj.kind == "ACCESS" and not obj.export_file:
            raise ValidationError({"export": "Build the copy of their data before completing an access request."})
        obj.status, obj.resolution = outcome, resolution
        obj.completed_at, obj.completed_by = timezone.now(), request.user
        obj.save()
        log_activity(request.user, f"privacy.request_{outcome.lower()}", obj, label=obj.number)
        return Response(self.get_serializer(obj).data)


# ------------------------------------------------------------------ retention
class RetentionView(APIView):
    permission_classes = [IsAuthenticated, PrivacyAccess]

    def get(self, request):
        policies = retention.ensure_policies()
        due = retention.run(dry_run=True, keys=[r.key for r in retention.RULES])
        return Response([{
            "key": r.key, "label": r.label, "description": r.description, "action": r.action,
            "default_days": r.default_days, "keep_days": policies[r.key].keep_days, "active": policies[r.key].active,
            "last_run_at": policies[r.key].last_run_at, "last_count": policies[r.key].last_count, "due": due[r.key],
        } for r in retention.RULES])

    def patch(self, request):
        key = request.data.get("key")
        if key not in retention.RULES_BY_KEY:
            raise ValidationError({"key": "Unknown policy."})
        p = retention.ensure_policies()[key]
        if "keep_days" in request.data:
            try:
                days = int(request.data["keep_days"])
            except (TypeError, ValueError):
                raise ValidationError({"keep_days": "Enter a number of days."})
            if not 7 <= days <= 3650 * 2:
                raise ValidationError({"keep_days": "Keep records between 7 days and 20 years."})
            p.keep_days = days
        if "active" in request.data:
            p.active = bool(request.data["active"])
        p.updated_by = request.user
        p.save()
        log_activity(request.user, "privacy.retention_changed", p, label=retention.RULES_BY_KEY[key].label,
                     keep_days=p.keep_days, active=p.active)
        return self.get(request)

    def post(self, request):
        """Run one policy now."""
        key = request.data.get("key")
        if key not in retention.RULES_BY_KEY:
            raise ValidationError({"key": "Unknown policy."})
        n = retention.run([key], user=request.user)[key]
        return Response({"key": key, "count": n})


# ------------------------------------------------------------------ breaches
class BreachSerializer(serializers.ModelSerializer):
    reported_by = serializers.SerializerMethodField()
    board_due_at = serializers.DateTimeField(read_only=True)
    severity_label = serializers.CharField(source="get_severity_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Breach
        fields = ["id", "number", "title", "description", "severity", "severity_label", "status", "status_label",
                  "occurred_at", "detected_at", "data_categories", "affected_count", "actions_taken",
                  "board_notified_at", "principals_notified_at", "board_due_at", "closed_at", "reported_by",
                  "created_at"]
        read_only_fields = ["number", "closed_at", "created_at"]

    def get_reported_by(self, o):
        return _person(o.reported_by)

    def validate(self, attrs):
        occurred = attrs.get("occurred_at", getattr(self.instance, "occurred_at", None))
        detected = attrs.get("detected_at", getattr(self.instance, "detected_at", None)) or timezone.now()
        if occurred and occurred > detected:
            raise ValidationError({"occurred_at": "A breach can't happen after it was detected."})
        if detected > timezone.now():
            raise ValidationError({"detected_at": "Detection can't be in the future."})
        return attrs


class BreachViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                    mixins.UpdateModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, PrivacyAccess]
    serializer_class = BreachSerializer

    def get_queryset(self):
        qs = Breach.objects.select_related("reported_by")
        if v := self.request.query_params.get("status"):
            qs = qs.filter(status__in=v.split(","))
        return qs

    def perform_create(self, serializer):
        obj = serializer.save(number=services.next_number("BR"), reported_by=self.request.user)
        log_activity(self.request.user, "privacy.breach_logged", obj, label=obj.number, severity=obj.severity)

    def perform_update(self, serializer):
        before = serializer.instance.status
        obj = serializer.save()
        if obj.status == "CLOSED" and before != "CLOSED":
            obj.closed_at = timezone.now()
            obj.save(update_fields=["closed_at"])
        log_activity(self.request.user, "privacy.breach_updated", obj, label=obj.number, status=obj.status)


# ------------------------------------------------------------------ privacy notice
class NoticeSerializer(serializers.ModelSerializer):
    class Meta:
        model = PrivacyNotice
        fields = ["id", "version", "body", "grievance_officer", "grievance_email", "published_at", "created_at"]
        read_only_fields = ["published_at", "created_at"]


class PublicNoticeView(APIView):
    """The published notice, for public forms, the portal and the payment page."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        n = PrivacyNotice.current()
        if not n:
            return Response({"version": None, "body": "", "grievance_officer": "", "grievance_email": ""})
        from apps.orgs.models import Organisation

        org = Organisation.objects.first()
        return Response({**NoticeSerializer(n).data, "organisation": org.legal_name or org.name if org else ""})


class NoticeViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.UpdateModelMixin,
                    viewsets.GenericViewSet):
    """Drafts can be edited; a published version is frozen. Publishing a new version replaces the old one."""

    permission_classes = [IsAuthenticated, PrivacyAccess]
    serializer_class = NoticeSerializer
    queryset = PrivacyNotice.objects.all()

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    def perform_update(self, serializer):
        if serializer.instance.published_at:
            raise ValidationError({"version": "A published notice can't change. Write a new version."})
        serializer.save()

    @action(detail=True, methods=["post"])
    def publish(self, request, pk=None):
        n = get_object_or_404(PrivacyNotice, pk=pk)
        if n.published_at:
            raise ValidationError({"version": "Already published."})
        if not n.body.strip():
            raise ValidationError({"body": "Write the notice first."})
        n.published_at = timezone.now()
        n.save(update_fields=["published_at"])
        log_activity(request.user, "privacy.notice_published", n, label=f"Privacy notice {n.version}")
        return Response(NoticeSerializer(n).data)


class SummaryView(APIView):
    permission_classes = [IsAuthenticated, PrivacyAccess]

    def get(self, request):
        today = timezone.localdate()
        open_q = DataRequest.objects.filter(status__in=["OPEN", "IN_PROGRESS"])
        open_breaches = Breach.objects.exclude(status="CLOSED")
        return Response({
            "open_requests": open_q.count(),
            "overdue_requests": open_q.filter(due_on__lt=today).count(),
            "open_breaches": open_breaches.count(),
            "board_overdue": sum(1 for b in open_breaches
                                 if not b.board_notified_at and b.board_due_at < timezone.now()),
            "notice_version": getattr(PrivacyNotice.current(), "version", None),
            "consents_30d": ConsentRecord.objects.filter(recorded_at__gte=timezone.now() - timedelta(days=30)).count(),
        })


class PeopleLookupView(APIView):
    """Find the data principal behind a request by name, email or phone, across every division."""

    permission_classes = [IsAuthenticated, PrivacyAccess]

    def get(self, request):
        from apps.crm import normalize

        q = (request.query_params.get("search") or "").strip()
        if len(q) < 2:
            return Response([])
        cond = Q(name__icontains=q) | Q(email_normalized=normalize.email(q))
        if phone := normalize.phone(q):
            cond |= Q(phone_normalized=phone)
        rows = Contact.all_objects.filter(cond).order_by("name")[:20]
        return Response([{"id": c.pk, "name": c.name, "email": c.email, "phone": c.phone,
                          "anonymised": bool(c.anonymised_at)} for c in rows])
