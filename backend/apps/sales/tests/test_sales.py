"""Quotations and contracts (SRS Module 7: quotation and contract details, advance payments)."""

from datetime import date, timedelta
from decimal import Decimal

from apps.approvals.models import ApprovalRequest
from apps.core.numbering import financial_year
from apps.crm.models import Activity
from apps.projects.models import Project, ProjectPayment
from apps.projects.tests.fixtures import ITFixture
from apps.sales.models import Contract, Quotation
from apps.sales.services import expire_quotations
from apps.support.models import SlaPolicy

LINES = [{"description": "Mobile app (iOS + Android)", "sac_code": "998314", "quantity": 1, "rate": "400000"},
         {"description": "Admin dashboard", "quantity": 2, "unit": "modules", "rate": "50000"}]
PLAN = [{"label": "Advance", "kind": "ADVANCE", "percent": 40}, {"label": "Beta", "kind": "MILESTONE", "percent": 40},
        {"label": "Go-live", "kind": "FINAL", "percent": 20}]


class QuotationFixture(ITFixture):
    def setUp(self):
        self.lead = self.lead(self.ft_exec, department=self.ft, business_unit=self.ftit, name="Omar Aziz",
                              company="Bluepeak Health", phone="+91 98950 00001")

    def quote(self, by=None, **kw):
        body = {"title": "Patient app build", "lead_id": self.lead["id"], "discount": "50000", "lines": LINES,
                "payment_plan": PLAN, **kw}
        r = self.as_(by or self.ft_exec).post("/api/sales/quotations", body, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()

    def approve(self, q):
        req = ApprovalRequest.objects.get(pk=Quotation.objects.get(pk=q["id"]).approval_id)
        while req.status == "PENDING":
            approver = req.pending_approvers.first()
            r = self.as_(approver).post(f"/api/approvals/requests/{req.pk}/approve", {}, format="json")
            self.assertEqual(r.status_code, 200, r.content)
            req.refresh_from_db()
        return req


class QuotationTests(QuotationFixture):
    def test_numbering_and_gst_totals(self):
        q = self.quote()
        self.assertEqual(q["number"], f"FT-Q-{financial_year()}-0001")
        self.assertEqual((q["subtotal"], q["taxable"], q["tax_amount"], q["total"]),
                         ("500000.00", "450000.00", "81000.00", "531000.00"))
        self.assertEqual(q["department"]["code"], "FT")  # placed with the lead
        self.assertEqual(self.quote()["number"], f"FT-Q-{financial_year()}-0002")

    def test_full_cycle_to_a_project_with_its_payment_schedule(self):
        q = self.quote()
        ex = self.as_(self.ft_exec)
        self.assertEqual(ex.post(f"/api/sales/quotations/{q['id']}/send").status_code, 400)  # not approved
        r = ex.post(f"/api/sales/quotations/{q['id']}/submit")
        self.assertEqual(r.json()["status"], "PENDING_APPROVAL")
        self.assertEqual(ex.patch(f"/api/sales/quotations/{q['id']}", {"title": "x"}, format="json").status_code, 400)
        self.approve(q)
        r = ex.post(f"/api/sales/quotations/{q['id']}/send")
        self.assertEqual(r.json()["status"], "SENT")
        self.assertEqual(r.json()["valid_until"], str(date.today() + timedelta(days=30)))
        self.assertTrue(Activity.objects.filter(lead_id=self.lead["id"], subject__startswith="Quotation").exists())
        r = ex.post(f"/api/sales/quotations/{q['id']}/decide", {"decision": "ACCEPTED"}, format="json")
        self.assertEqual(r.json()["status"], "ACCEPTED")
        # a sales executive can't create projects; the department head can
        self.assertEqual(ex.post(f"/api/sales/quotations/{q['id']}/start-project", {"key": "BPX"}).status_code, 403)
        r = self.as_(self.ft_head).post(f"/api/sales/quotations/{q['id']}/start-project",
                                        {"key": "BPX", "name": "Bluepeak app v2", "manager_id": self.pm.pk},
                                        format="json")
        self.assertEqual(r.status_code, 201, r.content)
        p = Project.objects.get(pk=r.json()["project_id"])
        self.assertEqual((p.contract_value, p.manager, p.department, p.business_unit),
                         (Decimal("450000.00"), self.pm, self.ft, self.ftit))
        self.assertEqual(p.client.name, "Bluepeak Health")  # matched, not duplicated
        pays = list(p.payments.order_by("position").values_list("kind", "amount", "due_date"))
        self.assertEqual(pays, [("ADVANCE", Decimal("180000.00"), date.today()), ("MILESTONE", Decimal("180000.00"), None),
                                ("FINAL", Decimal("90000.00"), None)])
        self.assertEqual(self.as_(self.ft_head).post(f"/api/sales/quotations/{q['id']}/start-project",
                                                     {"key": "BPY"}).status_code, 400)  # only once

    def test_rejection_and_withdrawal_return_to_draft(self):
        q = self.quote()
        self.as_(self.ft_exec).post(f"/api/sales/quotations/{q['id']}/submit")
        req = ApprovalRequest.objects.get(pk=Quotation.objects.get(pk=q["id"]).approval_id)
        self.as_(req.pending_approvers.first()).post(f"/api/approvals/requests/{req.pk}/reject",
                                                     {"comment": "Discount too deep"}, format="json")
        q2 = Quotation.objects.get(pk=q["id"])
        self.assertEqual((q2.status, q2.decision_note), ("DRAFT", "Discount too deep"))
        self.as_(self.ft_exec).post(f"/api/sales/quotations/{q['id']}/submit")
        req = ApprovalRequest.objects.get(pk=Quotation.objects.get(pk=q["id"]).approval_id)
        r = self.as_(self.ft_exec).post(f"/api/approvals/requests/{req.pk}/cancel", {}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(Quotation.objects.get(pk=q["id"]).status, "DRAFT")

    def test_validation_revision_and_expiry(self):
        r = self.as_(self.ft_exec).post("/api/sales/quotations", {
            "title": "x", "lead_id": self.lead["id"], "payment_plan": [{"label": "All", "percent": 90}]}, format="json")
        self.assertEqual(r.status_code, 400)  # plan must total 100%
        q = self.quote()
        self.as_(self.ft_exec).post(f"/api/sales/quotations/{q['id']}/submit")
        self.approve(q)
        self.as_(self.ft_exec).post(f"/api/sales/quotations/{q['id']}/send")
        r = self.as_(self.ft_exec).post(f"/api/sales/quotations/{q['id']}/revise")
        self.assertEqual(r.status_code, 201)
        self.assertEqual((r.json()["number"], r.json()["status"], r.json()["total"]),
                         (f"{q['number']}/R2", "DRAFT", q["total"]))
        self.assertEqual(Quotation.objects.get(pk=q["id"]).status, "CANCELLED")
        q3 = self.quote()
        Quotation.objects.filter(pk=q3["id"]).update(status="SENT", valid_until=date.today() - timedelta(days=1))
        self.assertEqual(expire_quotations(), 1)
        self.assertEqual(Quotation.objects.get(pk=q3["id"]).status, "EXPIRED")

    def test_scoping_and_pdf(self):
        q = self.quote()
        self.assertEqual(self.as_(self.exec1).get(f"/api/sales/quotations/{q['id']}").status_code, 404)
        self.assertEqual(self.as_(self.fad_head).get(f"/api/sales/quotations/{q['id']}").status_code, 404)
        self.assertEqual(self.as_(self.ftac_head).get(f"/api/sales/quotations/{q['id']}").status_code, 404)
        self.assertEqual(self.as_(self.ft_head).get(f"/api/sales/quotations/{q['id']}").status_code, 200)
        self.assertEqual(self.as_(self.dev1).get("/api/sales/quotations").status_code, 403)
        r = self.as_(self.ft_exec).get(f"/api/sales/quotations/{q['id']}/pdf")
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))
        # a sales executive can't place a quotation in another department
        r = self.as_(self.exec1).post("/api/sales/quotations", {"title": "x", "department_id": self.ft.pk,
                                                                "client_id": self.client_co.pk}, format="json")
        self.assertIn(r.status_code, (400, 403))


