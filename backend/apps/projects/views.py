from datetime import timedelta

from django.db import transaction
from django.db.models import Count, IntegerField, Max, OuterRef, Q, Subquery, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.core.capabilities import can
from apps.core.models import ActivityLog, Notification
from apps.core.serializers import ActivityLogSerializer
from apps.core.services import diff_instance, log_activity, notify, snapshot
from apps.timesheets.models import TimeEntry

from . import workflow
from apps.rbac.engine import access_for

from .access import can_manage_project, is_member, manageable_projects, task_permissions, visible_projects, visible_tasks
from .models import ChecklistItem, Comment, Issue, Milestone, Project, Task
from .serializers import (
    ChecklistItemSerializer,
    CommentSerializer,
    ProjectSerializer,
    TaskDetailSerializer,
    TaskListSerializer,
    TaskWriteSerializer,
)

S = Task.Status


def require_it(request) -> None:
    from apps.core.flags import is_enabled

    if not is_enabled("it-projects", request.user):
        raise PermissionDenied("IT project extensions are switched off for you.")


class ProjectViewSet(viewsets.ModelViewSet):
    serializer_class = ProjectSerializer
    search_fields = ["name", "key", "client__name"]
    ordering_fields = ["name", "due_date", "updated_at", "created_at"]
    filterset_fields = ["status", "client", "manager", "department", "priority"]

    def get_queryset(self):
        today = timezone.localdate()
        if not can(self.request.user, "view_projects"):
            return Project.objects.none()
        logged = (
            TimeEntry.objects.filter(project=OuterRef("pk")).values("project").annotate(t=Sum("minutes")).values("t")[:1]
        )

        def count(model, **flt):
            return Coalesce(Subquery(model.objects.filter(project=OuterRef("pk"), **flt).values("project")
                                     .annotate(n=Count("pk")).values("n")[:1], output_field=IntegerField()), 0)

        qs = (
            visible_projects(self.request.user)
            .select_related("client", "manager", "department", "business_unit")
            .prefetch_related("members")
            .annotate(
                task_total=Count("tasks", distinct=True),
                task_done=Count("tasks", filter=Q(tasks__status=S.DONE), distinct=True),
                task_in_review=Count("tasks", filter=Q(tasks__status=S.IN_REVIEW), distinct=True),
                task_overdue=Count(
                    "tasks", filter=Q(tasks__due_date__lt=today) & ~Q(tasks__status=S.DONE), distinct=True
                ),
                logged_minutes=Coalesce(Subquery(logged, output_field=IntegerField()), 0),
                milestone_total=count(Milestone),
                milestone_done=count(Milestone, status=Milestone.Status.COMPLETED),
                open_issues=count(Issue, status__in=Issue.OPEN_STATUSES),
            )
        )
        qs = qs.order_by("-updated_at")
        if self.request.query_params.get("mine") == "1":
            qs = qs.filter(manager=self.request.user)
        if self.request.query_params.get("open") == "1":
            qs = qs.filter(status__in=[Project.Status.PLANNING, Project.Status.ACTIVE, Project.Status.ON_HOLD])
        return qs

    def perform_create(self, serializer):
        user = self.request.user
        acc = access_for(user)
        if not acc.has("projects.create"):
            raise PermissionDenied("Your role can't create projects.")
        # Only people who may assign projects can pick another manager; everyone else manages what they create.
        manager = serializer.validated_data.get("manager") if acc.has("projects.assign") else user
        if manager is None:
            raise ValidationError({"manager_id": "Choose a project manager."})
        with transaction.atomic():
            project = serializer.save(manager=manager, created_by=user, updated_by=user)
            if not acc.can("view", project):
                raise PermissionDenied("You can only create projects inside your own scope.")
        log_activity(user, "project.created", project, project=project)
        notify(project.members.all(), actor=user, kind=Notification.Kind.PROJECT,
               title=f"You were added to {project.name}", link=f"/projects/{project.pk}")

    def perform_update(self, serializer):
        user, project = self.request.user, serializer.instance
        if not can_manage_project(user, project):
            raise PermissionDenied("Only the project manager or an administrator can edit this project.")
        if not access_for(user).has("projects.assign"):
            serializer.validated_data.pop("manager", None)
        from apps.rbac.drf import check_version

        check_version(self.request, project)
        before = set(project.members.values_list("pk", flat=True))
        old_status = project.status
        fields_before = snapshot(project)
        project = serializer.save(updated_by=user)
        if project.status == Project.Status.COMPLETED and old_status != project.status and not project.delivered_on:
            Project.objects.filter(pk=project.pk).update(delivered_on=timezone.localdate())
        elif project.status in Project.OPEN_STATUSES and old_status == Project.Status.COMPLETED:
            Project.objects.filter(pk=project.pk).update(delivered_on=None)
        added = project.members.exclude(pk__in=before)
        notify(added, actor=user, kind=Notification.Kind.PROJECT,
               title=f"You were added to {project.name}", link=f"/projects/{project.pk}")
        meta = {"fields": sorted(serializer.validated_data.keys())}
        if old_status != project.status:
            meta.update({"from": old_status, "to": project.status})
        log_activity(user, "project.updated", project, project=project, changes=diff_instance(fields_before, project),
                     **meta)

    def destroy(self, request, *args, **kwargs):
        project = self.get_object()
        if not access_for(request.user).can("delete", project):
            raise PermissionDenied("You don't have permission to delete this project.")
        if project.time_entries.exists():
            return Response(
                {"detail": "Time has been logged on this project. Cancel or complete it instead.", "code": "conflict"},
                status=409,
            )
        project.delete()
        return Response(status=204)

    @action(detail=True, methods=["get"])
    def activity(self, request, pk=None):
        project = self.get_object()
        qs = ActivityLog.objects.filter(project=project).select_related("actor")[:100]
        return Response(ActivityLogSerializer(qs, many=True).data)

    @action(detail=True, methods=["get"])
    def delivery(self, request, pk=None):
        """Milestone, bug and deliverable counts with an overall health flag."""
        require_it(request)
        from .delivery import delivery_stats, health

        project = self.get_object()
        stats = delivery_stats(project)
        return Response({**stats, "health": health(project, stats)})

    @action(detail=True, methods=["get"])
    def profitability(self, request, pk=None):
        require_it(request)
        from apps.rbac.engine import access_for as _access

        from .billing import profitability, sees_money

        project = self.get_object()
        if not sees_money(request.user):
            raise PermissionDenied("Project revenue and profitability are restricted.")
        return Response(profitability(project, people_costs=_access(request.user).can_view_field("people.hourly_cost")))

    @action(detail=False, methods=["get"])
    def portfolio(self, request):
        """Every visible project with delivery health (and money for revenue viewers)."""
        require_it(request)
        from .billing import portfolio

        qs = self.get_queryset().select_related("client", "manager")
        if dept := request.query_params.get("department"):
            qs = qs.filter(department_id=dept)
        if request.query_params.get("all") != "1":
            qs = qs.filter(status__in=Project.OPEN_STATUSES)
        return Response(portfolio(list(qs[:300]), request.user))

    @action(detail=True, methods=["get"])
    def workload(self, request, pk=None):
        """Open tasks, estimates and hours per person on this project."""
        project = self.get_object()
        people = list(project.members.all())
        if project.manager not in people:
            people.insert(0, project.manager)
        rows = []
        for person in people:
            tasks = project.tasks.filter(assignee=person)
            rows.append({
                "user": {"id": person.pk, "full_name": person.full_name, "initials": person.initials,
                         "job_title": person.job_title},
                "open_tasks": tasks.exclude(status=S.DONE).count(),
                "done_tasks": tasks.filter(status=S.DONE).count(),
                "estimate_hours": float(tasks.exclude(status=S.DONE).aggregate(s=Sum("estimate_hours"))["s"] or 0),
                "logged_minutes": project.time_entries.filter(user=person).aggregate(s=Sum("minutes"))["s"] or 0,
            })
        return Response(rows)


