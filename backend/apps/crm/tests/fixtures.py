"""A small FyndBiz organisation for Stage 1 tests (mirrors SRS §2 and §4.3).

    FyndAds Digital Marketing (FAD) ── FyndAds Agency (FADAG) · FyndAds Academy (FADAC)
    Fynd Tech (FT) ─────────────────── IT & Software Solutions (FTIT) · Fynd Tech Academy (FTAC)
    Central Sales & Marketing (CSM, central)
"""

from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core.models import FeatureFlag
from apps.crm.models import LeadSource, LostReason
from apps.crm.templates import BY_KEY, create_pipeline
from apps.orgs.models import BusinessUnit, Department, Team
from apps.rbac.models import Role, UserRole

PW = "Str0ng-pass!"


class Stage1Fixture(TestCase):
    @classmethod
    def setUpTestData(cls):
        for key in ("crm", "academy", "central-sales"):
            FeatureFlag.objects.update_or_create(key=key, defaults={"name": key, "enabled": True})
        D, B = Department, BusinessUnit
        cls.fad = D.objects.create(name="FyndAds Digital Marketing", code="FAD", position=1)
        cls.ft = D.objects.create(name="Fynd Tech", code="FT", position=2)
        cls.csm = D.objects.create(name="Central Sales & Marketing", code="CSM", kind=D.Kind.CENTRAL, position=3)
        cls.fin = D.objects.create(name="Finance & Accounts", code="FIN", kind=D.Kind.CENTRAL, position=4)
        cls.agency = B.objects.create(department=cls.fad, name="FyndAds Agency", code="FADAG")
        cls.fadac = B.objects.create(department=cls.fad, name="FyndAds Academy", code="FADAC", kind=B.Kind.ACADEMY)
        cls.ftit = B.objects.create(department=cls.ft, name="IT & Software Solutions", code="FTIT")
        cls.ftac = B.objects.create(department=cls.ft, name="Fynd Tech Academy", code="FTAC", kind=B.Kind.ACADEMY)

        def mk(name, roles=(), dept=None, bu=None, team=None, manager=None, **anchor):
            u = User.objects.create_user(email=f"{name}@x.dev", password=PW, first_name=name.title(),
                                         department=dept, business_unit=bu, team=team, manager=manager)
            for code in roles:
                UserRole.objects.create(user=u, role=Role.objects.get(code=code), **anchor)
            return u

        cls.admin = mk("admin", ["administrator"])
        cls.coo = mk("coo", ["coo"])
        cls.fad_head = mk("fadhead", ["department_head"], dept=cls.fad, department=cls.fad)
        cls.ft_head = mk("fthead", ["department_head"], dept=cls.ft, department=cls.ft)
        D.objects.filter(pk=cls.fad.pk).update(head=cls.fad_head)
        D.objects.filter(pk=cls.ft.pk).update(head=cls.ft_head)
        cls.fad.refresh_from_db()
        cls.ft.refresh_from_db()
        cls.ac_head = mk("achead", ["business_unit_head"], dept=cls.fad, bu=cls.fadac, manager=cls.fad_head,
                         business_unit=cls.fadac)
        B.objects.filter(pk=cls.fadac.pk).update(head=cls.ac_head)
        cls.tl = mk("tl", ["team_leader"], dept=cls.fad, bu=cls.agency, manager=cls.fad_head)
        cls.team = Team.objects.create(department=cls.fad, business_unit=cls.agency, name="Agency Sales", lead=cls.tl)
        cls.exec1 = mk("exec1", ["sales_executive"], dept=cls.fad, bu=cls.agency, team=cls.team, manager=cls.tl)
        cls.exec2 = mk("exec2", ["sales_executive"], dept=cls.fad, bu=cls.agency, team=cls.team, manager=cls.tl)
        cls.counsellor = mk("counsellor", ["counsellor"], dept=cls.fad, bu=cls.fadac, manager=cls.ac_head)
        cls.trainer = mk("trainer", ["trainer"], dept=cls.fad, bu=cls.fadac, manager=cls.ac_head)
        cls.ft_exec = mk("ftexec", ["sales_executive"], dept=cls.ft, bu=cls.ftit, manager=cls.ft_head)
        cls.ftac_counsellor = mk("ftcounsellor", ["counsellor"], dept=cls.ft, bu=cls.ftac, manager=cls.ft_head)
        cls.csm_head = mk("csmhead", ["central_sales_head"], dept=cls.csm, department=cls.csm)
        cls.csm_exec = mk("csmexec", ["sales_executive"], dept=cls.csm, manager=cls.csm_head)
        cls.finance_head = mk("finhead", ["finance_head"], dept=cls.fin)
        cls.accounts = mk("accounts", ["accounts_executive"], dept=cls.fin, manager=cls.finance_head)

        cls.p_agency = create_pipeline(BY_KEY["fyndads_agency"], cls.fad, cls.agency)
        cls.p_fadac = create_pipeline(BY_KEY["fyndads_academy"], cls.fad, cls.fadac)
        cls.p_it = create_pipeline(BY_KEY["fyndtech_it"], cls.ft, cls.ftit)
        cls.p_ftac = create_pipeline(BY_KEY["fyndtech_academy"], cls.ft, cls.ftac)
        cls.website = LeadSource.objects.get(name="Website enquiry")
        cls.price = LostReason.objects.get(name="Price too high")

    # ------------------------------------------------------------------ helpers
    def as_(self, user):
        c = APIClient()
        c.force_authenticate(User.objects.get(pk=user.pk))  # fresh: no cached access between requests
        return c

    def stage(self, pipeline, name):
        return pipeline.stages.get(name=name)

    def lead(self, by, **kw):
        """Create a lead through the API and return its JSON."""
        data = {"name": kw.pop("name", "Test Lead"), "phone": kw.pop("phone", "+91 98450 00001"),
                "department_id": kw.pop("department", self.fad).pk, **kw}
        if "business_unit" in data:
            data["business_unit_id"] = data.pop("business_unit").pk
        if "owner" in data:
            owner = data.pop("owner")
            data["owner_id"] = owner.pk if owner else None
        r = self.as_(by).post("/api/crm/leads", data, format="json")
        assert r.status_code == 201, r.content
        return r.json()

    @staticmethod
    def money(v):
        return Decimal(str(v))
