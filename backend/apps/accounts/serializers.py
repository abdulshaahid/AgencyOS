from django.contrib.auth import password_validation
from rest_framework import serializers

from apps.core.capabilities import capabilities_for

from .models import Department, Role, User


class UserMiniSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    initials = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "full_name", "initials", "email", "job_title", "role"]


class DepartmentMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "name", "code"]


class UserSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    initials = serializers.CharField(read_only=True)
    department = DepartmentMiniSerializer(read_only=True)
    manager = UserMiniSerializer(read_only=True)
    direct_report_count = serializers.IntegerField(read_only=True, default=None)

    class Meta:
        model = User
        fields = [
            "id", "email", "first_name", "last_name", "full_name", "initials", "role", "employee_code",
            "job_title", "phone", "department", "manager", "employment_type", "hourly_cost",
            "weekly_capacity_hours", "joined_on", "is_active", "last_login", "direct_report_count",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        viewer = getattr(request, "user", None)
        if not viewer or not (viewer.is_admin or viewer.is_hr or viewer.pk == instance.pk):
            # Compensation is private to the person, HR and admins.
            data.pop("hourly_cost", None)
        return data


class UserWriteSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=False, min_length=8)
    department_id = serializers.PrimaryKeyRelatedField(
        source="department", queryset=Department.objects.all(), allow_null=True, required=False
    )
    manager_id = serializers.PrimaryKeyRelatedField(
        source="manager", queryset=User.objects.filter(is_active=True), allow_null=True, required=False
    )

    class Meta:
        model = User
        fields = [
            "email", "first_name", "last_name", "role", "employee_code", "job_title", "phone",
            "department_id", "manager_id", "employment_type", "hourly_cost", "weekly_capacity_hours",
            "joined_on", "is_active", "password",
        ]

    def validate_email(self, value):
        value = value.lower().strip()
        qs = User.objects.filter(email__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return value

    def validate(self, attrs):
        actor = self.context["request"].user
        role = attrs.get("role", getattr(self.instance, "role", Role.EMPLOYEE))
        if not actor.is_admin:
            if role == Role.ADMIN or (self.instance and self.instance.is_admin):
                raise serializers.ValidationError({"role": "Only administrators can manage administrator accounts."})
        manager = attrs.get("manager")
        if manager is not None:
            if self.instance and manager.pk == self.instance.pk:
                raise serializers.ValidationError({"manager_id": "A person cannot report to themselves."})
            if self.instance and manager.pk in self.instance.team_ids():
                raise serializers.ValidationError({"manager_id": "This would create a circular reporting line."})
            if manager.role not in (Role.ADMIN, Role.MANAGER, Role.HR):
                raise serializers.ValidationError({"manager_id": "Reporting manager must be a manager or admin."})
        if not self.instance and not attrs.get("password"):
            raise serializers.ValidationError({"password": "An initial password is required."})
        if attrs.get("password"):
            password_validation.validate_password(attrs["password"], self.instance)
        if self.instance and self.instance.pk == actor.pk:
            if attrs.get("is_active") is False:
                raise serializers.ValidationError({"is_active": "You cannot deactivate your own account."})
            if "role" in attrs and attrs["role"] != actor.role:
                raise serializers.ValidationError({"role": "You cannot change your own role."})
        return attrs

    def create(self, validated):
        password = validated.pop("password")
        return User.objects.create_user(password=password, **validated)

    def update(self, instance, validated):
        password = validated.pop("password", None)
        for k, v in validated.items():
            setattr(instance, k, v)
        if password:
            instance.set_password(password)
        instance.save()
        return instance


class MeSerializer(UserSerializer):
    capabilities = serializers.SerializerMethodField()
    is_people_manager = serializers.SerializerMethodField()

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ["capabilities", "is_people_manager"]

    def get_capabilities(self, obj):
        return capabilities_for(obj)

    def get_is_people_manager(self, obj):
        return obj.direct_reports.filter(is_active=True).exists()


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


class DepartmentSerializer(serializers.ModelSerializer):
    head = UserMiniSerializer(read_only=True)
    head_id = serializers.PrimaryKeyRelatedField(
        source="head", queryset=User.objects.filter(is_active=True), allow_null=True, required=False, write_only=True
    )
    member_count = serializers.IntegerField(read_only=True, default=0)
    project_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Department
        fields = [
            "id", "name", "code", "description", "head", "head_id", "is_active", "member_count",
            "project_count", "created_at",
        ]

    def validate_code(self, value):
        return value.upper().strip()
