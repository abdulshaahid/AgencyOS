"""IT delivery rules (SRS Module 7): milestones, client deliverables, bug tracking and QA.

Who may do what:
* The project manager (or anyone whose grant lets them edit the project) plans milestones and deliverables,
  records client decisions and completes milestones.
* Any project member reports bugs and records QA results, but not on their own work: a task's assignee can't pass
  its QA, and whoever fixed a bug can't verify it (the manager can always).
"""

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.core.models import Notification
from apps.core.services import log_activity, notify

from .access import can_manage_project, is_member
from .models import Comment, Deliverable, Issue, Milestone, Project, ProjectPayment, Task

M, D, I = Milestone.Status, Deliverable.Status, Issue.Status


def require_manager(user, project: Project) -> None:
    if not can_manage_project(user, project):
        raise PermissionDenied("Only the project manager can do this.")


def require_member(user, project: Project) -> None:
    if not is_member(user, project):
        raise PermissionDenied("Only people on this project can do this.")


def _link(project, view="board"):
    return f"/projects/{project.pk}?view={view}"


# ------------------------------------------------------------------ milestones
@transaction.atomic
def complete_milestone(m: Milestone, by, completed_on=None) -> Milestone:
    require_manager(by, m.project)
    if m.status in (M.COMPLETED, M.CANCELLED):
        raise ValidationError("This milestone is already closed.")
    if m.requires_client_approval:
        waiting = m.deliverables.exclude(status=D.APPROVED)
        if not m.deliverables.exists():
            raise ValidationError("This milestone needs client approval: add its deliverables and record the "
                                  "client's sign-off first.")
        if waiting.exists():
            raise ValidationError(f"{waiting.count()} deliverable(s) aren't approved by the client yet.")
    completed_on = completed_on or timezone.localdate()
    if completed_on > timezone.localdate():
        raise ValidationError({"completed_on": "The completion date can't be in the future."})
    m.status, m.completed_on = M.COMPLETED, completed_on
    m.save(update_fields=["status", "completed_on", "updated_at"])
    # Billing: a milestone payment falls due when the milestone is done.
    due = ProjectPayment.objects.filter(milestone=m, status=ProjectPayment.Status.PENDING, due_date__isnull=True)
    for pay in due:
        pay.due_date = completed_on
        pay.save(update_fields=["due_date", "updated_at"])
    log_activity(by, "milestone.completed", m, project=m.project, label=m.name, on_time=m.on_time)
    if due:
        from apps.automation.engine import people

        accounts = people(["accounts"], {})
        notify(accounts, actor=by, kind=Notification.Kind.PAYMENT, link=_link(m.project, "finance"),
               title=f"Milestone done: bill {m.project.client.name}",
               body=f"{m.project.name} · {m.name}")
    return m


def reopen_milestone(m: Milestone, by) -> Milestone:
    require_manager(by, m.project)
    if m.status != M.COMPLETED:
        raise ValidationError("Only completed milestones can be reopened.")
    m.status, m.completed_on = M.IN_PROGRESS, None
    m.save(update_fields=["status", "completed_on", "updated_at"])
    log_activity(by, "milestone.reopened", m, project=m.project, label=m.name)
    return m


# ------------------------------------------------------------------ deliverables
@transaction.atomic
def submit_deliverable(d: Deliverable, by, note: str = "") -> Deliverable:
    require_manager(by, d.project)
    if d.status in (D.SUBMITTED, D.APPROVED):
        raise ValidationError(f"This deliverable is already {d.get_status_display().lower()}.")
    d.status, d.round, d.submitted_at, d.submitted_by = D.SUBMITTED, d.round + 1, timezone.now(), by
    d.decided_on, d.decided_by_name, d.decision_note = None, "", ""
    d.save()
    if d.milestone_id and d.milestone.status in (M.PLANNED, M.IN_PROGRESS) and d.milestone.requires_client_approval:
        Milestone.objects.filter(pk=d.milestone_id).update(status=M.AWAITING_APPROVAL, updated_at=timezone.now())
    log_activity(by, "deliverable.submitted", d, project=d.project, label=d.title, round=d.round, note=note)
    return d


