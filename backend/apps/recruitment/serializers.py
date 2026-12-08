from rest_framework import serializers

from apps.accounts.models import User
from apps.accounts.serializers import UserMiniSerializer
from apps.documents.serializers import VisaSerializerBase
from apps.rbac.drf import FieldPermissionMixin
from apps.rbac.engine import access_for

from .models import (Application, Candidate, CandidateExperience, CandidateQualification, Employer, Interview,
                     InterviewFeedback, JobCategory, Offer, Placement, PlacementCheckIn, RegistrationFee, Skill,
                     Vacancy, VacancyRequirement, VisaCase)


def _mini(obj, *fields):
    return {f: getattr(obj, f) for f in ("id", *fields)} if obj is not None else None


def _dept(obj):
    return {"id": obj.department_id, "name": obj.department.name, "code": obj.department.code} \
        if obj.department_id else None


class _CanEdit:
    def get_can_edit(self, obj):
        req = self.context.get("request")
        return bool(req and access_for(req.user).can("edit", obj))


class JobCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = JobCategory
        fields = ["id", "name", "is_active"]


class SkillSerializer(serializers.ModelSerializer):
    class Meta:
        model = Skill
        fields = ["id", "name"]


def contact_payload(c):
    return {"id": c.pk, "name": c.name, "phone": c.phone, "email": c.email, "city": c.city, "country": c.country}


class CandidateListSerializer(_CanEdit, serializers.ModelSerializer):
    name = serializers.CharField(source="contact.name", read_only=True)
    phone = serializers.CharField(source="contact.phone", read_only=True)
    owner = UserMiniSerializer(read_only=True)
    department = serializers.SerializerMethodField()
    skills = SkillSerializer(many=True, read_only=True)
    open_applications = serializers.IntegerField(read_only=True, default=0)
    docs_outstanding = serializers.IntegerField(read_only=True, default=0)
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = Candidate
        fields = ["id", "code", "name", "phone", "track", "status", "headline", "experience_years",
                  "highest_qualification", "preferred_locations", "eligibility", "owner", "department", "skills",
                  "registered_on", "next_follow_up_on", "open_applications", "docs_outstanding", "can_edit",
                  "created_at"]

    def get_department(self, obj):
        return _dept(obj)


class ExperienceSerializer(serializers.ModelSerializer):
    class Meta:
        model = CandidateExperience
        fields = ["id", "title", "employer", "location", "start_date", "end_date", "is_current", "description"]


class QualificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = CandidateQualification
        fields = ["id", "level", "title", "institution", "year", "score"]


class CandidateSerializer(_CanEdit, serializers.ModelSerializer):
    contact = serializers.SerializerMethodField()
    lead = serializers.SerializerMethodField()
    owner = UserMiniSerializer(read_only=True)
    department = serializers.SerializerMethodField()
    business_unit = serializers.SerializerMethodField()
    skills = SkillSerializer(many=True, read_only=True)
    categories = JobCategorySerializer(many=True, read_only=True)
    skill_ids = serializers.PrimaryKeyRelatedField(source="skills", queryset=Skill.objects.all(), many=True,
                                                   write_only=True, required=False)
    category_ids = serializers.PrimaryKeyRelatedField(source="categories", queryset=JobCategory.objects.all(),
                                                      many=True, write_only=True, required=False)
    experiences = ExperienceSerializer(many=True, read_only=True)
    qualifications = QualificationSerializer(many=True, read_only=True)
    verified_by = UserMiniSerializer(read_only=True)
    resume_approved_by = UserMiniSerializer(read_only=True)
    eligibility_checked_by = UserMiniSerializer(read_only=True)
    can_edit = serializers.SerializerMethodField()
    version = serializers.IntegerField(read_only=True)

    class Meta:
        model = Candidate
        fields = ["id", "code", "contact", "lead", "track", "status", "headline", "current_title",
                  "current_employer", "experience_years", "highest_qualification", "skills", "skill_ids",
                  "categories", "category_ids", "languages", "preferred_locations", "willing_to_relocate",
                  "notice_period_days", "current_salary", "expected_salary", "nationality", "registered_on",
                  "verified_at", "verified_by", "resume_approved_at", "resume_approved_by", "eligibility",
                  "eligibility_note", "eligibility_checked_at", "eligibility_checked_by", "share_consent",
                  "share_consent_at", "next_follow_up_on", "notes", "owner", "department", "business_unit",
                  "experiences", "qualifications", "can_edit", "version", "created_at", "updated_at"]
        read_only_fields = ["code", "track", "status", "registered_on", "verified_at", "resume_approved_at",
                            "eligibility", "eligibility_note", "eligibility_checked_at", "share_consent",
                            "share_consent_at"]

    def get_contact(self, obj):
        return contact_payload(obj.contact)

    def get_lead(self, obj):
        return _mini(obj.lead, "code", "name") if obj.lead_id else None

    def get_department(self, obj):
        return _dept(obj)

    def get_business_unit(self, obj):
        return _mini(obj.business_unit, "name")

    def validate_languages(self, v):
        return _str_list(v, "languages")

    def validate_preferred_locations(self, v):
        return _str_list(v, "preferred_locations")