class TaskViewSet(viewsets.ModelViewSet):
    search_fields = ["title", "description"]
    ordering_fields = ["due_date", "priority", "updated_at", "created_at", "position"]

    def get_queryset(self):
        user = self.request.user
        params = self.request.query_params
        logged = (
            TimeEntry.objects.filter(task=OuterRef("pk")).values("task").annotate(t=Sum("minutes")).values("t")[:1]
        )
        qs = (
            visible_tasks(user)
            .select_related("project", "assignee", "reporter", "project__manager", "milestone", "qa_by")
            .annotate(
                checklist_total=Count("checklist", distinct=True),
                checklist_done=Count("checklist", filter=Q(checklist__is_done=True), distinct=True),
                comment_count=Count("comments", distinct=True),
                logged_minutes=Coalesce(Subquery(logged, output_field=IntegerField()), 0),
            )
        )
        qs = qs.order_by("position", "-created_at")
        if project := params.get("project"):
            qs = qs.filter(project_id=project)
        if statuses := params.get("status"):
            qs = qs.filter(status__in=statuses.split(","))
        if params.get("open") == "1":
            qs = qs.exclude(status=S.DONE)
        if assignee := params.get("assignee"):
            if assignee == "me":
                qs = qs.filter(assignee=user)
            elif assignee == "none":
                qs = qs.filter(assignee__isnull=True)
            else:
                qs = qs.filter(assignee_id=assignee)
        if priority := params.get("priority"):
            qs = qs.filter(priority__in=priority.split(","))
        if milestone := params.get("milestone"):
            qs = qs.filter(milestone__isnull=True) if milestone == "none" else qs.filter(milestone_id=milestone)
        if qa := params.get("qa"):
            qs = qs.filter(qa_status__in=qa.split(","))
        today = timezone.localdate()
        due = params.get("due")
        if due == "overdue":
            qs = qs.filter(due_date__lt=today).exclude(status=S.DONE)
        elif due == "today":
            qs = qs.filter(due_date=today)
        elif due == "week":
            qs = qs.filter(due_date__range=(today, today + timedelta(days=7)))
        elif due == "none":
            qs = qs.filter(due_date__isnull=True)
        if params.get("review") == "1":
            qs = qs.filter(status=S.IN_REVIEW, project__in=manageable_projects(user))
        return qs

    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return TaskWriteSerializer
        if self.action == "list":
            return TaskListSerializer
        return TaskDetailSerializer

    def _detail(self, task_id):
        return TaskDetailSerializer(self.get_queryset().get(pk=task_id), context={"request": self.request}).data

    def create(self, request, *args, **kwargs):
        ser = TaskWriteSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        user, project = request.user, ser.validated_data["project"]
        if not visible_projects(user).filter(pk=project.pk).exists() or not is_member(user, project):
            raise PermissionDenied("You can only add tasks to projects you're on.")
        manage = can_manage_project(user, project)
        if not manage:
            assignee = ser.validated_data.get("assignee")
            if assignee is not None and assignee.pk != user.pk:
                raise PermissionDenied("Only the project manager can assign tasks to other people.")
            if ser.validated_data.get("status", S.TODO) not in (S.BACKLOG, S.TODO, S.IN_PROGRESS):
                raise ValidationError({"status": "New tasks start in Backlog, To do or In progress."})
        status_ = ser.validated_data.get("status", S.TODO)
        top = Task.objects.filter(project=project, status=status_).aggregate(m=Max("position"))["m"] or 0
        with transaction.atomic():
            task = ser.save(reporter=user, position=top + 1000)
        log_activity(user, "task.created", task, project=project, label=task.code)
        if task.assignee_id:
            notify(task.assignee, actor=user, kind=Notification.Kind.TASK, link=f"/projects/{project.pk}?task={task.pk}",
                   title=f"You were assigned {task.code}", body=task.title)
        return Response(self._detail(task.pk), status=status.HTTP_201_CREATED)

    ASSIGNEE_EDITABLE = {"description", "start_date", "labels", "estimate_hours"}

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        task = self.get_object()
        perms = task_permissions(request.user, task)
        if not perms["edit"]:
            raise PermissionDenied("You can't edit this task.")
        ser = TaskWriteSerializer(task, data=request.data, partial=partial, context={"request": request})
        ser.is_valid(raise_exception=True)
        changed = {k for k, v in ser.validated_data.items() if getattr(task, k) != v}
        if not perms["edit_all"] and changed - self.ASSIGNEE_EDITABLE:
            blocked = ", ".join(sorted(changed - self.ASSIGNEE_EDITABLE))
            raise PermissionDenied(f"Only the project manager can change: {blocked}.")
        old_assignee = task.assignee_id
        fields_before = snapshot(task)
        task = ser.save()
        if changed:
            log_activity(request.user, "task.updated", task, project=task.project, label=task.code,
                         changes=diff_instance(fields_before, task), fields=sorted(changed))
        if task.assignee_id and task.assignee_id != old_assignee:
            notify(task.assignee, actor=request.user, kind=Notification.Kind.TASK,
                   link=f"/projects/{task.project_id}?task={task.pk}",
                   title=f"You were assigned {task.code}", body=task.title)
        return Response(self._detail(task.pk))

    def destroy(self, request, *args, **kwargs):
        task = self.get_object()
        if not can_manage_project(request.user, task.project):
            raise PermissionDenied("Only the project manager can delete tasks.")
        if task.time_entries.exists():
            return Response({"detail": "Time is logged against this task; it can't be deleted.", "code": "conflict"},
                            status=409)
        log_activity(request.user, "task.deleted", task, project=task.project, label=task.code)
        task.delete()
        return Response(status=204)

    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        task = self.get_object()
        workflow.transition(task, request.data.get("status", ""), request.user, request.data.get("note", "") or "")
        return Response(self._detail(task.pk))

    @action(detail=True, methods=["post"])
    def qa(self, request, pk=None):
        """Record a QA result: {"result": "PASSED"|"FAILED", "note": "...", "raise_bug": false}."""
        require_it(request)
        from .delivery import record_qa

        result = request.data.get("result")
        if result not in ("PASSED", "FAILED"):
            raise ValidationError({"result": "Use PASSED or FAILED."})
        record_qa(self.get_object(), request.user, passed=result == "PASSED", note=request.data.get("note", "") or "",
                  raise_bug=bool(request.data.get("raise_bug")), severity=request.data.get("severity", "MAJOR"))
        return Response(self._detail(pk))

    @action(detail=True, methods=["post"])
    def move(self, request, pk=None):
        """Board drag & drop: optional status change plus new position between neighbours."""
        task = self.get_object()
        to_status = request.data.get("status") or task.status
        if to_status != task.status:
            if to_status == S.CHANGES_REQUESTED:
                raise ValidationError({"status": "Request changes from the task panel so you can leave a note."})
            workflow.transition(task, to_status, request.user)
        elif not task_permissions(request.user, task)["edit"]:
            raise PermissionDenied("You can't reorder this task.")
        before, after = request.data.get("before"), request.data.get("after")
        siblings = Task.objects.filter(project=task.project, status=to_status).exclude(pk=task.pk)
        prev_pos = siblings.filter(pk=before).values_list("position", flat=True).first() if before else None
        next_pos = siblings.filter(pk=after).values_list("position", flat=True).first() if after else None
        if prev_pos is not None and next_pos is not None:
            task.position = (prev_pos + next_pos) / 2
        elif prev_pos is not None:
            task.position = prev_pos + 1000
        elif next_pos is not None:
            task.position = next_pos - 1000
        Task.objects.filter(pk=task.pk).update(position=task.position)
        return Response(self._detail(task.pk))

    @action(detail=True, methods=["get", "post"])
    def comments(self, request, pk=None):
        task = self.get_object()
        if request.method == "GET":
            qs = task.comments.select_related("author")
            return Response(CommentSerializer(qs, many=True, context={"request": request}).data)
        if not task_permissions(request.user, task)["comment"]:
            raise PermissionDenied("Only project members can comment.")
        ser = CommentSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        comment = ser.save(task=task, author=request.user)
        recipients = {u for u in (task.assignee, task.reporter, task.project.manager) if u}
        recipients |= {c.author for c in task.comments.select_related("author").exclude(author=request.user)}
        notify(recipients, actor=request.user, kind=Notification.Kind.COMMENT,
               link=f"/projects/{task.project_id}?task={task.pk}",
               title=f"{request.user.full_name} commented on {task.code}", body=comment.body[:300])
        return Response(CommentSerializer(comment, context={"request": request}).data, status=201)

    @action(detail=True, methods=["post"])
    def checklist(self, request, pk=None):
        task = self.get_object()
        if not task_permissions(request.user, task)["edit"]:
            raise PermissionDenied("You can't edit this task's checklist.")
        title = (request.data.get("title") or "").strip()
        if not title:
            raise ValidationError({"title": "Checklist item can't be empty."})
        pos = (task.checklist.aggregate(m=Max("position"))["m"] or 0) + 1
        item = ChecklistItem.objects.create(task=task, title=title[:255], position=pos)
        return Response(ChecklistItemSerializer(item).data, status=201)

    @action(detail=True, methods=["get"])
    def activity(self, request, pk=None):
        task = self.get_object()
        qs = ActivityLog.objects.filter(target_type="task", target_id=task.pk).select_related("actor")[:50]
        return Response(ActivityLogSerializer(qs, many=True).data)


class ChecklistItemViewSet(mixins.UpdateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = ChecklistItemSerializer

    def get_queryset(self):
        return ChecklistItem.objects.filter(task__in=visible_tasks(self.request.user)).select_related("task__project")

    def _guard(self, item):
        if not task_permissions(self.request.user, item.task)["edit"]:
            raise PermissionDenied("You can't edit this task's checklist.")

    def perform_update(self, serializer):
        self._guard(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self._guard(instance)
        instance.delete()


class CommentViewSet(mixins.UpdateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = CommentSerializer

    def get_queryset(self):
        return Comment.objects.filter(author=self.request.user, kind=Comment.Kind.COMMENT)

    def perform_update(self, serializer):
        serializer.save(edited_at=timezone.now())
