from datetime import date, timedelta

from django.db import transaction
from django.db.models import Count, Prefetch, Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.flags import feature_required
from apps.core.services import diff_instance, log_activity, snapshot
from apps.crm.views import covers_unit
from apps.documents.models import ChecklistTemplate, DocStatus
from apps.documents.views import DocumentActionsMixin, VisaViewSetBase
from apps.orgs.models import Department
from apps.rbac.drf import check_version, requires
from apps.rbac.engine import access_for

from . import services
from .models import (AdmissionApplication, Applicant, ApplicantDocument, CounsellingSession, Destination,
                     Institution, Program, ServiceFee, ServiceFeePayment, StudentVisa)
from .serializers import (AdmissionSerializer, ApplicantListSerializer, ApplicantSerializer, InstitutionSerializer,
                          ProgramSerializer, ServiceFeeSerializer, SessionSerializer, StudentVisaSerializer)

EDU = feature_required("admissions")
S = AdmissionApplication.Status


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


def _department_for_new(request):
    acc, user = access_for(request.user), request.user
    if not acc.has("admissions.create"):
        raise PermissionDenied("You can't add admissions records.")
    dept_id = _int(request.data.get("department_id"))
    dept = Department.objects.filter(pk=dept_id).first() if dept_id else user.department
    if dept is None:
        raise ValidationError({"department_id": "Choose the division."})
    if dept.pk != user.department_id and not covers_unit(acc, "admissions.edit", dept):
        raise PermissionDenied(f"You can't add records to {dept.name}.")
    return dept


def visible_institutions(user):
    """The institution catalogue: what the viewer's scope covers, plus everything listed by their own division
    (counsellors place students at institutions their head added; commissions stay behind the fee field)."""
    acc = access_for(user)
    if not acc.has("admissions.view"):
        return Institution.objects.none()
    scoped = acc.filter(Institution.objects.all(), "view").values("pk")
    return Institution.objects.filter(Q(pk__in=scoped) | Q(department_id=user.department_id))


class _Scoped:
    permission_classes = [EDU, requires("admissions.view")]
    model = None

    @property
    def acc(self):
        return access_for(self.request.user)

    def scoped(self):
        return self.acc.filter(self.model.objects.all(), "view")

    def _edit(self, obj=None):
        obj = obj or self.get_object()
        if not self.acc.can("edit", obj):
            raise PermissionDenied("You can't change this.")
        return obj


class InstitutionViewSet(_Scoped, viewsets.ModelViewSet):
    model = Institution
    serializer_class = InstitutionSerializer
    search_fields = ["name", "city", "country"]
    ordering_fields = ["name", "created_at"]

    def get_queryset(self):
        p = self.request.query_params
        qs = visible_institutions(self.request.user).select_related("department", "owner").annotate(
            program_count=Count("programs", filter=Q(programs__is_active=True)))
        if v := p.get("country"):
            qs = qs.filter(country__iexact=v)
        if v := p.get("department"):
            qs = qs.filter(department_id=v)
        if p.get("partner") == "1":
            qs = qs.filter(is_partner=True)
        if p.get("active") == "1":
            qs = qs.filter(is_active=True)
        return qs.order_by("name", "id") if not p.get("ordering") else qs

    def perform_create(self, serializer):
        dept = _department_for_new(self.request)
        i = serializer.save(department=dept, owner=self.request.user, created_by=self.request.user,
                            updated_by=self.request.user)
        log_activity(self.request.user, "institution.created", i, label=i.name)

    def perform_update(self, serializer):
        self._edit(serializer.instance)
        check_version(self.request, serializer.instance)
        before = snapshot(serializer.instance)
        i = serializer.save(updated_by=self.request.user)
        log_activity(self.request.user, "institution.updated", i, label=i.name, changes=diff_instance(before, i))

    def perform_destroy(self, instance):
        if not self.acc.can("delete", instance):
            raise PermissionDenied("You can't delete institutions.")
        if instance.applications.exists():
            raise ValidationError("Students have applied here; mark it inactive instead.")
        log_activity(self.request.user, "institution.deleted", instance, label=instance.name)
        instance.delete()


