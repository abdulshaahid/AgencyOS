"""HR and payroll: statutory deductions, payroll runs to the ledger, payslip privacy, salary approvals, reviews,
separations with clearance, shifts (SRS Module 13, Part C.13)."""

from datetime import date, time, timedelta
from decimal import Decimal

from django.utils import timezone

from apps.accounts.models import User
from apps.attendance.models import AttendanceRecord, LeaveRequest
from apps.attendance.services import workday_start
from apps.core.models import FeatureFlag
from apps.core.numbering import financial_year
from apps.finance import ledger
from apps.finance.tests.test_finance import FinanceFixture
from apps.hr import payroll
from apps.hr.models import EmployeeProfile, PayrollRun, SalaryStructure, Shift
from apps.rbac.models import Role, UserRole

D = Decimal


def last_month() -> date:
    return (timezone.localdate().replace(day=1) - timedelta(days=1)).replace(day=1)


class HRFixture(FinanceFixture):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        for key in ("hr", "payroll"):
            FeatureFlag.objects.update_or_create(key=key, defaults={"name": key, "enabled": True})
        cls.hr = User.objects.create_user(email="hr@x.dev", password="x", first_name="Hema", department=cls.fin)
        UserRole.objects.create(user=cls.hr, role=Role.objects.get(code="hr_executive"))
        User.objects.update(joined_on=date(2024, 4, 1))

    def structure(self, user, basic, hra=0, special=0, **kw):
        c = self.as_(self.hr)
        s = self.ok(c.post(f"/api/hr/employees/{user.pk}/salary", {
            "effective_from": "2024-04-01", "basic": str(basic), "hra": str(hra), "special_allowance": str(special),
            "submit": True, **kw}, format="json"), 201)
        obj = SalaryStructure.objects.get(pk=s["id"])
        self.approve_all(obj.approval)
        obj.refresh_from_db()
        self.assertEqual(obj.status, "ACTIVE")
        return obj


class StatutoryTests(HRFixture):
    def test_new_regime_rebate_marginal_relief_and_slabs(self):
        self.assertEqual(payroll.annual_tax(D("1275000"))["total"], 0)  # 12L taxable: full 87A rebate
        self.assertEqual(payroll.annual_tax(D("1285000"))["total"], D("10400"))  # marginal relief + cess
        self.assertEqual(payroll.annual_tax(D("1500000"))["total"], D("97500"))
        self.assertEqual(payroll.annual_tax(D("600000"), "OLD", employee_pf=D("21600"))["total"],
                         D("18907"))  # 5,28,400 taxable: 12,500 + 5,680, no rebate; + 4% cess

    def test_pf_cap_esi_limit_and_professional_tax(self):
        self.assertEqual(payroll.pf(D("30000"), True), D("1800"))
        self.assertEqual(payroll.pf(D("10000"), True), D("1200"))
        self.assertEqual(payroll.pf(D("30000"), False), 0)
        self.assertEqual(payroll.esi(D("20000"), D("20000"), True), (D("150"), D("650")))
        self.assertEqual(payroll.esi(D("25000"), D("25000"), True), (0, 0))
        self.assertEqual(payroll.professional_tax("29", D("30000"), date(2026, 5, 1)), D("200"))
        self.assertEqual(payroll.professional_tax("29", D("30000"), date(2027, 2, 1)), D("300"))
        self.assertEqual(payroll.professional_tax("32", D("30000"), date(2026, 5, 1)), D("208"))
        self.assertEqual(payroll.professional_tax("32", D("1500"), date(2026, 5, 1)), 0)
        self.assertEqual(payroll.professional_tax("07", D("90000"), date(2026, 5, 1)), 0)


