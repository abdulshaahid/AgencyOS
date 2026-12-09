from datetime import date

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.flags import feature_required
from apps.core.idempotency import idempotent
from apps.core.numbering import next_code
from apps.core.services import diff_instance, log_activity, snapshot
from apps.crm.models import Contact, Lead
from apps.crm.views import covers_unit
from apps.rbac.drf import check_version, requires
from apps.rbac.engine import access_for
from apps.rbac.registry import ALL, BUSINESS_UNIT, DEPARTMENT

from . import services
from .models import (Academy, AcademyExpense, Batch, Certificate, Course, CourseModule,
                     Enrolment, FeePayment, Placement, Student)
from .serializers import (AcademySerializer, AssessmentSerializer, BatchSerializer, CategorySerializer,
                          CertificateSerializer, CourseSerializer, EnrolmentSerializer, ExpenseSerializer,
                          ModuleSerializer, PlacementSerializer, SessionSerializer, StudentListSerializer,
                          StudentSerializer, TrainerSerializer)

ACADEMY = feature_required("academy")


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def my_academies(user):
    """Academies the user works in: their own unit, or any covered by an academy grant."""
    acc = access_for(user)
    qs = Academy.objects.filter(is_active=True).select_related("business_unit", "department")
    if acc.superuser or acc.level("academy.view") >= ALL:
        return qs
    q = Q(pk__in=[])
    if getattr(user, "business_unit_id", None):
        q |= Q(business_unit_id=user.business_unit_id)
    for g in acc.grants.get("academy.view", ()):
        if g.level >= DEPARTMENT:
            q |= Q(department_id__in=g.departments)
        if g.level >= BUSINESS_UNIT:
            q |= Q(business_unit_id__in=g.business_units)
    q |= Q(batches__trainer=user) | Q(students__owner=user)
    return qs.filter(q).distinct()


def manages(user, academy) -> bool:
    return covers_unit(access_for(user), "academy.edit", academy.department, academy.business_unit)


def can_collect(user, enr) -> bool:
    acc = access_for(user)
    if not acc.can_view_field("academy.fees"):
        return False
    return acc.can("edit", enr) or (acc.has("finance.create") and acc.can("view", enr))


class AcademyViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                     viewsets.GenericViewSet):
    serializer_class = AcademySerializer
    permission_classes = [ACADEMY, requires("academy.view")]
    pagination_class = None

    def get_queryset(self):
        return my_academies(self.request.user)

    def perform_update(self, serializer):
        if not manages(self.request.user, serializer.instance):
            raise PermissionDenied("You can't change this academy.")
        before = snapshot(serializer.instance)
        a = serializer.save(updated_by=self.request.user)
        log_activity(self.request.user, "academy.updated", a, changes=diff_instance(before, a))

    @action(detail=True, methods=["get"])
    def report(self, request, pk=None):
        academy = self.get_object()
        acc = access_for(request.user)
        if not covers_unit(acc, "academy.view", academy.department, academy.business_unit):
            raise PermissionDenied("Academy reports need academy-wide access.")
        today = timezone.localdate()
        try:
            start = date.fromisoformat(request.query_params.get("start") or today.replace(day=1).isoformat())
            end = date.fromisoformat(request.query_params.get("end") or today.isoformat())
        except ValueError:
            raise ValidationError("Dates must be YYYY-MM-DD.")
        data = services.academy_report(academy, start, end)
        if not acc.can_view_field("academy.fees"):
            data.pop("revenue"), data.pop("expenses"), data.pop("result"), data.pop("monthly")
        return Response(data)

    @action(detail=True, methods=["get", "post"])
    def categories(self, request, pk=None):
        academy = self.get_object()
        if request.method == "POST":
            if not manages(request.user, academy):
                raise PermissionDenied("You can't change this academy's catalogue.")
            s = CategorySerializer(data={**request.data, "academy": academy.pk})
            s.is_valid(raise_exception=True)
            s.save()
            return Response(s.data, status=201)
        return Response(CategorySerializer(academy.categories.all(), many=True).data)

    @action(detail=True, methods=["get", "post"])
    def trainers(self, request, pk=None):
        academy = self.get_object()
        if request.method == "POST":
            if not manages(request.user, academy):
                raise PermissionDenied("You can't change this academy's trainers.")
            s = TrainerSerializer(data={**request.data, "academy": academy.pk})
            s.is_valid(raise_exception=True)
            try:
                s.save()
            except IntegrityError:
                raise ValidationError({"user_id": "Already a trainer here."})
            log_activity(request.user, "academy.trainer_added", academy, trainer=s.instance.user.full_name)
            return Response(s.data, status=201)
        return Response(TrainerSerializer(academy.trainers.select_related("user"), many=True).data)


