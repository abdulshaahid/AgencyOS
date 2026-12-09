"""Sales commissions and referral partners (Part C.24): earned on collections, approved into the ledger, paid;
salespeople see only their own; idempotent accrual; partner fees on referred customers."""

from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from apps.academy.models import Academy, Course, Enrolment
from apps.commissions.models import Commission, CommissionPlan, Partner, Referral
from apps.crm.models import Contact
from apps.finance import ledger
from apps.finance.tests.test_finance import FinanceFixture

D = Decimal


class CommissionTests(FinanceFixture):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        today = timezone.localdate()
        cls.today = today
        CommissionPlan.objects.create(name="FyndTech IT", department=cls.ft, basis="INVOICES", rate=D("5"),
                                      effective_from=today - timedelta(days=90))
        CommissionPlan.objects.create(name="Company default", rate=D("1"), effective_from=today - timedelta(days=90))
        CommissionPlan.objects.create(name="Academy fees", department=cls.fad, business_unit=cls.fadac, basis="FEES",
                                      rate=D("10"), min_amount=D("1000"), effective_from=today - timedelta(days=90))
        cls.client_co.account_manager = cls.ft_exec
        cls.client_co.save()

    def receive(self, amount="118000", inv=None):
        inv = inv or self.invoice()
        return self.ok(self.as_(self.finance_head).post("/api/finance/receipts", {
            "client_id": self.client_co.pk, "amount": amount,
            "allocations": [{"invoice_id": inv["id"], "amount": amount}]}, format="json"), 201)

    def accrue(self, by=None):
        return self.ok(self.as_(by or self.finance_head).post("/api/commissions/accrue", {
            "from": (self.today - timedelta(days=30)).isoformat(), "to": self.today.isoformat()}, format="json"))

    def test_collection_earns_the_account_manager_under_the_most_specific_plan(self):
        self.receive()
        self.assertEqual(self.accrue()["staff"], 1)
        c = Commission.objects.get()
        self.assertEqual((c.user, c.plan.name, c.amount, c.status), (self.ft_exec, "FyndTech IT", D("5900.00"),
                                                                    "ACCRUED"))
        self.assertEqual(self.accrue()["staff"], 0)  # idempotent
        self.assertEqual(Commission.objects.count(), 1)

    def test_approve_books_expense_and_payable_then_pay_clears_it(self):
        self.receive()
        self.accrue()
        c = Commission.objects.get()
        fh = self.as_(self.finance_head)
        self.assertEqual(self.ok(fh.post("/api/commissions/approve", {"ids": [c.pk]}, format="json"))["approved"], 1)
        self.assertEqual(self.bal("sales_commission"), D("5900"))
        self.assertEqual(self.bal("commission_payable"), D("5900"))
        self.assertTrue(self.tb()["balanced"])
        bank = ledger.account("bank")
        self.assertEqual(self.ok(fh.post("/api/commissions/pay", {"ids": [c.pk], "pay_from_id": bank.pk},
                                         format="json"))["paid"], 1)
        self.assertEqual(self.bal("commission_payable"), 0)
        c.refresh_from_db()
        self.assertEqual(c.status, "PAID")
        self.assertTrue(self.tb()["balanced"])
        self.assertEqual(fh.post(f"/api/commissions/{c.pk}/cancel", {"reason": "x"}, format="json").status_code, 400)

    def test_cancelling_an_approved_commission_reverses_it(self):
        self.receive()
        self.accrue()
        c = Commission.objects.get()
        fh = self.as_(self.finance_head)
        fh.post("/api/commissions/approve", {"ids": [c.pk]}, format="json")
        self.ok(fh.post(f"/api/commissions/{c.pk}/cancel", {"reason": "Client disputed"}, format="json"))
        self.assertEqual(self.bal("sales_commission"), 0)
        self.assertTrue(self.tb()["balanced"])

    def test_salespeople_see_only_their_own_and_cannot_approve(self):
        self.receive()
        self.accrue()
        mine = self.as_(self.ft_exec).get("/api/commissions").json()
        self.assertEqual((mine["count"], D(mine["results"][0]["amount"])), (1, D("5900")))
        self.assertEqual(self.as_(self.exec1).get("/api/commissions").json()["count"], 0)
        c = Commission.objects.get()
        self.assertEqual(self.as_(self.ft_exec).post("/api/commissions/approve", {"ids": [c.pk]},
                                                     format="json").status_code, 403)
        self.assertEqual(self.as_(self.ft_exec).post("/api/commissions/accrue", {}, format="json").status_code, 403)
        self.assertEqual(self.as_(self.ft_exec).post("/api/commissions/plans", {"name": "Me", "rate": "50",
                                                                                "effective_from": "2026-01-01"},
                                                     format="json").status_code, 403)

    def test_cancelled_receipt_cancels_the_unapproved_commission(self):
        r = self.receive()
        self.accrue()
        self.ok(self.as_(self.finance_head).post(f"/api/finance/receipts/{r['id']}/cancel", {"reason": "Bounced"},
                                                 format="json"))
        self.assertEqual(self.accrue()["cancelled"], 1)
        self.assertEqual(Commission.objects.get().status, "CANCELLED")

    def test_referred_student_earns_partner_fee_and_counsellor_commission(self):
        academy = Academy.objects.create(business_unit=self.fadac, department=self.fad, name="FyndAds Academy",
                                         code="FAA")
        course = Course(academy=academy, code="DM", name="Digital marketing", fee=D("11800"), pass_percentage=50)
        course._place(academy)
        course.save()
        r = self.as_(self.counsellor).post("/api/academy/admissions", {"course_id": course.pk, "name": "Asha",
                                                                         "phone": "98470 55555"}, format="json")
        enr = Enrolment.objects.get(student_id=r.json()["id"])
        contact = enr.student.contact
        ca = self.as_(self.counsellor)
        partner = self.ok(ca.post("/api/commissions/partners", {"name": "Ravi (alumnus)", "kind": "ALUMNUS"},
                                  format="json"), 201)
        self.assertEqual(ca.patch(f"/api/commissions/partners/{partner['id']}", {"rate": "5"},
                                  format="json").status_code, 403)  # finance sets rates
        Partner.objects.filter(pk=partner["id"]).update(rate=D("5"))
        self.ok(ca.post("/api/commissions/referrals", {"partner": partner["id"], "contact": contact.pk},
                        format="json"), 201)
        self.assertEqual(ca.post("/api/commissions/referrals", {"partner": partner["id"], "contact": contact.pk},
                                 format="json").status_code, 400)
        other = Contact.objects.create(name="Not mine", department=self.ft, owner=self.ft_exec)
        self.assertEqual(ca.post("/api/commissions/referrals", {"partner": partner["id"], "contact": other.pk},
                                 format="json").status_code, 400)
        self.ok(ca.post(f"/api/academy/enrolments/{enr.pk}/pay", {"amount": "11800", "mode": "UPI"}, format="json"))
        self.assertEqual(self.accrue(), {"staff": 1, "partner": 1, "cancelled": 0})
        staff = Commission.objects.get(earner="STAFF")
        fee = Commission.objects.get(earner="PARTNER")
        self.assertEqual((staff.user, staff.amount), (self.counsellor, D("1180.00")))
        self.assertEqual((fee.partner_id, fee.amount, fee.contact), (partner["id"], D("590.00"), contact))
        self.ok(self.as_(self.finance_head).post("/api/commissions/approve", {"ids": [staff.pk, fee.pk]},
                                                 format="json"))
        self.assertEqual(self.bal("referral_payable"), D("590"))
        self.assertTrue(self.tb()["balanced"])
        ref = Referral.objects.get()
        self.assertEqual(ca.delete(f"/api/commissions/referrals/{ref.pk}").status_code, 403)
        self.assertEqual(self.as_(self.fad_head).delete(f"/api/commissions/referrals/{ref.pk}").status_code, 400)
