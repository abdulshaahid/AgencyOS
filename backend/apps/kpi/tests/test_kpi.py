"""KPI engine (SRS §8): the source catalogue, seeded division KPIs and formulas, lead de-duplication, the custom
KPI builder and its formula sandbox, scorecard scoping, targets against KPIs and manual KPIs."""

from datetime import date
from decimal import Decimal

from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.core.models import FeatureFlag
from apps.crm.models import Contact, Lead
from apps.crm.tests.fixtures import Stage1Fixture
from apps.kpi import engine
from apps.kpi.defaults import DIVISIONS, ensure_kpis
from apps.kpi.engine import Scope
from apps.kpi.models import KPIDefinition
from apps.kpi.sources import SOURCES
from apps.orgs.models import Department

D = Decimal


class KPIFixture(Stage1Fixture):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        FeatureFlag.objects.update_or_create(key="kpi", defaults={"name": "kpi", "enabled": True})
        for code in ("FJC", "FAJ", "SAC", "IEC"):
            Department.objects.create(name=code, code=code)
        ensure_kpis()

    def ok(self, r, status=200):
        self.assertEqual(r.status_code, status, r.content[:600])
        return r.json()

    def mklead(self, name, contact=None, dept=None, bu=None, **kw):
        pipe = {self.agency: self.p_agency, self.ftit: self.p_it, self.fadac: self.p_fadac}[bu or self.agency]
        n = Lead.all_objects.count() + 1
        return Lead.objects.create(code=f"T-{n}", name=name, contact=contact, department=dept or pipe.department, business_unit=bu
                                   or self.agency, pipeline=pipe, stage=pipe.stages.first(), **kw)

    def month(self):
        s = timezone.localdate().replace(day=1)
        return engine.bounds("MONTH", s)


class EngineTests(KPIFixture):
    def test_every_source_and_scope_path_queries(self):
        s, e = self.month()
        for src in SOURCES.values():
            for date_field in src.dates:
                k = KPIDefinition(key="t", kind="METRIC", source=src.key, aggregation="count", date_field=date_field)
                for level in src.scope:
                    engine.value(k, s, e, Scope(**{f"{level}_id": 1}))
            for f in src.flags:
                engine.value(KPIDefinition(key="t", source=src.key, flags=[f], date_field=""), s, e, None)

    def test_seeded_lists_cover_every_division_and_evaluate(self):
        for dept_code, _bu, prefix, items in DIVISIONS:
            self.assertEqual(KPIDefinition.objects.filter(key__startswith=f"{prefix}_").count(), len(items), prefix)
        s, e = self.month()
        for k in KPIDefinition.objects.all():
            engine.value(k, s, e, None)
            engine.value(k, s, e, Scope(department_id=self.fad.pk))
        for key in ("lead_conversion_rate", "follow_up_completion", "collection_efficiency", "task_completion"):
            self.assertTrue(KPIDefinition.objects.filter(key=key, kind="FORMULA").exists())

    def test_a_person_enquiring_with_two_divisions_is_one_company_lead(self):
        c = Contact.objects.create(name="Asha", phone="+919800000001", department=self.fad)
        self.mklead("Asha", c, self.fad, self.agency, owner=self.exec1)
        self.mklead("Asha", c, self.ft, self.ftit, owner=self.ft_exec)
        self.mklead("No contact", None, self.ft, self.ftit)
        k = KPIDefinition.objects.get(key="leads_new")
        s, e = self.month()
        self.assertEqual(engine.value(k, s, e, None), 2)
        self.assertEqual(engine.value(k, s, e, Scope(department_id=self.fad.pk)), 1)
        self.assertEqual(engine.value(k, s, e, Scope(department_id=self.ft.pk)), 2)
        self.assertEqual(engine.value(k, s, e, Scope(user_id=self.exec1.pk)), 1)

    def test_formulas_are_sandboxed_and_zero_division_is_no_value(self):
        self.assertEqual(engine.evaluate_formula("a / b * 100", {"a": D(3), "b": D(4)}), D("75.00"))
        self.assertIsNone(engine.evaluate_formula("a / b", {"a": D(3), "b": D(0)}))
        self.assertIsNone(engine.evaluate_formula("a + 1", {"a": None}))
        for bad in ("__import__('os')", "a.b", "a ** 2", "[1]", "'x'", "a if b else c", "f(a)"):
            with self.assertRaises(ValidationError, msg=bad):
                engine.formula_names(bad)

    def test_conversion_rate(self):
        c1 = Contact.objects.create(name="A", department=self.fad)
        c2 = Contact.objects.create(name="B", department=self.fad)
        self.mklead("A", c1, status="WON", converted_at=timezone.now())
        self.mklead("B", c2, status="QUALIFIED")
        s, e = self.month()
        self.assertEqual(engine.value(KPIDefinition.objects.get(key="lead_conversion_rate"), s, e, None), D("50.00"))

    def test_rates_compare_the_same_group_and_stay_within_100(self):
        from datetime import timedelta

        from apps.crm.models import Activity

        # Won this month but created long ago: counted as converted, not in this month's conversion rate.
        old = self.mklead("Old", Contact.objects.create(name="Old", department=self.fad), status="WON",
                          converted_at=timezone.now())
        Lead.all_objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=120))
        self.mklead("New", Contact.objects.create(name="New", department=self.fad), status="QUALIFIED")
        s, e = self.month()
        rate = engine.value(KPIDefinition.objects.get(key="lead_conversion_rate"), s, e, None)
        self.assertEqual(rate, D("0.00"))
        # Follow-ups: any scheduled activity; only those already due count, and completion is of those.
        now = timezone.now()
        lead = self.mklead("F", Contact.objects.create(name="F", department=self.fad))
        mk = lambda **kw: Activity.objects.create(lead=lead, department=lead.department, owner=self.exec1, subject="x", **kw)
        mk(kind="CALL", status="DONE", due_at=now - timedelta(minutes=5), completed_at=now)
        mk(kind="WHATSAPP", status="PLANNED", due_at=now - timedelta(minutes=1))
        mk(kind="CALL", status="PLANNED", due_at=now + timedelta(days=40))  # not due yet
        if s <= (now - timedelta(minutes=5)).date():
            v = engine.value(KPIDefinition.objects.get(key="follow_up_completion"), s, e, None)
            self.assertEqual(v, D("50.00"))