def _str_list(v, field):
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise serializers.ValidationError("Send a list of names.")
    out, seen = [], set()
    for x in v:
        x = x.strip()[:80]
        if x and x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out[:20]


class EmployerSerializer(_CanEdit, FieldPermissionMixin, serializers.ModelSerializer):
    sensitive_fields = {"fee_basis": "recruitment.fees", "fee_value": "recruitment.fees"}
    owner = UserMiniSerializer(read_only=True)
    department = serializers.SerializerMethodField()
    verified_by = UserMiniSerializer(read_only=True)
    open_vacancies = serializers.IntegerField(read_only=True, default=0)
    placements_count = serializers.IntegerField(read_only=True, default=0)
    can_edit = serializers.SerializerMethodField()
    version = serializers.IntegerField(read_only=True)
    lead_id = serializers.IntegerField(required=False, allow_null=True, write_only=True)

    class Meta:
        model = Employer
        fields = ["id", "code", "name", "industry", "country", "city", "website", "contact_name", "contact_email",
                  "contact_phone", "status", "is_verified", "verified_at", "verified_by", "verification_note",
                  "fee_basis", "fee_value", "replacement_days", "payment_terms_days", "notes", "owner",
                  "department", "open_vacancies", "placements_count", "can_edit", "version", "lead_id",
                  "created_at"]
        read_only_fields = ["code", "is_verified", "verified_at", "verification_note"]

    def get_department(self, obj):
        return _dept(obj)


class RequirementSerializer(serializers.ModelSerializer):
    skill_id = serializers.PrimaryKeyRelatedField(source="skill", queryset=Skill.objects.all(), required=False,
                                                  allow_null=True)
    label = serializers.CharField(read_only=True)

    class Meta:
        model = VacancyRequirement
        fields = ["id", "kind", "skill_id", "value", "label", "is_mandatory", "weight"]

    def validate(self, attrs):
        kind = attrs.get("kind", VacancyRequirement.Kind.SKILL)
        if kind == VacancyRequirement.Kind.SKILL and not attrs.get("skill"):
            raise serializers.ValidationError({"skill_id": "Choose the skill."})
        if kind != VacancyRequirement.Kind.SKILL and not (attrs.get("value") or "").strip():
            raise serializers.ValidationError({"value": "Name the language or certificate."})
        if not 1 <= attrs.get("weight", 3) <= 5:
            raise serializers.ValidationError({"weight": "Weight runs from 1 to 5."})
        return attrs