class PayrollRunTests(HRFixture):
    def setUp(self):
        self.s1 = self.structure(self.dev1, 30000, hra=12000, special=8000)  # gross 50,000
        self.s2 = self.structure(self.dev2, 10000, hra=4000, special=4000)  # gross 18,000: ESI applies
        m = last_month()
        first_weekday = next(m + timedelta(days=i) for i in range(7) if (m + timedelta(days=i)).weekday() == 0)
        LeaveRequest.objects.create(user=self.dev2, leave_type="UNPAID", start_date=first_weekday,
                                    end_date=first_weekday + timedelta(days=1), days=2, reason="x", status="APPROVED")
        AttendanceRecord.objects.create(user=self.dev2, date=first_weekday + timedelta(days=2), status="ABSENT")

    def prepare(self):
        r = self.ok(self.as_(self.hr).post("/api/payroll/runs", {"month": last_month().isoformat()[:7]},
                                           format="json"), 201)
        return r

    def test_full_cycle_posts_balanced_and_pays(self):
        r = self.prepare()
        slips = {p["person"]["id"]: p for p in self.ok(self.as_(self.hr).get(f"/api/payroll/runs/{r['id']}/payslips"))}
        a, b = slips[self.dev1.pk], slips[self.dev2.pk]
        self.assertEqual(D(a["gross"]), D("50000"))
        self.assertEqual(D(a["pf_employee"]), D("1800"))
        self.assertEqual(D(a["esi_employee"]), 0)
        self.assertEqual(D(b["lop_days"]), 3)
        dim = D(b["days_in_month"])
        self.assertEqual(D(b["gross"]), sum(payroll.rupee(v * (dim - 3) / dim) for v in (D(10000), D(4000), D(4000))))
        self.assertGreater(D(b["esi_employee"]), 0)
        self.assertEqual(D(a["net_pay"]), D(a["gross"]) - D(a["total_deductions"]))
        # employees don't see a draft payslip
        self.assertEqual(self.ok(self.as_(self.dev1).get("/api/payroll/payslips"))["count"], 0)

        self.ok(self.as_(self.hr).post(f"/api/payroll/runs/{r['id']}/submit"))
        run = PayrollRun.objects.get(pk=r["id"])
        self.approve_all(run.approval)
        run.refresh_from_db()
        self.assertEqual(run.status, "APPROVED")
        self.assertEqual(run.journal.status, "POSTED")
        self.assertEqual(self.bal("salary_payable"), run.net)
        self.assertEqual(self.bal("salary_expense"), run.gross)
        self.assertTrue(self.tb()["balanced"])

        bank = ledger.account("bank")
        self.ok(self.as_(self.finance_head).post(f"/api/payroll/runs/{run.pk}/pay", {"pay_from": bank.pk},
                                                 format="json"))
        self.assertEqual(self.bal("salary_payable"), 0)
        self.assertTrue(self.tb()["balanced"])

        mine = self.ok(self.as_(self.dev1).get("/api/payroll/payslips"))
        self.assertEqual([p["person"]["id"] for p in mine["results"]], [self.dev1.pk])
        pdf = self.as_(self.dev1).get(f"/api/payroll/payslips/{mine['results'][0]['id']}/pdf")
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        other = slips[self.dev2.pk]["id"]
        self.assertEqual(self.as_(self.dev1).get(f"/api/payroll/payslips/{other}").status_code, 404)
        f16 = self.ok(self.as_(self.dev1).get(f"/api/hr/employees/{self.dev1.pk}/form16",
                                              {"fy": financial_year(last_month())}))
        self.assertEqual(D(f16["gross_salary"]), D("50000"))

    def test_runs_are_company_wide_and_approved_runs_are_frozen(self):
        self.assertEqual(self.as_(self.ft_head).get("/api/payroll/runs").status_code, 403)
        self.assertEqual(self.as_(self.dev1).post("/api/payroll/runs", {"month": "2026-01"}).status_code, 403)
        r = self.prepare()
        self.ok(self.as_(self.hr).post(f"/api/payroll/runs/{r['id']}/submit"))
        self.assertEqual(self.as_(self.hr).post(f"/api/payroll/runs/{r['id']}/recompute").status_code, 400)
        # HR can't pay: that needs payroll approval and finance
        self.assertEqual(self.as_(self.hr).post(f"/api/payroll/runs/{r['id']}/pay").status_code, 403)

    def test_future_month_is_refused(self):
        nxt = (timezone.localdate().replace(day=28) + timedelta(days=5)).isoformat()[:7]
        self.assertEqual(self.as_(self.hr).post("/api/payroll/runs", {"month": nxt}).status_code, 400)


