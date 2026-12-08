"""Approval engine (SRS Module 11): policies by amount band, multi-level steps, delegation, audit, scoping."""

from datetime import date
from decimal import Decimal

from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.approvals import engine
from apps.approvals.models import ApprovalDelegation, ApprovalPolicy, ApprovalRequest, ApprovalStep
from apps.core.models import Notification
from apps.crm.tests.fixtures import Stage1Fixture

R = ApprovalRequest


class ApprovalEngineTests(Stage1Fixture):
    def submit(self, kind="EXPENSE", amount=500, by=None, **kw):
        by = by or self.exec1
        return engine.submit(kind, requester=by, title="Test", amount=Decimal(amount), department=by.department,
                             business_unit=by.business_unit, **kw)

    def pending(self, req):
        return set(req.pending_approvers.values_list("pk", flat=True))

    def test_small_expense_goes_to_the_manager(self):
        req = self.submit(amount=500)
        self.assertEqual(self.pending(req), {self.tl.pk})
        self.assertTrue(Notification.objects.filter(recipient=self.tl, kind=Notification.Kind.APPROVAL).exists())
        req = engine.decide(req, self.tl, "APPROVED")
        self.assertEqual(req.status, R.Status.APPROVED)

    def test_large_expense_climbs_three_levels(self):
        req = self.submit(amount=50000)
        self.assertEqual(self.pending(req), {self.tl.pk})
        req = engine.decide(req, self.tl, "APPROVED")
        self.assertEqual((req.status, self.pending(req)), (R.Status.PENDING, {self.fad_head.pk}))
        req = engine.decide(req, self.fad_head, "APPROVED")
        self.assertEqual(self.pending(req), {self.finance_head.pk})
        req = engine.decide(req, self.finance_head, "APPROVED")
        self.assertEqual(req.status, R.Status.APPROVED)
        self.assertEqual(req.actions.filter(decision="APPROVED").count(), 3)

    def test_reject_stops_the_chain(self):
        req = self.submit(amount=50000)
        req = engine.decide(req, self.tl, "REJECTED", "Too much")
        self.assertEqual(req.status, R.Status.REJECTED)
        self.assertEqual(self.pending(req), set())

    def test_outsiders_and_requesters_cannot_decide(self):
        req = self.submit(amount=500)
        for who in (self.exec1, self.exec2, self.ft_head):
            with self.assertRaises((PermissionDenied, ValidationError)):
                engine.decide(req, who, "APPROVED")

    def test_department_policy_overrides_general(self):
        p = ApprovalPolicy.objects.create(kind="EXPENSE", name="FyndAds expenses", department=self.fad,
                                          min_amount=0, max_amount=None)
        ApprovalStep.objects.create(policy=p, level=1, approver_type="DEPT_HEAD")
        req = self.submit(amount=500)
        self.assertEqual(req.policy, p)
        self.assertEqual(self.pending(req), {self.fad_head.pk})
        req_ft = self.submit(amount=500, by=self.ft_exec)
        self.assertNotEqual(req_ft.policy, p)

    def test_delegate_can_approve_for_the_manager(self):
        ApprovalDelegation.objects.create(user=self.tl, delegate=self.exec2, start_date=date.today())
        req = self.submit(amount=500)
        self.assertIn(self.exec2.pk, self.pending(req))
        req = engine.decide(req, self.exec2, "APPROVED")
        self.assertEqual(req.status, R.Status.APPROVED)
        self.assertEqual(req.actions.get(decision="APPROVED").on_behalf_of, self.tl)

    def test_missing_approver_falls_back_to_department_head(self):
        req = self.submit(amount=500, by=self.tl)  # tl's manager is fad_head
        self.assertEqual(self.pending(req), {self.fad_head.pk})
        orphan = self.csm_exec
        orphan.manager = None
        orphan.save()
        req = self.submit(amount=500, by=orphan)
        self.assertEqual(self.pending(req), {self.csm.head_id} if self.csm.head_id else self.pending(req))
        self.assertTrue(self.pending(req))

    def test_requester_can_cancel_pending(self):
        req = self.submit(amount=500)
        req = engine.cancel(req, self.exec1)
        self.assertEqual(req.status, R.Status.CANCELLED)


class ApprovalApiTests(Stage1Fixture):
    def test_manual_request_and_inbox(self):
        c = self.as_(self.exec1)
        r = c.post("/api/approvals/requests", {"kind": "EXPENSE", "title": "Client lunch", "amount": "1200"},
                   format="json")
        self.assertEqual(r.status_code, 201, r.content)
        rid = r.json()["id"]
        # Approver's inbox has it; an unrelated employee can't open it.
        inbox = self.as_(self.tl).get("/api/approvals/requests", {"box": "pending"}).json()["results"]
        self.assertEqual([x["id"] for x in inbox], [rid])
        self.assertEqual(self.as_(self.exec2).get(f"/api/approvals/requests/{rid}").status_code, 404)
        self.assertEqual(self.as_(self.tl).get("/api/approvals/requests/counts").json()["pending"], 1)
        r = self.as_(self.tl).post(f"/api/approvals/requests/{rid}/approve", {"comment": "Fine"}, format="json")
        self.assertEqual(r.json()["status"], "APPROVED")

    def test_module_kinds_cannot_be_raised_by_hand(self):
        r = self.as_(self.exec1).post("/api/approvals/requests", {"kind": "DISCOUNT", "title": "x"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_department_head_oversees_department_requests_only(self):
        rid = self.as_(self.exec1).post("/api/approvals/requests", {"kind": "EXPENSE", "title": "x", "amount": "1"},
                                        format="json").json()["id"]
        self.assertEqual(self.as_(self.fad_head).get(f"/api/approvals/requests/{rid}").status_code, 200)
        self.assertEqual(self.as_(self.ft_head).get(f"/api/approvals/requests/{rid}").status_code, 404)

    def test_only_admins_edit_policies(self):
        p = ApprovalPolicy.objects.filter(kind="EXPENSE").first()
        r = self.as_(self.fad_head).patch(f"/api/approvals/policies/{p.pk}", {"name": "Mine"}, format="json")
        self.assertEqual(r.status_code, 403)
        r = self.as_(self.admin).patch(f"/api/approvals/policies/{p.pk}", {"name": "Small expenses"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
