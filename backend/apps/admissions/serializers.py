from rest_framework import serializers

from apps.accounts.serializers import UserMiniSerializer
from apps.documents.serializers import VisaSerializerBase
from apps.rbac.drf import FieldPermissionMixin
from apps.rbac.engine import access_for

from .models import (AdmissionApplication, Applicant, CounsellingSession, Institution, Program, ServiceFee,
                     ServiceFeePayment, StudentVisa)


def _dept(obj):
    return {"id": obj.department_id, "name": obj.department.name, "code": obj.department.code} \
        if obj.department_id else None


class _CanEdit:
    def get_can_edit(self, obj):
        req = self.context.get("request")
        return bool(req and access_for(req.user).can("edit", obj))


def _str_list(v):
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise serializers.ValidationError("Send a list of names.")
    out, seen = [], set()
    for x in v:
        x = x.strip()[:80]
        if x and x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out[:20]


class InstitutionSerializer(_CanEdit, FieldPermissionMixin, serializers.ModelSerializer):
    sensitive_fields = {"commission_percent": "admissions.fees"}
    department = serializers.SerializerMethodField()
    owner = UserMiniSerializer(read_only=True)
    program_count = serializers.IntegerField(read_only=True, default=0)
    can_edit = serializers.SerializerMethodField()
    version = serializers.IntegerField(read_only=True)

    class Meta:
        model = Institution
        fields = ["id", "name", "kind", "country", "city", "website", "is_partner", "commission_percent",
                  "contact_name", "contact_email", "contact_phone", "notes", "is_active", "department", "owner",
                  "program_count", "can_edit", "version", "created_at"]

    def get_department(self, obj):
        return _dept(obj)


class ProgramSerializer(serializers.ModelSerializer):
    institution_id = serializers.PrimaryKeyRelatedField(source="institution", queryset=Institution.objects.all())
    institution = serializers.SerializerMethodField()

    class Meta:
        model = Program
        fields = ["id", "institution_id", "institution", "name", "level", "discipline", "duration_months", "intakes",
                  "tuition_fee", "currency", "application_fee", "entry_requirements", "english_requirement",
                  "is_active"]

    def get_institution(self, obj):
        i = obj.institution
        return {"id": i.pk, "name": i.name, "country": i.country, "city": i.city, "is_partner": i.is_partner}

    def validate_intakes(self, v):
        return _str_list(v)


class ApplicantListSerializer(_CanEdit, serializers.ModelSerializer):
    name = serializers.CharField(source="contact.name", read_only=True)
    phone = serializers.CharField(source="contact.phone", read_only=True)
    owner = UserMiniSerializer(read_only=True)
    department = serializers.SerializerMethodField()
    open_applications = serializers.IntegerField(read_only=True, default=0)
    offers = serializers.IntegerField(read_only=True, default=0)
    docs_outstanding = serializers.IntegerField(read_only=True, default=0)
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = Applicant
        fields = ["id", "code", "name", "phone", "destination", "status", "preferred_countries", "preferred_fields",
                  "level_sought", "target_intake", "owner", "department", "registered_on", "next_follow_up_on",
                  "open_applications", "offers", "docs_outstanding", "can_edit", "created_at"]

    def get_department(self, obj):
        return _dept(obj)


class ApplicantSerializer(_CanEdit, serializers.ModelSerializer):
    contact = serializers.SerializerMethodField()
    lead = serializers.SerializerMethodField()
    owner = UserMiniSerializer(read_only=True)
    department = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    version = serializers.IntegerField(read_only=True)

    class Meta:
        model = Applicant
        fields = ["id", "code", "contact", "lead", "destination", "status", "preferred_countries", "preferred_fields",
                  "level_sought", "target_intake", "budget", "highest_qualification", "academic_score",
                  "graduation_year", "english_test", "english_score", "entrance_exam", "entrance_score",
                  "guardian_name", "guardian_phone", "registered_on", "joined_on", "next_follow_up_on", "notes",
                  "owner", "department", "can_edit", "version", "created_at", "updated_at"]
        read_only_fields = ["code", "destination", "status", "registered_on", "joined_on"]

    def get_contact(self, obj):
        c = obj.contact
        return {"id": c.pk, "name": c.name, "phone": c.phone, "email": c.email, "city": c.city}

    def get_lead(self, obj):
        return {"id": obj.lead_id, "code": obj.lead.code, "name": obj.lead.name} if obj.lead_id else None

    def get_department(self, obj):
        return _dept(obj)

    def validate_preferred_countries(self, v):
        return _str_list(v)

    def validate_preferred_fields(self, v):
        return _str_list(v)


