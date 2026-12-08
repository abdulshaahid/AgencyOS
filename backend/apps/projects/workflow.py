"""Task workflow state machine.

    BACKLOG ─▶ TODO ─▶ IN_PROGRESS ─▶ IN_REVIEW ─▶ DONE
                         ▲               │
                         └─ CHANGES_REQUESTED ◀┘

* Assignees move their own work forward and submit it for review.
* Only the project manager (or an admin) can approve (→ DONE) or request
  changes, and they may also move a task anywhere as an override.
"""

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.core.models import Notification
from apps.core.services import log_activity, notify

from .models import Comment, Task

S = Task.Status

ASSIGNEE_FLOW: dict[str, set[str]] = {
    S.BACKLOG: {S.TODO, S.IN_PROGRESS},
    S.TODO: {S.IN_PROGRESS, S.BACKLOG},
    S.IN_PROGRESS: {S.TODO, S.IN_REVIEW},
    S.IN_REVIEW: {S.IN_PROGRESS},  # withdraw submission
    S.CHANGES_REQUESTED: {S.IN_PROGRESS, S.IN_REVIEW},
    S.DONE: set(),
}

REVIEW_DECISIONS = {S.DONE, S.CHANGES_REQUESTED}


def allowed_transitions(user, task: Task) -> list[str]:
    from .access import can_manage_project

    if can_manage_project(user, task.project):
        return [s for s in S.values if s != task.status]
    if task.assignee_id == user.pk:
        return sorted(ASSIGNEE_FLOW.get(task.status, set()))
    return []


@transaction.atomic
def transition(task: Task, to_status: str, user, note: str = "") -> Task:
    if to_status not in S.values:
        raise ValidationError({"status": "Unknown status."})
    if to_status == task.status:
        return task
    if to_status not in allowed_transitions(user, task):
        raise PermissionDenied(
            f"You can't move this task from {task.get_status_display()} to {S(to_status).label}."
        )
    if to_status == S.IN_REVIEW and not task.assignee_id:
        raise ValidationError({"status": "Assign the task before submitting it for review."})
    if to_status == S.CHANGES_REQUESTED and not note.strip():
        raise ValidationError({"note": "Explain what needs to change."})
    if to_status == S.DONE:
        from .delivery import qa_gate

        qa_gate(task)

    previous = task.status
    task.status = to_status
    now = timezone.now()
    if previous == S.DONE or to_status == S.CHANGES_REQUESTED:
        task.qa_status = "NOT_TESTED"  # reworked: test again
    if to_status == S.IN_REVIEW:
        task.submitted_at = now
    if to_status == S.DONE:
        task.completed_at = now
    elif previous == S.DONE:
        task.completed_at = None
    task.save(update_fields=["status", "submitted_at", "completed_at", "qa_status", "updated_at"])

    if note.strip():
        Comment.objects.create(
            task=task, author=user, body=note.strip(),
            kind=Comment.Kind.REVIEW if to_status in REVIEW_DECISIONS | {S.IN_REVIEW} else Comment.Kind.COMMENT,
        )

    log_activity(user, "task.status_changed", task, project=task.project, label=task.code,
                 **{"from": previous, "to": to_status})

    link = f"/projects/{task.project_id}?task={task.pk}"
    if to_status == S.IN_REVIEW:
        notify(task.project.manager, actor=user, kind=Notification.Kind.REVIEW, link=link,
               title=f"{task.code} is ready for review", body=task.title)
    elif to_status == S.DONE and previous == S.IN_REVIEW:
        notify(task.assignee, actor=user, kind=Notification.Kind.REVIEW, link=link,
               title=f"{task.code} was approved", body=task.title)
    elif to_status == S.CHANGES_REQUESTED:
        notify(task.assignee, actor=user, kind=Notification.Kind.REVIEW, link=link,
               title=f"Changes requested on {task.code}", body=note.strip()[:300])
    return task
