from datetime import date, timedelta

from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.flags import feature_required
from apps.core.numbering import next_code
from apps.core.services import diff_instance, log_activity, snapshot
from apps.crm.views import covers_unit
from apps.documents.models import ChecklistTemplate, DocStatus
from apps.documents.views import DocumentActionsMixin, VisaViewSetBase
from apps.orgs.models import Department
from apps.rbac.drf import check_version, requires
from apps.rbac.engine import access_for

from . import matching, services
from .models import (Application, Candidate, CandidateDocument, CandidateExperience, CandidateQualification,
                     Employer, Interview, JobCategory, Placement, RegistrationFee, Skill, Track, Vacancy,
                     VacancyRequirement, VisaCase)
from .serializers import (ApplicationSerializer, CandidateListSerializer, CandidateSerializer, EmployerSerializer,
                          ExperienceSerializer, FeeSerializer, InterviewSerializer, JobCategorySerializer,
                          PlacementSerializer, QualificationSerializer, SkillSerializer,
                          VacancySerializer, VisaSerializer)

REC = feature_required("recruitment")
A = Application.Stage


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


def _dt(v, field):
    if v in (None, ""):
        return None
    d = parse_datetime(str(v))
    if d is None:
        raise ValidationError({field: "Use an ISO date and time."})
    return d if timezone.is_aware(d) else timezone.make_aware(d)


def _department_for_new(request, code: str = "recruitment.create"):
    """Department for a new record: the one asked for (if the user covers it) or their own."""
    acc, user = access_for(request.user), request.user
    if not acc.has(code):
        raise PermissionDenied("You can't add recruitment records.")
    dept_id = _int(request.data.get("department_id"))
    dept = Department.objects.filter(pk=dept_id).first() if dept_id else user.department
    if dept is None:
        raise ValidationError({"department_id": "Choose the division."})
    if dept.pk != user.department_id and not covers_unit(acc, "recruitment.edit", dept):
        raise PermissionDenied(f"You can't add records to {dept.name}.")
    return dept


def _owner_from(request):
    oid = request.data.get("owner_id")
    if not oid:
        return None
    owner = User.objects.filter(pk=_int(oid), is_active=True).first()
    if owner is None:
        raise ValidationError({"owner_id": "Choose an active person."})
    if owner.pk != request.user.pk and not access_for(request.user).has("recruitment.assign"):
        raise PermissionDenied("You can't assign records to other people.")
    return owner


class _Scoped:
    permission_classes = [REC, requires("recruitment.view")]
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


# ------------------------------------------------------------------ lookups
class JobCategoryViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    permission_classes = [REC, requires("recruitment.view")]
    serializer_class = JobCategorySerializer
    pagination_class = None
    queryset = JobCategory.objects.filter(is_active=True)

    def perform_create(self, serializer):
        if not access_for(self.request.user).has("recruitment.edit"):
            raise PermissionDenied("You can't add categories.")
        cat = serializer.save()
        log_activity(self.request.user, "job_category.created", cat, label=cat.name)


class SkillViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    permission_classes = [REC, requires("recruitment.view")]
    serializer_class = SkillSerializer
    pagination_class = None

    def get_queryset(self):
        qs = Skill.objects.all()
        if q := self.request.query_params.get("q"):
            qs = qs.filter(name__icontains=q.strip())
        return qs[:200]

    def create(self, request, *args, **kwargs):
        if not access_for(request.user).has("recruitment.create"):
            raise PermissionDenied("You can't add skills.")
        name = (request.data.get("name") or "").strip()[:80]
        if not name:
            raise ValidationError({"name": "Name the skill."})
        skill = Skill.objects.filter(name__iexact=name).first() or Skill.objects.create(name=name)
        return Response(SkillSerializer(skill).data, status=201)


