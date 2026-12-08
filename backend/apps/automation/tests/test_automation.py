"""Workflow automation (SRS Module 12): the 12 seeded triggers, conditions, actions, idempotency, admin API."""

from apps.automation.engine import conditions_hold, emit, render
from apps.automation.models import AutomationRule, AutomationRun, Trigger
from apps.core.models import Notification
from apps.crm.models import Activity, Lead
from apps.crm.tests.fixtures import Stage1Fixture


class SeedRuleTests(Stage1Fixture):
    def test_twelve_rules_are_seeded_and_cover_the_srs_triggers(self):
        rules = AutomationRule.objects.filter(is_system=True)
        # 12 SRS Module 12 rules + 5 Stage 2 rules (tickets, SLA breach, deliverables, milestones, project payments)
        # + 4 Stage 3 rules (document expiry, visa decision, joining, confirmed admission)
        self.assertEqual(rules.count(), 21)
        self.assertEqual(set(rules.values_list("trigger", flat=True)),
                         set(Trigger.values) - {Trigger.LEAD_LOST})
        fee = rules.get(name="Payment overdue: tell accounts staff")
        self.assertEqual(fee.conditions, [{"field": "feeinstallment.pk", "op": "not_empty"}])

    def test_new_lead_notifies_owner_and_assignment_tells_head(self):
        lead = self.lead(self.coo, owner=self.exec1, phone="90040 00001")  # the actor is never notified
        self.assertTrue(Notification.objects.filter(recipient=self.exec1, title__contains=lead["code"]).exists())
        self.assertTrue(Notification.objects.filter(recipient=self.fad_head, title__contains=lead["code"]).exists())
        self.assertTrue(AutomationRun.objects.filter(trigger="lead.created", target_id=lead["id"]).exists())

    def test_proposal_stage_creates_follow_up_task(self):
        lead = self.lead(self.exec1, business_unit=self.agency, phone="90040 00002", expected_revenue="90000")
        st = self.p_agency.stages.filter(name__icontains="proposal").first()
        self.assertIsNotNone(st)
        r = self.as_(self.exec1).post(f"/api/crm/leads/{lead['id']}/move", {"stage_id": st.pk}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(Activity.objects.filter(lead_id=lead["id"], subject__startswith="Follow up on the proposal")
                        .exists())

    def test_won_tells_finance(self):
        lead = self.lead(self.exec1, phone="90040 00003")
        self.as_(self.exec1).post(f"/api/crm/leads/{lead['id']}/convert")
        self.assertTrue(Notification.objects.filter(recipient=self.finance_head, title__startswith="Won:").exists())

    def test_switched_off_rule_does_nothing(self):
        AutomationRule.objects.filter(trigger="lead.created").update(is_active=False)
        lead = self.lead(self.exec1, phone="90040 00004")
        self.assertFalse(AutomationRun.objects.filter(trigger="lead.created", target_id=lead["id"]).exists())

    def test_dedupe_runs_once(self):
        lead = Lead.objects.get(pk=self.lead(self.exec1, phone="90040 00005")["id"])
        AutomationRun.objects.all().delete()
        self.assertEqual(emit(Trigger.LEAD_CREATED, lead, dedupe="x"), 1)
        self.assertEqual(emit(Trigger.LEAD_CREATED, lead, dedupe="x"), 0)

    def test_department_specific_rule(self):
        AutomationRule.objects.create(name="FT only", trigger="lead.created", department=self.ft,
                                      actions=[{"type": "notify", "to": ["department_head"], "title": "FT lead"}])
        self.lead(self.exec1, phone="90040 00006")
        self.assertFalse(Notification.objects.filter(recipient=self.ft_head, title="FT lead").exists())


class EngineUnitTests(Stage1Fixture):
    def test_conditions(self):
        ctx = {"lead": {"city": "Kochi"}}
        lead = Lead(name="X", city="Kochi", expected_revenue=500)
        ctx = {"lead": lead, "record": lead}
        self.assertTrue(conditions_hold([{"field": "lead.city", "op": "eq", "value": "Kochi"}], ctx))
        self.assertFalse(conditions_hold([{"field": "lead.expected_revenue", "op": "gte", "value": 1000}], ctx))
        self.assertTrue(conditions_hold([{"field": "lead.company", "op": "empty"}], ctx))

    def test_template_rendering_is_safe(self):
        lead = Lead(name="Asha", code="FAD-L-000001")
        self.assertEqual(render("{lead.code} {lead.name}", {"lead": lead}), "FAD-L-000001 Asha")
        # Unknown or private attributes render empty instead of failing or leaking.
        self.assertNotIn("Error", render("{lead.nope} {lead.__class__}", {"lead": lead}))


class AutomationApiTests(Stage1Fixture):
    def test_admin_manages_rules_and_others_cannot(self):
        self.assertEqual(self.as_(self.exec1).get("/api/automation/rules").status_code, 403)
        c = self.as_(self.admin)
        r = c.post("/api/automation/rules", {"name": "Hot lead", "trigger": "lead.created",
                                             "conditions": [{"field": "lead.priority", "op": "eq", "value": "URGENT"}],
                                             "actions": [{"type": "notify", "to": ["department_head"],
                                                          "title": "Urgent lead {lead.code}"}]}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        r = c.post("/api/automation/rules", {"name": "Bad", "trigger": "lead.created",
                                             "actions": [{"type": "set_field", "field": "owner_id", "value": 1}]},
                   format="json")
        self.assertEqual(r.status_code, 400)
        system = AutomationRule.objects.filter(is_system=True).first()
        self.assertEqual(c.delete(f"/api/automation/rules/{system.pk}").status_code, 400)
        r = c.patch(f"/api/automation/rules/{system.pk}", {"is_active": False}, format="json")
        self.assertEqual(r.status_code, 200)
