"""Payment links, webhook reconciliation and dunning (Part C.20, C.21)."""

import json
from datetime import timedelta
from decimal import Decimal

from django.core import mail
from django.core.cache import cache
from django.utils import timezone

from apps.academy.models import Academy, Course, Enrolment, FeeInstallment
from apps.finance import dunning, gateway
from apps.finance.models import GatewayEvent, Invoice, PaymentLink, Receipt, Reminder

from .test_finance import FinanceFixture

D = Decimal


class PaymentLinkTests(FinanceFixture):
    def setUp(self):
        super().setUp()
        cache.clear()  # public endpoints are throttled per IP; every test starts with a fresh allowance

    def link(self, inv_id, by=None):
        return self.ok(self.as_(by or self.finance_head).post("/api/finance/payment-links", {"invoice_id": inv_id},
                                                               format="json"), 201)

    def test_invoice_link_paid_online_is_reconciled_once(self):
        inv = self.invoice()
        link = self.link(inv["id"])
        self.assertEqual(link["provider"], "test")
        self.assertEqual(self.link(inv["id"])["id"], link["id"])  # reused while open
        token = PaymentLink.objects.get(pk=link["id"]).token
        page = self.client.get(f"/api/pay/{token}").json()
        self.assertEqual((D(page["amount"]), page["status"], page["test_mode"]), (D("118000"), "CREATED", True))
        self.assertNotIn("customer_email", page)
        paid = self.client.post(f"/api/pay/{token}/test-payment").json()
        self.assertEqual(paid["status"], "PAID")
        self.assertEqual(Invoice.objects.get(pk=inv["id"]).status, "PAID")
        r = Receipt.objects.get()
        self.assertEqual((r.mode, r.amount), ("ONLINE", D("118000")))
        self.assertTrue(r.gateway_payment_id.startswith("pay_test_"))
        self.assertEqual(self.bal("gateway"), D("118000"))
        self.assertTrue(self.tb()["balanced"])
        self.assertEqual(self.client.post(f"/api/pay/{token}/test-payment").status_code, 400)

    def test_webhook_needs_a_valid_signature_and_ignores_redelivery(self):
        inv = self.invoice()
        link = PaymentLink.objects.get(pk=self.link(inv["id"])["id"])
        body, sig, event_id = gateway.test_payment_payload(link)
        url = "/api/payments/razorpay/webhook"
        bad = self.client.post(url, body, content_type="application/json", HTTP_X_RAZORPAY_SIGNATURE="0" * 64)
        self.assertEqual(bad.status_code, 400)
        self.assertFalse(GatewayEvent.objects.exists())
        hdr = {"HTTP_X_RAZORPAY_SIGNATURE": sig, "HTTP_X_RAZORPAY_EVENT_ID": event_id}
        self.assertEqual(self.client.post(url, body, content_type="application/json", **hdr).json()["detail"],
                         "Reconciled.")
        again = self.client.post(url, body, content_type="application/json", **hdr)
        self.assertEqual((again.status_code, again.json()["detail"]), (200, "Already processed."))
        # a fresh event id for the same payment still can't book it twice
        other = self.client.post(url, body, content_type="application/json", HTTP_X_RAZORPAY_SIGNATURE=sig,
                                 HTTP_X_RAZORPAY_EVENT_ID="evt_other")
        self.assertEqual(other.json()["detail"], "Already reconciled.")
        self.assertEqual(Receipt.objects.count(), 1)

    def test_fee_instalment_link_records_the_fee_payment(self):
        academy = Academy.objects.create(business_unit=self.fadac, department=self.fad, name="FyndAds Academy",
                                         code="FAA")
        course = Course(academy=academy, code="DM", name="Digital marketing", fee=D("11800"), pass_percentage=50)
        course._place(academy)
        course.save()
        r = self.as_(self.counsellor).post("/api/academy/admissions", {"course_id": course.pk, "name": "Asha",
                                                                         "phone": "98470 55555"}, format="json")
        enr = Enrolment.objects.get(student_id=r.json()["id"])
        inst = enr.installments.first() or FeeInstallment.objects.create(
            enrolment=enr, number=1, due_date=timezone.localdate(), amount=D("11800"))
        link = self.ok(self.as_(self.counsellor).post("/api/finance/payment-links", {"installment_id": inst.pk},
                                                       format="json"), 201)
        self.assertEqual(self.as_(self.exec1).post("/api/finance/payment-links", {"installment_id": inst.pk},
                                                   format="json").status_code, 400)
        token = PaymentLink.objects.get(pk=link["id"]).token
        self.assertEqual(self.client.post(f"/api/pay/{token}/test-payment").json()["status"], "PAID")
        inst.refresh_from_db()
        self.assertEqual(inst.paid_amount, inst.amount)
        self.assertEqual(enr.payments.get().mode, "ONLINE")
        self.assertTrue(self.tb()["balanced"])

    def test_links_are_scoped_and_unknown_tokens_404(self):
        inv = self.invoice()
        self.link(inv["id"])
        self.assertEqual(self.as_(self.dev1).post("/api/finance/payment-links", {"invoice_id": inv["id"]},
                                                  format="json").status_code, 400)
        self.assertEqual(self.as_(self.dev1).get("/api/finance/payment-links").json()["count"], 0)
        self.assertEqual(self.as_(self.accounts).get("/api/finance/payment-links").json()["count"], 0)
        self.assertEqual(self.as_(self.finance_head).get("/api/finance/payment-links").json()["count"], 1)
        self.assertEqual(self.client.get("/api/pay/nope").status_code, 404)

    def test_cancel_and_expiry(self):
        inv = self.invoice()
        link = self.link(inv["id"])
        self.ok(self.as_(self.finance_head).post(f"/api/finance/payment-links/{link['id']}/cancel"))
        token = PaymentLink.objects.get(pk=link["id"]).token
        self.assertEqual(self.client.post(f"/api/pay/{token}/test-payment").status_code, 400)
        fresh = self.link(inv["id"])
        self.assertNotEqual(fresh["id"], link["id"])
        PaymentLink.objects.filter(pk=fresh["id"]).update(expires_at=timezone.now() - timedelta(minutes=1))
        tok = PaymentLink.objects.get(pk=fresh["id"]).token
        self.assertEqual(self.client.get(f"/api/pay/{tok}").json()["status"], "EXPIRED")


class DunningTests(FinanceFixture):
    def test_reminders_follow_the_schedule_once_and_escalate_late(self):
        today = timezone.localdate()
        inv = self.invoice(date=(today - timedelta(days=40)).isoformat(),
                           due_date=(today - timedelta(days=7)).isoformat(), bill_to_email="ap@bluepeak.example")
        mail.outbox.clear()
        self.assertEqual(dunning.run(today)["sent"], 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("7 days overdue", mail.outbox[0].body)
        self.assertIn("/pay/", mail.outbox[0].body)
        self.assertEqual(dunning.run(today)["sent"], 0)  # same step never twice
        self.assertEqual(dunning.run(today + timedelta(days=1))["sent"], 0)  # not a step day
        out = dunning.run(today + timedelta(days=8))  # 15 days overdue: escalate
        self.assertEqual((out["sent"], out["escalated"]), (1, 1))
        self.assertEqual(Reminder.objects.filter(invoice_id=inv["id"]).count(), 2)
        self.assertTrue(self.finance_head.notifications.filter(title__contains="overdue").exists())
        self.assertEqual(len(PaymentLink.objects.filter(invoice_id=inv["id"], status="CREATED")), 1)
        json.dumps(dunning.run(today + timedelta(days=60)))
