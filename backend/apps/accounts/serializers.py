from django.contrib.auth import password_validation
from rest_framework import serializers

from apps.core.custom_fields import CustomFieldsMixin
from apps.core.flags import enabled_for
from apps.orgs.models import BusinessUnit, Department, Team
from apps.rbac import registry
from apps.rbac.drf import FieldPermissionMixin
from apps.rbac.engine import access_for
from apps.rbac.models import Role

from .models import LoginEvent, User, UserSession


class UserMiniSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    initials = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "full_name", "initials", "email", "job_title"]


class DepartmentMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "name", "code"]


class BusinessUnitMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = BusinessUnit
        fields = ["id", "name", "code", "kind", "department_id"]


class TeamMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Team
        fields = ["id", "name"]


class RoleMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ["id", "code", "name", "level", "is_privileged"]


class RoleAssignmentSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    role = RoleMiniSerializer(read_only=True)
    department = DepartmentMiniSerializer(read_only=True)
    business_unit = BusinessUnitMiniSerializer(read_only=True)
    team = TeamMiniSerializer(read_only=True)


def _primary(user):
    roles = [a.role for a in user.role_assignments.all() if a.role.is_active]
    return min(roles, key=lambda r: (r.level, r.name)) if roles else None


class UserSerializer(FieldPermissionMixin, CustomFieldsMixin, serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    initials = serializers.CharField(read_only=True)
    department = DepartmentMiniSerializer(read_only=True)
    business_unit = BusinessUnitMiniSerializer(read_only=True)
    team = TeamMiniSerializer(read_only=True)
    manager = UserMiniSerializer(read_only=True)
    direct_report_count = serializers.IntegerField(read_only=True, default=None)
    role = serializers.SerializerMethodField()
    role_name = serializers.SerializerMethodField()
    roles = serializers.SerializerMethodField()
    is_locked = serializers.BooleanField(read_only=True)

    sensitive_fields = {"hourly_cost": "people.hourly_cost"}
    subject_user_field = "pk"
    custom_entity = "accounts.user"

    class Meta:
        model = User
        fields = [
            "id", "email", "first_name", "last_name", "full_name", "initials", "role", "role_name", "roles",
            "employee_code", "job_title", "phone", "department", "business_unit", "team", "manager",
            "employment_type", "hourly_cost", "weekly_capacity_hours", "joined_on", "is_active", "is_locked",
            "last_login", "direct_report_count", "custom_fields",
        ]

    def get_role(self, obj):
        r = _primary(obj)
        return r.code if r else None

    def get_role_name(self, obj):
        r = _primary(obj)
        return r.name if r else "No role"

    def get_roles(self, obj):
        return [{"id": a.role.id, "code": a.role.code, "name": a.role.name,
                 "department": a.department.name if a.department_id else None,
                 "business_unit": a.business_unit.name if a.business_unit_id else None,
                 "team": a.team.name if a.team_id else None}
                for a in obj.role_assignments.all() if a.role.is_active]


class UserWriteSerializer(FieldPermissionMixin, CustomFieldsMixin, serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=False, min_length=8)
    department_id = serializers.PrimaryKeyRelatedField(
        source="department", queryset=Department.objects.all(), allow_null=True, required=False
    )
    business_unit_id = serializers.PrimaryKeyRelatedField(
        source="business_unit", queryset=BusinessUnit.objects.all(), allow_null=True, required=False
    )
    team_id = serializers.PrimaryKeyRelatedField(source="team", queryset=Team.objects.all(), allow_null=True,
                                                 required=False)
    manager_id = serializers.PrimaryKeyRelatedField(
        source="manager", queryset=User.objects.filter(is_active=True), allow_null=True, required=False
    )
    # On create: initial roles. Role codes, or the legacy ADMIN/HR/MANAGER/EMPLOYEE values.
    role = serializers.CharField(write_only=True, required=False)
    role_ids = serializers.PrimaryKeyRelatedField(queryset=Role.objects.filter(is_active=True), many=True,
                                                  write_only=True, required=False)

    sensitive_fields = {"hourly_cost": "people.hourly_cost"}
    custom_entity = "accounts.user"

    class Meta:
        model = User
        fields = [
            "email", "first_name", "last_name", "role", "role_ids", "employee_code", "job_title", "phone",
            "department_id", "business_unit_id", "team_id", "manager_id", "employment_type", "hourly_cost",
            "weekly_capacity_hours", "joined_on", "is_active", "password", "custom_fields",
        ]

    def validate_email(self, value):
        value = value.lower().strip()
        qs = User.objects.filter(email__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value

    def _initial_roles(self, attrs) -> list[Role]:
        roles = list(attrs.pop("role_ids", []) or [])
        code = attrs.pop("role", None)
        if code:
            codes = registry.LEGACY_ROLE_MAP.get(code.upper(), (code,))
            found = list(Role.objects.filter(code__in=codes, is_active=True))
            if not found:
                raise serializers.ValidationError({"role": "Unknown role."})
            roles += found
        return roles

    def validate(self, attrs):
        attrs = super().validate(attrs)
        actor = self.context["request"].user
        roles = self._initial_roles(attrs)
        if self.instance is None:
            roles = roles or list(Role.objects.filter(code="employee"))
            acc = access_for(actor)
            for r in roles:
                if not acc.can_grant_role(r):
                    raise serializers.ValidationError(
                        {"role": f"You can't grant {r.name}: it includes access you don't have."})
            attrs["_roles"] = roles
        elif roles:
            raise serializers.ValidationError({"role": "Change roles from the person's Access tab."})
        manager = attrs.get("manager")
        if manager is not None and self.instance:
            if manager.pk == self.instance.pk:
                raise serializers.ValidationError({"manager_id": "A person cannot report to themselves."})
            if manager.pk in self.instance.team_ids():
                raise serializers.ValidationError({"manager_id": "This would create a circular reporting line."})
        bu = attrs.get("business_unit", getattr(self.instance, "business_unit", None))
        dept = attrs.get("department", getattr(self.instance, "department", None))
        if bu is not None and dept is not None and bu.department_id != dept.pk:
            raise serializers.ValidationError({"business_unit_id": f"{bu.name} isn't part of {dept.name}."})
        team = attrs.get("team", getattr(self.instance, "team", None))
        if team is not None and dept is not None and team.department_id != dept.pk:
            raise serializers.ValidationError({"team_id": f"{team.name} isn't part of {dept.name}."})
        if not self.instance and not attrs.get("password"):
            raise serializers.ValidationError({"password": "An initial password is required."})
        if attrs.get("password"):
            password_validation.validate_password(attrs["password"], self.instance)
        if self.instance and self.instance.pk == actor.pk and attrs.get("is_active") is False:
            raise serializers.ValidationError({"is_active": "You cannot deactivate your own account."})
        return attrs

    def create(self, validated):
        from apps.rbac.models import UserRole

        password = validated.pop("password")
        roles = validated.pop("_roles", [])
        user = User.objects.create_user(password=password, **validated)
        actor = self.context["request"].user
        for r in roles:
            UserRole.objects.get_or_create(user=user, role=r, department=None, business_unit=None, team=None,
                                           defaults={"granted_by": actor})
        return user

    def update(self, instance, validated):
        from django.utils import timezone

        password = validated.pop("password", None)
        validated.pop("_roles", None)
        for k, v in validated.items():
            setattr(instance, k, v)
        if password:
            instance.set_password(password)
            instance.password_changed_at = timezone.now()
        instance.save()
        return instance


class MeSerializer(UserSerializer):
    capabilities = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()
    fields_access = serializers.SerializerMethodField()
    features = serializers.SerializerMethodField()
    is_people_manager = serializers.SerializerMethodField()
    has_dashboard_grants = serializers.SerializerMethodField()
    mfa = serializers.SerializerMethodField()
    organisation = serializers.SerializerMethodField()

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ["capabilities", "permissions", "fields_access", "features",
                                               "is_people_manager", "has_dashboard_grants", "mfa", "organisation"]

    def get_capabilities(self, obj):
        return access_for(obj).capabilities()

    def get_permissions(self, obj):
        return access_for(obj).permission_map()

    def get_fields_access(self, obj):
        acc = access_for(obj)
        return {f.key: ("edit" if acc.can_edit_field(f.key) else "view" if acc.can_view_field(f.key) else None)
                for f in registry.FIELDS}

    def get_features(self, obj):
        return enabled_for(obj)

    def get_is_people_manager(self, obj):
        return obj.direct_reports.filter(is_active=True).exists()

    def get_has_dashboard_grants(self, obj):
        """Company-dashboard widgets granted to someone without company-wide dashboard access (directors)."""
        return obj.dashboard_grants.exists()

    def get_mfa(self, obj):
        from .security import mfa_enrolled, mfa_required

        request = self.context.get("request")
        return {"enrolled": mfa_enrolled(obj), "required": mfa_required(obj),
                "setup_required": bool(request and hasattr(request, "session")
                                       and request.session.get("mfa_setup_required"))}

    def get_organisation(self, obj):
        o = obj.organisation
        return {"id": o.pk, "name": o.name, "timezone": o.timezone, "currency": o.currency,
                "fy_start_month": o.fy_start_month}


class ProfileUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "phone"]


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField()
    new_password = serializers.CharField(min_length=8)

    def validate(self, attrs):
        user = self.context["request"].user
        if not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError({"current_password": "Current password is incorrect."})
        password_validation.validate_password(attrs["new_password"], user)
        return attrs


class LoginEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoginEvent
        fields = ["id", "email", "outcome", "channel", "ip", "user_agent", "created_at"]


class UserSessionSerializer(serializers.ModelSerializer):
    is_current = serializers.SerializerMethodField()

    class Meta:
        model = UserSession
        fields = ["id", "kind", "device_name", "ip", "user_agent", "created_at", "last_seen_at", "revoked_at",
                  "is_current"]

    def get_is_current(self, obj):
        request = self.context.get("request")
        return bool(request and hasattr(request, "session") and request.session.get("fb_session_id") == obj.pk)
