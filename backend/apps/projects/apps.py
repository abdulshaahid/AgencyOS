from django.apps import AppConfig
from django.db.models import Q


def _task_code_q(q: str) -> Q:
    key, _, num = q.partition("-")
    if num.isdigit():
        return Q(project__key__iexact=key, number=int(num))
    return Q(pk__in=[])


class ProjectsConfig(AppConfig):
    name = "apps.projects"

    def ready(self):
        from apps.approvals import engine as approvals
        from apps.approvals.models import Kind
        from apps.core import entities, search

        from . import billing
        from .models import Deliverable, Issue, Project, ProjectExpense, Task

        entities.register("projects.project", Project, label="Project", href="/projects/{id}")
        entities.register("projects.deliverable", Deliverable, label="Deliverable",
                          href="/projects/{project_id}?view=deliverables", department_field="project__department_id")
        entities.register("projects.issue", Issue, label="Bug", href="/projects/{project_id}?view=bugs&issue={id}",
                          department_field="project__department_id")
        entities.register("projects.expense", ProjectExpense, label="Project expense",
                          href="/projects/{project_id}?view=finance", department_field="project__department_id")
        approvals.register(Kind.EXPENSE, on_approved=billing.expense_approved, on_rejected=billing.expense_rejected,
                           model=ProjectExpense)
        entities.register("projects.task", Task, label="Task", href="/projects/{project_id}?task={id}",
                          department_field="project__department_id")
        search.register(search.Provider(
            type="project", label="Projects", model=Project, fields=("name",),
            extra_q=lambda q: Q(key__iexact=q), base=lambda qs: qs.select_related("client"),
            to_result=lambda p: {"title": p.name, "subtitle": p.client.name if p.client_id else "",
                                 "href": f"/projects/{p.pk}"},
        ))
        search.register(search.Provider(
            type="issue", label="Bugs", model=Issue, fields=("title",), features=("it-projects",),
            base=lambda qs: qs.select_related("project"),
            to_result=lambda i: {"title": i.title, "subtitle": f"{i.code} · {i.project.name}",
                                 "href": f"/projects/{i.project_id}?view=bugs&issue={i.pk}"},
        ))
        search.register(search.Provider(
            type="task", label="Tasks", model=Task, fields=("title",), limit=8, extra_q=_task_code_q,
            base=lambda qs: qs.select_related("project"),
            to_result=lambda t: {"title": t.title, "subtitle": f"{t.code} · {t.project.name}",
                                 "href": f"/projects/{t.project_id}?task={t.pk}"},
        ))