class ProgramViewSet(viewsets.ModelViewSet):
    """Programmes of institutions the viewer can see; changing them needs edit access to the institution."""

    permission_classes = [EDU, requires("admissions.view")]
    serializer_class = ProgramSerializer
    search_fields = ["name", "discipline", "institution__name"]

    def get_queryset(self):
        p = self.request.query_params
        qs = Program.objects.filter(institution__in=visible_institutions(self.request.user)).select_related("institution")
        for f in ("institution", "level"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}_id" if f == "institution" else f: v})
        if v := p.get("country"):
            qs = qs.filter(institution__country__iexact=v)
        if v := p.get("department"):
            qs = qs.filter(institution__department_id=v)
        if p.get("active") == "1":
            qs = qs.filter(is_active=True, institution__is_active=True)
        return qs.order_by("institution__name", "name", "id")

    def _guard(self, institution):
        acc = access_for(self.request.user)
        if not visible_institutions(self.request.user).filter(pk=institution.pk).exists():
            raise ValidationError({"institution_id": "Unknown institution."})
        if not acc.can("edit", institution):
            raise PermissionDenied("You can't change this institution's programmes.")

    def perform_create(self, serializer):
        self._guard(serializer.validated_data["institution"])
        p = serializer.save()
        log_activity(self.request.user, "program.created", p.institution, label=p.name)

    def perform_update(self, serializer):
        self._guard(serializer.instance.institution)
        if "institution" in serializer.validated_data:
            self._guard(serializer.validated_data["institution"])
        p = serializer.save()
        log_activity(self.request.user, "program.updated", p.institution, label=p.name)

    def perform_destroy(self, instance):
        self._guard(instance.institution)
        if instance.applications.exists():
            raise ValidationError("Students have applied to this programme; switch it off instead.")
        log_activity(self.request.user, "program.deleted", instance.institution, label=instance.name)
        instance.delete()