@transaction.atomic
def record_decision(d: Deliverable, by, *, approved: bool, client_name: str, decided_on=None, note: str = "",
                    rating=None) -> Deliverable:
    require_manager(by, d.project)
    if d.status != D.SUBMITTED:
        raise ValidationError("Send the deliverable to the client before recording their decision.")
    if not client_name.strip():
        raise ValidationError({"client_name": "Who at the client decided?"})
    if not approved and not note.strip():
        raise ValidationError({"note": "Write down the changes the client asked for."})
    if rating is not None and rating not in (1, 2, 3, 4, 5):
        raise ValidationError({"rating": "Give a score from 1 to 5."})
    decided_on = decided_on or timezone.localdate()
    if decided_on > timezone.localdate():
        raise ValidationError({"decided_on": "The decision date can't be in the future."})
    d.status = D.APPROVED if approved else D.CHANGES_REQUESTED
    d.decided_on, d.decided_by_name, d.decision_note = decided_on, client_name.strip()[:120], note.strip()
    d.recorded_by, d.rating = by, rating
    d.save()
    if not approved and d.milestone_id and d.milestone.status == M.AWAITING_APPROVAL:
        Milestone.objects.filter(pk=d.milestone_id).update(status=M.IN_PROGRESS, updated_at=timezone.now())
    log_activity(by, "deliverable.approved" if approved else "deliverable.changes_requested", d, project=d.project,
                 label=d.title, client=d.decided_by_name)
    from apps.automation.engine import emit
    from apps.automation.models import Trigger

    emit(Trigger.DELIVERABLE_DECIDED, d, actor=by, project=d.project, assignee=d.project.manager,
         department=d.project.department, business_unit=d.project.business_unit, link=_link(d.project, "deliverables"))
    return d


# ------------------------------------------------------------------ issues (bugs)
def report_issue(project: Project, by, *, title: str, description: str = "", steps: str = "", severity="MAJOR",
                 source="QA", environment: str = "", assignee=None, task=None, milestone=None) -> Issue:
    require_member(by, project)
    if not title.strip():
        raise ValidationError({"title": "Give the bug a title."})
    if assignee is not None and not project.is_participant(assignee):
        raise ValidationError({"assignee_id": f"{assignee.full_name} isn't on this project."})
    if assignee is not None and assignee.pk != by.pk and not can_manage_project(by, project) and source != "QA":
        raise PermissionDenied("Only the project manager can assign bugs to other people.")
    if task is not None and task.project_id != project.pk or milestone is not None and milestone.project_id != project.pk:
        raise ValidationError("The task and milestone must belong to this project.")
    with transaction.atomic():
        issue = Issue.objects.create(project=project, title=title.strip()[:255], description=description, steps=steps,
                                     severity=severity, source=source, environment=environment[:80], reported_by=by,
                                     assignee=assignee or (task.assignee if task is not None else None), task=task,
                                     milestone=milestone)
    log_activity(by, "issue.reported", issue, project=project, label=issue.code, severity=severity)
    who = {issue.assignee} if issue.assignee_id else set()
    if severity == Issue.Severity.CRITICAL:
        who.add(project.manager)
    who.discard(by)
    if who:
        notify(who, actor=by, kind=Notification.Kind.TASK, link=_link(project, "bugs") + f"&issue={issue.pk}",
               title=f"{issue.get_severity_display()} bug {issue.code}", body=issue.title)
    return issue


ISSUE_FLOW = {
    "start": ({I.OPEN}, I.IN_PROGRESS),
    "fix": ({I.OPEN, I.IN_PROGRESS}, I.FIXED),
    "verify": ({I.FIXED}, I.CLOSED),
    "reopen": ({I.FIXED, I.CLOSED, I.WONT_FIX}, I.OPEN),
    "wont_fix": ({I.OPEN, I.IN_PROGRESS}, I.WONT_FIX),
}


@transaction.atomic
def move_issue(issue: Issue, by, action: str, note: str = "") -> Issue:
    if action not in ISSUE_FLOW:
        raise ValidationError({"action": "Unknown action."})
    sources, target = ISSUE_FLOW[action]
    if issue.status not in sources:
        raise ValidationError(f"A bug that is {issue.get_status_display().lower()} can't be moved that way.")
    project = issue.project
    manager = can_manage_project(by, project)
    mine = issue.assignee_id == by.pk
    if action in ("start", "fix") and not (manager or mine or (issue.assignee_id is None and is_member(by, project))):
        raise PermissionDenied("Only the assignee or the project manager can work on this bug.")
    if action == "verify":
        require_member(by, project)
        if issue.fixed_by_id == by.pk and not manager:
            raise PermissionDenied("Someone other than the person who fixed it must verify the fix.")
    if action == "reopen":
        require_member(by, project)
        if not note.strip():
            raise ValidationError({"note": "Say why the bug is reopened."})
    if action == "wont_fix":
        require_manager(by, project)
        if not note.strip():
            raise ValidationError({"note": "Say why it won't be fixed."})
    now = timezone.now()
    previous = issue.status
    issue.status = target
    if action in ("start", "fix") and issue.assignee_id is None:
        issue.assignee = by
    if action == "fix":
        issue.fixed_by, issue.fixed_at = by, now
    elif action in ("verify", "wont_fix"):
        issue.closed_by, issue.closed_at = by, now
    elif action == "reopen":
        issue.reopen_count += 1
        issue.closed_by = issue.closed_at = issue.fixed_by = issue.fixed_at = None
    issue.save()
    log_activity(by, f"issue.{action}", issue, project=project, label=issue.code, note=note.strip(),
                 **{"from": previous, "to": target})
    link = _link(project, "bugs") + f"&issue={issue.pk}"
    if action == "fix" and issue.reported_by_id and issue.reported_by_id != by.pk:
        notify(issue.reported_by, actor=by, kind=Notification.Kind.TASK, link=link,
               title=f"{issue.code} is fixed: please verify", body=issue.title)
    elif action == "reopen" and issue.assignee_id and issue.assignee_id != by.pk:
        notify(issue.assignee, actor=by, kind=Notification.Kind.TASK, link=link, title=f"{issue.code} was reopened",
               body=note.strip()[:300])
    return issue


