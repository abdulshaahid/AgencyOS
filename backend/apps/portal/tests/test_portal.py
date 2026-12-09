"""Self-service portal (Part C.22): separate login, invitation, lockout, and a customer sees only their own
invoices, fees, applications and documents (happy path, denial, leak)."""

import re
from datetime import timedelta
from decimal import Decimal

from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.models import FeatureFlag
from apps.crm.models import Contact
from apps.finance.models import PaymentLink
from apps.finance.tests.test_finance import FinanceFixture
from apps.portal.models import PortalAccount

D = Decimal
PW = "Sunrise-Harbour-42"


class PortalTests(FinanceFixture):
    def setUp(self):
        super().setUp()
        cache.clear()  # public endpoints are throttled per IP; every test starts with a fresh allowance

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        FeatureFlag.objects.update_or_create(key="client-portal", defaults={"name": "portal", "enabled": True})
        cls.person = Contact.objects.create(name="Asha Menon", email="asha@example.com", department=cls.fad,
                                            business_unit=cls.agency, owner=cls.exec1)
        cls.other = Contact.objects.create(name="Bala", email="bala@example.com", department=cls.fad,
                                           business_unit=cls.agency, owner=cls.exec2)

    def invite(self, by=None, **kw):
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            r = self.ok(self.as_(by or self.exec1).post("/api/portal-accounts",
                                                         {"contact_id": self.person.pk, **kw}, format="json"), 201)
        token = re.search(r"token=([\w-]+)", mail.outbox[-1].body).group(1)
        return r, token

    def session(self, token=None):
        token = token or self.invite()[1]
        out = self.ok(APIClient().post("/api/portal/auth/accept", {"token": token, "password": PW}, format="json"))
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Portal {out['token']}")
        return c

    def test_invite_accept_login_and_me(self):
        acc, token = self.invite()
        self.assertEqual((acc["status"], acc["email"]), ("INVITED", "asha@example.com"))
        self.assertEqual(APIClient().post("/api/portal/auth/accept", {"token": token, "password": "123"},
                                          format="json").status_code, 400)
        c = self.session(token)
        me = self.ok(c.get("/api/portal/me"))
        self.assertEqual(me["name"], "Asha Menon")
        self.assertEqual(APIClient().post("/api/portal/auth/accept", {"token": token, "password": PW},
                                          format="json").status_code, 400)  # one-time
        login = self.ok(APIClient().post("/api/portal/auth/login", {"email": "ASHA@example.com", "password": PW},
                                         format="json"))
        self.assertTrue(login["token"])

    def test_lockout_after_repeated_failures(self):
        self.session()
        anon = APIClient()
        for _ in range(5):
            self.assertEqual(anon.post("/api/portal/auth/login", {"email": "asha@example.com", "password": "x"},
                                       format="json").status_code, 400)
        r = anon.post("/api/portal/auth/login", {"email": "asha@example.com", "password": PW}, format="json")
        self.assertIn("Too many attempts", r.content.decode())
        PortalAccount.objects.update(locked_until=timezone.now() - timedelta(seconds=1))
        self.ok(anon.post("/api/portal/auth/login", {"email": "asha@example.com", "password": PW}, format="json"))

    def test_tokens_are_separate_from_staff_auth(self):
        c = self.session()
        self.assertIn(c.get("/api/finance/invoices").status_code, (401, 403))
        self.assertEqual(self.as_(self.admin).get("/api/portal/me").status_code, 403)
        self.assertEqual(c.post("/api/portal/auth/logout").status_code, 204)
        self.assertEqual(c.get("/api/portal/me").status_code, 401)
        bad = APIClient()
        bad.credentials(HTTP_AUTHORIZATION="Portal forged.token")
        self.assertEqual(bad.get("/api/portal/me").status_code, 401)

    def test_customer_sees_only_their_invoices_and_pays_online(self):
        mine = self.invoice(contact_id=self.person.pk, client_id=None)
        theirs = self.invoice(contact_id=self.other.pk, client_id=None)
        draft = self.invoice(contact_id=self.person.pk, client_id=None, issue=False)
        c = self.session()
        ids = [i["id"] for i in self.ok(c.get("/api/portal/invoices"))["results"]]
        self.assertEqual(ids, [mine["id"]])
        self.assertNotIn(draft["id"], ids)
        self.assertEqual(c.get(f"/api/portal/invoices/{theirs['id']}/pdf").status_code, 404)
        self.assertEqual(c.post(f"/api/portal/invoices/{theirs['id']}/pay").status_code, 404)
        self.assertEqual(c.get(f"/api/portal/invoices/{mine['id']}/pdf")["Content-Type"], "application/pdf")
        pay = self.ok(c.post(f"/api/portal/invoices/{mine['id']}/pay"))
        token = PaymentLink.objects.get(invoice_id=mine["id"]).token
        self.assertTrue(pay["url"].endswith(f"/pay/{token}"))
        self.assertEqual(APIClient().post(f"/api/pay/{token}/test-payment").json()["status"], "PAID")
        self.assertEqual(self.ok(c.get("/api/portal/invoices"))["results"][0]["status"], "PAID")

    def test_client_contact_also_sees_company_invoices(self):
        company = self.invoice()  # billed to client_co
        c = self.session(self.invite(by=self.admin, client_id=self.client_co.pk)[1])
        self.assertEqual([i["id"] for i in self.ok(c.get("/api/portal/invoices"))["results"]], [company["id"]])

    def test_staff_can_only_invite_people_they_manage(self):
        r = self.as_(self.exec1).post("/api/portal-accounts", {"contact_id": self.other.pk}, format="json")
        self.assertEqual(r.status_code, 403)
        r = self.as_(self.exec1).post("/api/portal-accounts", {"contact_id": self.person.pk,
                                                                "client_id": self.client_co.pk}, format="json")
        self.assertEqual(r.status_code, 400)
        self.invite()
        self.assertEqual(self.as_(self.exec2).get("/api/portal-accounts").json()["count"], 0)
        self.assertEqual(self.as_(self.exec1).get("/api/portal-accounts").json()["count"], 1)

    def test_disable_ends_sessions_and_flag_closes_the_portal(self):
        c = self.session()
        acc = PortalAccount.objects.get()
        self.ok(self.as_(self.exec1).post(f"/api/portal-accounts/{acc.pk}/disable"))
        self.assertEqual(c.get("/api/portal/me").status_code, 401)
        FeatureFlag.objects.filter(key="client-portal").update(enabled=False)
        self.assertEqual(APIClient().post("/api/portal/auth/login", {"email": "asha@example.com", "password": PW},
                                          format="json").status_code, 404)

    def test_documents_upload_marks_received_and_tells_the_owner(self):
        from apps.documents.models import DocumentType
        from apps.recruitment.models import Candidate, CandidateDocument

        cand = Candidate.objects.create(contact=self.person, code="CAN-1", department=self.fad,
                                        registered_on=timezone.localdate(),
                                        business_unit=self.agency, owner=self.exec1)
        passport = DocumentType.objects.get_or_create(code="passport-test", defaults={"name": "Passport"})[0]
        doc = CandidateDocument.objects.create(candidate=cand, document_type=passport)
        c = self.session()
        docs = self.ok(c.get("/api/portal/documents"))["results"]
        self.assertEqual([(d["id"], d["uploadable"]) for d in docs], [(doc.pk, True)])
        self.assertNotIn("number", docs[0])
        f = SimpleUploadedFile("passport.pdf", b"%PDF-1.4 test", content_type="application/pdf")
        self.ok(c.post(f"/api/portal/documents/candidate/{doc.pk}/upload", {"file": f}, format="multipart"), 201)
        doc.refresh_from_db()
        self.assertEqual(doc.status, "RECEIVED")
        self.assertTrue(self.exec1.notifications.filter(title__contains="uploaded Passport").exists())
        f2 = SimpleUploadedFile("again.pdf", b"%PDF-1.4 x", content_type="application/pdf")
        self.assertEqual(c.post(f"/api/portal/documents/candidate/{doc.pk}/upload", {"file": f2},
                                format="multipart").status_code, 400)
        self.assertEqual(c.post(f"/api/portal/documents/applicant/{doc.pk}/upload", {"file": f2},
                                format="multipart").status_code, 404)
