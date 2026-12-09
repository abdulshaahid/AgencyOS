"""Reports (SRS Module 11) and the CEO/COO dashboards (§7.2, §7.3): every report runs and exports, reports are
scoped to the viewer, figures reconcile with the ledger and the records (criterion 17), dashboards consolidate
correctly (criterion 13) and directors only see widgets granted to them."""

from decimal import Decimal

from django.utils import timezone

from apps.accounts.models import User
from apps.core.models import FeatureFlag
from apps.crm.models import Contact, Lead
from apps.finance import ledger, reports as fin
from apps.finance.tests.test_finance import FinanceFixture
from apps.reports.models import ReportJob
from apps.reports.registry import REPORTS
from apps.rbac.models import Role, UserRole

D = Decimal


class ReportFixture(FinanceFixture):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        FeatureFlag.objects.update_or_create(key="kpi", defaults={"name": "kpi", "enabled": True})
        cls.ceo = User.objects.create_user(email="ceo@x.dev", password="x", first_name="Ceo")
        UserRole.objects.create(user=cls.ceo, role=Role.objects.get(code="ceo"))
        cls.director = User.objects.create_user(email="dir@x.dev", password="x", first_name="Dir")
        UserRole.objects.create(user=cls.director, role=Role.objects.get(code="director"))

    def setUp(self):
        inv = self.invoice()
        self.ok(self.as_(self.finance_head).post("/api/finance/receipts", {
            "date": timezone.localdate().isoformat(), "client_id": self.client_co.pk, "amount": "50000",
            "mode": "BANK", "allocations": [{"invoice_id": inv["id"], "amount": "50000"}]}, format="json"), 201)
        person = Contact.objects.create(name="Asha", department=self.fad)
        n = 0
        for dept, bu, pipe, owner in ((self.fad, self.agency, self.p_agency, self.exec1),
                                      (self.ft, self.ftit, self.p_it, self.ft_exec)):
            n += 1
            Lead.objects.create(code=f"R-{n}", name="Asha", contact=person, department=dept, business_unit=bu,
                                pipeline=pipe, stage=pipe.stages.first(), owner=owner, status="WON",
                                converted_at=timezone.now())


class ReportTests(ReportFixture):
    def test_every_report_runs_and_exports(self):
        c = self.as_(self.admin)
        cat = self.ok(c.get("/api/analytics/reports"))
        self.assertEqual({r["key"] for r in cat["results"]}, set(REPORTS))
        for key in REPORTS:
            r = self.ok(c.get(f"/api/analytics/reports/{key}", {"interval": "week"}))
            self.assertTrue(r["columns"], key)
        for fmt, magic in (("csv", b"\xef\xbb\xbf"), ("xlsx", b"PK"), ("pdf", b"%PDF")):
            resp = c.get("/api/analytics/reports/sales-conversion", {"export": fmt})
            self.assertEqual(resp.status_code, 200, fmt)
            self.assertTrue(resp.content.startswith(magic), fmt)

    def test_reports_are_scoped_to_the_viewer(self):
        self.assertEqual(self.ok(self.as_(self.exec1).get("/api/analytics/reports"))["results"], [])
        self.assertEqual(self.as_(self.exec1).get("/api/analytics/reports/sales-conversion").status_code, 403)
        rows = self.ok(self.as_(self.fad_head).get("/api/analytics/reports/sales-conversion"))["rows"]
        self.assertEqual({r["department"] for r in rows}, {self.fad.name})
        # department heads see their department's finances only
        self.assertEqual(self.as_(self.fad_head).get("/api/analytics/reports/profit-and-loss",
                                                     {"department": self.ft.pk}).status_code, 403)
        self.assertEqual(self.as_(self.fad_head).get("/api/analytics/reports/salary-pending").status_code, 403)
        self.assertEqual(self.as_(self.fad_head).get("/api/analytics/reports/sales-conversion",
                                                     {"export": "csv"}).status_code, 200)
        self.assertEqual(self.as_(self.tl).get("/api/analytics/reports/sales-conversion",
                                               {"export": "csv"}).status_code, 200)

    def test_reports_reconcile_with_the_ledger_and_records(self):
        c = self.as_(self.admin)
        today = timezone.localdate()
        start = today.replace(day=1)
        pl = self.ok(c.get("/api/analytics/reports/profit-and-loss"))
        ledger_pl = fin.profit_and_loss(start=start, end=today)
        self.assertEqual(pl["totals"]["net_profit"], ledger_pl["net_profit"])
        self.assertEqual(sum(D(r["amount"]) for r in pl["rows"] if r["section"] == "Income"),
                         D(ledger_pl["income"]["total"]))
        col = self.ok(c.get("/api/analytics/reports/collections"))
        self.assertEqual(D(col["totals"]["collected"]), D("50000"))
        pend = self.ok(c.get("/api/analytics/reports/pending-payments"))
        self.assertEqual(D(pend["totals"]["total"]), ledger.balance_of(ledger.account("ar")))
        conv = self.ok(c.get("/api/analytics/reports/sales-conversion"))
        self.assertEqual(sum(r["won"] for r in conv["rows"]), Lead.objects.filter(status="WON").count())

    def test_background_job_builds_a_download(self):
        c = self.as_(self.admin)
        with self.captureOnCommitCallbacks(execute=True):
            job = self.ok(c.post("/api/analytics/jobs", {"report": "profit-and-loss", "format": "xlsx",
                                                         "params": {"from": "2026-04-01"}}, format="json"), 201)
        j = ReportJob.objects.get(pk=job["id"])
        self.assertEqual(j.status, "DONE", j.error)
        resp = c.get(f"/api/analytics/jobs/{j.pk}/download")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self.as_(self.fad_head).get(f"/api/analytics/jobs/{j.pk}/download").status_code, 404)
        self.assertEqual(self.as_(self.exec1).post("/api/analytics/jobs", {"report": "attendance"},
                                                   format="json").status_code, 403)