class CourseViewSet(viewsets.ModelViewSet):
    serializer_class = CourseSerializer
    permission_classes = [ACADEMY, requires("academy.view")]

    def get_queryset(self):
        qs = Course.objects.filter(academy__in=my_academies(self.request.user)).select_related(
            "academy", "category").prefetch_related("modules").annotate(
            active_batches=Count("batches", filter=Q(batches__status__in=["PLANNED", "ONGOING"]), distinct=True),
            active_students=Count("enrolments", filter=Q(enrolments__status__in=Enrolment.ACTIVE), distinct=True))
        p = self.request.query_params
        if a := _int(p.get("academy")):
            qs = qs.filter(academy_id=a)
        if p.get("active") == "1":
            qs = qs.filter(is_active=True)
        if q := p.get("q", "").strip():
            qs = qs.filter(Q(name__icontains=q) | Q(code__icontains=q))
        return qs.order_by("academy__name", "name")

    def _need(self, academy):
        if not manages(self.request.user, academy):
            raise PermissionDenied("You can't change this academy's courses.")

    def perform_create(self, serializer):
        a = serializer.validated_data["academy"]
        self._need(a)
        try:
            with transaction.atomic():
                c = serializer.save(department_id=a.department_id, business_unit_id=a.business_unit_id,
                                    owner=self.request.user, created_by=self.request.user, updated_by=self.request.user)
        except IntegrityError:
            raise ValidationError({"code": "Another course here uses this code."})
        log_activity(self.request.user, "academy.course_created", c, label=c.name)

    def perform_update(self, serializer):
        self._need(serializer.instance.academy)
        check_version(self.request, serializer.instance)
        before = snapshot(serializer.instance)
        c = serializer.save(updated_by=self.request.user)
        log_activity(self.request.user, "academy.course_updated", c, changes=diff_instance(before, c))

    def perform_destroy(self, c):
        self._need(c.academy)
        if c.enrolments.exists():
            c.is_active = False
            c.save(update_fields=["is_active", "updated_at"])
        else:
            c.delete()
        log_activity(self.request.user, "academy.course_archived", c, label=c.name)

    @action(detail=True, methods=["put"])
    def modules(self, request, pk=None):
        c = self.get_object()
        self._need(c.academy)
        rows = request.data if isinstance(request.data, list) else request.data.get("modules", [])
        s = ModuleSerializer(data=rows, many=True)
        s.is_valid(raise_exception=True)
        with transaction.atomic():
            keep = []
            for i, (raw, m) in enumerate(zip(rows, s.validated_data)):
                obj = c.modules.filter(pk=raw.get("id")).first() if raw.get("id") else None
                if obj:
                    for k, v in m.items():
                        setattr(obj, k, v)
                    obj.position = i
                    obj.save()
                else:
                    obj = CourseModule.objects.create(course=c, **{**m, "position": i})
                keep.append(obj.pk)
            c.modules.exclude(pk__in=keep).delete()
        log_activity(request.user, "academy.syllabus_updated", c, modules=len(keep))
        return Response(ModuleSerializer(c.modules.all(), many=True).data)


