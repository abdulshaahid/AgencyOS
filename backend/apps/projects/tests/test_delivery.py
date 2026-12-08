"""IT project delivery (SRS Module 7, criterion 11): milestones, client deliverables, bugs, QA, the payment
schedule, expenses through approval, profitability and money-field filtering."""

from datetime import date, timedelta
from decimal import Decimal

from apps.approvals.models import ApprovalRequest
from apps.automation.engine import run_scheduled
from apps.core.models import FeatureFlag, Notification
from apps.projects.models import Deliverable, Issue, Milestone, ProjectExpense, ProjectPayment, ProjectReceipt, Task
from apps.timesheets.models import TimeEntry

from .fixtures import ITFixture


class MilestoneAndDeliverableTests(ITFixture):
    def milestone(self, **kw):
        body = {"project_id": self.project.pk, "name": kw.pop("name", "Beta release"),
                "due_date": kw.pop("due_date", str(date.today() + timedelta(days=5))), **kw}
        r = self.as_(self.pm).post("/api/milestones", body, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return Milestone.objects.get(pk=r.json()["id"])

    def test_manager_plans_milestones_members_read_outsiders_cannot(self):
        m = self.milestone()
        self.assertEqual(self.as_(self.pm).patch(f"/api/milestones/{m.pk}", {"amount": "150000"}, format="json")
                         .status_code, 403)  # a PM only views project money
        r = self.as_(self.ft_head).patch(f"/api/milestones/{m.pk}", {"amount": "150000"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        r = self.as_(self.dev1).post("/api/milestones", {"project_id": self.project.pk, "name": "x"}, format="json")
        self.assertEqual(r.status_code, 403)
        rows = self.as_(self.dev1).get(f"/api/milestones?project={self.project.pk}").json()
        self.assertEqual([x["id"] for x in rows], [m.pk])
        self.assertNotIn("amount", rows[0])  # developers don't see money
        self.assertEqual(self.as_(self.pm).get(f"/api/milestones/{m.pk}").json()["amount"], "150000.00")
        self.assertEqual(self.as_(self.outsider).get(f"/api/milestones?project={self.project.pk}").json(), [])
        self.assertEqual(self.as_(self.outsider).get(f"/api/milestones/{m.pk}").status_code, 404)
        self.assertEqual(self.as_(self.dev1).patch(f"/api/milestones/{m.pk}", {"name": "y"}, format="json")
                         .status_code, 403)

    def test_client_approval_gates_milestone_completion_and_bills_it(self):
        m = self.milestone()
        pay = ProjectPayment.objects.create(project=self.project, milestone=m, label="Beta", amount=Decimal("150000"))
        pm = self.as_(self.pm)
        r = pm.post(f"/api/milestones/{m.pk}/complete")
        self.assertEqual(r.status_code, 400)  # no deliverables yet
        d = pm.post("/api/deliverables", {"project_id": self.project.pk, "milestone_id": m.pk,
                                          "title": "Beta build"}, format="json").json()
        self.assertEqual(pm.post(f"/api/deliverables/{d['id']}/submit").json()["status"], "SUBMITTED")
        m.refresh_from_db()
        self.assertEqual(m.status, "AWAITING_APPROVAL")
        self.assertEqual(pm.post(f"/api/milestones/{m.pk}/complete").status_code, 400)
        r = pm.post(f"/api/deliverables/{d['id']}/decide", {"decision": "CHANGES", "client_name": "Omar"},
                    format="json")
        self.assertEqual(r.status_code, 400)  # changes need a note
        r = pm.post(f"/api/deliverables/{d['id']}/decide", {"decision": "CHANGES", "client_name": "Omar",
                                                             "note": "Bigger buttons"}, format="json")
        self.assertEqual(r.json()["status"], "CHANGES_REQUESTED")
        self.assertTrue(Notification.objects.filter(recipient=self.dev1, title__startswith="Beta build").exists())
        pm.post(f"/api/deliverables/{d['id']}/submit")
        r = pm.post(f"/api/deliverables/{d['id']}/decide", {"decision": "APPROVED", "client_name": "Omar",
                                                             "rating": 5}, format="json")
        self.assertEqual(r.json()["round"], 2)
        r = pm.post(f"/api/milestones/{m.pk}/complete")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()["on_time"])
        pay.refresh_from_db()
        self.assertEqual(pay.due_date, date.today())  # the milestone payment now falls due
        self.assertTrue(Notification.objects.filter(recipient=self.accounts, title__startswith="Milestone done").exists())
        self.assertEqual(self.as_(self.dev1).post(f"/api/deliverables/{d['id']}/submit").status_code, 403)

    def test_overdue_milestone_alerts_manager_and_head_once(self):
        m = self.milestone(due_date=str(date.today() - timedelta(days=2)), requires_client_approval=False)
        run_scheduled()
        run_scheduled()
        self.assertEqual(Notification.objects.filter(recipient=self.pm, title=f"Milestone overdue: {m.name}").count(), 1)
        self.assertTrue(Notification.objects.filter(recipient=self.ft_head, title__contains=m.name).exists())


class IssueTests(ITFixture):
    def test_bug_lifecycle_needs_someone_else_to_verify(self):
        r = self.as_(self.qa).post("/api/issues", {"project_id": self.project.pk, "title": "Crash on login",
                                                   "severity": "CRITICAL", "assignee_id": self.dev1.pk},
                                   format="json")
        self.assertEqual(r.status_code, 201, r.content)
        bug = r.json()
        self.assertEqual(bug["code"], "BPA-BUG-1")
        self.assertTrue(Notification.objects.filter(recipient=self.pm, title__contains="BPA-BUG-1").exists())
        self.assertEqual(bug["permissions"]["actions"], [])  # the reporter neither fixes nor verifies yet
        dev = self.as_(self.dev1)
        self.assertIn("fix", dev.get(f"/api/issues/{bug['id']}").json()["permissions"]["actions"])
        self.assertEqual(dev.post(f"/api/issues/{bug['id']}/move", {"action": "fix"}).json()["status"], "FIXED")
        self.assertTrue(Notification.objects.filter(recipient=self.qa, title="BPA-BUG-1 is fixed: please verify")
                        .exists())
        self.assertEqual(dev.post(f"/api/issues/{bug['id']}/move", {"action": "verify"}).status_code, 403)
        self.assertEqual(self.as_(self.qa).post(f"/api/issues/{bug['id']}/move", {"action": "reopen"}).status_code, 400)
        r = self.as_(self.qa).post(f"/api/issues/{bug['id']}/move", {"action": "reopen", "note": "Still crashes"})
        self.assertEqual(r.json()["reopen_count"], 1)
        dev.post(f"/api/issues/{bug['id']}/move", {"action": "fix"})
        r = self.as_(self.qa).post(f"/api/issues/{bug['id']}/move", {"action": "verify"})
        self.assertEqual(r.json()["status"], "CLOSED")

    def test_only_members_report_and_outsiders_see_nothing(self):
        r = self.as_(self.outsider).post("/api/issues", {"project_id": self.project.pk, "title": "x"}, format="json")
        self.assertIn(r.status_code, (400, 403))
        Issue.objects.create(project=self.project, title="Typo", reported_by=self.qa)
        self.assertEqual(self.as_(self.outsider).get("/api/issues").json()["count"], 0)
        self.assertEqual(self.as_(self.fad_head).get("/api/issues").json()["count"], 0)
        self.assertEqual(self.as_(self.ft_head).get("/api/issues").json()["count"], 1)
        # a developer can't hand a bug to someone else unless it's a QA report
        r = self.as_(self.dev2).post("/api/issues", {"project_id": self.project.pk, "title": "Slow list",
                                                     "source": "INTERNAL", "assignee_id": self.dev1.pk},
                                     format="json")
        self.assertEqual(r.status_code, 403)


class QaGateTests(ITFixture):
    def test_done_needs_a_passed_qa_by_someone_else(self):
        t = self.task(status="IN_REVIEW")
        pm = self.as_(self.pm)
        r = pm.post(f"/api/tasks/{t.pk}/transition", {"status": "DONE"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.as_(self.dev1).post(f"/api/tasks/{t.pk}/qa", {"result": "PASSED"}).status_code, 403)
        r = self.as_(self.qa).post(f"/api/tasks/{t.pk}/qa", {"result": "FAILED"}, format="json")
        self.assertEqual(r.status_code, 400)  # failing needs a note
        r = self.as_(self.qa).post(f"/api/tasks/{t.pk}/qa", {"result": "FAILED", "note": "Wrong error message",
                                                             "raise_bug": True}, format="json")
        self.assertEqual(r.json()["status"], "CHANGES_REQUESTED")
        self.assertEqual(r.json()["qa_status"], "FAILED")
        self.assertTrue(Issue.objects.filter(project=self.project, task=t, source="QA").exists())
        self.as_(self.dev1).post(f"/api/tasks/{t.pk}/transition", {"status": "IN_REVIEW"}, format="json")
        self.as_(self.qa).post(f"/api/tasks/{t.pk}/qa", {"result": "PASSED"}, format="json")
        r = pm.post(f"/api/tasks/{t.pk}/transition", {"status": "DONE"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)

    def test_projects_without_qa_are_unchanged(self):
        self.project.qa_required = False
        self.project.save()
        t = self.task(status="IN_REVIEW")
        r = self.as_(self.pm).post(f"/api/tasks/{t.pk}/transition", {"status": "DONE"}, format="json")
        self.assertEqual(r.status_code, 200)


class MoneyTests(ITFixture):
    def test_payment_schedule_receipts_and_idempotent_retries(self):
        body = {"project_id": self.project.pk, "kind": "ADVANCE", "label": "Advance 40%", "amount": "200000",
                "due_date": str(date.today())}
        self.assertEqual(self.as_(self.pm).post("/api/project-payments", body, format="json").status_code, 403)
        r = self.as_(self.ft_head).post("/api/project-payments", body, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        pay = r.json()["id"]
        self.assertEqual(self.as_(self.dev1).get(f"/api/project-payments?project={self.project.pk}").json(), [])
        acc = self.as_(self.accounts)
        r = acc.post(f"/api/project-payments/{pay}/receive", {"amount": "250000"}, format="json")
        self.assertEqual(r.status_code, 400)  # more than outstanding
        key = {"HTTP_IDEMPOTENCY_KEY": "7f0c-retry-1"}
        r1 = acc.post(f"/api/project-payments/{pay}/receive", {"amount": "80000", "mode": "UPI"}, format="json", **key)
        r2 = acc.post(f"/api/project-payments/{pay}/receive", {"amount": "80000", "mode": "UPI"}, format="json", **key)
        self.assertEqual(r1.status_code, 201, r1.content)
        self.assertEqual(r2.json()["number"], r1.json()["number"])
        self.assertEqual(r2["Idempotent-Replayed"], "true")
        self.assertEqual(ProjectReceipt.objects.count(), 1)
        self.assertRegex(r1.json()["number"], r"^RCPT/FT/\d{4}-\d{2}/00001$")
        p = ProjectPayment.objects.get(pk=pay)
        self.assertEqual((p.status, p.received_amount), ("PARTIAL", Decimal("80000")))
        self.assertTrue(Notification.objects.filter(recipient=self.pm, title__startswith="₹80,000 received").exists())
        self.assertEqual(self.as_(self.dev1).post(f"/api/project-payments/{pay}/receive", {"amount": "1"})
                         .status_code, 404)

    def test_overdue_project_payment_alerts_accounts_and_pm(self):
        ProjectPayment.objects.create(project=self.project, label="Final", amount=Decimal("50000"),
                                      due_date=date.today() - timedelta(days=3))
        run_scheduled()
        self.assertTrue(Notification.objects.filter(recipient=self.accounts,
                                                    title="Client payment overdue: Bluepeak Health").exists())
        self.assertTrue(Notification.objects.filter(recipient=self.pm, title__startswith="Client payment").exists())
        # the academy wording never leaks onto project payments
        self.assertFalse(Notification.objects.filter(title__startswith="Fee instalment overdue").exists())

    def test_expenses_go_through_approval_and_count_once_approved(self):
        r = self.as_(self.dev1).post("/api/project-expenses", {
            "project_id": self.project.pk, "date": str(date.today()), "category": "HOSTING",
            "description": "AWS staging", "amount": "5000"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        exp = ProjectExpense.objects.get(pk=r.json()["id"])
        req = ApprovalRequest.objects.get(pk=exp.approval_id)
        self.assertEqual((req.kind, req.status), ("EXPENSE", "PENDING"))
        self.assertEqual(self.as_(self.outsider).post("/api/project-expenses", {
            "project_id": self.project.pk, "date": str(date.today()), "description": "x", "amount": "1"},
            format="json").status_code, 400)  # not their project: unknown
        approver = req.pending_approvers.first()
        r = self.as_(approver).post(f"/api/approvals/requests/{req.pk}/approve", {"comment": "ok"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        exp.refresh_from_db()
        self.assertEqual(exp.status, "APPROVED")
        TimeEntry.objects.create(user=self.dev1, project=self.project, date=date.today(), minutes=120,
                                 description="Login")
        TimeEntry.objects.create(user=self.dev2, project=self.project, date=date.today(), minutes=60,
                                 description="Review", billable=False)
        f = self.as_(self.pm).get(f"/api/projects/{self.project.pk}/profitability").json()
        self.assertEqual(f["labour_cost"], "2200.00")  # 2h × 800 + 1h × 600
        self.assertEqual(f["expenses"], "5000.00")
        self.assertEqual(f["margin"], "492800.00")
        self.assertNotIn("cost", f["people"][0])  # a PM can't see individual rates
        self.assertIn("cost", self.as_(self.admin).get(f"/api/projects/{self.project.pk}/profitability")
                      .json()["people"][0])
        self.assertEqual(self.as_(self.dev1).get(f"/api/projects/{self.project.pk}/profitability").status_code, 403)
        # a generic expense request (no project) still works and doesn't touch project expenses
        r = self.as_(self.dev1).post("/api/approvals/requests", {"kind": "EXPENSE", "title": "Taxi",
                                                                 "amount": "300"}, format="json")
        self.assertIn(r.status_code, (200, 201), r.content)

    def test_contract_value_is_a_restricted_field(self):
        dev = self.as_(self.dev1).get(f"/api/projects/{self.project.pk}").json()
        self.assertNotIn("contract_value", dev)
        self.assertEqual(self.as_(self.pm).get(f"/api/projects/{self.project.pk}").json()["contract_value"],
                         "500000.00")
        r = self.as_(self.pm).patch(f"/api/projects/{self.project.pk}", {"contract_value": "1"}, format="json")
        self.assertEqual(r.status_code, 403)
        r = self.as_(self.ft_head).patch(f"/api/projects/{self.project.pk}", {"contract_value": "550000"},
                                         format="json")
        self.assertEqual(r.status_code, 200, r.content)

    def test_portfolio_shows_health_and_money_only_to_revenue_viewers(self):
        Milestone.objects.create(project=self.project, name="Late", due_date=date.today() - timedelta(days=1))
        Issue.objects.create(project=self.project, title="Data loss", severity="CRITICAL", reported_by=self.qa)
        pm = self.as_(self.pm).get("/api/projects/portfolio").json()
        row = next(r for r in pm["results"] if r["id"] == self.project.pk)
        self.assertEqual(row["health"], "AT_RISK")
        self.assertIn("finance", row)
        dev = self.as_(self.dev1).get("/api/projects/portfolio").json()
        self.assertNotIn("finance", dev["results"][0])
        self.assertNotIn("finance", dev["summary"])
        self.assertEqual([r["id"] for r in dev["results"]], [self.project.pk])

    def test_extensions_respect_the_feature_flag(self):
        FeatureFlag.objects.filter(key="it-projects").update(enabled=False)
        self.assertEqual(self.as_(self.pm).get(f"/api/milestones?project={self.project.pk}").status_code, 403)
        self.assertEqual(self.as_(self.pm).get("/api/projects/portfolio").status_code, 403)
        self.assertEqual(self.as_(self.pm).get(f"/api/projects/{self.project.pk}").status_code, 200)


class TaskMilestoneTests(ITFixture):
    def test_tasks_link_to_milestones_of_their_project_only(self):
        m = Milestone.objects.create(project=self.project, name="MVP")
        other = Milestone.objects.create(project=self.fad_project, name="Other")
        t = self.task()
        pm = self.as_(self.pm)
        self.assertEqual(pm.patch(f"/api/tasks/{t.pk}", {"milestone_id": other.pk}, format="json").status_code, 400)
        r = pm.patch(f"/api/tasks/{t.pk}", {"milestone_id": m.pk}, format="json")
        self.assertEqual(r.json()["milestone"], {"id": m.pk, "name": "MVP"})
        self.assertEqual(pm.get(f"/api/tasks?project={self.project.pk}&milestone={m.pk}").json()["count"], 1)
        self.assertEqual(Task.objects.get(pk=t.pk).milestone_id, m.pk)
        self.assertEqual(Deliverable.objects.count(), 0)