class VacancySerializer(_CanEdit, serializers.ModelSerializer):
    employer_id = serializers.PrimaryKeyRelatedField(source="employer", queryset=Employer.objects.all())
    employer = serializers.SerializerMethodField()
    category_id = serializers.PrimaryKeyRelatedField(source="category", queryset=JobCategory.objects.all(),
                                                     required=False, allow_null=True)
    category = JobCategorySerializer(read_only=True)
    requirements = RequirementSerializer(many=True, required=False)
    owner = UserMiniSerializer(read_only=True)
    recruiters = UserMiniSerializer(many=True, read_only=True)
    recruiter_ids = serializers.PrimaryKeyRelatedField(source="recruiters", many=True, write_only=True,
                                                       required=False, queryset=User.objects.filter(is_active=True))
    department = serializers.SerializerMethodField()
    pipeline = serializers.SerializerMethodField()
    joined = serializers.IntegerField(read_only=True, default=0)
    can_edit = serializers.SerializerMethodField()
    version = serializers.IntegerField(read_only=True)

    class Meta:
        model = Vacancy
        fields = ["id", "code", "employer_id", "employer", "title", "category_id", "category", "description",
                  "location", "country", "openings", "employment_type", "experience_min", "experience_max",
                  "qualification_min", "salary_min", "salary_max", "salary_currency", "salary_period", "benefits",
                  "status", "is_verified", "opened_on", "closes_on", "requirements", "owner", "recruiters",
                  "recruiter_ids", "department",
                  "pipeline", "joined", "can_edit", "version", "created_at"]
        read_only_fields = ["code", "status", "is_verified", "opened_on"]

    def get_employer(self, obj):
        e = obj.employer
        return {"id": e.pk, "name": e.name, "code": e.code, "country": e.country, "is_verified": e.is_verified}

    def get_department(self, obj):
        return _dept(obj)

    def get_pipeline(self, obj):
        return getattr(obj, "_stage_counts", None)

    def validate(self, attrs):
        lo, hi = attrs.get("salary_min"), attrs.get("salary_max")
        if lo is not None and hi is not None and hi < lo:
            raise serializers.ValidationError({"salary_max": "The maximum is below the minimum."})
        emin, emax = attrs.get("experience_min"), attrs.get("experience_max")
        if emin is not None and emax is not None and emax < emin:
            raise serializers.ValidationError({"experience_max": "The maximum is below the minimum."})
        if attrs.get("openings") == 0:
            raise serializers.ValidationError({"openings": "At least one opening."})
        return attrs


class OfferSerializer(serializers.ModelSerializer):
    class Meta:
        model = Offer
        fields = ["id", "position", "salary", "salary_currency", "salary_period", "offered_on", "respond_by",
                  "joining_date", "status", "responded_on", "decline_reason"]


class FeedbackSerializer(serializers.ModelSerializer):
    author = UserMiniSerializer(read_only=True)

    class Meta:
        model = InterviewFeedback
        fields = ["id", "source", "given_by", "author", "rating", "recommendation", "strengths", "concerns",
                  "created_at"]


class InterviewSerializer(serializers.ModelSerializer):
    feedback = FeedbackSerializer(many=True, read_only=True)
    candidate = serializers.SerializerMethodField()
    vacancy = serializers.SerializerMethodField()
    application_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Interview
        fields = ["id", "application_id", "round", "title", "scheduled_at", "duration_minutes", "mode", "location",
                  "interviewer", "status", "result", "cancel_reason", "feedback", "candidate", "vacancy",
                  "created_at"]

    def get_candidate(self, obj):
        c = obj.application.candidate
        return {"id": c.pk, "code": c.code, "name": c.contact.name}

    def get_vacancy(self, obj):
        v = obj.application.vacancy
        return {"id": v.pk, "code": v.code, "title": v.title, "employer": v.employer.name}


