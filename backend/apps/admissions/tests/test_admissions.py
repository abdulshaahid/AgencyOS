"""Education consultancies: Study Abroad and India Education (SRS §2.2, Module 2 pipelines, §8 KPIs)."""

from datetime import timedelta

from django.utils import timezone

from apps.admissions.models import AdmissionApplication, Applicant
from apps.core.models import Notification
from apps.recruitment.tests.fixtures import Stage3Fixture


class EduFixture(Stage3Fixture):
    def student(self, by=None, **kw):
        body = {"name": kw.pop("name", "Meera Nair"), "phone": kw.pop("phone", "97460 10101"), **kw}
        return self.ok(self.as_(by or self.sa_counsellor).post("/api/admissions/students", body, format="json"), 201)

    def institution(self, by, **kw):
        body = {"name": kw.pop("name", "University of Leeds"), "country": kw.pop("country", "United Kingdom"), **kw}
        return self.ok(self.as_(by).post("/api/admissions/institutions", body, format="json"), 201)

    def program(self, by, inst, **kw):
        body = {"institution_id": inst["id"], "name": kw.pop("name", "MSc Data Science"), "level": "PG",
                "intakes": ["Sep 2027"], "tuition_fee": "31000", "currency": "GBP", **kw}
        return self.ok(self.as_(by).post("/api/admissions/programs", body, format="json"), 201)


class StudentTests(EduFixture):
    def test_register_and_separation(self):
        s = self.student(level_sought="PG", preferred_countries=["United Kingdom", "Ireland"])
        self.assertEqual(s["code"], "SAC-S-00001")
        self.assertEqual(s["destination"], "ABROAD")
        docs = self.docs(self.sa_counsellor, "admissions/students", s["id"])
        self.assertIn("Passport", [d["document_type"]["name"] for d in docs["results"]])
        india = self.student(self.ie_counsellor, name="Arjun P", phone="97460 20202")
        self.assertEqual(india["destination"], "INDIA")
        url = f"/api/admissions/students/{s['id']}"
        self.assertEqual(self.as_(self.ie_counsellor).get(url).status_code, 404)  # other consultancy
        self.assertEqual(self.as_(self.iec_head).get(url).status_code, 404)
        self.assertEqual(self.as_(self.sac_head).get(url).status_code, 200)
        self.assertEqual(self.as_(self.rec1).get("/api/admissions/students").status_code, 403)  # recruiters
        self.assertEqual(self.as_(self.sa_counsellor).get("/api/recruitment/candidates").status_code, 403)
        # academy counsellors (FyndAds Academy) get the admissions module at "own" scope but see nobody else's
        self.assertEqual(self.as_(self.counsellor).get("/api/admissions/students").json()["count"], 0)
        # counselling sessions count towards the KPI
        self.ok(self.as_(self.sa_counsellor).post(f"{url}/sessions", {
            "summary": "UK vs Ireland for data science", "mode": "VIDEO",
            "next_follow_up_on": str(timezone.localdate() + timedelta(days=3))}, format="json"), 201)
        self.assertEqual(self.as_(self.sa_counsellor).post(f"{url}/sessions", {"summary": ""}, format="json")
                         .status_code, 400)
        k = self.ok(self.as_(self.sac_head).get("/api/admissions/summary"))["kpis"]
        self.assertEqual(k["counselling_sessions"], 1)
        self.assertEqual(k["registrations"], 1)


