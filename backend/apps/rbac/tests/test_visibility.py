"""Record-scoping and permission-leak tests (SRS §4.2–§4.4).

The organisation used here mirrors SRS §4.3:

    FyndAds Digital Marketing (department)
      ├─ FyndAds Agency   (business unit)  ── team "Agency Performance" led by tl_agency
      └─ FyndAds Academy  (business unit)
    IT & Software Solutions (department)
      └─ Fynd Tech Academy (business unit)
"""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.clients.models import Client
from apps.orgs.models import BusinessUnit, Department, Team
from apps.projects.models import Project
from apps.rbac.engine import access_for
from apps.rbac.models import RecordShare, Role, RolePermission, UserDepartmentAccess, UserRole
from apps.rbac.registry import BUSINESS_UNIT
from apps.timesheets.models import Timesheet, week_start_for

PW = "Str0ng-pass!"


def role(code):
    return Role.objects.get(code=code)


class OrgFixture(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.fyndads = Department.objects.create(name="FyndAds Digital Marketing", code="FAD")
        cls.it = Department.objects.create(name="IT & Software Solutions", code="ITS")
        cls.agency = BusinessUnit.objects.create(department=cls.fyndads, name="FyndAds Agency", code="FADAG")
        cls.academy = BusinessUnit.objects.create(department=cls.fyndads, name="FyndAds Academy", code="FADAC",
                                                  kind=BusinessUnit.Kind.ACADEMY)
        cls.fta = BusinessUnit.objects.create(department=cls.it, name="Fynd Tech Academy", code="FTA",
                                              kind=BusinessUnit.Kind.ACADEMY)

        def mk(name, roles=(), dept=None, bu=None, team=None, **anchors):
            u = User.objects.create_user(email=f"{name}@x.dev", password=PW, first_name=name, department=dept,
                                         business_unit=bu, team=team)
            for code in roles:
                UserRole.objects.create(user=u, role=role(code), **anchors)
            return u

        cls.admin = mk("admin", ["administrator"])
        cls.fad_head = mk("fadhead", ["department_head"], dept=cls.fyndads, department=cls.fyndads)
        cls.it_head = mk("ithead", ["department_head"], dept=cls.it, department=cls.it)
        cls.tl_agency = mk("tlagency", ["team_leader"], dept=cls.fyndads, bu=cls.agency)
        cls.team = Team.objects.create(department=cls.fyndads, business_unit=cls.agency, name="Agency Performance",
                                       lead=cls.tl_agency)
        cls.agency_emp = mk("agencyemp", ["employee"], dept=cls.fyndads, bu=cls.agency, team=cls.team)
        cls.academy_emp = mk("academyemp", ["employee"], dept=cls.fyndads, bu=cls.academy)
        cls.it_emp = mk("itemp", ["employee"], dept=cls.it, bu=cls.fta)

        # A custom business-unit manager role: clients and projects for one business unit only.
        cls.bu_role = Role.objects.create(code="bu_manager", name="BU manager", organisation=cls.admin.organisation)
        from apps.rbac.models import Permission

        for code in ("clients.view", "projects.view"):
            RolePermission.objects.create(role=cls.bu_role, permission=Permission.objects.get(code=code),
                                          scope=BUSINESS_UNIT)
        cls.bu_mgr = mk("bumgr", dept=cls.fyndads, bu=cls.agency)
        UserRole.objects.create(user=cls.bu_mgr, role=cls.bu_role, business_unit=cls.agency)

        def client(name, dept, bu):
            return Client.objects.create(name=name, department=dept, business_unit=bu)

        cls.c_agency = client("Agency client", cls.fyndads, cls.agency)
        cls.c_academy = client("Academy client", cls.fyndads, cls.academy)
        cls.c_it = client("IT client", cls.it, cls.fta)

        def project(key, c, dept, bu, manager=None):
            return Project.objects.create(name=f"{key} project", key=key, client=c, department=dept,
                                          business_unit=bu, manager=manager or cls.admin)

        cls.p_agency = project("AGY", cls.c_agency, cls.fyndads, cls.agency)
        cls.p_academy = project("ACA", cls.c_academy, cls.fyndads, cls.academy)
        cls.p_it = project("ITP", cls.c_it, cls.it, cls.fta)

    def as_(self, user):
        c = APIClient()
        c.force_authenticate(User.objects.get(pk=user.pk))  # fresh object: no cached access between requests
        return c

    def ids(self, resp):
        self.assertEqual(resp.status_code, 200, getattr(resp, "data", resp))
        rows = resp.data["results"] if isinstance(resp.data, dict) and "results" in resp.data else resp.data
        return {r["id"] for r in rows}


class DepartmentScopeTests(OrgFixture):
    """SRS §4.3: a department head sees every business unit of their department and nothing else."""

    def test_fyndads_head_sees_agency_and_academy(self):
        self.assertEqual(self.ids(self.as_(self.fad_head).get("/api/clients")), {self.c_agency.pk, self.c_academy.pk})
        self.assertEqual(self.ids(self.as_(self.fad_head).get("/api/projects")),
                         {self.p_agency.pk, self.p_academy.pk})

    def test_fyndads_head_cannot_open_it_records(self):
        c = self.as_(self.fad_head)
        self.assertEqual(c.get(f"/api/clients/{self.c_it.pk}").status_code, 404)
        self.assertEqual(c.get(f"/api/projects/{self.p_it.pk}").status_code, 404)
        self.assertEqual(c.patch(f"/api/projects/{self.p_it.pk}", {"name": "x"}, format="json").status_code, 404)

    def test_fynd_tech_head_sees_only_it(self):
        self.assertEqual(self.ids(self.as_(self.it_head).get("/api/clients")), {self.c_it.pk})
        self.assertEqual(self.ids(self.as_(self.it_head).get("/api/projects")), {self.p_it.pk})

    def test_admin_sees_everything(self):
        self.assertEqual(self.ids(self.as_(self.admin).get("/api/clients")),
                         {self.c_agency.pk, self.c_academy.pk, self.c_it.pk})


class BusinessUnitScopeTests(OrgFixture):
    def test_agency_manager_cannot_see_academy(self):
        c = self.as_(self.bu_mgr)
        self.assertEqual(self.ids(c.get("/api/clients")), {self.c_agency.pk})
        self.assertEqual(self.ids(c.get("/api/projects")), {self.p_agency.pk})
        self.assertEqual(c.get(f"/api/clients/{self.c_academy.pk}").status_code, 404)
        self.assertEqual(c.get(f"/api/projects/{self.p_academy.pk}").status_code, 404)

    def test_business_unit_scope_cannot_write(self):
        r = self.as_(self.bu_mgr).patch(f"/api/clients/{self.c_agency.pk}", {"name": "Renamed"}, format="json")
        self.assertIn(r.status_code, (403, 404))
        self.c_agency.refresh_from_db()
        self.assertEqual(self.c_agency.name, "Agency client")

    def test_employee_sees_no_clients_or_unassigned_projects(self):
        c = self.as_(self.agency_emp)
        self.assertEqual(c.get("/api/clients").status_code, 403)
        self.assertEqual(self.ids(c.get("/api/projects")), set())

    def test_search_does_not_leak_out_of_scope_records(self):
        res = self.as_(self.bu_mgr).get("/api/search", {"q": "client"}).data["results"]
        titles = {r["title"] for r in res if r["type"] == "client"}
        self.assertEqual(titles, {"Agency client"})


class TeamScopeTests(OrgFixture):
    def setUp(self):
        week = week_start_for(timezone.localdate()) - timedelta(days=7)
        self.ts_team = Timesheet.objects.create(user=self.agency_emp, week_start=week,
                                                status=Timesheet.Status.SUBMITTED)
        self.ts_other = Timesheet.objects.create(user=self.academy_emp, week_start=week,
                                                 status=Timesheet.Status.SUBMITTED)

    def test_team_leader_sees_only_their_team(self):
        acc = access_for(self.tl_agency)
        visible = set(acc.filter(Timesheet.objects.all(), "view").values_list("pk", flat=True))
        self.assertIn(self.ts_team.pk, visible)
        self.assertNotIn(self.ts_other.pk, visible)

    def test_team_leader_approval_queue(self):
        ids = self.ids(self.as_(self.tl_agency).get("/api/timesheets", {"scope": "approvals"}))
        self.assertIn(self.ts_team.pk, ids)
        self.assertNotIn(self.ts_other.pk, ids)

    def test_team_leader_cannot_approve_other_team(self):
        r = self.as_(self.tl_agency).post(f"/api/timesheets/{self.ts_other.pk}/approve", {}, format="json")
        self.assertIn(r.status_code, (403, 404))
        self.ts_other.refresh_from_db()
        self.assertEqual(self.ts_other.status, Timesheet.Status.SUBMITTED)

    def test_employee_sees_only_own_timesheet(self):
        acc = access_for(self.academy_emp)
        self.assertEqual(set(acc.filter(Timesheet.objects.all()).values_list("pk", flat=True)), {self.ts_other.pk})


class SharingTests(OrgFixture):
    def test_share_grants_view_then_expires(self):
        c = self.as_(self.it_emp)
        self.assertEqual(c.get(f"/api/projects/{self.p_agency.pk}").status_code, 404)
        r = self.as_(self.admin).post("/api/shares", {"entity": "projects.project", "object_id": self.p_agency.pk,
                                                      "user_id": self.it_emp.pk, "access": "READ"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.as_(self.it_emp).get(f"/api/projects/{self.p_agency.pk}").status_code, 200)
        # Read-only share does not allow edits
        patch = self.as_(self.it_emp).patch(f"/api/projects/{self.p_agency.pk}", {"name": "x"}, format="json")
        self.assertEqual(patch.status_code, 403)
        RecordShare.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.as_(self.it_emp).get(f"/api/projects/{self.p_agency.pk}").status_code, 404)

    def test_cannot_share_what_you_cannot_see(self):
        r = self.as_(self.it_emp).post("/api/shares", {"entity": "projects.project", "object_id": self.p_agency.pk,
                                                       "user_id": self.academy_emp.pk}, format="json")
        self.assertEqual(r.status_code, 404)

    def test_viewer_cannot_reshare(self):
        self.as_(self.admin).post("/api/shares", {"entity": "projects.project", "object_id": self.p_agency.pk,
                                                  "user_id": self.it_emp.pk}, format="json")
        r = self.as_(self.it_emp).post("/api/shares", {"entity": "projects.project", "object_id": self.p_agency.pk,
                                                       "user_id": self.academy_emp.pk}, format="json")
        self.assertEqual(r.status_code, 403)


class DepartmentAccessGrantTests(OrgFixture):
    def test_extra_department_access_and_expiry(self):
        c = self.as_(self.it_head)
        self.assertNotIn(self.c_agency.pk, self.ids(c.get("/api/clients")))
        grant = UserDepartmentAccess.objects.create(user=self.it_head, department=self.fyndads,
                                                    granted_by=self.admin)
        self.assertIn(self.c_agency.pk, self.ids(self.as_(self.it_head).get("/api/clients")))
        grant.expires_at = timezone.now() - timedelta(seconds=1)
        grant.save()
        self.assertNotIn(self.c_agency.pk, self.ids(self.as_(self.it_head).get("/api/clients")))

    def test_only_rbac_editors_grant_department_access(self):
        r = self.as_(self.fad_head).post(f"/api/users/{self.it_emp.pk}/department-access",
                                         {"department_id": self.fyndads.pk}, format="json")
        self.assertIn(r.status_code, (403, 404))


class FieldPermissionTests(OrgFixture):
    def test_hourly_cost_hidden_without_field_permission(self):
        User.objects.filter(pk=self.agency_emp.pk).update(hourly_cost=900)
        row = self.as_(self.tl_agency).get(f"/api/users/{self.agency_emp.pk}").data
        self.assertNotIn("hourly_cost", row)
        self.assertEqual(float(self.as_(self.admin).get(f"/api/users/{self.agency_emp.pk}").data["hourly_cost"]), 900)

    def test_field_is_not_writable_without_edit_permission(self):
        hr = User.objects.create_user(email="hr2@x.dev", password=PW, first_name="H")
        UserRole.objects.create(user=hr, role=role("hr_executive"))
        hr_role = role("hr_executive")
        from apps.rbac.models import FieldPermission

        FieldPermission.objects.filter(role=hr_role).update(can_edit=False)
        self.as_(hr).patch(f"/api/users/{self.agency_emp.pk}", {"hourly_cost": "1234"}, format="json")
        self.agency_emp.refresh_from_db()
        self.assertNotEqual(float(self.agency_emp.hourly_cost), 1234)


class EscalationGuardTests(OrgFixture):
    def setUp(self):
        self.hr = User.objects.create_user(email="hr@x.dev", password=PW, first_name="HR")
        UserRole.objects.create(user=self.hr, role=role("hr_executive"))

    def test_hr_cannot_grant_administrator(self):
        r = self.as_(self.hr).put(f"/api/users/{self.agency_emp.pk}/roles",
                                  {"assignments": [{"role_id": role("administrator").pk}]}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertFalse(self.agency_emp.role_assignments.filter(role__code="administrator").exists())

    def test_hr_can_grant_employee_roles(self):
        r = self.as_(self.hr).put(f"/api/users/{self.academy_emp.pk}/roles",
                                  {"assignments": [{"role_id": role("employee").pk},
                                                   {"role_id": role("trainer").pk}]}, format="json")
        self.assertEqual(r.status_code, 200, r.data)

    def test_cannot_edit_more_powerful_account(self):
        r = self.as_(self.hr).patch(f"/api/users/{self.admin.pk}", {"job_title": "Hacked"}, format="json")
        self.assertIn(r.status_code, (403, 404))

    def test_cannot_change_own_roles(self):
        r = self.as_(self.hr).put(f"/api/users/{self.hr.pk}/roles",
                                  {"assignments": [{"role_id": role("administrator").pk}]}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_role_editor_cannot_exceed_own_access(self):
        editor = User.objects.create_user(email="ed@x.dev", password=PW, first_name="Ed")
        custom = Role.objects.create(code="role_editor", name="Role editor", organisation=self.admin.organisation)
        from apps.rbac.models import Permission

        for code in ("rbac.view", "rbac.edit", "clients.view"):
            RolePermission.objects.create(role=custom, permission=Permission.objects.get(code=code),
                                          scope=BUSINESS_UNIT if code == "clients.view" else 5)
        UserRole.objects.create(user=editor, role=custom)
        target = Role.objects.create(code="target", name="Target", organisation=self.admin.organisation)
        c = self.as_(editor)
        ok = c.put(f"/api/roles/{target.pk}/grants", {"grants": {"clients.view": "business_unit"}}, format="json")
        self.assertEqual(ok.status_code, 200, ok.data)
        bad = c.put(f"/api/roles/{target.pk}/grants", {"grants": {"clients.view": "all"}}, format="json")
        self.assertEqual(bad.status_code, 403)
        bad2 = c.put(f"/api/roles/{target.pk}/grants", {"grants": {"settings.edit": "all"}}, format="json")
        self.assertEqual(bad2.status_code, 403)

    def test_non_rbac_user_cannot_edit_roles(self):
        r = self.as_(self.fad_head).put(f"/api/roles/{role('employee').pk}/grants",
                                        {"grants": {"clients.view": "all"}}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_role_change_is_audited(self):
        from apps.core.models import ActivityLog

        self.as_(self.hr).put(f"/api/users/{self.academy_emp.pk}/roles",
                              {"assignments": [{"role_id": role("trainer").pk}]}, format="json")
        self.assertTrue(ActivityLog.objects.filter(verb="user.roles_changed", target_id=self.academy_emp.pk).exists())


class LegacyRoleMappingTests(TestCase):
    def test_create_user_role_kwarg_maps_to_seeded_roles(self):
        u = User.objects.create_user(email="m@x.dev", password=PW, first_name="M", role="MANAGER")
        self.assertEqual(set(u.role_assignments.values_list("role__code", flat=True)),
                         {"team_leader", "project_manager"})

    def test_seeded_roles_exist(self):
        # 16 SRS §4.1 roles + Administrator + Business Unit Head (Stage 1, e.g. an academy head).
        self.assertEqual(Role.objects.filter(is_system=True).count(), 18)
        self.assertTrue(Role.objects.filter(code="business_unit_head").exists())
