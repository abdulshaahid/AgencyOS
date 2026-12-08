from django.utils import timezone
from rest_framework import serializers

from apps.accounts.models import User
from apps.accounts.serializers import UserMiniSerializer
from apps.clients.models import Client
from apps.orgs.models import Department
from apps.projects.models import Project

from .models import DEFAULT_TARGETS, Priority, SlaPolicy, SupportTicket, TicketReply


def _mini(obj, *fields):
    return {f: getattr(obj, f) for f in ("id", *fields)} if obj is not None else None


class SlaPolicySerializer(serializers.ModelSerializer):
    department_id = serializers.PrimaryKeyRelatedField(source="department", queryset=Department.objects.all(),
                                                       required=False, allow_null=True)
    department = serializers.SerializerMethodField()

    class Meta:
        model = SlaPolicy
        fields = ["id", "name", "description", "department", "department_id", "is_default", "working_hours_only",
                  "targets", "is_active", "created_at"]

    def get_department(self, obj):
        return _mini(obj.department, "name")

    def validate_targets(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Give targets per priority.")
        out = {}
        for p in Priority.values:
            row = value.get(p) or DEFAULT_TARGETS[p]
            try:
                response, resolution = int(row["response"]), int(row["resolution"])
            except (KeyError, TypeError, ValueError):
                raise serializers.ValidationError(f"{Priority(p).label}: give response and resolution minutes.")
            if response <= 0 or resolution < response:
                raise serializers.ValidationError(f"{Priority(p).label}: resolution must be at least the response "
                                                  "time, and both above zero.")
            out[p] = {"response": response, "resolution": resolution}
        return out


class TicketReplySerializer(serializers.ModelSerializer):
    author = UserMiniSerializer(read_only=True)

    class Meta:
        model = TicketReply
        fields = ["id", "author", "kind", "body", "created_at"]


class TicketSerializer(serializers.ModelSerializer):
    client = serializers.SerializerMethodField()
    project = serializers.SerializerMethodField()
    contract = serializers.SerializerMethodField()
    sla_policy = serializers.SerializerMethodField()
    issue = serializers.SerializerMethodField()
    assignee = UserMiniSerializer(read_only=True)
    owner = UserMiniSerializer(read_only=True)
    department = serializers.SerializerMethodField()
    sla = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = SupportTicket
        fields = ["id", "number", "subject", "description", "client", "project", "contract", "priority", "category",
                  "channel", "status", "requester_name", "requester_email", "requester_phone", "assignee", "owner",
                  "department", "sla_policy", "first_response_due_at", "resolution_due_at", "first_responded_at",
                  "resolved_at", "closed_at", "response_breached_at", "resolution_breached_at", "paused_at",
                  "paused_minutes", "csat", "csat_comment", "issue", "sla", "permissions", "created_at",
                  "updated_at"]

    def get_client(self, obj):
        return _mini(obj.client, "name")

    def get_project(self, obj):
        return _mini(obj.project, "name", "key")

    def get_contract(self, obj):
        return _mini(obj.contract, "number", "title")

    def get_sla_policy(self, obj):
        return _mini(obj.sla_policy, "name")

    def get_department(self, obj):
        return _mini(obj.department, "name", "code")

    def get_issue(self, obj):
        if not obj.issue_id:
            return None
        i = obj.issue
        return {"id": i.pk, "code": i.code, "status": i.status, "project_id": i.project_id}

    def get_sla(self, obj):
        """Where each clock stands: met / breached / running / paused, and minutes left (negative = late)."""
        now = timezone.now()

        def state(done_at, due_at, breached_at, paused=False):
            if done_at:
                return {"state": "breached" if (breached_at or (due_at and done_at > due_at)) else "met",
                        "minutes_left": None}
            if due_at is None:
                return {"state": "none", "minutes_left": None}
            if paused:
                return {"state": "paused", "minutes_left": obj.resolution_remaining}
            left = int((due_at - now).total_seconds() // 60)
            return {"state": "breached" if left < 0 or breached_at else "running", "minutes_left": left}

        return {"response": state(obj.first_responded_at, obj.first_response_due_at, obj.response_breached_at),
                "resolution": state(obj.resolved_at, obj.resolution_due_at, obj.resolution_breached_at,
                                    paused=obj.status == SupportTicket.Status.WAITING)}

    def get_permissions(self, obj):
        from apps.rbac.engine import access_for

        acc = access_for(self.context["request"].user)
        edit = acc.can("edit", obj)
        return {"edit": edit, "assign": edit and acc.has("support.assign"),
                "raise_bug": edit and bool(obj.project_id) and not obj.issue_id}


class TicketWriteSerializer(serializers.Serializer):
    subject = serializers.CharField(max_length=200)
    description = serializers.CharField(required=False, allow_blank=True)
    client_id = serializers.PrimaryKeyRelatedField(queryset=Client.objects.all(), required=False, allow_null=True)
    project_id = serializers.PrimaryKeyRelatedField(queryset=Project.objects.all(), required=False, allow_null=True)
    priority = serializers.ChoiceField(choices=Priority.choices, default=Priority.MEDIUM)
    category = serializers.ChoiceField(choices=SupportTicket.Category.choices, default=SupportTicket.Category.BUG)
    channel = serializers.ChoiceField(choices=SupportTicket.Channel.choices, default=SupportTicket.Channel.EMAIL)
    assignee_id = serializers.PrimaryKeyRelatedField(queryset=User.objects.filter(is_active=True), required=False,
                                                     allow_null=True)
    requester_name = serializers.CharField(max_length=120, required=False, allow_blank=True)
    requester_email = serializers.EmailField(required=False, allow_blank=True)
    requester_phone = serializers.CharField(max_length=32, required=False, allow_blank=True)

    def validate_subject(self, v):
        if not v.strip():
            raise serializers.ValidationError("Give the ticket a subject.")
        return v.strip()
