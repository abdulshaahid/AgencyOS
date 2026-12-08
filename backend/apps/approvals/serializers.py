from rest_framework import serializers

from apps.accounts.models import User
from apps.accounts.serializers import UserMiniSerializer
from apps.orgs.models import Department
from apps.rbac.models import Role

from .models import ApprovalAction, ApprovalDelegation, ApprovalPolicy, ApprovalRequest, ApprovalStep


class StepSerializer(serializers.ModelSerializer):
    role_id = serializers.PrimaryKeyRelatedField(source="role", queryset=Role.objects.filter(is_active=True),
                                                 required=False, allow_null=True)
    user_id = serializers.PrimaryKeyRelatedField(source="user", queryset=User.objects.filter(is_active=True),
                                                 required=False, allow_null=True)
    role_name = serializers.CharField(source="role.name", default=None, read_only=True)
    user_name = serializers.CharField(source="user.full_name", default=None, read_only=True)

    class Meta:
        model = ApprovalStep
        fields = ["level", "approver_type", "role_id", "role_name", "user_id", "user_name", "role_in_department"]
        read_only_fields = ["level"]

    def validate(self, attrs):
        t = attrs.get("approver_type")
        if t == ApprovalStep.Approver.ROLE and not attrs.get("role"):
            raise serializers.ValidationError({"role_id": "Choose the role that approves."})
        if t == ApprovalStep.Approver.USER and not attrs.get("user"):
            raise serializers.ValidationError({"user_id": "Choose who approves."})
        return attrs


class PolicySerializer(serializers.ModelSerializer):
    steps = StepSerializer(many=True)
    department_id = serializers.PrimaryKeyRelatedField(source="department", queryset=Department.objects.all(),
                                                       required=False, allow_null=True)
    department_name = serializers.CharField(source="department.name", default=None, read_only=True)

    class Meta:
        model = ApprovalPolicy
        fields = ["id", "kind", "name", "department_id", "department_name", "min_amount", "max_amount",
                  "auto_approve", "is_active", "position", "steps"]

    def validate(self, attrs):
        lo = attrs.get("min_amount", getattr(self.instance, "min_amount", 0))
        hi = attrs.get("max_amount", getattr(self.instance, "max_amount", None))
        if hi is not None and hi < lo:
            raise serializers.ValidationError({"max_amount": "The upper limit is below the lower limit."})
        if not attrs.get("auto_approve", getattr(self.instance, "auto_approve", False)) and \
                "steps" in attrs and not attrs["steps"]:
            raise serializers.ValidationError({"steps": "Add at least one approval step."})
        return attrs

    def _write_steps(self, policy, steps):
        policy.steps.all().delete()
        for i, s in enumerate(steps, start=1):
            ApprovalStep.objects.create(policy=policy, level=i, **s)

    def create(self, data):
        steps = data.pop("steps", [])
        policy = ApprovalPolicy.objects.create(**data)
        self._write_steps(policy, steps)
        return policy

    def update(self, policy, data):
        steps = data.pop("steps", None)
        for k, v in data.items():
            setattr(policy, k, v)
        policy.save()
        if steps is not None:
            self._write_steps(policy, steps)
        return policy


class ActionSerializer(serializers.ModelSerializer):
    actor = UserMiniSerializer(read_only=True)
    on_behalf_of = UserMiniSerializer(read_only=True)

    class Meta:
        model = ApprovalAction
        fields = ["id", "level", "actor", "on_behalf_of", "decision", "comment", "created_at"]


class RequestSerializer(serializers.ModelSerializer):
    requester = UserMiniSerializer(read_only=True)
    pending_approvers = UserMiniSerializer(many=True, read_only=True)
    actions = ActionSerializer(many=True, read_only=True)
    department = serializers.SerializerMethodField()
    can_decide = serializers.SerializerMethodField()
    policy_name = serializers.CharField(source="policy.name", default=None, read_only=True)
    entity = serializers.SerializerMethodField()

    class Meta:
        model = ApprovalRequest
        fields = ["id", "kind", "title", "description", "amount", "currency", "requester", "department", "status",
                  "current_level", "total_levels", "pending_approvers", "subject_label", "subject_link", "policy_name",
                  "decided_at", "created_at", "actions", "can_decide", "entity"]
        read_only_fields = fields

    def get_department(self, obj):
        return {"id": obj.department_id, "name": obj.department.name} if obj.department_id else None

    def get_can_decide(self, obj):
        from .engine import can_decide

        return can_decide(obj, self.context["request"].user)

    def get_entity(self, obj):
        return "approvals.request"


class DelegationSerializer(serializers.ModelSerializer):
    user = UserMiniSerializer(read_only=True)
    delegate = UserMiniSerializer(read_only=True)
    user_id = serializers.PrimaryKeyRelatedField(source="user", queryset=User.objects.filter(is_active=True),
                                                 required=False, write_only=True)
    delegate_id = serializers.PrimaryKeyRelatedField(source="delegate", queryset=User.objects.filter(is_active=True),
                                                     write_only=True)

    class Meta:
        model = ApprovalDelegation
        fields = ["id", "user", "user_id", "delegate", "delegate_id", "start_date", "end_date", "kinds", "reason",
                  "is_active", "created_at"]

    def validate(self, attrs):
        s, e = attrs.get("start_date"), attrs.get("end_date")
        if s and e and e < s:
            raise serializers.ValidationError({"end_date": "The end date is before the start date."})
        from .models import Kind

        bad = [k for k in attrs.get("kinds") or [] if k not in Kind.values]
        if bad:
            raise serializers.ValidationError({"kinds": "Unknown approval type."})
        return attrs