# ------------------------------------------------------------------ candidates
class CandidateViewSet(DocumentActionsMixin, _Scoped, viewsets.ModelViewSet):
    model = Candidate
    doc_model, doc_owner_field, identity_field = CandidateDocument, "candidate", "recruitment.id_documents"
    search_fields = ["contact__name", "code", "contact__phone", "contact__email", "headline", "current_title"]
    ordering_fields = ["created_at", "registered_on", "experience_years", "next_follow_up_on"]

    def checklist_args(self, obj):
        return {"department": obj.department, "applies_to": ChecklistTemplate.AppliesTo.CANDIDATE,
                "track": obj.track, "country": ""}

    def get_serializer_class(self):
        return CandidateListSerializer if self.action == "list" else CandidateSerializer

    def get_queryset(self):
        p = self.request.query_params
        qs = self.scoped().select_related("contact", "owner", "department", "business_unit", "lead",
                                          "verified_by", "resume_approved_by", "eligibility_checked_by")
        if self.action == "list":
            open_q = Q(applications__stage__in=Application.OPEN)
            out_q = Q(documents__is_required=True) & ~Q(documents__status__in=[DocStatus.VERIFIED, DocStatus.WAIVED])
            qs = qs.prefetch_related("skills").annotate(
                open_applications=Count("applications", filter=open_q, distinct=True),
                docs_outstanding=Count("documents", filter=out_q, distinct=True))
        else:
            qs = qs.prefetch_related("skills", "categories", "experiences", "qualifications")
        for f in ("status", "track", "eligibility", "highest_qualification"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}__in": v.split(",")})
        for f in ("department", "owner", "lead"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}_id": v})
        if v := p.get("skill"):
            qs = qs.filter(skills__id__in=v.split(",")).distinct()
        if v := p.get("category"):
            qs = qs.filter(categories__id=v)
        if p.get("mine") == "1":
            qs = qs.filter(owner=self.request.user)
        if p.get("available") == "1":
            qs = qs.filter(status__in=Candidate.AVAILABLE)
        if p.get("follow_up_due") == "1":
            qs = qs.filter(next_follow_up_on__lte=timezone.localdate())
        return qs.order_by("-created_at", "-id") if not p.get("ordering") else qs

    def _out(self, c, status=200):
        return Response(CandidateSerializer(self.get_queryset().get(pk=c.pk), context={"request": self.request}).data,
                        status=status)

    def create(self, request, *args, **kwargs):
        from apps.crm import services as crm

        dept = _department_for_new(request)
        bu_id = _int(request.data.get("business_unit_id"))
        bu = dept.business_units.filter(pk=bu_id).first() if bu_id else None
        owner = _owner_from(request)
        s = CandidateSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        fields = dict(s.validated_data)
        skills, cats = fields.pop("skills", []), fields.pop("categories", [])
        fields["share_consent"] = bool(request.data.get("share_consent"))
        track = request.data.get("track") or ""
        if track and track not in Track.values:
            raise ValidationError({"track": "Domestic or overseas?"})
        with transaction.atomic():
            contact, lead = crm.person_from(request.user, request.data, department=dept, business_unit=bu,
                                            what="candidate")
            c = services.register(request.user, contact=contact, lead=lead, department=dept, business_unit=bu,
                                  owner=owner, track=track, fields=fields)
            c.skills.set(skills)
            c.categories.set(cats)
        return self._out(c, 201)

    def update(self, request, *args, **kwargs):
        c = self._edit()
        check_version(request, c)
        before = snapshot(c)
        s = CandidateSerializer(c, data=request.data, partial=True, context={"request": request})
        s.is_valid(raise_exception=True)
        c = s.save(updated_by=request.user)
        if "owner_id" in request.data:
            owner = _owner_from(request)
            if owner is not None and owner != c.owner:
                Candidate.objects.filter(pk=c.pk).update(owner=owner, team=owner.team)
        log_activity(request.user, "candidate.updated", c, label=c.code, changes=diff_instance(before, c))
        return self._out(c)

    def destroy(self, request, *args, **kwargs):
        c = self.get_object()
        if not self.acc.can("delete", c):
            raise PermissionDenied("You can't delete candidates.")
        if c.applications.exists() or c.fees.exists() or c.visas.exists():
            raise ValidationError("This candidate has applications, charges or visa cases; mark them inactive instead.")
        log_activity(request.user, "candidate.deleted", c, label=c.code)
        c.delete()
        return Response(status=204)

    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        return self._out(services.verify_profile(self._edit(), request.user))

    @action(detail=True, methods=["post"], url_path="approve-resume")
    def approve_resume(self, request, pk=None):
        return self._out(services.approve_resume(self._edit(), request.user))

    @action(detail=True, methods=["post"])
    def eligibility(self, request, pk=None):
        c = self._edit()
        if c.track != Track.ABROAD:
            raise ValidationError("Eligibility checks are for overseas candidates.")
        return self._out(services.check_eligibility(c, request.user, eligible=bool(request.data.get("eligible")),
                                                    note=request.data.get("note", "")))

    @action(detail=True, methods=["post"])
    def consent(self, request, pk=None):
        return self._out(services.set_consent(self._edit(), request.user, bool(request.data.get("given"))))

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        c = self._edit()
        to, note = request.data.get("status"), (request.data.get("note") or "").strip()
        allowed = {Candidate.Status.ON_HOLD, Candidate.Status.INACTIVE, Candidate.Status.REGISTERED}
        if to not in allowed:
            raise ValidationError({"status": "Put on hold, mark inactive or reactivate."})
        if c.status == Candidate.Status.PLACED and to != Candidate.Status.INACTIVE:
            raise ValidationError("Placed candidates go back into the pool when the placement ends.")
        if to != Candidate.Status.REGISTERED and not note:
            raise ValidationError({"note": "Say why."})
        before = c.status
        c.status = Candidate.Status.VERIFIED if to == Candidate.Status.REGISTERED and c.verified_at else to
        c.updated_by = request.user
        c.save()
        if to == Candidate.Status.INACTIVE:
            for app in c.applications.filter(stage__in=Application.OPEN):
                services._set_stage(app, A.WITHDRAWN, request.user, f"Candidate inactive: {note}")
        log_activity(request.user, "candidate.status", c, label=c.code, **{"from": before, "to": c.status}, note=note)
        return self._out(c)

    def _nested(self, request, model, serializer, rid=None):
        c = self._edit()
        if rid is None:
            s = serializer(data=request.data)
            s.is_valid(raise_exception=True)
            row = s.save(candidate=c)
            log_activity(request.user, f"candidate.{model._meta.model_name}_added", c, label=str(row))
            return self._out(c, 201)
        row = model.objects.filter(candidate=c, pk=rid).first()
        if row is None:
            raise ValidationError("Not found.")
        if request.method == "DELETE":
            row.delete()
        else:
            s = serializer(row, data=request.data, partial=True)
            s.is_valid(raise_exception=True)
            s.save()
        log_activity(request.user, f"candidate.{model._meta.model_name}_changed", c, label=c.code)
        return self._out(c)

    @action(detail=True, methods=["post"])
    def experiences(self, request, pk=None):
        return self._nested(request, CandidateExperience, ExperienceSerializer)

    @action(detail=True, methods=["patch", "delete"], url_path=r"experiences/(?P<rid>\d+)")
    def experience(self, request, pk=None, rid=None):
        return self._nested(request, CandidateExperience, ExperienceSerializer, rid)

    @action(detail=True, methods=["post"])
    def qualifications(self, request, pk=None):
        return self._nested(request, CandidateQualification, QualificationSerializer)

    @action(detail=True, methods=["patch", "delete"], url_path=r"qualifications/(?P<rid>\d+)")
    def qualification(self, request, pk=None, rid=None):
        return self._nested(request, CandidateQualification, QualificationSerializer, rid)

    @action(detail=True, methods=["get"])
    def matches(self, request, pk=None):
        c = self.get_object()
        vacancies = self.acc.filter(Vacancy.objects.all(), "view").filter(
            department=c.department, status=Vacancy.Status.OPEN).exclude(applications__candidate=c) \
            .select_related("employer", "category").prefetch_related("requirements__skill")
        ranked = matching.rank_vacancies(c, vacancies, limit=min(_int(request.query_params.get("limit")) or 20, 50),
                                         min_score=_int(request.query_params.get("min_score")) or 0)
        return Response([{"vacancy": {"id": v.pk, "code": v.code, "title": v.title, "employer": v.employer.name,
                                      "location": v.location, "country": v.country, "is_verified": v.is_verified},
                          **s} for v, s in ranked])

    @action(detail=True, methods=["get", "post"])
    def fees(self, request, pk=None):
        c = self.get_object()
        if request.method == "GET":
            return Response(FeeSerializer(c.fees.select_related("candidate__contact", "received_by"), many=True,
                                          context={"request": request}).data)
        self._edit(c)
        if not self.acc.can_edit_field("recruitment.fees"):
            raise PermissionDenied("You can't record candidate charges.")
        data = dict(request.data.items())
        data["due_on"] = _date(data.get("due_on"), "due_on")
        data["paid_on"] = _date(data.get("paid_on"), "paid_on")
        fee = services.add_fee(request.user, c, data)
        return Response(FeeSerializer(fee, context={"request": request}).data, status=201)

    @action(detail=False, methods=["get"], url_path="fee-policy")
    def fee_policy(self, request):
        p = services.fee_policy()
        return Response({"legal_note": p["legal_note"], "require_acknowledgement": p["require_acknowledgement"],
                         "caps": p["caps"]})


