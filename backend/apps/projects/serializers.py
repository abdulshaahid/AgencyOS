import re

from django.utils import timezone
from rest_framework import serializers

from apps.accounts.models import Department, Role, User
from apps.accounts.serializers import DepartmentMiniSerializer, UserMiniSerializer
from apps.clients.models import Client

from .access import can_manage_project, task_permissions
from .models import ChecklistItem, Comment, Project, Task


class ClientMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Client
        fields = ["id", "name"]


class ProjectMiniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        fields = ["id", "name", "key", "color"]


class ProjectSerializer(serializers.ModelSerializer):
    client = ClientMiniSerializer(read_only=True)
    client_id = serializers.PrimaryKeyRelatedField(source="client", queryset=Client.objects.all(), write_only=True)
    department = DepartmentMiniSerializer(read_only=True)
    department_id = serializers.PrimaryKeyRelatedField(
        source="department", queryset=Department.objects.all(), allow_null=True, required=False, write_only=True
    )
    manager = UserMiniSerializer(read_only=True)
    manager_id = serializers.PrimaryKeyRelatedField(
        source="manager", queryset=User.objects.filter(is_active=True, role__in=[Role.ADMIN, Role.MANAGER]),
        required=False, write_only=True,
    )
    members = UserMiniSerializer(many=True, read_only=True)
    member_ids = serializers.PrimaryKeyRelatedField(
        source="members", queryset=User.objects.filter(is_active=True).exclude(role=Role.HR),
        many=True, required=False, write_only=True,
    )
    task_total = serializers.IntegerField(read_only=True, default=0)
    task_done = serializers.IntegerField(read_only=True, default=0)
    task_in_review = serializers.IntegerField(read_only=True, default=0)
    task_overdue = serializers.IntegerField(read_only=True, default=0)
    logged_minutes = serializers.IntegerField(read_only=True, default=0)
    can_manage = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = [
            "id", "name", "key", "description", "client", "client_id", "department", "department_id", "manager",
            "manager_id", "members", "member_ids", "status", "priority", "start_date", "due_date", "budget_hours",
            "billable", "color", "task_total", "task_done", "task_in_review", "task_overdue", "logged_minutes",
            "can_manage", "created_at", "updated_at",
        ]

    def get_can_manage(self, obj):
        return can_manage_project(self.context["request"].user, obj)

    def validate_key(self, value):
        value = value.upper().strip()
        if not re.fullmatch(r"[A-Z][A-Z0-9]{1,5}", value):
            raise serializers.ValidationError("Use 2–6 letters or digits, starting with a letter.")
        qs = Project.objects.filter(key=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError("Another project already uses this key.")
        return value

    def validate_color(self, value):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise serializers.ValidationError("Use a hex colour like #6366f1.")
        return value

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        due = attrs.get("due_date", getattr(self.instance, "due_date", None))
        if start and due and due < start:
            raise serializers.ValidationError({"due_date": "Due date must be after the start date."})
        if self.instance and "key" in attrs and attrs["key"] != self.instance.key and self.instance.tasks.exists():
            raise serializers.ValidationError({"key": "The key can't change once tasks exist."})
        return attrs


class ChecklistItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChecklistItem
        fields = ["id", "title", "is_done", "position"]


class CommentSerializer(serializers.ModelSerializer):
    author = UserMiniSerializer(read_only=True)
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = ["id", "author", "kind", "body", "created_at", "edited_at", "can_edit"]
        read_only_fields = ["kind", "created_at", "edited_at"]

    def get_can_edit(self, obj):
        return obj.author_id == self.context["request"].user.pk

    def validate_body(self, value):
        if not value.strip():
            raise serializers.ValidationError("Comment cannot be empty.")
        return value.strip()


class TaskListSerializer(serializers.ModelSerializer):
    code = serializers.CharField(read_only=True)
    project = ProjectMiniSerializer(read_only=True)
    assignee = UserMiniSerializer(read_only=True)
    checklist_total = serializers.IntegerField(read_only=True, default=0)
    checklist_done = serializers.IntegerField(read_only=True, default=0)
    comment_count = serializers.IntegerField(read_only=True, default=0)
    logged_minutes = serializers.IntegerField(read_only=True, default=0)
    is_overdue = serializers.SerializerMethodField()

    class Meta:
        model = Task
        fields = [
            "id", "code", "number", "project", "title", "status", "priority", "assignee", "due_date",
            "estimate_hours", "labels", "position", "checklist_total", "checklist_done", "comment_count",
            "logged_minutes", "is_overdue", "updated_at",
        ]

    def get_is_overdue(self, obj):
        return bool(obj.due_date and obj.status != Task.Status.DONE and obj.due_date < timezone.localdate())


class TaskDetailSerializer(TaskListSerializer):
    reporter = UserMiniSerializer(read_only=True)
    checklist = ChecklistItemSerializer(many=True, read_only=True)
    permissions = serializers.SerializerMethodField()

    class Meta(TaskListSerializer.Meta):
        fields = TaskListSerializer.Meta.fields + [
            "description", "reporter", "start_date", "submitted_at", "completed_at", "created_at", "checklist",
            "permissions",
        ]

    def get_permissions(self, obj):
        return task_permissions(self.context["request"].user, obj)


class TaskWriteSerializer(serializers.ModelSerializer):
    project_id = serializers.PrimaryKeyRelatedField(source="project", queryset=Project.objects.all())
    assignee_id = serializers.PrimaryKeyRelatedField(
        source="assignee", queryset=User.objects.filter(is_active=True), allow_null=True, required=False
    )
    labels = serializers.ListField(child=serializers.CharField(max_length=32), required=False, max_length=8)

    class Meta:
        model = Task
        fields = [
            "project_id", "title", "description", "status", "priority", "assignee_id", "start_date", "due_date",
            "estimate_hours", "labels",
        ]

    def validate_title(self, value):
        if not value.strip():
            raise serializers.ValidationError("Title is required.")
        return value.strip()

    def validate(self, attrs):
        project = attrs.get("project", getattr(self.instance, "project", None))
        if self.instance and "project" in attrs and attrs["project"].pk != self.instance.project_id:
            raise serializers.ValidationError({"project_id": "Tasks can't be moved between projects."})
        assignee = attrs.get("assignee")
        if assignee is not None and project is not None and not project.is_participant(assignee):
            raise serializers.ValidationError({"assignee_id": f"{assignee.full_name} is not on this project."})
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        due = attrs.get("due_date", getattr(self.instance, "due_date", None))
        if start and due and due < start:
            raise serializers.ValidationError({"due_date": "Due date must be after the start date."})
        if self.instance and "status" in attrs:
            raise serializers.ValidationError({"status": "Use the transition endpoint to change status."})
        return attrs
