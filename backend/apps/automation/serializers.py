from rest_framework import serializers

from apps.orgs.models import Department

from .engine import RECIPIENTS, SETTABLE
from .models import AutomationRule, AutomationRun, Trigger

ACTION_TYPES = {"notify", "escalate", "create_task", "set_field", "send_message"}
OPS = {"eq", "neq", "in", "not_in", "contains", "gte", "lte", "empty", "not_empty"}


def _valid_recipient(token: str) -> bool:
    return token in RECIPIENTS or (token.startswith("role:") and len(token) > 5) or \
        (token.startswith("user:") and token[5:].isdigit())


class RuleSerializer(serializers.ModelSerializer):
    department_id = serializers.PrimaryKeyRelatedField(source="department", queryset=Department.objects.all(),
                                                       required=False, allow_null=True)
    last_run = serializers.SerializerMethodField()

    class Meta:
        model = AutomationRule
        fields = ["id", "name", "description", "trigger", "department_id", "conditions", "actions", "params",
                  "is_active", "is_system", "position", "last_run", "updated_at"]
        read_only_fields = ["is_system", "updated_at"]

    def get_last_run(self, obj):
        r = obj.runs.order_by("-created_at").first()
        return {"status": r.status, "at": r.created_at, "detail": r.detail} if r else None

    def validate_trigger(self, v):
        if self.instance is not None and self.instance.is_system and v != self.instance.trigger:
            raise serializers.ValidationError("A built-in rule's trigger can't change; add a new rule instead.")
        return v

    def validate_conditions(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError("Conditions must be a list.")
        for c in value:
            if not isinstance(c, dict) or not c.get("field") or c.get("op", "eq") not in OPS:
                raise serializers.ValidationError("Each condition needs a field and a valid operator.")
        return value

    def validate_actions(self, value):
        if not isinstance(value, list) or not value:
            raise serializers.ValidationError("Add at least one action.")
        for a in value:
            t = a.get("type") if isinstance(a, dict) else None
            if t not in ACTION_TYPES:
                raise serializers.ValidationError(f"Unknown action type {t}.")
            if t in ("notify", "escalate", "create_task"):
                to = a.get("to") or []
                if not to or not all(_valid_recipient(x) for x in to):
                    raise serializers.ValidationError("Choose who receives it.")
            if t == "set_field" and a.get("field") not in set().union(*SETTABLE.values()):
                raise serializers.ValidationError("That field can't be changed by automation.")
            if t == "send_message" and a.get("channel") not in ("email", "whatsapp", "sms"):
                raise serializers.ValidationError("Choose email, WhatsApp or SMS.")
        return value

    def validate_params(self, value):
        allowed = {"minutes_before", "hours_overdue", "days_before", "grace_days"}
        if not isinstance(value, dict) or set(value) - allowed:
            raise serializers.ValidationError(f"Parameters may be: {', '.join(sorted(allowed))}.")
        for k, v in value.items():
            if not isinstance(v, (int, float)) or v < 0:
                raise serializers.ValidationError(f"{k} must be a number ≥ 0.")
        return value


class RunSerializer(serializers.ModelSerializer):
    class Meta:
        model = AutomationRun
        fields = ["id", "trigger", "target_type", "target_id", "status", "detail", "created_at"]


TRIGGER_HELP = {t.value: t.label for t in Trigger}
