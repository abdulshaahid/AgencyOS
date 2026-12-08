"""Support tickets with SLA (SRS Module 7: maintenance and support tickets; Module 12 escalation)."""

from datetime import date, timedelta

from django.utils import timezone

from apps.core.models import Notification
from apps.projects.models import Issue
from apps.projects.tests.fixtures import ITFixture
from apps.sales.models import Contract
from apps.support import services
from apps.support.models import SlaPolicy, SupportTicket


class TicketFixture(ITFixture):
    def ticket(self, by=None, **kw):
        body = {"subject": kw.pop("subject", "App crashes on launch"), "project_id": self.project.pk,
                "priority": kw.pop("priority", "HIGH"), **kw}
        r = self.as_(by or self.dev2).post("/api/support/tickets", body, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()


class TicketTests(TicketFixture):
    def test_raise_ticket_sets_sla_and_tells_the_project_manager(self):
        t = self.ticket()
        self.assertEqual(t["number"], "FT-TKT-000001")
        self.assertEqual(t["client"]["name"], "Bluepeak Health")
        self.assertEqual(t["assignee"]["id"], self.pm.pk)  # defaults to the project manager
        self.assertEqual(t["sla_policy"]["name"], "Standard support")
        self.assertLess(t["first_response_due_at"], t["resolution_due_at"])
        self.assertEqual(t["sla"]["response"]["state"], "running")
        self.assertTrue(Notification.objects.filter(recipient=self.pm, kind="SUPPORT",
                                                    title__startswith="FT-TKT-000001").exists())

    def test_maintenance_contract_policy_wins(self):
        premium = SlaPolicy.objects.get(name__startswith="Premium")
        Contract.objects.create(number="FT-C-1", title="AMC", kind="MAINTENANCE", status="ACTIVE",
                                client=self.client_co, project=self.project, sla_policy=premium,
                                start_date=date.today() - timedelta(days=1), department=self.ft)
        t = self.ticket(priority="CRITICAL")
        self.assertEqual(t["sla_policy"]["name"], premium.name)
        tk = SupportTicket.objects.get(pk=t["id"])
        self.assertEqual(round((tk.first_response_due_at - tk.created_at).total_seconds() / 60), 30)  # 24×7

    def test_replies_waiting_pause_resolution_and_csat(self):
        premium = SlaPolicy.objects.get(name__startswith="Premium")
        t = self.ticket()
        tk = SupportTicket.objects.get(pk=t["id"])
        SupportTicket.objects.filter(pk=tk.pk).update(sla_policy=premium)
        pm = self.as_(self.pm)
        pm.post(f"/api/support/tickets/{tk.pk}/replies", {"body": "Checking logs", "internal": True}, format="json")
        tk.refresh_from_db()
        self.assertIsNone(tk.first_responded_at)  # internal notes don't count as a response
        pm.post(f"/api/support/tickets/{tk.pk}/replies", {"body": "We're on it"}, format="json")
        tk.refresh_from_db()
        self.assertIsNotNone(tk.first_responded_at)
        self.assertEqual(tk.status, "IN_PROGRESS")
        pm.post(f"/api/support/tickets/{tk.pk}/status", {"status": "WAITING"}, format="json")
        tk.refresh_from_db()
        left = tk.resolution_remaining
        self.assertGreater(left, 0)
        # two hours pass while the client is silent
        SupportTicket.objects.filter(pk=tk.pk).update(paused_at=timezone.now() - timedelta(hours=2))
        r = pm.post(f"/api/support/tickets/{tk.pk}/status", {"status": "IN_PROGRESS"}, format="json")
        tk.refresh_from_db()
        self.assertEqual(tk.paused_minutes, 120)
        self.assertAlmostEqual((tk.resolution_due_at - timezone.now()).total_seconds() / 60, left, delta=2)
        self.assertEqual(r.json()["sla"]["resolution"]["state"], "running")
        self.assertEqual(pm.post(f"/api/support/tickets/{tk.pk}/rate", {"csat": 5}).status_code, 400)
        self.assertEqual(pm.post(f"/api/support/tickets/{tk.pk}/status", {"status": "RESOLVED"}).status_code, 400)
        r = pm.post(f"/api/support/tickets/{tk.pk}/status", {"status": "RESOLVED", "note": "Patched in 2.3.1"},
                    format="json")
        self.assertEqual(r.json()["sla"]["resolution"]["state"], "met")
        self.assertEqual(pm.post(f"/api/support/tickets/{tk.pk}/rate", {"csat": 4}).json()["csat"], 4)
        kinds = list(tk.replies.values_list("kind", flat=True))
        self.assertIn("EVENT", kinds)

    def test_breaches_escalate_once_and_resolved_tickets_auto_close(self):
        t = self.ticket()
        past = timezone.now() - timedelta(minutes=5)
        SupportTicket.objects.filter(pk=t["id"]).update(first_response_due_at=past, resolution_due_at=past)
        self.assertEqual(services.sweep(), 2)
        self.assertEqual(services.sweep(), 0)
        tk = SupportTicket.objects.get(pk=t["id"])
        self.assertIsNotNone(tk.response_breached_at)
        self.assertIsNotNone(tk.escalated_at)
        self.assertEqual(Notification.objects.filter(recipient=self.ft_head, title__startswith="SLA missed").count(), 2)
        self.assertEqual(self.as_(self.pm).get("/api/support/tickets?breached=1").json()["count"], 1)
        SupportTicket.objects.filter(pk=tk.pk).update(status="RESOLVED", resolved_at=timezone.now() - timedelta(days=4))
        services.sweep()
        self.assertEqual(SupportTicket.objects.get(pk=tk.pk).status, "CLOSED")

    def test_scoping_and_who_may_work_a_ticket(self):
        t = self.ticket()
        self.assertEqual(self.as_(self.outsider).get(f"/api/support/tickets/{t['id']}").status_code, 404)
        self.assertEqual(self.as_(self.fad_head).get(f"/api/support/tickets/{t['id']}").status_code, 404)
        self.assertEqual(self.as_(self.ftac_head).get(f"/api/support/tickets/{t['id']}").status_code, 404)
        self.assertEqual(self.as_(self.ft_head).get(f"/api/support/tickets/{t['id']}").status_code, 200)
        # dev1 is on the project: can read, but only the assignee / PM / raiser work it
        self.assertEqual(self.as_(self.dev1).get(f"/api/support/tickets/{t['id']}").status_code, 200)
        self.assertEqual(self.as_(self.dev1).post(f"/api/support/tickets/{t['id']}/replies", {"body": "x"})
                         .status_code, 403)
        self.assertEqual(self.as_(self.dev2).post(f"/api/support/tickets/{t['id']}/assign",
                                                  {"assignee_id": self.dev1.pk}).status_code, 403)
        r = self.as_(self.pm).post(f"/api/support/tickets/{t['id']}/assign", {"assignee_id": self.dev1.pk})
        self.assertEqual(r.json()["assignee"]["id"], self.dev1.pk)
        self.assertEqual(self.as_(self.dev1).post(f"/api/support/tickets/{t['id']}/replies", {"body": "Fixed"})
                         .status_code, 201)
        self.assertEqual(self.as_(self.pm).post(f"/api/support/tickets/{t['id']}/assign",
                                                {"assignee_id": self.exec1.pk}).status_code, 400)  # not on project

    def test_ticket_raises_a_linked_bug_and_priority_replans_sla(self):
        t = self.ticket(priority="LOW")
        before = SupportTicket.objects.get(pk=t["id"]).resolution_due_at
        r = self.as_(self.pm).post(f"/api/support/tickets/{t['id']}/priority", {"priority": "CRITICAL"})
        self.assertLess(SupportTicket.objects.get(pk=t["id"]).resolution_due_at, before)
        r = self.as_(self.pm).post(f"/api/support/tickets/{t['id']}/raise-bug", {"severity": "CRITICAL"})
        self.assertEqual(r.status_code, 200, r.content)
        bug = Issue.objects.get(pk=r.json()["issue"]["id"])
        self.assertEqual((bug.source, bug.project_id, bug.severity), ("PRODUCTION", self.project.pk, "CRITICAL"))
        self.assertEqual(self.as_(self.pm).post(f"/api/support/tickets/{t['id']}/raise-bug").status_code, 400)

    def test_summary(self):
        self.ticket()
        s = self.as_(self.pm).get("/api/support/tickets/summary").json()
        self.assertEqual((s["open"], s["mine"]), (1, 1))


class SlaPolicyTests(TicketFixture):
    def test_department_heads_edit_their_policies_only(self):
        body = {"name": "Fynd Tech gold", "department_id": self.ft.pk, "is_default": True,
                "targets": {"CRITICAL": {"response": 30, "resolution": 240}}}
        self.assertEqual(self.as_(self.dev1).post("/api/support/sla-policies", body, format="json").status_code, 403)
        self.assertEqual(self.as_(self.fad_head).post("/api/support/sla-policies", body, format="json").status_code,
                         403)
        r = self.as_(self.ft_head).post("/api/support/sla-policies", body, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["targets"]["LOW"], {"response": 1080, "resolution": 5400})  # defaults filled in
        self.assertEqual(self.as_(self.ft_head).post("/api/support/sla-policies", {**body, "department_id": None},
                                                     format="json").status_code, 403)
        t = self.ticket(priority="CRITICAL")
        self.assertEqual(t["sla_policy"]["name"], "Fynd Tech gold")  # department default beats the global one
        bad = {**body, "targets": {"HIGH": {"response": 300, "resolution": 60}}}
        self.assertEqual(self.as_(self.ft_head).post("/api/support/sla-policies", bad, format="json").status_code,
                         400)
