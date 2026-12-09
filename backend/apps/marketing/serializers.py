from rest_framework import serializers

from apps.accounts.models import User
from apps.accounts.serializers import UserMiniSerializer
from apps.kpi.models import KPIDefinition
from apps.orgs.models import BusinessUnit, Department, Team
from apps.rbac.engine import access_for

from .models import Campaign, DistributionRule, SalesTarget


def unit(obj, attr):
    v = getattr(obj, attr, None)
    return {"id": v.pk, "name": v.name} if v is not None else None


class _Placed(serializers.ModelSerializer):
    department = serializers.SerializerMethodField()
    business_unit = serializers.SerializerMethodField()
    department_id = serializers.PrimaryKeyRelatedField(source="department", queryset=Department.objects.all(),
                                                       required=False, allow_null=True, write_only=True)
    business_unit_id = serializers.PrimaryKeyRelatedField(source="business_unit", queryset=BusinessUnit.objects.all(),
                                                          required=False, allow_null=True, write_only=True)
    owner = UserMiniSerializer(read_only=True)
    can_edit = serializers.SerializerMethodField()

    def get_department(self, obj):
        return unit(obj, "department")

    def get_business_unit(self, obj):
        return unit(obj, "business_unit")

    def get_can_edit(self, obj):
        return access_for(self.context["request"].user).can("edit", obj)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        d = attrs.get("department", getattr(self.instance, "department", None))
        b = attrs.get("business_unit", getattr(self.instance, "business_unit", None))
        if b is not None and b.department_id != getattr(d, "pk", None):
            raise serializers.ValidationError({"business_unit_id": "Pick a unit of the chosen department."})
        return attrs


class CampaignSerializer(_Placed):
    target_department_ids = serializers.PrimaryKeyRelatedField(source="target_departments", many=True,
                                                               queryset=Department.objects.all(), required=False)
    stats = serializers.SerializerMethodField()

    class Meta:
        model = Campaign
        fields = ["id", "name", "code", "channel", "status", "department", "department_id", "business_unit",
                  "business_unit_id", "target_department_ids", "start_date", "end_date", "budget", "spend",
                  "utm_source", "utm_medium", "description", "owner", "can_edit", "stats", "created_at", "version"]
        read_only_fields = ["version"]

    def get_stats(self, obj):
        return self.context.get("stats", {}).get(obj.pk)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        s, e = attrs.get("start_date", getattr(self.instance, "start_date", None)), \
            attrs.get("end_date", getattr(self.instance, "end_date", None))
        if s and e and e < s:
            raise serializers.ValidationError({"end_date": "The end date is before the start date."})
        return attrs


class DistributionRuleSerializer(_Placed):
    member_ids = serializers.PrimaryKeyRelatedField(source="members", many=True, required=False,
                                                    queryset=User.objects.filter(is_active=True))
    members = UserMiniSerializer(many=True, read_only=True)
    last_assigned = UserMiniSerializer(read_only=True)

    class Meta:
        model = DistributionRule
        fields = ["id", "name", "position", "is_active", "conditions", "method", "members", "member_ids",
                  "only_present", "department", "department_id", "business_unit", "business_unit_id", "owner",
                  "last_assigned", "assigned_count", "can_edit", "version"]
        read_only_fields = ["assigned_count", "version"]

    ALLOWED = {"source_ids", "campaign_ids", "cities", "interest_contains", "utm_source"}

    def validate_conditions(self, value):
        if not isinstance(value, dict) or set(value) - self.ALLOWED:
            raise serializers.ValidationError(f"Conditions may use: {', '.join(sorted(self.ALLOWED))}.")
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        dept = attrs.get("department", getattr(self.instance, "department", None))
        if dept is None:
            raise serializers.ValidationError({"department_id": "Choose the department leads are routed to."})
        members = attrs.get("members")
        if members is not None:
            from apps.rbac.engine import access_for as af

            outsiders = [m.full_name for m in members if m.department_id != dept.pk and not af(m).has("leads.view")]
            if outsiders:
                raise serializers.ValidationError({"member_ids": f"{', '.join(outsiders)} can't work leads."})
        return attrs


class SalesTargetSerializer(_Placed):
    user = UserMiniSerializer(read_only=True)
    user_id = serializers.PrimaryKeyRelatedField(source="user", queryset=User.objects.filter(is_active=True),
                                                 required=False, allow_null=True, write_only=True)
    team = serializers.SerializerMethodField()
    team_id = serializers.PrimaryKeyRelatedField(source="team", queryset=Team.objects.all(), required=False,
                                                 allow_null=True, write_only=True)
    level = serializers.CharField(read_only=True)
    progress = serializers.SerializerMethodField()
    kpi = serializers.SerializerMethodField()
    kpi_id = serializers.PrimaryKeyRelatedField(source="kpi", queryset=KPIDefinition.objects.filter(is_active=True),
                                                required=False, allow_null=True, write_only=True)

    class Meta:
        model = SalesTarget
        fields = ["id", "period", "period_start", "metric", "kpi", "kpi_id", "target_value", "department", "department_id",
                  "business_unit", "business_unit_id", "team", "team_id", "user", "user_id", "level", "is_baseline",
                  "notes", "progress", "can_edit", "version"]
        read_only_fields = ["version"]
        # The unique constraint spans nullable unit/team/user columns; duplicates are caught on save instead of
        # DRF making every one of those fields required.
        validators = []

    def get_team(self, obj):
        return unit(obj, "team")

    def get_kpi(self, obj):
        k = obj.kpi
        return {"id": k.pk, "key": k.key, "name": k.name, "unit": k.unit} if k else None

    def get_progress(self, obj):
        from .metrics import progress

        return progress(obj)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        metric = attrs.get("metric", getattr(self.instance, "metric", ""))
        kpi = attrs.get("kpi", getattr(self.instance, "kpi", None))
        if bool(metric) == bool(kpi):
            raise serializers.ValidationError({"metric": "Choose either a sales metric or a KPI."})
        start = attrs.get("period_start", getattr(self.instance, "period_start", None))
        period = attrs.get("period", getattr(self.instance, "period", SalesTarget.Period.MONTH))
        if start is not None:
            if start.day != 1 or (period == SalesTarget.Period.QUARTER and start.month not in (1, 4, 7, 10)):
                raise serializers.ValidationError({"period_start": "Targets start on the first day of a month "
                                                                   "(quarters: Apr, Jul, Oct, Jan)."})
        user = attrs.get("user", getattr(self.instance, "user", None))
        team = attrs.get("team", getattr(self.instance, "team", None))
        if user is not None:
            attrs.setdefault("department", user.department)
            attrs.setdefault("business_unit", user.business_unit)
            attrs.setdefault("team", user.team)
        elif team is not None:
            attrs.setdefault("department", team.department)
            attrs.setdefault("business_unit", team.business_unit)
        if attrs.get("department", getattr(self.instance, "department", None)) is None:
            raise serializers.ValidationError({"department_id": "Choose who the target is for."})
        if attrs.get("target_value") is not None and attrs["target_value"] <= 0:
            raise serializers.ValidationError({"target_value": "Enter a target above zero."})
        return attrs
