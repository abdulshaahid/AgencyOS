"""Academy (SRS Module 5–6): admissions from enquiries, fees, discounts and refunds through approval, batches,
attendance, assessment, certificates, and separation between academies and from the agency (criterion 4, 7–9)."""

from datetime import date, timedelta
from decimal import Decimal

from apps.academy.models import Academy, Batch, Course, Enrolment, FeeInstallment, Refund
from apps.approvals.models import ApprovalRequest
from apps.automation.engine import run_scheduled
from apps.core.models import Notification
from apps.crm.models import ContactRelationship, Lead
from apps.crm.tests.fixtures import Stage1Fixture


class AcademyFixture(Stage1Fixture):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.fa = Academy.objects.create(business_unit=cls.fadac, department=cls.fad, name="FyndAds Academy",
                                        code="FAA")
        cls.fta = Academy.objects.create(business_unit=cls.ftac, department=cls.ft, name="Fynd Tech Academy",
                                         code="FTA")

        def course(academy, code, fee):
            c = Course(academy=academy, code=code, name=f"Course {code}", fee=Decimal(fee), pass_percentage=50)
            c._place(academy)
            c.save()
            return c

        cls.dm = course(cls.fa, "DM", "30000")
        cls.py = course(cls.fta, "PY", "40000")
        start = date.today() - timedelta(days=7)
        cls.batch = Batch(academy=cls.fa, course=cls.dm, code="DM-01", trainer=cls.trainer, start_date=start,
                          end_date=start + timedelta(days=27), days=["mon", "wed", "fri"], capacity=2)
        cls.batch._place(cls.fa)
        cls.batch.save()

    def admit(self, by=None, phone="98470 00001", **kw):
        by = by or self.counsellor
        body = {"course_id": kw.pop("course", self.dm).pk, "name": kw.pop("name", "Student"), "phone": phone, **kw}
        r = self.as_(by).post("/api/academy/admissions", body, format="json")
        assert r.status_code == 201, r.content
        return Enrolment.objects.get(student_id=r.json()["id"], course_id=body["course_id"])