class BatchViewSet(viewsets.ModelViewSet):
    serializer_class = BatchSerializer
    permission_classes = [ACADEMY, requires("academy.view")]

    def get_queryset(self):
        qs = access_for(self.request.user).filter(Batch.objects.select_related("course", "academy", "trainer"),
                                                  "view").annotate(
            enrolled=Count("enrolments", filter=Q(enrolments__status__in=Enrolment.ACTIVE + (Enrolment.Status.COMPLETED,)),
                           distinct=True))
        p = self.request.query_params
        if a := _int(p.get("academy")):
            qs = qs.filter(academy_id=a)
        if c := _int(p.get("course")):
            qs = qs.filter(course_id=c)
        if p.get("status"):
            qs = qs.filter(status__in=p["status"].split(","))
        if p.get("mine") == "1":
            qs = qs.filter(trainer=self.request.user)
        return qs.order_by("-start_date")

    def _need_edit(self, batch):
        if not access_for(self.request.user).can("edit", batch):
            raise PermissionDenied("You can't change this batch.")

    def perform_create(self, serializer):
        course = serializer.validated_data["course"]
        academy = course.academy
        if not manages(self.request.user, academy):
            raise PermissionDenied("You can't create batches for this academy.")
        code = next_code(f"batch:{academy.code}", f"{academy.code}-B", 3)
        b = serializer.save(academy=academy, code=code, department_id=academy.department_id,
                            business_unit_id=academy.business_unit_id, owner=self.request.user,
                            mode=serializer.validated_data.get("mode", course.mode),
                            created_by=self.request.user, updated_by=self.request.user)
        log_activity(self.request.user, "academy.batch_created", b, label=b.code)

    def perform_update(self, serializer):
        b = serializer.instance
        self._need_edit(b)
        check_version(self.request, b)
        before = snapshot(b)
        b = serializer.save(updated_by=self.request.user)
        if b.status == Batch.Status.ONGOING:
            b.enrolments.filter(status=Enrolment.Status.CONFIRMED).update(status=Enrolment.Status.IN_TRAINING)
        log_activity(self.request.user, "academy.batch_updated", b, changes=diff_instance(before, b))

    def perform_destroy(self, b):
        if not manages(self.request.user, b.academy):
            raise PermissionDenied("You can't delete batches here.")
        if b.enrolments.exists():
            raise ValidationError("Students are allocated; cancel the batch instead.")
        log_activity(self.request.user, "academy.batch_deleted", b, label=b.code)
        b.delete()

    @action(detail=True, methods=["get"])
    def students(self, request, pk=None):
        b = self.get_object()
        enrs = b.enrolments.select_related("student__contact", "course", "batch", "owner").prefetch_related(
            "installments", "payments", "refunds")
        out = []
        for e in EnrolmentSerializer(enrs, many=True, context={"request": request}).data:
            enr = next(x for x in enrs if x.pk == e["id"])
            out.append({**e, "student": {"id": enr.student_id, "code": enr.student.code,
                                         "name": enr.student.contact.name, "phone": enr.student.contact.phone}})
        return Response(out)

    @action(detail=True, methods=["get"])
    def sessions(self, request, pk=None):
        b = self.get_object()
        qs = b.sessions.select_related("module", "trainer").annotate(
            present=Count("attendance", filter=Q(attendance__status__in=["PRESENT", "LATE"])))
        return Response(SessionSerializer(qs, many=True).data)

    @action(detail=True, methods=["post"], url_path="generate-sessions")
    def generate_sessions(self, request, pk=None):
        b = self.get_object()
        self._need_edit(b)
        return Response({"created": services.generate_sessions(b, request.user)})

    @action(detail=True, methods=["post"], url_path=r"sessions/(?P<session_id>\d+)/attendance")
    def attendance(self, request, pk=None, session_id=None):
        b = self.get_object()
        self._need_edit(b)
        s = b.sessions.filter(pk=session_id).first()
        if s is None:
            raise NotFound()
        if s.date > timezone.localdate():
            raise ValidationError("You can't take attendance for a future class.")
        n = services.mark_attendance(s, request.data.get("marks") or {}, request.user)
        return Response({"marked": n})

    @action(detail=True, methods=["get"], url_path=r"sessions/(?P<session_id>\d+)/marks")
    def marks(self, request, pk=None, session_id=None):
        b = self.get_object()
        s = b.sessions.filter(pk=session_id).first()
        if s is None:
            raise NotFound()
        return Response({str(a.enrolment_id): a.status for a in s.attendance.all()})

    @action(detail=True, methods=["get", "post"])
    def assessments(self, request, pk=None):
        b = self.get_object()
        if request.method == "POST":
            self._need_edit(b)
            s = AssessmentSerializer(data=request.data)
            s.is_valid(raise_exception=True)
            a = s.save(batch=b)
            log_activity(request.user, "academy.assessment_created", b, assessment=a.title)
            return Response(AssessmentSerializer(a).data, status=201)
        qs = b.assessments.annotate(graded=Count("results", filter=Q(results__marks__isnull=False)))
        return Response(AssessmentSerializer(qs, many=True).data)

    @action(detail=True, methods=["get", "post"], url_path=r"assessments/(?P<assessment_id>\d+)/results")
    def results(self, request, pk=None, assessment_id=None):
        b = self.get_object()
        a = b.assessments.filter(pk=assessment_id).first()
        if a is None:
            raise NotFound()
        if request.method == "POST":
            self._need_edit(b)
            services.record_results(a, request.data.get("results") or [], request.user)
        return Response([{"enrolment_id": r.enrolment_id, "marks": str(r.marks) if r.marks is not None else None,
                          "status": r.status, "feedback": r.feedback} for r in a.results.all()])


class StudentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                     viewsets.GenericViewSet):
    permission_classes = [ACADEMY, requires("academy.view")]

    def get_serializer_class(self):
        return StudentListSerializer if self.action == "list" else StudentSerializer

    def get_queryset(self):
        qs = access_for(self.request.user).filter(
            Student.objects.select_related("contact", "academy", "owner", "lead").prefetch_related(
                "enrolments__course"), "view")
        p = self.request.query_params
        if a := _int(p.get("academy")):
            qs = qs.filter(academy_id=a)
        if p.get("status"):
            qs = qs.filter(status__in=p["status"].split(","))
        if c := _int(p.get("course")):
            qs = qs.filter(enrolments__course_id=c).distinct()
        if b := _int(p.get("batch")):
            qs = qs.filter(enrolments__batch_id=b).distinct()
        if p.get("fees") == "due":
            qs = qs.filter(enrolments__installments__status__in=["PENDING", "PARTIAL", "OVERDUE"]).distinct()
        if p.get("fees") == "overdue":
            qs = qs.filter(enrolments__installments__status="OVERDUE").distinct()
        if p.get("mine") == "1":
            qs = qs.filter(owner=self.request.user)
        if q := p.get("q", "").strip():
            qs = qs.filter(Q(contact__name__icontains=q) | Q(code__iexact=q) | Q(contact__phone__icontains=q)
                           | Q(contact__email__icontains=q))
        return qs.order_by("-registered_on", "-id")

    def perform_update(self, serializer):
        s = serializer.instance
        if not access_for(self.request.user).can("edit", s):
            raise PermissionDenied("You can't edit this student.")
        if "owner" in serializer.validated_data and serializer.validated_data["owner"] != s.owner and \
                not access_for(self.request.user).has("academy.assign"):
            raise PermissionDenied("You can't reassign students.")
        check_version(self.request, s)
        before = snapshot(s)
        obj = serializer.save(updated_by=self.request.user)
        log_activity(self.request.user, "academy.student_updated", obj, changes=diff_instance(before, obj))