class ApplicantViewSet(DocumentActionsMixin, _Scoped, viewsets.ModelViewSet):
    model = Applicant
    doc_model, doc_owner_field, identity_field = ApplicantDocument, "applicant", "admissions.id_documents"
    search_fields = ["contact__name", "code", "contact__phone", "contact__email"]
    ordering_fields = ["created_at", "registered_on", "next_follow_up_on"]

    def checklist_args(self, obj):
        return {"department": obj.department, "applies_to": ChecklistTemplate.AppliesTo.APPLICANT,
                "track": obj.destination, "country": ""}

    def get_serializer_class(self):
        return ApplicantListSerializer if self.action == "list" else ApplicantSerializer

    def get_queryset(self):
        p = self.request.query_params
        qs = self.scoped().select_related("contact", "owner", "department", "lead")
        if self.action == "list":
            out_q = Q(documents__is_required=True) & ~Q(documents__status__in=[DocStatus.VERIFIED, DocStatus.WAIVED])
            qs = qs.annotate(
                open_applications=Count("applications", filter=Q(applications__status__in=AdmissionApplication.OPEN),
                                        distinct=True),
                offers=Count("applications", filter=Q(applications__status__in=AdmissionApplication.OFFERS),
                             distinct=True),
                docs_outstanding=Count("documents", filter=out_q, distinct=True))
        for f in ("status", "destination", "level_sought"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}__in": v.split(",")})
        for f in ("department", "owner"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}_id": v})
        if p.get("mine") == "1":
            qs = qs.filter(owner=self.request.user)
        if p.get("active") == "1":
            qs = qs.filter(status__in=Applicant.ACTIVE)
        if p.get("follow_up_due") == "1":
            qs = qs.filter(next_follow_up_on__lte=timezone.localdate())
        return qs.order_by("-created_at", "-id") if not p.get("ordering") else qs

    def _out(self, a, status=200):
        return Response(ApplicantSerializer(self.get_queryset().get(pk=a.pk), context={"request": self.request}).data,
                        status=status)

    def create(self, request, *args, **kwargs):
        from apps.crm import services as crm

        dept = _department_for_new(request)
        owner = None
        if oid := request.data.get("owner_id"):
            owner = User.objects.filter(pk=_int(oid), is_active=True).first()
            if owner is None:
                raise ValidationError({"owner_id": "Choose an active person."})
            if owner.pk != request.user.pk and not self.acc.has("admissions.assign"):
                raise PermissionDenied("You can't assign students to other counsellors.")
        s = ApplicantSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        dest = request.data.get("destination") or ""
        if dest and dest not in Destination.values:
            raise ValidationError({"destination": "Abroad or India?"})
        with transaction.atomic():
            contact, lead = crm.person_from(request.user, request.data, department=dept, what="student")
            a = services.register(request.user, contact=contact, lead=lead, department=dept, owner=owner,
                                  destination=dest, fields=dict(s.validated_data))
        return self._out(a, 201)

    def update(self, request, *args, **kwargs):
        a = self._edit()
        check_version(request, a)
        before = snapshot(a)
        s = ApplicantSerializer(a, data=request.data, partial=True, context={"request": request})
        s.is_valid(raise_exception=True)
        a = s.save(updated_by=request.user)
        log_activity(request.user, "applicant.updated", a, label=a.code, changes=diff_instance(before, a))
        return self._out(a)

    def destroy(self, request, *args, **kwargs):
        a = self.get_object()
        if not self.acc.can("delete", a):
            raise PermissionDenied("You can't delete students.")
        if a.applications.exists() or a.service_fees.exists() or a.visas.exists():
            raise ValidationError("This student has applications, fees or visa cases; close the file instead.")
        log_activity(request.user, "applicant.deleted", a, label=a.code)
        a.delete()
        return Response(status=204)

    @action(detail=True, methods=["get", "post"])
    def sessions(self, request, pk=None):
        if request.method == "GET":
            a = self.get_object()
            return Response(SessionSerializer(a.sessions.select_related("counsellor"), many=True).data)
        a = self._edit()
        data = dict(request.data.items())
        if request.data.get("held_at"):
            held = parse_datetime(str(request.data["held_at"]))
            if held is None:
                raise ValidationError({"held_at": "Use an ISO date and time."})
            data["held_at"] = held if timezone.is_aware(held) else timezone.make_aware(held)
        data["next_follow_up_on"] = _date(request.data.get("next_follow_up_on"), "next_follow_up_on")
        s = services.log_session(a, request.user, data)
        return Response(SessionSerializer(s).data, status=201)

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        a = self._edit()
        return self._out(services.set_status(a, request.user, request.data.get("status", ""),
                                             request.data.get("note", "")))

    @action(detail=True, methods=["post"])
    def joined(self, request, pk=None):
        a = self._edit()
        return self._out(services.mark_joined(a, request.user, _date(request.data.get("joined_on"), "joined_on")))

    @action(detail=True, methods=["get", "post"])
    def fees(self, request, pk=None):
        a = self.get_object()
        if request.method == "GET":
            return Response(ServiceFeeSerializer(a.service_fees.prefetch_related("payments__received_by")
                                                 .select_related("applicant__contact"), many=True,
                                                 context={"request": request}).data)
        self._edit(a)
        if not self.acc.can_edit_field("admissions.fees"):
            raise PermissionDenied("You can't record service fees.")
        data = dict(request.data.items())
        data["due_on"] = _date(request.data.get("due_on"), "due_on")
        fee = services.add_fee(request.user, a, data)
        return Response(ServiceFeeSerializer(fee, context={"request": request}).data, status=201)