# ------------------------------------------------------------------ employers
class EmployerViewSet(_Scoped, viewsets.ModelViewSet):
    model = Employer
    serializer_class = EmployerSerializer
    search_fields = ["name", "code", "industry", "city", "country", "contact_name"]
    ordering_fields = ["name", "created_at"]

    def get_queryset(self):
        p = self.request.query_params
        qs = self.scoped().select_related("owner", "department", "verified_by").annotate(
            open_vacancies=Count("vacancies", filter=Q(vacancies__status=Vacancy.Status.OPEN), distinct=True),
            placements_count=Count("placements", distinct=True))
        for f in ("status", "country"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}__in": v.split(",")})
        if v := p.get("department"):
            qs = qs.filter(department_id=v)
        if p.get("verified") in ("0", "1"):
            qs = qs.filter(is_verified=p["verified"] == "1")
        return qs.order_by("name", "id") if not p.get("ordering") else qs

    def _out(self, e, status=200):
        return Response(self.get_serializer(self.get_queryset().get(pk=e.pk)).data, status=status)

    def create(self, request, *args, **kwargs):
        from apps.crm.models import ContactRelationship, Lead
        from apps.crm import services as crm

        dept = _department_for_new(request)
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = dict(s.validated_data)
        lead = None
        if lid := d.pop("lead_id", None):
            lead = self.acc.filter(Lead.objects.all(), "view").filter(pk=lid).first()
            if lead is None:
                raise ValidationError({"lead_id": "Lead not found."})
        owner = _owner_from(request) or request.user
        with transaction.atomic():
            e = Employer.objects.create(
                code=next_code(f"employer:{dept.code}", f"{dept.code}-E-", 4), department=dept,
                owner=owner, team=owner.team, lead=lead, contact=lead.contact if lead else None,
                account=lead.account if lead else None, created_by=request.user, updated_by=request.user, **d)
            if e.contact_id:
                crm.ensure_relationship(e.contact, dept, None, ContactRelationship.Kind.EMPLOYER, owner)
        log_activity(request.user, "employer.created", e, label=e.name)
        return self._out(e, 201)

    def update(self, request, *args, **kwargs):
        e = self._edit()
        check_version(request, e)
        before = snapshot(e)
        s = self.get_serializer(e, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.validated_data.pop("lead_id", None)
        e = s.save(updated_by=request.user)
        log_activity(request.user, "employer.updated", e, label=e.name, changes=diff_instance(before, e))
        return self._out(e)

    def destroy(self, request, *args, **kwargs):
        e = self.get_object()
        if not self.acc.can("delete", e):
            raise PermissionDenied("You can't delete employers.")
        if e.vacancies.exists():
            raise ValidationError("This employer has vacancies; mark it inactive instead.")
        log_activity(request.user, "employer.deleted", e, label=e.name)
        e.delete()
        return Response(status=204)

    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        e = self._edit()
        verified = bool(request.data.get("verified", True))
        note = (request.data.get("note") or "").strip()
        if verified and not note:
            raise ValidationError({"note": "What was checked (licence, registration, demand letter)?"})
        e.is_verified, e.verification_note = verified, note[:300]
        e.verified_at, e.verified_by = (timezone.now(), request.user) if verified else (None, None)
        if verified and e.status == Employer.Status.PROSPECT:
            e.status = Employer.Status.ACTIVE
        e.updated_by = request.user
        e.save()
        log_activity(request.user, "employer.verified" if verified else "employer.unverified", e, label=e.name,
                     note=note)
        return self._out(e)


# ------------------------------------------------------------------ vacancies
class VacancyViewSet(_Scoped, viewsets.ModelViewSet):
    model = Vacancy
    serializer_class = VacancySerializer
    search_fields = ["title", "code", "employer__name", "location", "country"]
    ordering_fields = ["created_at", "closes_on", "title"]

    def get_queryset(self):
        p = self.request.query_params
        qs = self.scoped().select_related("employer", "category", "owner", "department").prefetch_related(
            "requirements__skill", "recruiters").annotate(joined=Count("applications", filter=Q(applications__stage=A.JOINED)))
        if v := p.get("status"):
            qs = qs.filter(status__in=v.split(","))
        for f in ("employer", "department", "category"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}_id": v})
        if v := p.get("country"):
            qs = qs.filter(country__iexact=v)
        if p.get("open") == "1":
            qs = qs.filter(status=Vacancy.Status.OPEN)
        if p.get("mine") == "1":
            qs = qs.filter(Q(owner=self.request.user) | Q(employer__owner=self.request.user)
                           | Q(recruiters=self.request.user)).distinct()
        return qs.order_by("-created_at", "-id") if not p.get("ordering") else qs

    def _with_counts(self, v):
        rows = v.applications.values("stage").annotate(n=Count("pk"))
        v._stage_counts = {r["stage"]: r["n"] for r in rows}
        return v

    def retrieve(self, request, *args, **kwargs):
        return Response(self.get_serializer(self._with_counts(self.get_object())).data)

    def _out(self, v, status=200):
        return Response(self.get_serializer(self._with_counts(self.get_queryset().get(pk=v.pk))).data, status=status)

    def _requirements(self, v, rows):
        if rows is None:
            return
        v.requirements.all().delete()
        VacancyRequirement.objects.bulk_create([VacancyRequirement(vacancy=v, **r) for r in rows])

    def create(self, request, *args, **kwargs):
        if not self.acc.has("recruitment.create"):
            raise PermissionDenied("You can't add vacancies.")
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = dict(s.validated_data)
        employer = d["employer"]
        if not self.acc.can("view", employer):
            raise ValidationError({"employer_id": "Unknown employer."})
        if employer.status == Employer.Status.INACTIVE:
            raise ValidationError({"employer_id": "This employer is inactive."})
        reqs = d.pop("requirements", [])
        recruiters = d.pop("recruiters", [])
        dept = employer.department
        owner = _owner_from(request) or request.user
        draft = bool(request.data.get("draft"))
        with transaction.atomic():
            v = Vacancy.objects.create(
                code=next_code(f"vacancy:{dept.code}", f"{dept.code}-V-", 4), department=dept,
                business_unit=employer.business_unit, owner=owner, team=owner.team,
                status=Vacancy.Status.DRAFT if draft else Vacancy.Status.OPEN,
                opened_on=None if draft else timezone.localdate(), created_by=request.user, updated_by=request.user,
                **d)
            self._requirements(v, reqs)
            v.recruiters.set(recruiters)
        log_activity(request.user, "vacancy.created", v, label=f"{v.code} {v.title}")
        return self._out(v, 201)

    def update(self, request, *args, **kwargs):
        v = self._edit()
        check_version(request, v)
        before = snapshot(v)
        s = self.get_serializer(v, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        reqs = s.validated_data.pop("requirements", None)
        if "employer" in s.validated_data and s.validated_data["employer"] != v.employer:
            raise ValidationError({"employer_id": "A vacancy can't move to another employer."})
        with transaction.atomic():
            v = s.save(updated_by=request.user)
            self._requirements(v, reqs)
        log_activity(request.user, "vacancy.updated", v, label=v.code, changes=diff_instance(before, v))
        return self._out(v)

    def destroy(self, request, *args, **kwargs):
        v = self.get_object()
        if not self.acc.can("delete", v):
            raise PermissionDenied("You can't delete vacancies.")
        if v.applications.exists():
            raise ValidationError("Candidates are in the running; close the vacancy instead.")
        log_activity(request.user, "vacancy.deleted", v, label=v.code)
        v.delete()
        return Response(status=204)

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        v = self._edit()
        to = request.data.get("status")
        if to == Vacancy.Status.OPEN:
            return self._out(services.open_vacancy(v, request.user))
        if to not in (Vacancy.Status.ON_HOLD, Vacancy.Status.CLOSED, Vacancy.Status.FILLED):
            raise ValidationError({"status": "Open, hold, fill or close."})
        before = v.status
        v.status, v.updated_by = to, request.user
        v.save()
        log_activity(request.user, "vacancy.status", v, label=v.code, **{"from": before, "to": to})
        return self._out(v)

    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        v = self._edit()
        note = (request.data.get("note") or "").strip()
        if not note:
            raise ValidationError({"note": "What was checked (demand letter, job order, attestation)?"})
        v.is_verified, v.updated_by = True, request.user
        v.save()
        log_activity(request.user, "vacancy.verified", v, label=v.code, note=note)
        return self._out(v)

    @action(detail=True, methods=["get"])
    def matches(self, request, pk=None):
        v = self.get_object()
        pool = self.acc.filter(Candidate.objects.all(), "view").filter(
            department=v.department, status__in=Candidate.AVAILABLE).exclude(applications__vacancy=v) \
            .select_related("contact").prefetch_related("skills", "categories", "qualifications")
        if v.country and v.country.lower() != "india":
            pool = pool.filter(track=Track.ABROAD)
        ranked = matching.rank_candidates(v, pool, limit=min(_int(request.query_params.get("limit")) or 25, 100),
                                          min_score=_int(request.query_params.get("min_score")) or 0)
        return Response([{"candidate": {"id": c.pk, "code": c.code, "name": c.contact.name, "headline": c.headline,
                                        "experience_years": c.experience_years, "status": c.status,
                                        "eligibility": c.eligibility, "track": c.track},
                          **s} for c, s in ranked])


# ------------------------------------------------------------------ applications
class ApplicationViewSet(_Scoped, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    model = Application
    serializer_class = ApplicationSerializer
    search_fields = ["candidate__contact__name", "candidate__code", "vacancy__title", "vacancy__code"]
    ordering_fields = ["created_at", "match_score", "stage_changed_at"]

    def _with_interviews(self):
        """Interviews ride along on detail views and on one person's / one vacancy's list (small, bounded)."""
        p = self.request.query_params
        return self.action != "list" or bool(p.get("candidate") or p.get("vacancy"))

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "with_interviews": self._with_interviews()}

    def get_queryset(self):
        p = self.request.query_params
        qs = self.scoped().select_related("candidate__contact", "vacancy__employer", "owner", "offer",
                                          "placement")
        if self._with_interviews():
            qs = qs.prefetch_related(Prefetch("interviews", Interview.objects.prefetch_related("feedback__author")))
        if v := p.get("stage"):
            qs = qs.filter(stage__in=v.split(","))
        if p.get("open") == "1":
            qs = qs.filter(stage__in=Application.OPEN)
        for f in ("candidate", "vacancy", "department"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}_id": v})
        if v := p.get("employer"):
            qs = qs.filter(vacancy__employer_id=v)
        if p.get("mine") == "1":
            qs = qs.filter(Q(owner=self.request.user) | Q(candidate__owner=self.request.user))
        return qs.order_by("-match_score", "-created_at") if p.get("vacancy") and not p.get("ordering") \
            else qs.order_by("-created_at", "-id") if not p.get("ordering") else qs

    def _out(self, app, status=200):
        ctx = {"request": self.request, "with_interviews": True}
        return Response(ApplicationSerializer(self.get_queryset().get(pk=app.pk), context=ctx).data, status=status)

    def create(self, request, *args, **kwargs):
        """Shortlist a candidate for a vacancy."""
        if not self.acc.has("recruitment.create"):
            raise PermissionDenied("You can't shortlist candidates.")
        c = self.acc.filter(Candidate.objects.all(), "view").filter(pk=_int(request.data.get("candidate_id"))).first()
        v = self.acc.filter(Vacancy.objects.all(), "view").filter(pk=_int(request.data.get("vacancy_id"))).first()
        if c is None:
            raise ValidationError({"candidate_id": "Unknown candidate."})
        if v is None:
            raise ValidationError({"vacancy_id": "Unknown vacancy."})
        if not self.acc.can("edit", c):
            raise PermissionDenied("You can't put this candidate forward.")
        app = services.shortlist(request.user, c, v, override_reason=request.data.get("override_reason", ""))
        return self._out(app, 201)

    @action(detail=True, methods=["post"])
    def stage(self, request, pk=None):
        app = self._edit()
        return self._out(services.move(app, request.user, request.data.get("stage", ""), request.data.get("note", "")))

    @action(detail=True, methods=["post"])
    def interviews(self, request, pk=None):
        app = self._edit()
        data = dict(request.data.items())
        data["scheduled_at"] = _dt(request.data.get("scheduled_at"), "scheduled_at")
        services.schedule_interview(app, request.user, data)
        return self._out(app, 201)

    @action(detail=True, methods=["post"])
    def offer(self, request, pk=None):
        app = self._edit()
        data = dict(request.data.items())
        for f in ("offered_on", "respond_by", "joining_date"):
            data[f] = _date(request.data.get(f), f)
        services.make_offer(app, request.user, data)
        return self._out(app)

    @action(detail=True, methods=["post"], url_path="offer/respond")
    def respond(self, request, pk=None):
        app = self._edit()
        services.respond_offer(app, request.user, accepted=bool(request.data.get("accepted")),
                               reason=request.data.get("reason", ""))
        return self._out(app)

    @action(detail=True, methods=["post"])
    def join(self, request, pk=None):
        app = self._edit()
        services.record_joining(app, request.user, joined_on=_date(request.data.get("joined_on"), "joined_on"))
        return self._out(app)


class InterviewViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Interviews across visible applications (calendar and agenda)."""

    permission_classes = [REC, requires("recruitment.view")]
    serializer_class = InterviewSerializer
    ordering_fields = ["scheduled_at"]

    def get_queryset(self):
        p, acc = self.request.query_params, access_for(self.request.user)
        apps = acc.filter(Application.objects.all(), "view")
        qs = Interview.objects.filter(application__in=apps).select_related(
            "application__candidate__contact", "application__vacancy__employer").prefetch_related("feedback__author")
        if v := _date(p.get("from"), "from"):
            qs = qs.filter(scheduled_at__date__gte=v)
        if v := _date(p.get("to"), "to"):
            qs = qs.filter(scheduled_at__date__lte=v)
        if v := p.get("status"):
            qs = qs.filter(status__in=v.split(","))
        if p.get("mine") == "1":
            qs = qs.filter(Q(application__candidate__owner=self.request.user) | Q(application__owner=self.request.user))
        if v := p.get("application"):
            qs = qs.filter(application_id=v)
        return qs.order_by("scheduled_at", "id")

    def _edit(self):
        iv = self.get_object()
        if not access_for(self.request.user).can("edit", iv.application):
            raise PermissionDenied("You can't change this interview.")
        return iv

    def _out(self, iv):
        return Response(self.get_serializer(self.get_queryset().get(pk=iv.pk)).data)

    @action(detail=True, methods=["post"])
    def reschedule(self, request, pk=None):
        iv = self._edit()
        services.reschedule(iv, request.user, _dt(request.data.get("scheduled_at"), "scheduled_at"),
                            request.data.get("reason", ""))
        return self._out(iv)

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        iv = self._edit()
        services.close_interview(iv, request.user, status=request.data.get("status", ""),
                                 result=request.data.get("result", ""), reason=request.data.get("reason", ""))
        return self._out(iv)

    @action(detail=True, methods=["post"])
    def feedback(self, request, pk=None):
        iv = self._edit()
        services.add_feedback(iv, request.user, request.data)
        return self._out(iv)


class PlacementViewSet(_Scoped, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    model = Placement
    serializer_class = PlacementSerializer
    search_fields = ["candidate__contact__name", "candidate__code", "employer__name", "vacancy__title"]
    ordering_fields = ["joined_on", "guarantee_until"]

    def get_queryset(self):
        p = self.request.query_params
        qs = self.scoped().select_related("candidate__contact", "employer", "vacancy", "owner").prefetch_related(
            "check_ins__done_by")
        if v := p.get("status"):
            qs = qs.filter(status__in=v.split(","))
        for f in ("employer", "candidate", "department"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}_id": v})
        if p.get("check_ins_due") == "1":
            qs = qs.filter(check_ins__done_at__isnull=True, check_ins__due_on__lte=timezone.localdate()).distinct()
        if p.get("replacement_due") == "1":
            qs = qs.filter(replacement_due=True)
        return qs.order_by("-joined_on", "-id") if not p.get("ordering") else qs

    def _out(self, pl):
        return Response(self.get_serializer(self.get_queryset().get(pk=pl.pk)).data)

    @action(detail=True, methods=["post"], url_path=r"check-ins/(?P<ci_id>\d+)")
    def check_in(self, request, pk=None, ci_id=None):
        pl = self._edit()
        ci = pl.check_ins.filter(pk=ci_id).first()
        if ci is None:
            raise ValidationError("Unknown check-in.")
        services.complete_check_in(ci, request.user, outcome=request.data.get("outcome", ""),
                                   note=request.data.get("note", ""))
        return self._out(pl)

    @action(detail=True, methods=["post"])
    def left(self, request, pk=None):
        pl = self._edit()
        services.mark_left(pl, request.user, left_on=_date(request.data.get("left_on"), "left_on"),
                           reason=request.data.get("reason", ""))
        return self._out(pl)

    @action(detail=True, methods=["post"], url_path="fee-status")
    def fee_status(self, request, pk=None):
        pl = self._edit()
        if not self.acc.can_edit_field("recruitment.fees"):
            raise PermissionDenied("You can't change placement fees.")
        to = request.data.get("fee_status")
        if to not in Placement.FeeStatus.values:
            raise ValidationError({"fee_status": "Unknown status."})
        before = pl.fee_status
        pl.fee_status, pl.updated_by = to, request.user
        pl.save()
        log_activity(request.user, "placement.fee_status", pl, label=pl.candidate.code, **{"from": before, "to": to})
        return self._out(pl)


class FeeViewSet(_Scoped, mixins.ListModelMixin, viewsets.GenericViewSet):
    """Register of candidate charges, kept apart from employer fees."""

    model = RegistrationFee
    serializer_class = FeeSerializer
    search_fields = ["candidate__contact__name", "candidate__code", "receipt_number", "reference"]

    def get_queryset(self):
        p = self.request.query_params
        qs = self.scoped().select_related("candidate__contact", "received_by")
        for f in ("status", "kind"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}__in": v.split(",")})
        for f in ("candidate", "department"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}_id": v})
        if v := _date(p.get("from"), "from"):
            qs = qs.filter(Q(paid_on__gte=v) | Q(paid_on__isnull=True, created_at__date__gte=v))
        if v := _date(p.get("to"), "to"):
            qs = qs.filter(Q(paid_on__lte=v) | Q(paid_on__isnull=True, created_at__date__lte=v))
        return qs.order_by("-created_at", "-id")

    def _money_guard(self, fee):
        self._edit(fee)
        if not self.acc.can_edit_field("recruitment.fees"):
            raise PermissionDenied("You can't record candidate charges.")

    @action(detail=True, methods=["post"])
    def pay(self, request, pk=None):
        from apps.core.idempotency import idempotent

        fee = self.get_object()
        self._money_guard(fee)

        def run():
            data = dict(request.data.items())
            data["paid_on"] = _date(request.data.get("paid_on"), "paid_on")
            services.pay_fee(fee, request.user, data)
            return Response(self.get_serializer(RegistrationFee.objects.get(pk=fee.pk)).data)

        return idempotent(request, f"candidate-fee:{fee.pk}:pay", run)

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        fee = self.get_object()
        self._money_guard(fee)
        services.close_fee(fee, request.user, status=request.data.get("status", ""),
                           reason=request.data.get("reason", ""))
        return Response(self.get_serializer(RegistrationFee.objects.get(pk=fee.pk)).data)


class VisaViewSet(VisaViewSetBase):
    permission_classes = [REC, requires("recruitment.view")]
    model, owner_model, owner_field, module = VisaCase, Candidate, "candidate", "recruitment"
    serializer_class = VisaSerializer

    def get_queryset(self):
        return super().get_queryset().select_related("application__vacancy")

    def check_owner(self, owner):
        if owner.track != Track.ABROAD:
            raise ValidationError({"candidate_id": "Visa cases are for overseas candidates."})

    def missing_docs(self, owner):
        from apps.documents import services as docs

        return docs.outstanding(CandidateDocument.objects.filter(candidate=owner).select_related("document_type"))

    def context(self, case):
        c = case.candidate
        return {"assignee": c.owner, "person": c.contact.name, "link": f"/recruitment/candidates/{c.pk}"}


class SummaryView(APIView):
    """Recruitment KPIs (SRS §8: Job Consultancy and Abroad Job Consultancy) for what the viewer can see."""

    permission_classes = [REC, requires("recruitment.view")]

    def get(self, request):
        p, acc = request.query_params, access_for(request.user)
        today = timezone.localdate()
        start = _date(p.get("from"), "from") or today.replace(day=1)
        end = _date(p.get("to"), "to") or today
        dept = _int(p.get("department"))

        def scoped(model):
            qs = acc.filter(model.objects.all(), "view")
            return qs.filter(department_id=dept) if dept else qs

        cands, vacs, apps = scoped(Candidate), scoped(Vacancy), scoped(Application)
        within = {"gte": start, "lte": end}
        interviews = Interview.objects.filter(application__in=apps)
        placements = scoped(Placement)
        visas = scoped(VisaCase)
        docs = CandidateDocument.objects.filter(candidate__in=cands, status__in=[DocStatus.RECEIVED, DocStatus.VERIFIED],
                                                expires_on__gte=today, expires_on__lte=today + timedelta(days=30))
        rng = {f"__{k}": v for k, v in within.items()}

        def between(qs, field):
            return qs.filter(**{f"{field}{k}": v for k, v in rng.items()})

        upcoming = interviews.filter(status=Interview.Status.SCHEDULED, scheduled_at__gte=timezone.now(),
                                     scheduled_at__lte=timezone.now() + timedelta(days=7)) \
            .select_related("application__candidate__contact", "application__vacancy__employer")[:10]
        return Response({
            "period": {"from": start, "to": end},
            "kpis": {
                "registrations": between(cands, "registered_on").count(),
                "verified_profiles": between(cands, "verified_at__date").count(),
                "employer_leads": between(scoped(Employer), "created_at__date").count(),
                "vacancies_opened": between(vacs, "opened_on").count(),
                "verified_vacancies": vacs.filter(status=Vacancy.Status.OPEN, is_verified=True).count(),
                "submissions": between(apps, "submitted_at__date").count(),
                "interviews": between(interviews, "scheduled_at__date").exclude(
                    status=Interview.Status.CANCELLED).count(),
                "offers": between(apps.filter(offer__isnull=False), "offer__offered_on").count(),
                "placements": between(placements, "joined_on").count(),
                "visas_approved": between(visas.filter(status=VisaCase.Status.APPROVED), "decision_on").count(),
                "visas_refused": between(visas.filter(status=VisaCase.Status.REFUSED), "decision_on").count(),
            },
            "now": {
                "open_vacancies": vacs.filter(status=Vacancy.Status.OPEN).count(),
                "openings": sum(vacs.filter(status=Vacancy.Status.OPEN).values_list("openings", flat=True)),
                "available_candidates": cands.filter(status__in=Candidate.AVAILABLE).count(),
                "pipeline": {r["stage"]: r["n"] for r in apps.filter(stage__in=Application.OPEN)
                             .values("stage").annotate(n=Count("pk"))},
                "open_visas": visas.filter(status__in=VisaCase.OPEN).count(),
                "documents_expiring": docs.count(),
                "check_ins_due": placements.filter(check_ins__done_at__isnull=True,
                                                   check_ins__due_on__lte=today).distinct().count(),
                "replacements_due": placements.filter(replacement_due=True, status=Placement.Status.LEFT).count(),
            },
            "upcoming_interviews": [{
                "id": i.pk, "scheduled_at": i.scheduled_at, "title": i.title, "mode": i.mode,
                "candidate": {"id": i.application.candidate_id, "name": i.application.candidate.contact.name},
                "vacancy": {"id": i.application.vacancy_id, "title": i.application.vacancy.title,
                            "employer": i.application.vacancy.employer.name}} for i in upcoming],
        })

