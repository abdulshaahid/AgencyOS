from rest_framework import serializers

from apps.accounts.serializers import UserMiniSerializer
from apps.clients.models import Client
from apps.crm.models import Contact, Lead
from apps.orgs.models import BusinessUnit, Department
from apps.projects.models import Project
from apps.rbac.engine import access_for
from apps.support.models import SlaPolicy

from .models import Contract, Quotation, QuotationLine


def _mini(obj, *fields):
    return {f: getattr(obj, f) for f in ("id", *fields)} if obj is not None else None


class QuotationLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = QuotationLine
        fields = ["id", "position", "description", "sac_code", "quantity", "unit", "rate", "amount"]
        read_only_fields = ["amount"]


class _Placed(serializers.ModelSerializer):
    department_id = serializers.PrimaryKeyRelatedField(source="department", queryset=Department.objects.all(),
                                                       required=False, allow_null=True)
    business_unit_id = serializers.PrimaryKeyRelatedField(source="business_unit", queryset=BusinessUnit.objects.all(),
                                                          required=False, allow_null=True)
    department = serializers.SerializerMethodField()
    business_unit = serializers.SerializerMethodField()
    owner = UserMiniSerializer(read_only=True)
    client_id = serializers.PrimaryKeyRelatedField(source="client", queryset=Client.objects.all(), required=False,
                                                   allow_null=True)
    client = serializers.SerializerMethodField()
    project_id = serializers.PrimaryKeyRelatedField(source="project", queryset=Project.objects.all(), required=False,
                                                    allow_null=True)
    project = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    version = serializers.IntegerField(read_only=True)

    def get_department(self, obj):
        return _mini(obj.department, "name", "code")

    def get_business_unit(self, obj):
        return _mini(obj.business_unit, "name")

    def get_client(self, obj):
        return _mini(obj.client, "name")

    def get_project(self, obj):
        return _mini(obj.project, "name", "key")

    def get_can_edit(self, obj):
        request = self.context.get("request")
        return bool(request and access_for(request.user).can("edit", obj))

    def validate(self, attrs):
        dept = attrs.get("department", getattr(self.instance, "department", None))
        bu = attrs.get("business_unit", getattr(self.instance, "business_unit", None))
        if bu is not None and (dept is None or bu.department_id != dept.pk):
            raise serializers.ValidationError({"business_unit_id": "Pick a business unit of the department."})
        return attrs


class QuotationSerializer(_Placed):
    lead_id = serializers.PrimaryKeyRelatedField(source="lead", queryset=Lead.objects.all(), required=False,
                                                 allow_null=True)
    lead = serializers.SerializerMethodField()
    contact_id = serializers.PrimaryKeyRelatedField(source="contact", queryset=Contact.objects.all(), required=False,
                                                    allow_null=True)
    contact = serializers.SerializerMethodField()
    lines = QuotationLineSerializer(many=True, read_only=True)
    taxable = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    is_expired = serializers.BooleanField(read_only=True)
    previous = serializers.SerializerMethodField()
    approval_id = serializers.PrimaryKeyRelatedField(source="approval", read_only=True)

    class Meta:
        model = Quotation
        fields = ["id", "number", "title", "revision", "previous", "status", "lead", "lead_id", "client", "client_id",
                  "contact", "contact_id", "project", "project_id", "department", "department_id", "business_unit",
                  "business_unit_id", "owner", "issue_date", "valid_until", "currency", "subtotal", "discount",
                  "taxable", "tax_rate", "tax_amount", "total", "payment_plan", "terms", "notes", "lines",
                  "sent_at", "decided_at", "decision_note", "approval_id", "is_expired", "can_edit", "version",
                  "created_at", "updated_at"]
        read_only_fields = ["number", "revision", "status", "subtotal", "tax_amount", "total", "sent_at",
                            "decided_at", "decision_note", "project"]

    def get_lead(self, obj):
        return _mini(obj.lead, "code", "name", "company")

    def get_contact(self, obj):
        return _mini(obj.contact, "name")

    def get_previous(self, obj):
        return _mini(obj.previous, "number")

    def validate_tax_rate(self, v):
        if v < 0 or v > 28:
            raise serializers.ValidationError("GST rates run from 0% to 28%.")
        return v

    def validate_discount(self, v):
        if v < 0:
            raise serializers.ValidationError("The discount can't be negative.")
        return v


class QuotationListSerializer(QuotationSerializer):
    class Meta(QuotationSerializer.Meta):
        fields = [f for f in QuotationSerializer.Meta.fields if f not in ("lines", "terms", "notes", "payment_plan")]


class ContractSerializer(_Placed):
    quotation_id = serializers.PrimaryKeyRelatedField(source="quotation", queryset=Quotation.objects.all(),
                                                      required=False, allow_null=True)
    quotation = serializers.SerializerMethodField()
    client_id = serializers.PrimaryKeyRelatedField(source="client", queryset=Client.objects.all())
    sla_policy_id = serializers.PrimaryKeyRelatedField(source="sla_policy", required=False, allow_null=True,
                                                       queryset=SlaPolicy.objects.filter(is_active=True))
    sla_policy = serializers.SerializerMethodField()
    is_current = serializers.BooleanField(read_only=True)
    approval_id = serializers.PrimaryKeyRelatedField(source="approval", read_only=True)
    ticket_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Contract
        fields = ["id", "number", "title", "kind", "status", "client", "client_id", "project", "project_id", "quotation",
                  "quotation_id", "department", "department_id", "business_unit", "business_unit_id", "owner",
                  "value", "currency", "start_date", "end_date", "signed_on", "client_signatory", "payment_terms",
                  "scope", "sla_policy", "sla_policy_id", "support_hours_per_month", "ended_on", "end_reason",
                  "approval_id", "is_current", "ticket_count", "can_edit", "version", "created_at", "updated_at"]
        read_only_fields = ["number", "status", "signed_on", "client_signatory", "ended_on", "end_reason"]

    def get_quotation(self, obj):
        return _mini(obj.quotation, "number", "title")

    def get_sla_policy(self, obj):
        return _mini(obj.sla_policy, "name")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end < start:
            raise serializers.ValidationError({"end_date": "The end date is before the start date."})
        if attrs.get("value") is not None and attrs["value"] < 0:
            raise serializers.ValidationError({"value": "The value can't be negative."})
        client = attrs.get("client", getattr(self.instance, "client", None))
        project = attrs.get("project")
        if project is not None and client is not None and project.client_id != client.pk:
            raise serializers.ValidationError({"project_id": "That project belongs to another client."})
        return attrs