class ContractTests(QuotationFixture):
    def test_contract_approval_signature_and_maintenance_period(self):
        premium = SlaPolicy.objects.get(name__startswith="Premium")
        body = {"title": "AMC 2027", "kind": "MAINTENANCE", "client_id": self.client_co.pk,
                "project_id": self.project.pk, "value": "120000", "start_date": str(date.today()),
                "end_date": str(date.today() + timedelta(days=365)), "sla_policy_id": premium.pk}
        r = self.as_(self.pm).post("/api/sales/contracts", body, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        c = r.json()
        self.assertEqual(c["number"], f"FT-C-{financial_year()}-0001")
        pm = self.as_(self.pm)
        self.assertEqual(pm.post(f"/api/sales/contracts/{c['id']}/sign").status_code, 400)
        self.assertEqual(pm.post(f"/api/sales/contracts/{c['id']}/submit").json()["status"], "PENDING_APPROVAL")
        req = ApprovalRequest.objects.get(pk=Contract.objects.get(pk=c["id"]).approval_id)
        self.assertEqual(req.total_levels, 2)  # department head, then COO
        while req.status == "PENDING":
            self.as_(req.pending_approvers.first()).post(f"/api/approvals/requests/{req.pk}/approve", {},
                                                         format="json")
            req.refresh_from_db()
        r = pm.post(f"/api/sales/contracts/{c['id']}/sign", {"signatory": "Dr. Omar Aziz"}, format="json")
        self.assertEqual(r.json()["status"], "ACTIVE")
        self.assertTrue(r.json()["is_current"])
        self.project.refresh_from_db()
        self.assertEqual(self.project.maintenance_until, date.today() + timedelta(days=365))
        r = pm.patch(f"/api/sales/contracts/{c['id']}", {"value": "1"}, format="json")
        self.assertEqual(r.status_code, 400)  # signed contracts keep their value
        self.assertEqual(pm.post(f"/api/sales/contracts/{c['id']}/end", {"outcome": "TERMINATED"}).status_code, 400)

    def test_project_must_belong_to_the_client(self):
        r = self.as_(self.ft_head).post("/api/sales/contracts", {
            "title": "x", "client_id": self.client_co.pk, "project_id": self.fad_project.pk, "value": "1"},
            format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(ProjectPayment.objects.count(), 0)