class StudyAbroadFlowTests(EduFixture):
    def test_offer_fee_visa_confirmation_and_joining(self):
        inst = self.institution(self.sac_head)
        prog = self.program(self.sac_head, inst)
        other = self.program(self.sac_head, inst, name="MSc AI")
        s = self.student()
        c = self.as_(self.sa_counsellor)
        app = self.ok(c.post("/api/admissions/applications", {"applicant_id": s["id"], "program_id": prog["id"],
                                                              "intake": "Sep 2027"}, format="json"), 201)
        backup = self.ok(c.post("/api/admissions/applications", {"applicant_id": s["id"], "program_id": other["id"],
                                                                 "intake": "Sep 2027"}, format="json"), 201)
        self.assertEqual(Applicant.objects.get(pk=s["id"]).status, "APPLYING")
        url = f"/api/admissions/applications/{app['id']}/status"
        r = c.post(url, {"status": "SUBMITTED"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Passport", r.json()["errors"]["status"])
        self.collect_all(self.sa_counsellor, "admissions/students", s["id"])
        self.ok(c.post(url, {"status": "SUBMITTED", "reference": "LEEDS-1"}, format="json"))
        self.assertEqual(c.post(url, {"status": "CONDITIONAL_OFFER"}, format="json").status_code, 400)
        self.ok(c.post(url, {"status": "CONDITIONAL_OFFER", "offer_conditions": "Final transcript"}, format="json"))
        self.ok(c.post(url, {"status": "ACCEPTED"}, format="json"))
        self.assertEqual(c.post(url, {"status": "FEE_PAID"}, format="json").status_code, 400)
        self.ok(c.post(url, {"status": "FEE_PAID", "fee_amount": "5000", "fee_currency": "GBP"}, format="json"))
        r = c.post(url, {"status": "CONFIRMED"}, format="json")
        self.assertIn("visa", r.json()["errors"]["status"])
        visa = self.ok(c.post("/api/admissions/visas", {"applicant_id": s["id"], "country": "United Kingdom",
                                                       "visa_type": "STUDENT", "application_id": app["id"]},
                              format="json"), 201)
        vurl = f"/api/admissions/visas/{visa['id']}"
        self.ok(c.post(f"{vurl}/status", {"status": "SUBMITTED"}, format="json"))
        self.ok(c.post(f"{vurl}/status", {"status": "APPROVED",
                                          "valid_until": str(timezone.localdate() + timedelta(days=500))},
                       format="json"))
        done = self.ok(c.post(url, {"status": "CONFIRMED"}, format="json"))
        self.assertEqual(done["status"], "CONFIRMED")
        self.assertEqual(AdmissionApplication.objects.get(pk=backup["id"]).status, "WITHDRAWN")
        self.assertEqual(Applicant.objects.get(pk=s["id"]).status, "ADMITTED")
        self.assertTrue(Notification.objects.filter(recipient=self.sac_head, kind="ADMISSIONS",
                                                    title__startswith="Admission confirmed").exists())
        # joining abroad needs travel on the visa
        surl = f"/api/admissions/students/{s['id']}"
        self.assertEqual(c.post(f"{surl}/joined").status_code, 400)
        self.ok(c.post(f"{vurl}/travel", {"travel_date": str(timezone.localdate())}, format="json"))
        self.assertEqual(self.ok(c.post(f"{surl}/joined"))["status"], "ENROLLED")
        k = self.ok(self.as_(self.sac_head).get("/api/admissions/summary"))["kpis"]
        self.assertEqual((k["applications"], k["offers"], k["visas_approved"], k["confirmed_admissions"]), (1, 1, 1, 1))

    def test_india_admission_needs_no_visa_and_programmes_stay_in_their_division(self):
        inst = self.institution(self.iec_head, name="Christ University", country="India", city="Bengaluru")
        prog = self.program(self.iec_head, inst, name="BBA", level="UG", currency="INR", tuition_fee="300000")
        s = self.student(self.ie_counsellor, name="Arjun P", phone="97460 20202")
        c = self.as_(self.ie_counsellor)
        app = self.ok(c.post("/api/admissions/applications", {"applicant_id": s["id"], "program_id": prog["id"],
                                                              "intake": "Jun 2027"}, format="json"), 201)
        self.collect_all(self.ie_counsellor, "admissions/students", s["id"])
        url = f"/api/admissions/applications/{app['id']}/status"
        for body in ({"status": "SUBMITTED"}, {"status": "OFFER"}, {"status": "ACCEPTED"},
                     {"status": "FEE_PAID", "fee_amount": "50000"}, {"status": "CONFIRMED"}):
            self.ok(c.post(url, body, format="json"))
        # a study-abroad counsellor can't apply to an IEC programme
        sa = self.student()
        r = self.as_(self.sa_counsellor).post("/api/admissions/applications", {
            "applicant_id": sa["id"], "program_id": prog["id"], "intake": "Jun 2027"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.as_(self.ie_counsellor).post("/api/admissions/visas", {
            "applicant_id": s["id"], "country": "India"}, format="json").status_code, 400)


class ServiceFeeTests(EduFixture):
    def test_part_payments_receipts_and_visibility(self):
        s = self.student(self.ie_counsellor, name="Arjun P", phone="97460 20202")
        c = self.as_(self.ie_counsellor)
        fee = self.ok(c.post(f"/api/admissions/students/{s['id']}/fees", {
            "description": "Admission counselling package", "amount": "25000"}, format="json"), 201)
        pay = f"/api/admissions/fees/{fee['id']}/pay"
        part = self.ok(c.post(pay, {"amount": "10000", "mode": "UPI"}, format="json", HTTP_IDEMPOTENCY_KEY="a"))
        again = self.ok(c.post(pay, {"amount": "10000", "mode": "UPI"}, format="json", HTTP_IDEMPOTENCY_KEY="a"))
        self.assertEqual(part["status"], "PARTIAL")
        self.assertEqual(again["paid_amount"], "10000.00")  # replayed, not paid twice
        self.assertTrue(part["payments"][0]["receipt_number"].startswith("IEC/SF/"))
        self.assertEqual(c.post(pay, {"amount": "20000", "mode": "UPI"}, format="json").status_code, 400)
        self.assertEqual(self.ok(c.post(pay, {"mode": "CASH"}, format="json"))["status"], "PAID")
        k = self.ok(self.as_(self.iec_head).get("/api/admissions/summary"))["kpis"]
        self.assertEqual(float(k["fee_collections"]), 25000)
        # the COO sees the fee register but finance figures follow the field permission (COO: financial view)
        self.assertIn("amount", self.ok(self.as_(self.coo).get("/api/admissions/fees"))["results"][0])
        self.assertEqual(self.as_(self.coo).post(pay, {"mode": "CASH"}, format="json").status_code, 403)