class SessionSerializer(serializers.ModelSerializer):
    counsellor = UserMiniSerializer(read_only=True)

    class Meta:
        model = CounsellingSession
        fields = ["id", "counsellor", "held_at", "mode", "duration_minutes", "summary", "recommendations",
                  "next_steps", "created_at"]


class AdmissionSerializer(_CanEdit, serializers.ModelSerializer):
    applicant = serializers.SerializerMethodField()
    program = serializers.SerializerMethodField()
    institution = serializers.SerializerMethodField()
    owner = UserMiniSerializer(read_only=True)
    visa = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = AdmissionApplication
        fields = ["id", "applicant", "program", "institution", "intake", "status", "reference", "submitted_on",
                  "offer_on", "offer_conditions", "offer_expires_on", "accepted_on", "fee_amount", "fee_currency",
                  "fee_paid_on", "confirmed_on", "closed_reason", "status_changed_at", "owner", "visa", "can_edit",
                  "created_at"]

    def get_applicant(self, obj):
        a = obj.applicant
        return {"id": a.pk, "code": a.code, "name": a.contact.name, "destination": a.destination}

    def get_program(self, obj):
        p = obj.program
        return {"id": p.pk, "name": p.name, "level": p.level, "tuition_fee": p.tuition_fee, "currency": p.currency}

    def get_institution(self, obj):
        i = obj.institution
        return {"id": i.pk, "name": i.name, "country": i.country, "city": i.city}

    def get_visa(self, obj):
        if obj.applicant.destination != "ABROAD":
            return None
        v = next((v for v in obj.applicant.visas.all() if v.country.lower() == obj.institution.country.lower()), None)
        return {"id": v.pk, "number": v.number, "status": v.status} if v else None


class PaymentSerializer(serializers.ModelSerializer):
    received_by = UserMiniSerializer(read_only=True)

    class Meta:
        model = ServiceFeePayment
        fields = ["id", "amount", "paid_on", "mode", "reference", "receipt_number", "received_by"]


class ServiceFeeSerializer(_CanEdit, FieldPermissionMixin, serializers.ModelSerializer):
    sensitive_fields = {"amount": "admissions.fees", "paid_amount": "admissions.fees", "balance": "admissions.fees",
                        "payments": "admissions.fees"}
    applicant = serializers.SerializerMethodField()
    payments = PaymentSerializer(many=True, read_only=True)
    balance = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = ServiceFee
        fields = ["id", "applicant", "description", "amount", "paid_amount", "balance", "due_on", "status",
                  "waived_reason", "payments", "can_edit", "created_at"]

    def get_applicant(self, obj):
        return {"id": obj.applicant_id, "code": obj.applicant.code, "name": obj.applicant.contact.name}


class StudentVisaSerializer(VisaSerializerBase):
    applicant = serializers.SerializerMethodField()
    application_id = serializers.PrimaryKeyRelatedField(source="application",
                                                        queryset=AdmissionApplication.objects.all(), required=False,
                                                        allow_null=True)

    class Meta(VisaSerializerBase.Meta):
        model = StudentVisa
        fields = VisaSerializerBase.Meta.fields + ["applicant", "application_id"]

    def get_applicant(self, obj):
        a = obj.applicant
        return {"id": a.pk, "code": a.code, "name": a.contact.name}
