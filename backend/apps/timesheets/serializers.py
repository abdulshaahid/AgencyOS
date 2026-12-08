from django.conf import settings
from django.db.models import Sum
from django.utils import timezone
from rest_framework import serializers

from apps.accounts.serializers import UserMiniSerializer
from apps.projects.access import is_member
from apps.projects.models import Project, Task
from apps.projects.serializers import ProjectMiniSerializer

from .models import TimeEntry, Timesheet, week_start_for


class TaskRefSerializer(serializers.ModelSerializer):
    code = serializers.CharField(read_only=True)

    class Meta:
        model = Task
        fields = ["id", "code", "title"]


class TimeEntrySerializer(serializers.ModelSerializer):
    user = UserMiniSerializer(read_only=True)
    project = ProjectMiniSerializer(read_only=True)
    task = TaskRefSerializer(read_only=True)
    project_id = serializers.PrimaryKeyRelatedField(source="project", queryset=Project.objects.all(), write_only=True)
    task_id = serializers.PrimaryKeyRelatedField(
        source="task", queryset=Task.objects.all(), allow_null=True, required=False, write_only=True
    )
    is_locked = serializers.SerializerMethodField()

    class Meta:
        model = TimeEntry
        fields = [
            "id", "user", "project", "project_id", "task", "task_id", "date", "minutes", "description", "billable",
            "is_locked", "created_at",
        ]

    def get_is_locked(self, obj):
        locked = self.context.get("locked_weeks")
        if locked is not None:
            return week_start_for(obj.date) in locked
        return Timesheet.objects.filter(
            user_id=obj.user_id, week_start=week_start_for(obj.date),
            status__in=[Timesheet.Status.SUBMITTED, Timesheet.Status.APPROVED],
        ).exists()

    def validate_description(self, value):
        if not value.strip():
            raise serializers.ValidationError("Describe what you worked on.")
        return value.strip()

    def validate(self, attrs):
        user = self.context["request"].user
        project = attrs.get("project", getattr(self.instance, "project", None))
        task = attrs.get("task", getattr(self.instance, "task", None))
        day = attrs.get("date", getattr(self.instance, "date", None))
        minutes = attrs.get("minutes", getattr(self.instance, "minutes", 0))

        if not is_member(user, project):
            raise serializers.ValidationError({"project_id": "You can only log time on projects you're on."})
        if project.status in (Project.Status.COMPLETED, Project.Status.CANCELLED):
            raise serializers.ValidationError({"project_id": "This project is closed for time logging."})
        if task is not None and task.project_id != project.pk:
            raise serializers.ValidationError({"task_id": "Task doesn't belong to the selected project."})
        if day > timezone.localdate():
            raise serializers.ValidationError({"date": "You can't log time in the future."})

        for d in {day, getattr(self.instance, "date", day)}:
            sheet = Timesheet.objects.filter(user=user, week_start=week_start_for(d)).first()
            if sheet and sheet.is_locked:
                raise serializers.ValidationError(
                    {"date": f"The week of {sheet.week_start:%b %d} is {sheet.get_status_display().lower()} and locked."}
                )

        others = TimeEntry.objects.filter(user=user, date=day)
        if self.instance:
            others = others.exclude(pk=self.instance.pk)
        total = (others.aggregate(s=Sum("minutes"))["s"] or 0) + minutes
        if total > settings.AGENCY["MAX_DAILY_LOG_MINUTES"]:
            raise serializers.ValidationError({"minutes": "That would exceed 16 hours logged on a single day."})
        return attrs


class TimesheetSerializer(serializers.ModelSerializer):
    user = UserMiniSerializer(read_only=True)
    reviewer = UserMiniSerializer(read_only=True)
    week_end = serializers.DateField(read_only=True)
    total_minutes = serializers.IntegerField(read_only=True, default=0)
    billable_minutes = serializers.IntegerField(read_only=True, default=0)
    can_review = serializers.SerializerMethodField()

    class Meta:
        model = Timesheet
        fields = [
            "id", "user", "week_start", "week_end", "status", "submitted_at", "reviewer", "reviewed_at",
            "review_note", "total_minutes", "billable_minutes", "can_review",
        ]

    def get_can_review(self, obj):
        viewer = self.context["request"].user
        from apps.rbac.engine import access_for

        return (obj.status == Timesheet.Status.SUBMITTED and obj.user_id != viewer.pk
                and access_for(viewer).can("approve", obj))