class ProfilePrivacyTests(HRFixture):
    def test_sensitive_fields_follow_field_permissions(self):
        c = self.as_(self.hr)
        self.ok(c.patch(f"/api/hr/employees/{self.exec1.pk}", {"pan": "abcde1234f", "bank_account": "001122334455",
                                                               "bank_ifsc": "sbin0001234", "uan": "100200300400"},
                        format="json"))
        p = EmployeeProfile.objects.get(user=self.exec1)
        self.assertEqual((p.pan, p.pan_last4, p.bank_account_last4), ("ABCDE1234F", "234F", "4455"))
        own = self.ok(self.as_(self.exec1).get(f"/api/hr/employees/{self.exec1.pk}"))
        self.assertEqual(own["pan_last4"], "234F")
        self.assertNotIn("pan", own)
        lead = self.ok(self.as_(self.tl).get(f"/api/hr/employees/{self.exec1.pk}"))  # team leader: team scope
        self.assertIsNone(lead["pan_last4"])
        self.assertIsNone(lead["bank_account_last4"])
        self.assertEqual(self.as_(self.tl).get(f"/api/hr/employees/{self.exec1.pk}/salary").status_code, 403)
        self.assertEqual(self.as_(self.tl).patch(f"/api/hr/employees/{self.exec1.pk}", {"gender": "x"},
                                                 format="json").status_code, 403)
        # another department's head doesn't see the person at all
        self.assertEqual(self.as_(self.ft_head).get(f"/api/hr/employees/{self.exec1.pk}").status_code, 404)
        self.assertEqual(self.as_(self.exec2).get(f"/api/hr/employees/{self.exec1.pk}").status_code, 404)
        self.assertEqual(c.patch(f"/api/hr/employees/{self.exec1.pk}", {"pan": "123"}, format="json").status_code, 400)

    def test_salary_needs_approval_and_people_cant_set_their_own(self):
        self.assertEqual(self.as_(self.hr).post(f"/api/hr/employees/{self.hr.pk}/salary",
                                                {"effective_from": "2024-04-01", "basic": "90000"}).status_code, 403)
        c = self.as_(self.hr)
        s = self.ok(c.post(f"/api/hr/employees/{self.exec1.pk}/salary",
                           {"effective_from": "2024-04-01", "basic": "20000", "submit": True}, format="json"), 201)
        self.assertEqual(s["status"], "PENDING")
        self.assertIsNone(self.ok(self.as_(self.exec1).get(f"/api/hr/employees/{self.exec1.pk}/salary"))["current"])
        self.assertEqual(c.patch(f"/api/hr/salaries/{s['id']}", {"basic": "1"}, format="json").status_code, 400)


class ReviewAndSeparationTests(HRFixture):
    def test_review_shared_then_acknowledged(self):
        c = self.as_(self.tl)
        r = self.ok(c.post("/api/hr/reviews", {"employee_id": self.exec1.pk, "period": "H1", "period_start": "2026-04-01",
                                              "period_end": "2026-09-30", "rating": 4, "strengths": "Closes fast"},
                           format="json"), 201)
        self.assertEqual(self.ok(self.as_(self.exec1).get("/api/hr/reviews"))["count"], 0)
        self.assertEqual(self.as_(self.exec2).post("/api/hr/reviews", {
            "employee_id": self.exec1.pk, "period": "H1", "period_start": "2026-04-01", "period_end": "2026-09-30",
            "rating": 3}, format="json").status_code, 404)
        self.ok(c.post(f"/api/hr/reviews/{r['id']}/share"))
        self.ok(self.as_(self.exec1).post(f"/api/hr/reviews/{r['id']}/acknowledge", {"comment": "Thanks"},
                                          format="json"))
        self.assertEqual(c.patch(f"/api/hr/reviews/{r['id']}", {"rating": 5}, format="json").status_code, 400)

    def test_resignation_clearance_and_exit(self):
        today = timezone.localdate()
        sep = self.ok(self.as_(self.exec1).post("/api/hr/separations", {"reason": "Moving cities",
                                                                       "last_working_day": today.isoformat()},
                                                format="json"), 201)
        self.assertEqual(self.as_(self.exec1).post(f"/api/hr/separations/{sep['id']}/accept").status_code, 403)
        hr = self.as_(self.hr)
        self.ok(hr.post(f"/api/hr/separations/{sep['id']}/accept"))
        self.assertEqual(EmployeeProfile.objects.get(user=self.exec1).status, "NOTICE")
        self.assertEqual(hr.post(f"/api/hr/separations/{sep['id']}/complete").status_code, 400)
        for item in sep["clearance"]:
            self.ok(hr.post(f"/api/hr/separations/{sep['id']}/clearance/{item['id']}", {"done": True}, format="json"))
        self.ok(hr.post(f"/api/hr/separations/{sep['id']}/complete", {"exit_interview": "Good"}, format="json"))
        self.assertFalse(User.objects.get(pk=self.exec1.pk).is_active)
        self.assertEqual(EmployeeProfile.objects.get(user=self.exec1).status, "SEPARATED")


class ShiftTests(HRFixture):
    def test_check_in_lateness_follows_the_shift(self):
        day = date(2026, 6, 1)
        night = Shift.objects.create(name="Evening", start_time=time(14, 0), end_time=time(22, 0), grace_minutes=15)
        EmployeeProfile.objects.update_or_create(user=self.dev1, defaults={"shift": night})
        self.assertEqual(timezone.localtime(workday_start(day, self.dev1)).time(), time(14, 15))
        self.assertEqual(timezone.localtime(workday_start(day, self.dev2)).time(), time(9, 30))
        self.assertEqual(self.as_(self.dev1).post("/api/hr/shifts", {"name": "x", "start_time": "09:00",
                                                                     "end_time": "18:00"}).status_code, 403)
