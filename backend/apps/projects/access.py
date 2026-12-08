"""Row-level access rules for projects and tasks — thin wrappers over the RBAC engine."""

from django.db.models import QuerySet

from apps.rbac.engine import access_for

from .models import Project, Task


def visible_projects(user) -> QuerySet[Project]:
    acc = access_for(user)
    if not acc.has("projects.view"):
        return Project.objects.none()
    return acc.filter(Project.objects.all(), "view")


def manageable_projects(user) -> QuerySet[Project]:
    """Projects the user may edit (project manager, department head, administrator…)."""
    return access_for(user).filter(Project.objects.all(), "edit")


def visible_tasks(user) -> QuerySet[Task]:
    acc = access_for(user)
    if not acc.has("projects.view"):
        return Task.objects.none()
    return acc.filter(Task.objects.all(), "view")


def can_manage_project(user, project: Project) -> bool:
    return access_for(user).can("edit", project)


def is_member(user, project: Project) -> bool:
    return can_manage_project(user, project) or project.members.filter(pk=user.pk).exists()


def task_permissions(user, task: Task) -> dict:
    """What ``user`` may do with ``task`` — returned to the client and enforced by views."""
    from .workflow import allowed_transitions

    acc = access_for(user)
    manage = can_manage_project(user, task.project)
    assignee = task.assignee_id == user.pk
    member = manage or is_member(user, task.project)
    return {
        "edit": manage or assignee,  # assignees edit description/checklist/dates; managers edit everything
        "edit_all": manage,
        "delete": manage,
        "comment": member,
        "review": manage and task.status == Task.Status.IN_REVIEW,
        "log_time": member and acc.has("timesheets.create"),
        "transitions": allowed_transitions(user, task) if member else [],
    }