class AdmissionAndFeeTests(AcademyFixture):
    def test_enquiry_to_paid_admission_converts_the_lead(self):
        lead = self.lead(self.counsellor, business_unit=self.fadac, phone="98470 11111", name="Asha")
        self.assertEqual(Lead.objects.get(pk=lead["id"]).pipeline, self.p_fadac)
        enr = self.admit(lead_id=lead["id"], installment_count=3)
        self.assertEqual(enr.status, Enrolment.Status.PAYMENT_PENDING)
        self.assertEqual(enr.installments.count(), 3)
        self.assertEqual(sum(i.amount for i in enr.installments.all()), Decimal("30000"))
        r = self.as_(self.counsellor).post(f"/api/academy/enrolments/{enr.pk}/pay", {"amount": "10000", "mode": "UPI"},
                                           format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertRegex(r.json()["receipt_no"], r"^RCPT/FAA/\d{4}-\d{2}/00001$")
        enr.refresh_from_db()
        self.assertEqual(enr.status, Enrolment.Status.CONFIRMED)
        lead_row = Lead.objects.get(pk=lead["id"])
        self.assertEqual(lead_row.status, "WON")
        self.assertTrue(ContactRelationship.objects.filter(contact=lead_row.contact, business_unit=self.fadac,
                                                           kind="STUDENT").exists())
        self.assertTrue(Notification.objects.filter(recipient=self.ac_head, title__startswith="New admission").exists())

    def test_overpayment_and_future_dates_refused(self):
        enr = self.admit()
        c = self.as_(self.counsellor)
        self.assertEqual(c.post(f"/api/academy/enrolments/{enr.pk}/pay", {"amount": "30001"}, format="json")
                         .status_code, 400)
        future = (date.today() + timedelta(days=3)).isoformat()
        self.assertEqual(c.post(f"/api/academy/enrolments/{enr.pk}/pay", {"amount": "10", "paid_on": future},
                                format="json").status_code, 400)

    def test_counsellor_cannot_change_the_fee(self):
        r = self.as_(self.counsellor).post("/api/academy/admissions", {"course_id": self.dm.pk, "name": "X",
                                                                       "phone": "98470 22222", "fee": "100"},
                                           format="json")
        self.assertEqual(r.status_code, 403)

    def test_discount_needs_approval(self):
        enr = self.admit()
        r = self.as_(self.counsellor).post(f"/api/academy/enrolments/{enr.pk}/discount",
                                           {"amount": "3000", "reason": "Early bird"}, format="json")
        self.assertIn(r.status_code, (200, 201, 202), r.content)
        enr.refresh_from_db()
        self.assertEqual(enr.discount, 0)
        req = ApprovalRequest.objects.get(kind="DISCOUNT")
        self.assertEqual(set(req.pending_approvers.values_list("pk", flat=True)), {self.ac_head.pk})
        self.as_(self.ac_head).post(f"/api/approvals/requests/{req.pk}/approve", format="json")
        enr.refresh_from_db()
        self.assertEqual(enr.discount, Decimal("3000"))
        self.assertEqual(sum(i.amount for i in enr.installments.all()), Decimal("27000"))

    def test_refund_needs_head_and_finance_then_is_paid(self):
        enr = self.admit()
        self.as_(self.counsellor).post(f"/api/academy/enrolments/{enr.pk}/pay", {"amount": "5000"}, format="json")
        r = self.as_(self.counsellor).post(f"/api/academy/enrolments/{enr.pk}/refund",
                                           {"amount": "6000", "reason": "Moved city"}, format="json")
        self.assertEqual(r.status_code, 400)  # more than was paid
        self.as_(self.counsellor).post(f"/api/academy/enrolments/{enr.pk}/refund",
                                       {"amount": "5000", "reason": "Moved city"}, format="json")
        refund = Refund.objects.get(enrolment=enr)
        req = ApprovalRequest.objects.get(kind="REFUND")
        self.assertEqual(set(req.pending_approvers.values_list("pk", flat=True)), {self.fad_head.pk})
        self.as_(self.fad_head).post(f"/api/approvals/requests/{req.pk}/approve", format="json")
        self.assertEqual(set(ApprovalRequest.objects.get(pk=req.pk).pending_approvers.values_list("pk", flat=True)),
                         {self.finance_head.pk})
        self.assertEqual(self.as_(self.counsellor).post(f"/api/academy/enrolments/{enr.pk}/refunds/{refund.pk}/pay",
                                                        {"mode": "BANK"}, format="json").status_code, 400)
        self.as_(self.finance_head).post(f"/api/approvals/requests/{req.pk}/approve", format="json")
        refund.refresh_from_db()
        self.assertEqual(refund.status, Refund.Status.APPROVED)

    def test_fees_hidden_from_trainers(self):
        enr = self.admit()
        self.as_(self.ac_head).post(f"/api/academy/enrolments/{enr.pk}/allocate", {"batch_id": self.batch.pk},
                                    format="json")
        r = self.as_(self.trainer).get(f"/api/academy/enrolments/{enr.pk}")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertNotIn("fee", r.json())
        self.assertNotIn("balance", r.json())
        self.assertIn("fee", self.as_(self.counsellor).get(f"/api/academy/enrolments/{enr.pk}").json())

    def test_overdue_instalment_alerts_accounts(self):
        enr = self.admit(first_due=(date.today() - timedelta(days=40)).isoformat(), installment_count=2)
        run_scheduled()
        self.assertTrue(enr.installments.filter(status=FeeInstallment.Status.OVERDUE).exists())
        self.assertTrue(Notification.objects.filter(recipient=self.accounts, title__contains="overdue").exists())


class SeparationTests(AcademyFixture):
    """Criterion 4: FyndAds Academy data is separate from FyndAds Agency and from Fynd Tech Academy."""

    def test_academy_data_is_separated(self):
        enr = self.admit(phone="98470 33333")
        ft = self.admit(by=self.ftac_counsellor, course=self.py, phone="98470 44444")
        # The agency's people see no academy records.
        self.assertEqual(self.as_(self.exec1).get("/api/academy/students").status_code, 403)
        self.assertEqual(self.as_(self.tl).get(f"/api/academy/enrolments/{enr.pk}").status_code, 404)
        # Each academy's head sees only their own academy.
        ids = {s["id"] for s in self.as_(self.ac_head).get("/api/academy/students").json()["results"]}
        self.assertEqual(ids, {enr.student_id})
        self.assertEqual(self.as_(self.ac_head).get(f"/api/academy/enrolments/{ft.pk}").status_code, 404)
        self.assertEqual({a["id"] for a in self.as_(self.ac_head).get("/api/academy/academies").json()}, {self.fa.pk})
        # The department head sees FyndAds' academy, not Fynd Tech's.
        ids = {s["id"] for s in self.as_(self.fad_head).get("/api/academy/students").json()["results"]}
        self.assertEqual(ids, {enr.student_id})
        # Accounts sees fees across academies (read-only).
        self.assertEqual(self.as_(self.accounts).get(f"/api/academy/enrolments/{ft.pk}").status_code, 200)

    def test_counsellor_cannot_admit_to_another_academy(self):
        r = self.as_(self.counsellor).post("/api/academy/admissions", {"course_id": self.py.pk, "name": "X",
                                                                       "phone": "98470 55555"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_counsellors_see_only_their_students(self):
        mine = self.admit(phone="98470 66661")
        from apps.accounts.models import User
        from apps.rbac.models import Role, UserRole

        c2 = User.objects.create_user(email="c2@x.dev", password="Str0ng-pass!", department=self.fad,
                                      business_unit=self.fadac)
        UserRole.objects.create(user=c2, role=Role.objects.get(code="counsellor"))
        theirs = self.admit(by=c2, phone="98470 66662")
        ids = {s["id"] for s in self.as_(self.counsellor).get("/api/academy/students").json()["results"]}
        self.assertIn(mine.student_id, ids)
        self.assertNotIn(theirs.student_id, ids)


class TrainingTests(AcademyFixture):
    def test_timetable_attendance_results_and_certificate(self):
        enr = self.admit()
        self.as_(self.counsellor).post(f"/api/academy/enrolments/{enr.pk}/pay", {"amount": "30000"}, format="json")
        r = self.as_(self.ac_head).post(f"/api/academy/enrolments/{enr.pk}/allocate", {"batch_id": self.batch.pk},
                                        format="json")
        self.assertEqual(r.status_code, 200, r.content)
        r = self.as_(self.ac_head).post(f"/api/academy/batches/{self.batch.pk}/generate-sessions")
        self.assertEqual(r.status_code, 200, r.content)
        sessions = self.as_(self.trainer).get(f"/api/academy/batches/{self.batch.pk}/sessions").json()
        sessions = sessions["results"] if isinstance(sessions, dict) else sessions
        self.assertEqual(len(sessions), 12)  # 4 weeks × Mon/Wed/Fri
        s = sessions[0]
        r = self.as_(self.trainer).post(f"/api/academy/batches/{self.batch.pk}/sessions/{s['id']}/attendance",
                                        {"marks": {str(enr.pk): "PRESENT"}}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        r = self.as_(self.trainer).post(f"/api/academy/batches/{self.batch.pk}/assessments",
                                        {"title": "Final", "kind": "EXAM", "max_marks": "100", "weight": 1},
                                        format="json")
        self.assertEqual(r.status_code, 201, r.content)
        aid = r.json()["id"]
        r = self.as_(self.trainer).post(f"/api/academy/batches/{self.batch.pk}/assessments/{aid}/results",
                                        {"results": [{"enrolment_id": enr.pk, "marks": "72"}]}, format="json")
        self.assertIn(r.status_code, (200, 201), r.content)
        # Only the batch's trainer (or the academy's managers) take attendance.
        self.assertIn(self.as_(self.counsellor).post(
            f"/api/academy/batches/{self.batch.pk}/sessions/{s['id']}/attendance",
            {"marks": {str(enr.pk): "ABSENT"}}, format="json").status_code, (403, 404))
        r = self.as_(self.trainer).post(f"/api/academy/enrolments/{enr.pk}/complete")
        self.assertEqual(r.status_code, 200, r.content)
        r = self.as_(self.trainer).post(f"/api/academy/enrolments/{enr.pk}/certificate")
        self.assertEqual(r.status_code, 201, r.content)
        cert = r.json()
        self.assertEqual(cert["grade"], "First class")
        pdf = self.as_(self.counsellor).get(f"/api/academy/certificates/{cert['id']}/pdf")
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        ok = self.client.get(f"/api/public/certificates/{cert['verification_code']}")
        self.assertEqual(ok.status_code, 200)
        self.assertTrue(ok.json()["valid"])
        self.assertNotIn("phone", ok.json())
        self.assertEqual(self.client.get("/api/public/certificates/NOPE123456").status_code, 404)
        self.assertEqual(self.as_(self.tl).get(f"/api/academy/certificates/{cert['id']}/pdf").status_code, 404)

    def test_certificate_refused_with_balance_outstanding(self):
        enr = self.admit()
        self.as_(self.counsellor).post(f"/api/academy/enrolments/{enr.pk}/pay", {"amount": "1000"}, format="json")
        self.as_(self.counsellor).post(f"/api/academy/enrolments/{enr.pk}/complete")
        r = self.as_(self.counsellor).post(f"/api/academy/enrolments/{enr.pk}/certificate")
        self.assertEqual(r.status_code, 400)

    def test_batch_capacity(self):
        for i in range(2):
            e = self.admit(phone=f"98470 7777{i}")
            self.as_(self.ac_head).post(f"/api/academy/enrolments/{e.pk}/allocate", {"batch_id": self.batch.pk},
                                        format="json")
        e = self.admit(phone="98470 77779")
        r = self.as_(self.ac_head).post(f"/api/academy/enrolments/{e.pk}/allocate", {"batch_id": self.batch.pk},
                                        format="json")
        self.assertEqual(r.status_code, 400)

    def test_report_is_scoped(self):
        self.admit()
        self.assertEqual(self.as_(self.ac_head).get(f"/api/academy/academies/{self.fa.pk}/report").status_code, 200)
        self.assertEqual(self.as_(self.ac_head).get(f"/api/academy/academies/{self.fta.pk}/report").status_code, 404)


class StudentListTests(AcademyFixture):
    def test_re_enrolment_in_the_same_course_lists_each_enrolment_once(self):
        # A student who dropped a course and joined it again has two enrolments for one course; the list must
        # identify each enrolment, not just the course, or the UI renders duplicate keys.
        enr = self.admit()
        enr.status = Enrolment.Status.DROPPED
        enr.save()
        again = Enrolment.objects.get(pk=enr.pk)
        again.pk = None
        again.status = Enrolment.Status.PAYMENT_PENDING
        again.save()
        rows = self.as_(self.counsellor).get("/api/academy/students").json()["results"]
        courses = next(s for s in rows if s["id"] == enr.student_id)["courses"]
        self.assertEqual(len(courses), 2)
        self.assertEqual({c["id"] for c in courses}, {self.dm.pk})
        self.assertEqual({c["enrolment_id"] for c in courses}, {enr.pk, again.pk})