class AdmissionView(APIView):
    """Admit a person (an existing contact, a lead, or new details) onto a course."""

    permission_classes = [ACADEMY, requires("academy.create")]

    def post(self, request):
        from apps.crm import normalize
        from apps.crm import services as crm

        d = request.data
        user = request.user
        acc = access_for(user)
        course = Course.objects.filter(pk=_int(d.get("course_id")), academy__in=my_academies(user)).select_related(
            "academy").first()
        if course is None:
            raise ValidationError({"course_id": "Choose a course."})
        academy = course.academy
        batch = Batch.objects.filter(pk=_int(d.get("batch_id")), course=course).first() if d.get("batch_id") else None
        lead = contact = None
        if d.get("lead_id"):
            lead = acc.filter(Lead.objects.all(), "view").filter(pk=_int(d["lead_id"])).first()
            if lead is None:
                raise ValidationError({"lead_id": "Lead not found."})
            contact = lead.contact
        elif d.get("contact_id"):
            contact = acc.filter(Contact.objects.all(), "view").filter(pk=_int(d["contact_id"])).first()
            if contact is None:
                raise ValidationError({"contact_id": "Contact not found."})
        else:
            name = (d.get("name") or "").strip()
            if not name:
                raise ValidationError({"name": "Enter the student's name."})
            if not normalize.phone(d.get("phone")) and not normalize.email(d.get("email")):
                raise ValidationError({"phone": "Enter a phone number or an email address."})
            contact = crm.match_contact(d.get("phone", ""), d.get("email", ""))
            if contact is None:
                contact = Contact.objects.create(
                    name=name, phone=d.get("phone", ""), phone_normalized=normalize.phone(d.get("phone")),
                    email=d.get("email", ""), email_normalized=normalize.email(d.get("email")),
                    city=d.get("city", ""), owner=user, department_id=academy.department_id,
                    business_unit_id=academy.business_unit_id, created_by=user, updated_by=user)
        owner = User.objects.filter(pk=_int(d.get("owner_id")), is_active=True).first() if d.get("owner_id") else None
        if owner is not None and owner.pk != user.pk and not acc.has("academy.assign"):
            raise PermissionDenied("You can't assign students to other counsellors.")
        fee = d.get("fee")
        if fee not in (None, "") and str(fee) != str(course.fee) and not acc.can_edit_field("academy.fees"):
            raise PermissionDenied("You can't change the course fee; request a discount instead.")
        plan = None
        if d.get("installments"):
            plan = [{"due_date": date.fromisoformat(r["due_date"]), "amount": r["amount"]} for r in d["installments"]]
        first_due = date.fromisoformat(d["first_due"]) if d.get("first_due") else None
        enr = services.admit(
            user, academy=academy, course=course, contact=contact, lead=lead, batch=batch, owner=owner,
            fee=None if fee in (None, "") else fee, discount=d.get("discount") or 0,
            discount_reason=d.get("discount_reason", ""), installments=plan,
            installment_count=_int(d.get("installment_count")) or 1, first_due=first_due,
            student_fields={k: d[k] for k in ("qualification", "institution", "guardian_name", "guardian_phone")
                            if d.get(k)})
        student = Student.objects.get(pk=enr.student_id)
        return Response(StudentSerializer(student, context={"request": request}).data, status=201)


class EnrolmentViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = EnrolmentSerializer
    permission_classes = [ACADEMY, requires("academy.view")]

    def get_queryset(self):
        return access_for(self.request.user).filter(
            Enrolment.objects.select_related("course", "batch", "student__contact", "academy", "owner"), "view")

    def _edit(self, enr):
        if not access_for(self.request.user).can("edit", enr):
            raise PermissionDenied("You can't change this enrolment.")

    def _edit_or_trainer(self, enr):
        if not (enr.batch_id and enr.batch.trainer_id == self.request.user.pk):
            self._edit(enr)

    def _out(self, enr):
        enr = self.get_queryset().get(pk=enr.pk)
        return Response(self.get_serializer(enr).data)

    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        enr = self.get_object()
        if not can_collect(request.user, enr):
            raise PermissionDenied("You can't record fee payments for this student.")
        mode = request.data.get("mode", FeePayment.Mode.UPI)
        if mode not in FeePayment.Mode.values:
            raise ValidationError({"mode": "Choose how it was paid."})
        paid_on = date.fromisoformat(request.data["paid_on"]) if request.data.get("paid_on") else None

        def run():  # a retried request with the same Idempotency-Key records the payment once
            pay = services.record_payment(request.user, enr, amount=request.data.get("amount"), paid_on=paid_on,
                                          mode=mode, reference=request.data.get("reference", ""),
                                          notes=request.data.get("notes", ""))
            return Response({**self._out(enr).data, "receipt_no": pay.receipt_no})

        return idempotent(request, f"enrolment:{enr.pk}:pay", run)

    @action(detail=True, methods=["post"])
    def discount(self, request, pk=None):
        enr = self.get_object()
        self._edit(enr)
        req = services.request_discount(request.user, enr, request.data.get("amount"), request.data.get("reason", ""))
        enr.refresh_from_db()
        return Response({**self._out(enr).data, "approval_request": req.pk, "approval_status": req.status})

    @action(detail=True, methods=["post"])
    def refund(self, request, pk=None):
        enr = self.get_object()
        if not can_collect(request.user, enr):
            raise PermissionDenied("You can't request refunds for this student.")
        services.request_refund(request.user, enr, request.data.get("amount"), request.data.get("reason", ""))
        return self._out(enr)

    @action(detail=True, methods=["post"], url_path=r"refunds/(?P<refund_id>\d+)/pay")
    def pay_refund(self, request, pk=None, refund_id=None):
        enr = self.get_object()
        if not can_collect(request.user, enr):
            raise PermissionDenied("You can't pay out refunds.")
        refund = enr.refunds.filter(pk=refund_id).first()
        if refund is None:
            raise NotFound()
        services.pay_refund(request.user, refund, mode=request.data.get("mode", "BANK"),
                            reference=request.data.get("reference", ""))
        return self._out(enr)

    @action(detail=True, methods=["post"])
    def schedule(self, request, pk=None):
        enr = self.get_object()
        if not (access_for(request.user).can_edit_field("academy.fees") and access_for(request.user).can("edit", enr)):
            raise PermissionDenied("You can't change fee schedules.")
        plan = [{"due_date": date.fromisoformat(r["due_date"]), "amount": services.money(r["amount"])}
                for r in request.data.get("installments") or []]
        with transaction.atomic():
            services._write_schedule(enr, plan)
            log_activity(request.user, "academy.schedule_changed", enr, installments=len(plan))
        return self._out(enr)

    @action(detail=True, methods=["post"])
    def allocate(self, request, pk=None):
        enr = self.get_object()
        self._edit(enr)
        batch = Batch.objects.filter(pk=_int(request.data.get("batch_id"))).first() if request.data.get("batch_id") \
            else None
        services.allocate_batch(enr, batch, request.user)
        return self._out(enr)

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        enr = self.get_object()
        self._edit_or_trainer(enr)
        services.complete(enr, request.user)
        return self._out(enr)

    @action(detail=True, methods=["post"])
    def drop(self, request, pk=None):
        enr = self.get_object()
        self._edit(enr)
        if enr.status not in Enrolment.ACTIVE:
            raise ValidationError("This enrolment is already closed.")
        reason = (request.data.get("reason") or "").strip()
        if not reason:
            raise ValidationError({"reason": "Say why the student is leaving."})
        enr.status = Enrolment.Status.DROPPED if enr.admission_confirmed_at else Enrolment.Status.CANCELLED
        enr.save(update_fields=["status", "updated_at"])
        enr.installments.filter(paid_amount=0).update(status="WAIVED")
        s = enr.student
        if not s.enrolments.filter(status__in=Enrolment.ACTIVE).exists() and \
                not s.enrolments.filter(status=Enrolment.Status.COMPLETED).exists():
            s.status = Student.Status.DROPPED
            s.save(update_fields=["status", "updated_at"])
        log_activity(request.user, "academy.dropped", enr, reason=reason)
        return self._out(enr)

    @action(detail=True, methods=["post"])
    def certificate(self, request, pk=None):
        enr = self.get_object()
        self._edit_or_trainer(enr)
        cert = services.issue_certificate(enr, request.user)
        return Response(CertificateSerializer(cert).data, status=201)


class CertificatePdfView(APIView):
    permission_classes = [ACADEMY, requires("academy.view")]

    def get(self, request, pk):
        cert = Certificate.objects.select_related("enrolment__academy", "enrolment__student__contact",
                                                  "enrolment__course", "enrolment__batch").filter(pk=pk).first()
        if cert is None or not access_for(request.user).can("view", cert.enrolment):
            raise NotFound()
        pdf = services.certificate_pdf(cert)
        log_activity(request.user, "academy.certificate_downloaded", cert.enrolment, label=cert.number)
        resp = HttpResponse(pdf, content_type="application/pdf")
        resp["Content-Disposition"] = f'inline; filename="{cert.number.replace("/", "-")}.pdf"'
        return resp


class VerifyThrottle(AnonRateThrottle):
    rate = "30/min"


