"""Row-level access rules for projects and tasks."""

from django.db.models import Q, QuerySet

from .models import Project, Task


def visible_projects(user) -> QuerySet[Project]:
    qs = Project.objects.all()
    if user.is_admin:
        return qs
    if user.is_manager or user.is_employee:
        return qs.filter(Q(manager=user) | Q(members=user)).distinct()
    return qs.none()  # HR has no project access


def visible_tasks(user) -> QuerySet[Task]:
    qs = Task.objects.all()
    if user.is_admin:
        return qs
    if user.is_hr:
        return qs.none()
    return qs.filter(Q(project__manager=user) | Q(project__members=user)).distinct()


def can_manage_project(user, project: Project) -> bool:
    return user.is_admin or project.manager_id == user.pk


def is_member(user, project: Project) -> bool:
    return can_manage_project(user, project) or project.members.filter(pk=user.pk).exists()


def task_permissions(user, task: Task) -> dict:
    """What ``user`` may do with ``task`` — returned to the client and enforced by views."""
    from .workflow import allowed_transitions

    manage = can_manage_project(user, task.project)
    assignee = task.assignee_id == user.pk
    member = manage or is_member(user, task.project)
    return {
        "edit": manage or assignee,  # assignees edit description/checklist/dates; managers edit everything
        "edit_all": manage,
        "delete": manage,
        "comment": member,
        "review": manage and task.status == Task.Status.IN_REVIEW,
        "log_time": member and not user.is_hr,
        "transitions": allowed_transitions(user, task) if member else [],
    }
