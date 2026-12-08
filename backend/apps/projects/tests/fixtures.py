"""Stage 2 fixture: a Fynd Tech IT project team, a Fynd Tech Academy head, a client and a live project."""

from datetime import date, timedelta
from decimal import Decimal

from apps.accounts.models import User
from apps.clients.models import Client
from apps.core.models import FeatureFlag
from apps.crm.tests.fixtures import PW, Stage1Fixture
from apps.orgs.models import BusinessUnit
from apps.projects.models import Project, Task
from apps.rbac.models import Role, UserRole


class ITFixture(Stage1Fixture):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        FeatureFlag.objects.update_or_create(key="it-projects", defaults={"name": "IT", "enabled": True})

        def mk(name, roles=(), dept=None, bu=None, manager=None, cost=0, **anchor):
            u = User.objects.create_user(email=f"{name}@x.dev", password=PW, first_name=name.title(),
                                         department=dept, business_unit=bu, manager=manager)
            if cost:
                User.objects.filter(pk=u.pk).update(hourly_cost=Decimal(cost))
            for code in roles:
                UserRole.objects.create(user=u, role=Role.objects.get(code=code), **anchor)
            return User.objects.get(pk=u.pk)

        cls.pm = mk("pm", ["project_manager"], dept=cls.ft, bu=cls.ftit, manager=cls.ft_head, cost=1200)
        cls.dev1 = mk("dev1", ["developer"], dept=cls.ft, bu=cls.ftit, manager=cls.pm, cost=800)
        cls.dev2 = mk("dev2", ["developer"], dept=cls.ft, bu=cls.ftit, manager=cls.pm, cost=600)
        cls.qa = mk("qa", ["developer"], dept=cls.ft, bu=cls.ftit, manager=cls.pm, cost=500)
        cls.outsider = mk("outsider", ["developer"], dept=cls.ft, bu=cls.ftit, manager=cls.pm)
        cls.ftac_head = mk("ftachead", ["business_unit_head"], dept=cls.ft, bu=cls.ftac, manager=cls.ft_head,
                           business_unit=cls.ftac)
        BusinessUnit.objects.filter(pk=cls.ftac.pk).update(head=cls.ftac_head)
        cls.ftac_trainer = mk("fttrainer", ["trainer"], dept=cls.ft, bu=cls.ftac, manager=cls.ftac_head)

        cls.client_co = Client.objects.create(name="Bluepeak Health", department=cls.ft, business_unit=cls.ftit,
                                              account_manager=cls.pm, contact_name="Omar")
        cls.project = Project.objects.create(
            name="Patient app", key="BPA", client=cls.client_co, department=cls.ft, business_unit=cls.ftit,
            manager=cls.pm, status=Project.Status.ACTIVE, qa_required=True, contract_value=Decimal("500000"),
            budget_hours=Decimal("100"), start_date=date.today() - timedelta(days=30),
            due_date=date.today() + timedelta(days=60))
        cls.project.members.set([cls.dev1, cls.dev2, cls.qa])
        fad_client = Client.objects.create(name="Greenleaf Foods", department=cls.fad, business_unit=cls.agency,
                                           account_manager=cls.fad_head)
        cls.fad_project = Project.objects.create(name="Brand refresh", key="GLB", client=fad_client,
                                                 department=cls.fad, business_unit=cls.agency, manager=cls.fad_head)

    def task(self, status="IN_PROGRESS", assignee=None, **kw):
        return Task.objects.create(project=self.project, title=kw.pop("title", "Build login"), status=status,
                                   assignee=assignee or self.dev1, reporter=self.pm, **kw)