class CertificateVerifyView(APIView):
    """Public: confirm a certificate is genuine (QR code target). Shows only what's printed on it."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [VerifyThrottle]

    def get(self, request, code):
        cert = Certificate.objects.select_related("enrolment__academy", "enrolment__student__contact",
                                                  "enrolment__course").filter(verification_code=code.upper()).first()
        if cert is None:
            return Response({"valid": False}, status=404)
        e = cert.enrolment
        return Response({"valid": cert.revoked_at is None, "number": cert.number, "name": e.student.contact.name,
                         "course": e.course.name, "academy": e.academy.name, "issued_on": cert.issued_on,
                         "grade": cert.grade, "revoked": cert.revoked_at is not None})


class PlacementViewSet(viewsets.ModelViewSet):
    serializer_class = PlacementSerializer
    permission_classes = [ACADEMY, requires("academy.view")]

    def get_queryset(self):
        qs = access_for(self.request.user).filter(Placement.objects.select_related("student__contact", "academy"),
                                                  "view")
        if a := _int(self.request.query_params.get("academy")):
            qs = qs.filter(academy_id=a)
        if s := _int(self.request.query_params.get("student")):
            qs = qs.filter(student_id=s)
        return qs

    def perform_create(self, serializer):
        student = serializer.validated_data["student"]
        if not access_for(self.request.user).can("edit", student):
            raise PermissionDenied("You can't record placements for this student.")
        p = serializer.save(academy=student.academy, department_id=student.department_id,
                            business_unit_id=student.business_unit_id, owner=self.request.user,
                            created_by=self.request.user, updated_by=self.request.user)
        if p.status == Placement.Status.PLACED and student.status == Student.Status.COMPLETED:
            student.status = Student.Status.ALUMNI
            student.save(update_fields=["status", "updated_at"])
        log_activity(self.request.user, "academy.placement_recorded", student, company=p.company, status=p.status)

    def perform_update(self, serializer):
        if not access_for(self.request.user).can("edit", serializer.instance):
            raise PermissionDenied("You can't change this placement.")
        before = snapshot(serializer.instance)
        p = serializer.save(updated_by=self.request.user)
        log_activity(self.request.user, "academy.placement_updated", p, changes=diff_instance(before, p))


class ExpenseViewSet(viewsets.ModelViewSet):
    serializer_class = ExpenseSerializer
    permission_classes = [ACADEMY, requires("academy.view")]

    def get_queryset(self):
        acc = access_for(self.request.user)
        if not acc.can_view_field("academy.fees"):
            return AcademyExpense.objects.none()
        qs = acc.filter(AcademyExpense.objects.select_related("academy", "owner"), "view")
        if a := _int(self.request.query_params.get("academy")):
            qs = qs.filter(academy_id=a)
        return qs

    @transaction.atomic
    def perform_create(self, serializer):
        a = serializer.validated_data["academy"]
        if not manages(self.request.user, a) or not access_for(self.request.user).can_view_field("academy.fees"):
            raise PermissionDenied("You can't record expenses for this academy.")
        e = serializer.save(department_id=a.department_id, business_unit_id=a.business_unit_id,
                            owner=self.request.user, created_by=self.request.user, updated_by=self.request.user)
        log_activity(self.request.user, "academy.expense_recorded", e, amount=e.amount)
        from apps.finance import posting

        posting.academy_expense(e, self.request.user)

    @transaction.atomic
    def perform_update(self, serializer):
        if not manages(self.request.user, serializer.instance.academy):
            raise PermissionDenied("You can't change this expense.")
        before = snapshot(serializer.instance)
        e = serializer.save(updated_by=self.request.user)
        changes = diff_instance(before, e)
        log_activity(self.request.user, "academy.expense_updated", e, changes=changes)
        if {"amount", "date", "category"} & set(changes):
            from apps.finance import posting

            posting.academy_expense(e, self.request.user, changed=True)

    @transaction.atomic
    def perform_destroy(self, e):
        if not manages(self.request.user, e.academy):
            raise PermissionDenied("You can't delete this expense.")
        log_activity(self.request.user, "academy.expense_deleted", e, amount=e.amount)
        from apps.finance import posting

        posting.academy_expense_deleted(e, self.request.user)
        e.delete()