class ApplicationSerializer(_CanEdit, serializers.ModelSerializer):
    candidate = serializers.SerializerMethodField()
    vacancy = serializers.SerializerMethodField()
    owner = UserMiniSerializer(read_only=True)
    offer = serializers.SerializerMethodField()
    interviews = serializers.SerializerMethodField()
    placement_id = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = Application
        fields = ["id", "candidate", "vacancy", "stage", "match_score", "match_detail", "override_reason",
                  "submitted_at", "stage_changed_at", "closed_reason", "closed_at_stage", "owner", "offer",
                  "interviews", "placement_id", "can_edit", "created_at"]

    def get_candidate(self, obj):
        c = obj.candidate
        return {"id": c.pk, "code": c.code, "name": c.contact.name, "track": c.track, "status": c.status,
                "eligibility": c.eligibility, "share_consent": c.share_consent}

    def get_vacancy(self, obj):
        v = obj.vacancy
        return {"id": v.pk, "code": v.code, "title": v.title, "employer": {"id": v.employer_id, "name": v.employer.name},
                "country": v.country, "location": v.location, "is_verified": v.is_verified, "status": v.status}

    def get_offer(self, obj):
        try:
            return OfferSerializer(obj.offer).data
        except Offer.DoesNotExist:
            return None

    def get_interviews(self, obj):
        if not self.context.get("with_interviews"):
            return None
        return [{"id": i.pk, "round": i.round, "title": i.title, "scheduled_at": i.scheduled_at, "mode": i.mode,
                 "location": i.location, "interviewer": i.interviewer, "status": i.status, "result": i.result,
                 "duration_minutes": i.duration_minutes, "cancel_reason": i.cancel_reason,
                 "feedback": FeedbackSerializer(i.feedback.all(), many=True).data}
                for i in obj.interviews.all()]

    def get_placement_id(self, obj):
        try:
            return obj.placement.pk
        except Placement.DoesNotExist:
            return None


class CheckInSerializer(serializers.ModelSerializer):
    done_by = UserMiniSerializer(read_only=True)

    class Meta:
        model = PlacementCheckIn
        fields = ["id", "label", "due_on", "outcome", "note", "done_at", "done_by"]


class PlacementSerializer(_CanEdit, FieldPermissionMixin, serializers.ModelSerializer):
    sensitive_fields = {"placement_fee": "recruitment.fees", "fee_status": "recruitment.fees"}
    candidate = serializers.SerializerMethodField()
    employer = serializers.SerializerMethodField()
    vacancy = serializers.SerializerMethodField()
    owner = UserMiniSerializer(read_only=True)
    check_ins = CheckInSerializer(many=True, read_only=True)
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = Placement
        fields = ["id", "candidate", "employer", "vacancy", "joined_on", "salary", "salary_currency",
                  "salary_period", "guarantee_until", "status", "left_on", "left_reason", "replacement_due",
                  "placement_fee", "fee_status", "owner", "check_ins", "can_edit", "created_at"]

    def get_candidate(self, obj):
        return {"id": obj.candidate_id, "code": obj.candidate.code, "name": obj.candidate.contact.name}

    def get_employer(self, obj):
        return {"id": obj.employer_id, "name": obj.employer.name}

    def get_vacancy(self, obj):
        return {"id": obj.vacancy_id, "code": obj.vacancy.code, "title": obj.vacancy.title,
                "country": obj.vacancy.country}


class FeeSerializer(_CanEdit, FieldPermissionMixin, serializers.ModelSerializer):
    sensitive_fields = {"amount": "recruitment.fees"}
    candidate = serializers.SerializerMethodField()
    received_by = UserMiniSerializer(read_only=True)
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = RegistrationFee
        fields = ["id", "candidate", "kind", "description", "amount", "status", "due_on", "paid_on", "mode",
                  "reference", "receipt_number", "received_by", "legal_note", "acknowledged", "closed_reason",
                  "closed_on", "can_edit", "created_at"]

    def get_candidate(self, obj):
        return {"id": obj.candidate_id, "code": obj.candidate.code, "name": obj.candidate.contact.name}


class VisaSerializer(VisaSerializerBase):
    candidate = serializers.SerializerMethodField()
    application_id = serializers.PrimaryKeyRelatedField(source="application", queryset=Application.objects.all(),
                                                        required=False, allow_null=True)

    class Meta(VisaSerializerBase.Meta):
        model = VisaCase
        fields = VisaSerializerBase.Meta.fields + ["candidate", "application_id"]

    def get_candidate(self, obj):
        c = obj.candidate
        return {"id": c.pk, "code": c.code, "name": c.contact.name}