class ApiTests(KPIFixture):
    def test_scorecard_levels_follow_kpi_scope(self):
        self.assertEqual(self.as_(self.exec1).get("/api/kpi/scorecard", {"level": "company"}).status_code, 403)
        self.ok(self.as_(self.coo).get("/api/kpi/scorecard", {"level": "company"}))
        r = self.ok(self.as_(self.fad_head).get("/api/kpi/scorecard", {"level": "department", "id": self.fad.pk}))
        keys = {x["key"] for x in r["results"]}
        self.assertIn("agency_leads", keys)
        self.assertIn("fad_academy_registrations", keys)
        self.assertNotIn("fyndtech_leads", keys)
        self.assertEqual(self.as_(self.fad_head).get("/api/kpi/scorecard", {"level": "department",
                                                                             "id": self.ft.pk}).status_code, 403)
        mine = self.ok(self.as_(self.exec1).get("/api/kpi/scorecard"))
        self.assertEqual(mine["level"], "user")
        self.assertEqual({x["key"] for x in mine["results"]} >= {"agency_leads"}, True)
        self.ok(self.as_(self.tl).get("/api/kpi/scorecard", {"level": "user", "id": self.exec1.pk}))
        self.assertEqual(self.as_(self.exec2).get("/api/kpi/scorecard", {"level": "user",
                                                                          "id": self.exec1.pk}).status_code, 403)
        q = self.ok(self.as_(self.coo).get("/api/kpi/scorecard", {"level": "company", "period": "QUARTER"}))
        self.assertEqual(date.fromisoformat(q["start"]).month % 3, 1)

    def test_custom_kpi_builder(self):
        body = {"key": "agency_calls", "name": "Calls made", "department_id": self.fad.pk, "source": "activities",
                "aggregation": "count", "date_field": "completed_at", "filters": {"kind": "CALL"}, "flags": ["done"]}
        self.ok(self.as_(self.fad_head).post("/api/kpi/definitions", body, format="json"), 201)
        self.assertEqual(self.as_(self.fad_head).post("/api/kpi/definitions", {**body, "key": "x",
                                                                               "department_id": self.ft.pk},
                                                      format="json").status_code, 403)
        bad = self.as_(self.fad_head).post("/api/kpi/definitions", {**body, "key": "y", "filters": {"owner__password": "x"}},
                                           format="json")
        self.assertEqual(bad.status_code, 400)
        bad = self.as_(self.fad_head).post("/api/kpi/definitions", {**body, "key": "z", "aggregation": "sum",
                                                                    "field": "owner__hourly_cost"}, format="json")
        self.assertEqual(bad.status_code, 400)
        f = self.as_(self.fad_head).post("/api/kpi/definitions", {"key": "calls_per_lead", "name": "Calls per lead",
                                                                  "department_id": self.fad.pk, "kind": "FORMULA",
                                                                  "formula": "agency_calls / leads_new"}, format="json")
        self.ok(f, 201)
        self.assertEqual(self.as_(self.fad_head).post("/api/kpi/definitions", {
            "key": "w", "name": "w", "department_id": self.fad.pk, "kind": "FORMULA", "formula": "nope * 2"},
            format="json").status_code, 400)
        p = self.ok(self.as_(self.fad_head).post("/api/kpi/definitions/preview?level=department&id=%d" % self.fad.pk,
                                                 body, format="json"))
        self.assertEqual(p["value"], "0")
        sys_kpi = KPIDefinition.objects.get(key="leads_new")
        self.assertEqual(self.as_(self.fad_head).patch(f"/api/kpi/definitions/{sys_kpi.pk}", {"name": "x"},
                                                       format="json").status_code, 403)
        self.assertEqual(self.as_(self.admin).delete(f"/api/kpi/definitions/{sys_kpi.pk}").status_code, 400)

    def test_target_on_a_kpi_shows_achievement(self):
        k = KPIDefinition.objects.get(key="agency_leads")
        start = timezone.localdate().replace(day=1)
        t = self.ok(self.as_(self.fad_head).post("/api/targets", {
            "period": "MONTH", "period_start": start.isoformat(), "kpi_id": k.pk, "target_value": "4",
            "department_id": self.fad.pk, "business_unit_id": self.agency.pk, "is_baseline": True}, format="json"), 201)
        c = Contact.objects.create(name="Z", department=self.fad)
        self.mklead("Z", c)
        self.assertEqual(t["kpi"]["key"], "agency_leads")
        r = self.ok(self.as_(self.fad_head).get("/api/kpi/scorecard", {"level": "business_unit", "id": self.agency.pk}))
        row = next(x for x in r["results"] if x["key"] == "agency_leads")
        self.assertEqual((row["value"], row["target"], row["achievement"], row["is_baseline"]), ("1", "4.00", 25.0, True))
        self.assertEqual(self.as_(self.fad_head).post("/api/targets", {
            "period": "MONTH", "period_start": start.isoformat(), "target_value": "4",
            "department_id": self.fad.pk}, format="json").status_code, 400)  # neither metric nor KPI
        b = self.ok(self.as_(self.fad_head).get(f"/api/kpi/definitions/{k.pk}/baseline",
                                                {"level": "business_unit", "id": self.agency.pk}))
        self.assertEqual(b["suggested_monthly_target"], "1")

    def test_manual_kpi(self):
        k = self.ok(self.as_(self.admin).post("/api/kpi/definitions", {
            "key": "nps", "name": "Student NPS", "kind": "MANUAL", "unit": "RATING", "department_id": self.fad.pk},
            format="json"), 201)
        start = timezone.localdate().replace(day=1)
        self.ok(self.as_(self.fad_head).post("/api/kpi/entries", {"kpi_id": k["id"], "period_start": start.isoformat(),
                                                                  "department": self.fad.pk, "value": "8.5"},
                                             format="json"), 201)
        self.assertEqual(self.as_(self.exec1).post("/api/kpi/entries", {
            "kpi_id": k["id"], "period_start": start.isoformat(), "user": self.exec2.pk, "value": "9"},
            format="json").status_code, 403)
        s, e = self.month()
        self.assertEqual(engine.value(KPIDefinition.objects.get(key="nps"), s, e, Scope(department_id=self.fad.pk)),
                         D("8.5"))