# ------------------------------------------------------------------ QA
@transaction.atomic
def record_qa(task: Task, by, *, passed: bool, note: str = "", raise_bug: bool = False,
              severity: str = "MAJOR") -> Task:
    project = task.project
    require_member(by, project)
    if task.assignee_id == by.pk and not can_manage_project(by, project):
        raise PermissionDenied("Someone other than the assignee must test this task.")
    if task.status not in (Task.Status.IN_PROGRESS, Task.Status.IN_REVIEW, Task.Status.DONE,
                           Task.Status.CHANGES_REQUESTED):
        raise ValidationError("Only work that has been started can be tested.")
    if not passed and not note.strip():
        raise ValidationError({"note": "Describe what failed."})
    task.qa_status = "PASSED" if passed else "FAILED"
    task.qa_by, task.qa_at, task.qa_note = by, timezone.now(), note.strip()
    fields = ["qa_status", "qa_by", "qa_at", "qa_note", "updated_at"]
    if not passed and task.status in (Task.Status.IN_REVIEW, Task.Status.DONE):
        task.status, task.completed_at = Task.Status.CHANGES_REQUESTED, None
        fields += ["status", "completed_at"]
        Comment.objects.create(task=task, author=by, kind=Comment.Kind.REVIEW, body=f"QA failed: {note.strip()}")
    task.save(update_fields=fields)
    log_activity(by, "task.qa_passed" if passed else "task.qa_failed", task, project=project, label=task.code,
                 note=note.strip())
    if task.assignee_id and task.assignee_id != by.pk:
        notify(task.assignee, actor=by, kind=Notification.Kind.REVIEW,
               link=f"/projects/{project.pk}?task={task.pk}",
               title=f"QA {'passed' if passed else 'failed'} on {task.code}", body=note.strip()[:300] or task.title)
    if not passed and raise_bug:
        report_issue(project, by, title=f"{task.code}: {note.strip()[:200]}", description=note.strip(),
                     severity=severity, source="QA", task=task, milestone=task.milestone)
    return task


def qa_gate(task: Task) -> None:
    """Called by the task workflow before a task is marked done."""
    if task.project.qa_required and task.qa_status != "PASSED":
        raise ValidationError({"status": "This project needs a passed QA check before a task is done."})


# ------------------------------------------------------------------ health
def delivery_stats(project: Project) -> dict:
    today = timezone.localdate()
    ms = list(project.milestones.all())
    closed = [m for m in ms if m.status == M.COMPLETED]
    timed = [m for m in closed if m.on_time is not None]
    overdue = [m for m in ms if m.due_date and m.due_date < today and m.status not in (M.COMPLETED, M.CANCELLED)]
    issues = project.issues.all()
    ratings = [d.rating for d in project.deliverables.all() if d.rating]
    return {
        "milestones": {"total": len(ms), "completed": len(closed), "overdue": len(overdue),
                       "on_time_rate": round(100 * sum(1 for m in timed if m.on_time) / len(timed)) if timed else None},
        "issues": {"open": issues.filter(status__in=Issue.OPEN_STATUSES).count(),
                   "critical_open": issues.filter(status__in=Issue.OPEN_STATUSES,
                                                  severity=Issue.Severity.CRITICAL).count(),
                   "closed": issues.filter(status=I.CLOSED).count()},
        "deliverables": {"total": project.deliverables.count(),
                         "awaiting_client": project.deliverables.filter(status=D.SUBMITTED).count(),
                         "approved": project.deliverables.filter(status=D.APPROVED).count()},
        "client_rating": round(sum(ratings) / len(ratings), 1) if ratings else None,
    }


def health(project: Project, stats: dict | None = None) -> str:
    """GOOD / AT_RISK / OFF_TRACK from overdue milestones, critical bugs and the deadline."""
    if project.status not in Project.OPEN_STATUSES:
        return "CLOSED"
    s = stats or delivery_stats(project)
    today = timezone.localdate()
    late = project.due_date and project.due_date < today
    if late or s["milestones"]["overdue"] >= 2 or s["issues"]["critical_open"] >= 2:
        return "OFF_TRACK"
    if s["milestones"]["overdue"] or s["issues"]["critical_open"]:
        return "AT_RISK"
    return "GOOD"