class AdmissionViewSet(_Scoped, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    model = AdmissionApplication
    serializer_class = AdmissionSerializer
    search_fields = ["applicant__contact__name", "applicant__code", "program__name", "institution__name", "reference"]
    ordering_fields = ["created_at", "status_changed_at", "offer_expires_on"]

    def get_queryset(self):
        p = self.request.query_params
        qs = self.scoped().select_related("applicant__contact", "program", "institution", "owner") \
            .prefetch_related(Prefetch("applicant__visas", StudentVisa.objects.order_by("-created_at")))
        if v := p.get("status"):
            qs = qs.filter(status__in=v.split(","))
        if p.get("open") == "1":
            qs = qs.filter(status__in=AdmissionApplication.OPEN)
        for f in ("applicant", "institution", "program", "department"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}_id": v})
        if v := p.get("intake"):
            qs = qs.filter(intake__iexact=v)
        if v := p.get("country"):
            qs = qs.filter(institution__country__iexact=v)
        if p.get("mine") == "1":
            qs = qs.filter(Q(owner=self.request.user) | Q(applicant__owner=self.request.user))
        return qs.order_by("-created_at", "-id") if not p.get("ordering") else qs

    def _out(self, app, status=200):
        return Response(self.get_serializer(self.get_queryset().get(pk=app.pk)).data, status=status)

    def create(self, request, *args, **kwargs):
        a = self.acc.filter(Applicant.objects.all(), "view").filter(pk=_int(request.data.get("applicant_id"))).first()
        if a is None:
            raise ValidationError({"applicant_id": "Unknown student."})
        if not self.acc.can("edit", a):
            raise PermissionDenied("You can't apply on this student's behalf.")
        program = Program.objects.filter(pk=_int(request.data.get("program_id")),
                                         institution__in=visible_institutions(request.user)) \
            .select_related("institution").first()
        if program is None:
            raise ValidationError({"program_id": "Unknown programme."})
        app = services.add_application(request.user, a, program, request.data.get("intake", ""))
        return self._out(app, 201)

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        app = self._edit()
        services.move(app, request.user, request.data.get("status", ""), request.data)
        return self._out(app)

    def partial_update(self, request, pk=None):
        app = self._edit()
        before = snapshot(app)
        for f in ("reference", "offer_conditions"):
            if f in request.data:
                setattr(app, f, str(request.data[f] or "")[:AdmissionApplication._meta.get_field(f).max_length or 5000])
        if "offer_expires_on" in request.data:
            app.offer_expires_on = _date(request.data["offer_expires_on"], "offer_expires_on")
        app.updated_by = request.user
        app.save()
        log_activity(request.user, "admission.updated", app, changes=diff_instance(before, app))
        return self._out(app)


class ServiceFeeViewSet(_Scoped, mixins.ListModelMixin, viewsets.GenericViewSet):
    model = ServiceFee
    serializer_class = ServiceFeeSerializer
    search_fields = ["applicant__contact__name", "applicant__code", "description"]

    def get_queryset(self):
        p = self.request.query_params
        qs = self.scoped().select_related("applicant__contact").prefetch_related("payments__received_by")
        if v := p.get("status"):
            qs = qs.filter(status__in=v.split(","))
        for f in ("applicant", "department"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}_id": v})
        return qs.order_by("-created_at", "-id")

    def _money_guard(self, fee):
        self._edit(fee)
        if not self.acc.can_edit_field("admissions.fees"):
            raise PermissionDenied("You can't record service fees.")

    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        from apps.core.idempotency import idempotent

        fee = self.get_object()
        self._money_guard(fee)

        def run():
            data = dict(request.data.items())
            data["paid_on"] = _date(request.data.get("paid_on"), "paid_on")
            services.pay(fee, request.user, data)
            return Response(self.get_serializer(self.get_queryset().get(pk=fee.pk)).data)

        return idempotent(request, f"service-fee:{fee.pk}:pay", run)

    @action(detail=True, methods=["post"])
    def waive(self, request, pk=None):
        fee = self.get_object()
        self._money_guard(fee)
        services.waive(fee, request.user, request.data.get("reason", ""))
        return Response(self.get_serializer(self.get_queryset().get(pk=fee.pk)).data)


class StudentVisaViewSet(VisaViewSetBase):
    permission_classes = [EDU, requires("admissions.view")]
    model, owner_model, owner_field, module = StudentVisa, Applicant, "applicant", "admissions"
    serializer_class = StudentVisaSerializer

    def check_owner(self, owner):
        if owner.destination != Destination.ABROAD:
            raise ValidationError({"applicant_id": "Visa cases are for study-abroad students."})

    def missing_docs(self, owner):
        from apps.documents import services as docs

        return docs.outstanding(ApplicantDocument.objects.filter(applicant=owner).select_related("document_type"))

    def context(self, case):
        a = case.applicant
        return {"assignee": a.owner, "person": a.contact.name, "link": f"/admissions/students/{a.pk}"}


class SummaryView(APIView):
    """Education KPIs (SRS §8: Study Abroad and India Education Consultancy) for what the viewer can see."""

    permission_classes = [EDU, requires("admissions.view")]

    def get(self, request):
        from apps.crm.models import Lead

        p, acc = request.query_params, access_for(request.user)
        today = timezone.localdate()
        start = _date(p.get("from"), "from") or today.replace(day=1)
        end = _date(p.get("to"), "to") or today
        dept = _int(p.get("department"))

        def scoped(model):
            qs = acc.filter(model.objects.all(), "view")
            return qs.filter(department_id=dept) if dept else qs

        students, apps, visas = scoped(Applicant), scoped(AdmissionApplication), scoped(StudentVisa)
        depts = list(students.values_list("department_id", flat=True).distinct()) if not dept else [dept]
        leads = acc.filter(Lead.objects.all(), "view").filter(department_id__in=depts) if depts else Lead.objects.none()
        sessions = CounsellingSession.objects.filter(applicant__in=students, held_at__date__gte=start,
                                                     held_at__date__lte=end)
        fees_visible = acc.can_view_field("admissions.fees")
        collected = ServiceFeePayment.objects.filter(fee__in=scoped(ServiceFee), paid_on__gte=start, paid_on__lte=end) \
            .aggregate(t=Sum("amount"))["t"] if fees_visible else None
        expiring = ApplicantDocument.objects.filter(applicant__in=students,
                                                    status__in=[DocStatus.RECEIVED, DocStatus.VERIFIED],
                                                    expires_on__gte=today, expires_on__lte=today + timedelta(days=30))
        return Response({
            "period": {"from": start, "to": end},
            "kpis": {
                "enquiries": leads.filter(created_at__date__gte=start, created_at__date__lte=end).count(),
                "registrations": students.filter(registered_on__gte=start, registered_on__lte=end).count(),
                "counselling_sessions": sessions.count(),
                "applications": apps.filter(submitted_on__gte=start, submitted_on__lte=end).count(),
                "offers": apps.filter(offer_on__gte=start, offer_on__lte=end).count(),
                "visas_approved": visas.filter(status=StudentVisa.Status.APPROVED, decision_on__gte=start,
                                               decision_on__lte=end).count(),
                "visas_refused": visas.filter(status=StudentVisa.Status.REFUSED, decision_on__gte=start,
                                              decision_on__lte=end).count(),
                "confirmed_admissions": apps.filter(confirmed_on__gte=start, confirmed_on__lte=end).count(),
                "fee_collections": (collected or 0) if fees_visible else None,
            },
            "now": {
                "active_students": students.filter(status__in=Applicant.ACTIVE).count(),
                "pipeline": {r["status"]: r["n"] for r in apps.filter(status__in=AdmissionApplication.OPEN)
                             .values("status").annotate(n=Count("pk"))},
                "offers_expiring": apps.filter(status__in=[S.CONDITIONAL_OFFER, S.OFFER],
                                               offer_expires_on__gte=today,
                                               offer_expires_on__lte=today + timedelta(days=14)).count(),
                "open_visas": visas.filter(status__in=StudentVisa.OPEN).count(),
                "documents_expiring": expiring.count(),
                "follow_ups_due": students.filter(status__in=Applicant.ACTIVE, next_follow_up_on__lte=today).count(),
                "fees_outstanding": (scoped(ServiceFee).filter(status__in=[ServiceFee.Status.DUE,
                                                                          ServiceFee.Status.PARTIAL])
                                     .aggregate(t=Sum("amount") - Sum("paid_amount"))["t"] or 0)
                if fees_visible else None,
            },
        })
