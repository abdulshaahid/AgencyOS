"""Stage 3 fixture: the four consultancies (Job, Abroad Jobs, Study Abroad, India Education) with their heads,
recruiters and counsellors, the recommended document checklists, and a few skills and categories."""

from apps.accounts.models import User
from apps.core.models import FeatureFlag
from apps.crm.tests.fixtures import PW, Stage1Fixture
from apps.documents.defaults import load_preset
from apps.orgs.models import Department, Team
from apps.rbac.models import Role, UserRole
from apps.recruitment.models import JobCategory, Skill


class Stage3Fixture(Stage1Fixture):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        for key in ("recruitment", "admissions"):
            FeatureFlag.objects.update_or_create(key=key, defaults={"name": key, "enabled": True})
        D = Department
        cls.fjc = D.objects.create(name="FyndBiz Job Consultancy", code="FJC", position=5)
        cls.faj = D.objects.create(name="FyndBiz Abroad Job Consultancy", code="FAJ", position=6)
        cls.sac = D.objects.create(name="Study Abroad Consultancy", code="SAC", position=7)
        cls.iec = D.objects.create(name="India Education Consultancy", code="IEC", position=8)

        def mk(name, roles=(), dept=None, manager=None, **anchor):
            u = User.objects.create_user(email=f"{name}@x.dev", password=PW, first_name=name.title(),
                                         department=dept, manager=manager)
            for code in roles:
                UserRole.objects.create(user=u, role=Role.objects.get(code=code), **anchor)
            return User.objects.get(pk=u.pk)

        cls.fjc_head = mk("fjchead", ["department_head"], dept=cls.fjc, department=cls.fjc)
        cls.faj_head = mk("fajhead", ["department_head"], dept=cls.faj, department=cls.faj)
        cls.sac_head = mk("sachead", ["department_head"], dept=cls.sac, department=cls.sac)
        cls.iec_head = mk("iechead", ["department_head"], dept=cls.iec, department=cls.iec)
        for d, h in ((cls.fjc, cls.fjc_head), (cls.faj, cls.faj_head), (cls.sac, cls.sac_head), (cls.iec, cls.iec_head)):
            D.objects.filter(pk=d.pk).update(head=h)
            d.refresh_from_db()
        cls.rec1 = mk("rec1", ["recruitment_executive"], dept=cls.fjc, manager=cls.fjc_head)
        cls.rec2 = mk("rec2", ["recruitment_executive"], dept=cls.fjc, manager=cls.fjc_head)
        cls.abroad_rec = mk("abroadrec", ["recruitment_executive"], dept=cls.faj, manager=cls.faj_head)
        cls.sa_counsellor = mk("sacounsellor", ["counsellor"], dept=cls.sac, manager=cls.sac_head)
        cls.ie_counsellor = mk("iecounsellor", ["counsellor"], dept=cls.iec, manager=cls.iec_head)
        cls.fjc_tl = mk("fjctl", ["team_leader"], dept=cls.fjc, manager=cls.fjc_head)
        cls.desk = Team.objects.create(department=cls.fjc, name="Domestic desk", lead=cls.fjc_tl)
        User.objects.filter(pk=cls.rec1.pk).update(team=cls.desk)
        cls.rec1.refresh_from_db()

        for preset, dept in (("domestic_jobs", cls.fjc), ("abroad_jobs", cls.faj), ("study_abroad", cls.sac),
                             ("india_education", cls.iec)):
            load_preset(dept, preset)
        cls.electrical = JobCategory.objects.create(name="Electrical")
        cls.it = JobCategory.objects.create(name="IT & software")
        cls.wiring = Skill.objects.create(name="Industrial wiring")
        cls.python = Skill.objects.create(name="Python")
        cls.django = Skill.objects.create(name="Django")

    # ------------------------------------------------------------------ helpers
    def ok(self, r, status=200):
        self.assertEqual(r.status_code, status, r.content[:600])
        return r.json()

    def candidate(self, by=None, **kw):
        by = by or self.rec1
        body = {"name": kw.pop("name", "Ravi Kumar"), "phone": kw.pop("phone", "98450 11111"), **kw}
        return self.ok(self.as_(by).post("/api/recruitment/candidates", body, format="json"), 201)

    def employer(self, by=None, **kw):
        body = {"name": kw.pop("name", "Voltline Industries"), "fee_basis": "PERCENT", "fee_value": "8.33", **kw}
        return self.ok(self.as_(by or self.fjc_head).post("/api/recruitment/employers", body, format="json"), 201)

    def docs(self, by, base, oid):
        return self.ok(self.as_(by).get(f"/api/{base}/{oid}/documents"))

    def collect_all(self, by, base, oid, *, number="P1234567", expires="2031-01-01"):
        """Receive and verify every required document."""
        c = self.as_(by)
        for d in self.docs(by, base, oid)["results"]:
            if not d["is_required"]:
                continue
            t = d["document_type"]
            body = {"received": True}
            if t["has_number"]:
                body["number"] = number
            if t["has_expiry"]:
                body["expires_on"] = expires
            self.ok(c.patch(f"/api/{base}/{oid}/documents/{d['id']}", body, format="json"))
            self.ok(c.post(f"/api/{base}/{oid}/documents/{d['id']}/verify"))