class DashboardTests(ReportFixture):
    def test_ceo_dashboard_consolidates_correctly(self):
        d = self.ok(self.as_(self.ceo).get("/api/dashboards/company"))["widgets"]
        today = timezone.localdate()
        pl = fin.profit_and_loss(start=fin.fy_bounds(day=today)[0], end=today)
        self.assertEqual(d["revenue"]["year"], pl["income"]["total"])
        self.assertEqual(d["revenue"]["result_year"], pl["net_profit"])
        self.assertEqual(D(d["position"]["receivables"]), ledger.balance_of(ledger.account("ar")))
        # the same person enquiring with two divisions is one lead and one conversion for the company
        self.assertEqual((d["leads"]["new"], d["leads"]["won"], d["leads"]["raw_new"]), (1, 1, 2))
        self.assertEqual(sum(r["new"] for r in d["leads"]["by_department"]), 2)
        self.assertIn("approvals", d)

    def test_coo_dashboard_and_who_sees_what(self):
        d = self.ok(self.as_(self.coo).get("/api/dashboards/operations"))["widgets"]
        for key in ("attendance", "department_activity", "tasks", "follow_ups", "sales_progress", "service", "issues",
                    "productivity", "admissions", "recruitment", "projects"):
            self.assertIn(key, d)
        self.assertEqual(d["attendance"]["people"], User.objects.filter(is_active=True).count())
        self.assertEqual(self.as_(self.fad_head).get("/api/dashboards/company").status_code, 403)
        self.assertEqual(self.as_(self.director).get("/api/dashboards/company").status_code, 403)
        self.ok(self.as_(self.admin).put("/api/dashboards/grants", {"user_id": self.director.pk,
                                                                    "widgets": ["leads", "revenue"]}, format="json"))
        d = self.ok(self.as_(self.director).get("/api/dashboards/company"))["widgets"]
        self.assertEqual(set(d), {"leads", "revenue"})
        self.assertEqual(self.as_(self.director).get("/api/dashboards/operations").status_code, 403)
        self.assertEqual(self.as_(self.fad_head).put("/api/dashboards/grants", {"user_id": self.fad_head.pk,
                                                                                "widgets": ["leads"]},
                                                     format="json").status_code, 403)
