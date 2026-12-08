from rest_framework import serializers

from apps.accounts.models import User

from .models import BusinessUnit, Department, Organisation, Team


class _Head(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    initials = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "full_name", "initials", "email", "job_title"]


def _head_field(source="head"):
    return serializers.PrimaryKeyRelatedField(source=source, queryset=User.objects.filter(is_active=True),
                                              allow_null=True, required=False, write_only=True)


class OrganisationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organisation
        fields = ["id", "name", "code", "legal_name", "gstin", "state_code", "timezone", "currency",
                  "fy_start_month"]

    def validate_gstin(self, value):
        import re

        value = value.upper().strip()
        if value and not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", value):
            raise serializers.ValidationError("Enter a valid 15-character GSTIN.")
        return value

    def validate_fy_start_month(self, value):
        if not 1 <= value <= 12:
            raise serializers.ValidationError("Use a month number from 1 to 12.")
        return value


class DepartmentSerializer(serializers.ModelSerializer):
    head = _Head(read_only=True)
    head_id = _head_field()
    member_count = serializers.IntegerField(read_only=True, default=0)
    project_count = serializers.IntegerField(read_only=True, default=0)
    business_unit_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Department
        fields = ["id", "name", "code", "kind", "description", "head", "head_id", "settings", "position",
                  "is_active", "member_count", "project_count", "business_unit_count", "created_at"]

    def validate_code(self, value):
        return value.upper().strip()


class BusinessUnitSerializer(serializers.ModelSerializer):
    head = _Head(read_only=True)
    head_id = _head_field()
    department_id = serializers.PrimaryKeyRelatedField(source="department", queryset=Department.objects.all())
    member_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = BusinessUnit
        fields = ["id", "name", "code", "kind", "description", "department_id", "head", "head_id", "position",
                  "is_active", "member_count"]

    def validate_code(self, value):
        return value.upper().strip()


class TeamSerializer(serializers.ModelSerializer):
    lead = _Head(read_only=True)
    lead_id = _head_field("lead")
    department_id = serializers.PrimaryKeyRelatedField(source="department", queryset=Department.objects.all())
    business_unit_id = serializers.PrimaryKeyRelatedField(source="business_unit", queryset=BusinessUnit.objects.all(),
                                                          allow_null=True, required=False)
    member_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Team
        fields = ["id", "name", "department_id", "business_unit_id", "lead", "lead_id", "is_active", "member_count"]

    def validate(self, attrs):
        dept = attrs.get("department", getattr(self.instance, "department", None))
        bu = attrs.get("business_unit", getattr(self.instance, "business_unit", None))
        if bu is not None and dept is not None and bu.department_id != dept.pk:
            raise serializers.ValidationError({"business_unit_id": f"{bu.name} isn't part of {dept.name}."})
        return attrs
