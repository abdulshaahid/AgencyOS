"""SRS acceptance criterion 5: Fynd Tech Academy records stay separate from Fynd Tech IT project records,
with the Fynd Tech department head seeing both. Criterion 11: IT projects and milestones are tracked."""

from decimal import Decimal

from apps.academy.models import Academy, Course
from apps.projects.models import Milestone
from apps.projects.tests.fixtures import ITFixture
from apps.sales.models import Quotation
from apps.support import services as support


class AcademyItSeparationTests(ITFixture):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.fta = Academy.objects.create(business_unit=cls.ftac, department=cls.ft, name="Fynd Tech Academy",
                                         code="FTA")
        c = Course(academy=cls.fta, code="PY", name="Python full stack", fee=Decimal("40000"), pass_percentage=50)
        c._place(cls.fta)
        c.save()
        cls.course = c
        cls.quote = Quotation.objects.create(number="FT-Q-T-1", title="Patient app", client=cls.client_co,
                                             department=cls.ft, business_unit=cls.ftit, owner=cls.pm,
                                             created_by=cls.pm)
        cls.ticket = support.create_ticket(cls.dev2, subject="Crash", project=cls.project)

    def ids(self, user, url):
        r = self.as_(user).get(url)
        if r.status_code != 200:
            return r.status_code
        body = r.json()
        return {row["id"] for row in (body["results"] if isinstance(body, dict) else body)}

    def test_academy_head_sees_no_it_project_records(self):
        u = self.ftac_head
        listed = self.ids(u, "/api/projects")
        self.assertTrue(listed == 403 or self.project.pk not in listed)
        self.assertEqual(self.as_(u).get(f"/api/projects/{self.project.pk}").status_code, 404)
        self.assertNotEqual(self.as_(u).get(f"/api/clients/{self.client_co.pk}").status_code, 200)
        self.assertEqual(self.as_(u).get(f"/api/sales/quotations/{self.quote.pk}").status_code, 404)
        self.assertEqual(self.as_(u).get(f"/api/support/tickets/{self.ticket.pk}").status_code, 404)
        # …while their own academy is in view
        self.assertIn(self.course.pk, self.ids(u, "/api/academy/courses"))

    def test_it_team_sees_no_academy_records(self):
        for u in (self.pm, self.dev1):
            r = self.as_(u).get("/api/academy/courses")
            self.assertTrue(r.status_code == 403 or self.course.pk not in self.ids(u, "/api/academy/courses"), u)
            self.assertIn(self.as_(u).get(f"/api/academy/courses/{self.course.pk}").status_code, (403, 404))

    def test_department_head_sees_both(self):
        u = self.ft_head
        self.assertIn(self.project.pk, self.ids(u, "/api/projects"))
        self.assertIn(self.course.pk, self.ids(u, "/api/academy/courses"))
        self.assertEqual(self.as_(u).get(f"/api/sales/quotations/{self.quote.pk}").status_code, 200)
        self.assertEqual(self.as_(u).get(f"/api/support/tickets/{self.ticket.pk}").status_code, 200)

    def test_it_projects_and_milestones_are_tracked(self):
        """Criterion 11: a milestone plan with progress and health on the project."""
        Milestone.objects.create(project=self.project, name="Beta", position=1, amount=Decimal("200000"))
        r = self.as_(self.pm).get(f"/api/milestones?project={self.project.pk}")
        self.assertEqual(r.status_code, 200, r.content)
        d = self.as_(self.pm).get(f"/api/projects/{self.project.pk}/delivery").json()
        self.assertIn("health", d)
        self.assertEqual(self.as_(self.pm).get(f"/api/projects/{self.project.pk}").json()["milestone_total"], 1)
