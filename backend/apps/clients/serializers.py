from rest_framework import serializers

from apps.accounts.models import User
from apps.accounts.serializers import UserMiniSerializer
from apps.core.custom_fields import CustomFieldsMixin
from apps.orgs.models import BusinessUnit, Department
from apps.rbac.drf import FieldPermissionMixin
from apps.rbac.engine import access_for

from .models import Client


class ClientSerializer(FieldPermissionMixin, CustomFieldsMixin, serializers.ModelSerializer):
    account_manager = UserMiniSerializer(read_only=True)
    account_manager_id = serializers.PrimaryKeyRelatedField(
        source="account_manager", queryset=User.objects.filter(is_active=True),
        allow_null=True, required=False, write_only=True,
    )
    department = serializers.SerializerMethodField()
    department_id = serializers.PrimaryKeyRelatedField(source="department", queryset=Department.objects.all(),
                                                       allow_null=True, required=False, write_only=True)
    business_unit = serializers.SerializerMethodField()
    business_unit_id = serializers.PrimaryKeyRelatedField(source="business_unit", queryset=BusinessUnit.objects.all(),
                                                          allow_null=True, required=False, write_only=True)
    project_count = serializers.IntegerField(read_only=True, default=0)
    active_project_count = serializers.IntegerField(read_only=True, default=0)
    logged_minutes = serializers.IntegerField(read_only=True, default=0)
    can_edit = serializers.SerializerMethodField()
    version = serializers.IntegerField(read_only=True)

    sensitive_fields = {"monthly_retainer": "clients.monthly_retainer"}
    custom_entity = "clients.client"

    class Meta:
        model = Client
        fields = [
            "id", "name", "industry", "status", "contact_name", "contact_email", "contact_phone", "website",
            "address", "gstin", "pan", "state_code", "notes", "account_manager", "account_manager_id", "department",
            "department_id",
            "business_unit", "business_unit_id", "monthly_retainer", "project_count", "active_project_count",
            "logged_minutes", "can_edit", "custom_fields", "version", "created_at", "updated_at",
        ]

    def get_department(self, obj):
        return {"id": obj.department_id, "name": obj.department.name} if obj.department_id else None

    def get_business_unit(self, obj):
        return {"id": obj.business_unit_id, "name": obj.business_unit.name} if obj.business_unit_id else None

    def get_can_edit(self, obj):
        return access_for(self.context["request"].user).can("edit", obj)

    def validate_gstin(self, v):
        v = (v or "").strip().upper()
        if v and len(v) != 15:
            raise serializers.ValidationError("A GSTIN has 15 characters.")
        return v

    def validate_pan(self, v):
        v = (v or "").strip().upper()
        if v and len(v) != 10:
            raise serializers.ValidationError("A PAN has 10 characters.")
        return v

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if attrs.get("gstin") and not attrs.get("state_code"):
            attrs["state_code"] = attrs["gstin"][:2]
        dept = attrs.get("department", getattr(self.instance, "department", None))
        bu = attrs.get("business_unit", getattr(self.instance, "business_unit", None))
        if bu is not None and (dept is None or bu.department_id != dept.pk):
            raise serializers.ValidationError({"business_unit_id": "Pick a business unit of the client's department."})
        am = attrs.get("account_manager")
        if am is not None and not User.objects.with_permission("clients.edit").filter(pk=am.pk).exists():
            raise serializers.ValidationError({"account_manager_id": f"{am.full_name} can't manage clients."})
        return attrs
