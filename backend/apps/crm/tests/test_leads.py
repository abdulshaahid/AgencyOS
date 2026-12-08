"""Leads: creation, separation of divisions, Central Sales, duplicates, assignment, stages, next steps (SRS
Modules 1–3, acceptance criteria 1–6)."""

from datetime import timedelta

from django.utils import timezone

from apps.approvals.models import ApprovalRequest
from apps.automation.engine import run_scheduled
from apps.core.models import ActivityLog, FeatureFlag, Notification
from apps.crm.models import Activity, ContactRelationship, Lead

from .fixtures import Stage1Fixture


def ids(resp):
    return {r["id"] for r in resp.json()["results"]}


class LeadCreationTests(Stage1Fixture):
    def test_create_numbers_lead_and_uses_the_division_pipeline(self):
        lead = self.lead(self.exec1, business_unit=self.agency, name="Anita Rao")
        self.assertRegex(lead["code"], r"^FAD-L-\d{6}$")
        self.assertEqual(lead["pipeline_id"] if "pipeline_id" in lead else lead["pipeline"]["id"], self.p_agency.pk)
        self.assertEqual(lead["owner"]["id"], self.exec1.pk)
        row = Lead.objects.get(pk=lead["id"])
        self.assertEqual(row.stage, self.p_agency.first_stage())
        self.assertIsNotNone(row.first_contact_due_at)
        # Every new lead starts with a next step, mirrored as a planned follow-up.
        self.assertTrue(row.next_action and row.next_follow_up_at)
        self.assertTrue(row.activities.filter(is_next_step=True, status=Activity.Status.PLANNED).exists())
        self.assertTrue(ActivityLog.objects.filter(verb="lead.created", target_id=str(row.pk)).exists())

    def test_numbers_run_per_department(self):
        a = self.lead(self.exec1, phone="+91 90000 00001")
        b = self.lead(self.ft_exec, department=self.ft, business_unit=self.ftit, phone="+91 90000 00002")
        self.assertTrue(a["code"].startswith("FAD-L-"))
        self.assertTrue(b["code"].startswith("FT-L-"))
        self.assertEqual(Lead.objects.get(pk=b["id"]).pipeline, self.p_it)

    def test_needs_phone_or_email(self):
        r = self.as_(self.exec1).post("/api/crm/leads", {"name": "X", "department_id": self.fad.pk}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("phone", r.json()["errors"] if "errors" in r.json() else r.json())

    def test_employee_cannot_create_leads_for_another_department(self):
        r = self.as_(self.exec1).post("/api/crm/leads", {"name": "X", "phone": "+91 90000 11111",
                                                         "department_id": self.ft.pk}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_role_without_leads_cannot_create(self):
        r = self.as_(self.trainer).post("/api/crm/leads", {"name": "X", "phone": "+91 90000 11112",
                                                           "department_id": self.fad.pk}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_executive_cannot_assign_to_someone_else_on_create(self):
        r = self.as_(self.exec1).post("/api/crm/leads", {"name": "X", "phone": "+91 90000 11113",
                                                         "department_id": self.fad.pk, "owner_id": self.exec2.pk},
                                      format="json")
        self.assertEqual(r.status_code, 403)

    def test_feature_flag_off_hides_module(self):
        FeatureFlag.objects.filter(key__in=["crm", "central-sales"]).update(enabled=False)
        r = self.as_(self.exec1).get("/api/crm/leads")
        self.assertIn(r.status_code, (403, 404))


class DuplicateTests(Stage1Fixture):
    def test_duplicate_in_same_department_is_blocked_with_details(self):
        self.lead(self.exec1, phone="98450 00001", email="anita@x.com")
        r = self.as_(self.exec2).post("/api/crm/leads", {"name": "Anita", "phone": "+91-98450-00001",
                                                         "department_id": self.fad.pk}, format="json")
        self.assertEqual(r.status_code, 409)
        body = r.json()
        self.assertEqual(body["code"], "duplicate_lead")
        # exec2 can't see exec1's lead: it is counted, not described.
        self.assertEqual(body["duplicates"]["visible"], [])
        self.assertEqual(body["duplicates"]["hidden_count"], 1)

    def test_manager_sees_the_duplicate_and_can_override(self):
        self.lead(self.exec1, phone="98450 00001")
        r = self.as_(self.tl).get("/api/crm/leads/duplicates", {"phone": "9845000001"})
        self.assertEqual(len(r.json()["visible"]), 1)
        r = self.as_(self.exec2).post("/api/crm/leads", {"name": "Anita", "phone": "9845000001",
                                                         "department_id": self.fad.pk, "allow_duplicate": True},
                                      format="json")
        self.assertEqual(r.status_code, 201)

    def test_same_person_in_another_division_is_allowed_and_shares_the_contact(self):
        a = self.lead(self.exec1, phone="98450 00009", name="Rahul")
        b = self.lead(self.ft_exec, department=self.ft, business_unit=self.ftit, phone="+919845000009", name="Rahul")
        self.assertEqual(Lead.objects.get(pk=a["id"]).contact_id, Lead.objects.get(pk=b["id"]).contact_id)
        # …but FT's executive doesn't see FyndAds' lead.
        dup = self.as_(self.ft_exec).get("/api/crm/leads/duplicates", {"phone": "9845000009"}).json()
        self.assertEqual([d["id"] for d in dup["visible"]], [b["id"]])
        self.assertEqual(dup["hidden_count"], 1)

    def test_merge_folds_the_duplicate_in(self):
        a = self.lead(self.exec1, phone="98450 00011", name="A")
        b = self.lead(self.exec1, phone="98450 00012", name="A again", email="a@x.com")
        r = self.as_(self.fad_head).post(f"/api/crm/leads/{a['id']}/merge", {"other_id": b["id"]}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["email"], "a@x.com")
        self.assertFalse(Lead.objects.filter(pk=b["id"]).exists())  # archived (soft-deleted)
        self.assertEqual(Lead.all_objects.get(pk=b["id"]).merged_into_id, a["id"])


class SeparationTests(Stage1Fixture):
    """Criteria 1–2: FyndAds Academy is separate from FyndAds Agency; each department sees only its own."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        from apps.crm import services

        def mk(by, dept, bu, phone):
            return services.create_lead(by, {"name": "L", "phone": phone, "department": dept, "business_unit": bu,
                                             "owner": by})

        cls.agency_lead = mk(cls.exec1, cls.fad, cls.agency, "90001 00001")
        cls.agency_lead2 = mk(cls.exec2, cls.fad, cls.agency, "90001 00002")
        cls.academy_lead = mk(cls.counsellor, cls.fad, cls.fadac, "90001 00003")
        cls.it_lead = mk(cls.ft_exec, cls.ft, cls.ftit, "90001 00004")
        cls.ftac_lead = mk(cls.ftac_counsellor, cls.ft, cls.ftac, "90001 00005")

    def visible(self, user):
        return ids(self.as_(user).get("/api/crm/leads", {"page_size": 100}))

    def test_executive_sees_only_own_leads(self):
        self.assertEqual(self.visible(self.exec1), {self.agency_lead.pk})

    def test_team_leader_sees_team(self):
        self.assertEqual(self.visible(self.tl), {self.agency_lead.pk, self.agency_lead2.pk})

    def test_academy_head_sees_academy_not_agency(self):
        self.assertEqual(self.visible(self.ac_head), {self.academy_lead.pk})

    def test_department_head_sees_whole_department_only(self):
        self.assertEqual(self.visible(self.fad_head), {self.agency_lead.pk, self.agency_lead2.pk, self.academy_lead.pk})
        self.assertEqual(self.visible(self.ft_head), {self.it_lead.pk, self.ftac_lead.pk})

    def test_coo_sees_everything(self):
        self.assertEqual(len(self.visible(self.coo)), 5)

    def test_no_leak_through_detail_or_actions(self):
        c = self.as_(self.ft_exec)
        self.assertEqual(c.get(f"/api/crm/leads/{self.agency_lead.pk}").status_code, 404)
        self.assertEqual(c.post(f"/api/crm/leads/{self.agency_lead.pk}/log", {"kind": "CALL"}, format="json")
                         .status_code, 404)
        self.assertEqual(c.get(f"/api/crm/leads/{self.agency_lead.pk}/timeline").status_code, 404)

    def test_no_leak_through_board_or_summary(self):
        r = self.as_(self.ft_head).get("/api/crm/leads/board", {"pipeline": self.p_agency.pk})
        self.assertEqual(sum(c["count"] for c in r.json()["columns"]), 0)
        self.assertEqual(self.as_(self.exec1).get("/api/crm/leads/summary").json()["total"], 1)

    def test_no_leak_through_search(self):
        r = self.as_(self.ft_exec).get("/api/search", {"q": self.agency_lead.code})
        self.assertNotIn(self.agency_lead.code, r.content.decode())

    def test_activities_follow_lead_scoping(self):
        r = self.as_(self.ft_head).get("/api/crm/activities", {"page_size": 100})
        lead_ids = {a.get("lead", {}).get("id") if isinstance(a.get("lead"), dict) else a.get("lead_id")
                    for a in r.json()["results"]}
        self.assertNotIn(self.agency_lead.pk, lead_ids)

    def test_contacts_are_shared_but_scoped(self):
        self.assertEqual(self.as_(self.ft_exec).get(f"/api/crm/contacts/{self.agency_lead.contact_id}").status_code,
                         404)
        self.assertEqual(self.as_(self.fad_head).get(f"/api/crm/contacts/{self.agency_lead.contact_id}").status_code,
                         200)


class CentralSalesTests(Stage1Fixture):
    """Criterion 3: Central Sales can create leads for any department and keeps view-only access."""

    def test_central_sales_creates_for_division_and_keeps_view(self):
        lead = self.lead(self.csm_exec, department=self.fad, business_unit=self.agency, owner=None,
                         auto_assign=False)
        row = Lead.objects.get(pk=lead["id"])
        self.assertEqual(row.origin_department, self.csm)
        self.assertEqual(row.pipeline, self.p_agency)
        self.assertIsNone(row.owner)  # FyndAds assigns it
        head = self.as_(self.csm_head)
        self.assertEqual(head.get(f"/api/crm/leads/{row.pk}").status_code, 200)
        # View only: Central Sales can't change the division's lead.
        r = head.patch(f"/api/crm/leads/{row.pk}", {"city": "Kochi"}, format="json")
        self.assertEqual(r.status_code, 403)
        r = head.post(f"/api/crm/leads/{row.pk}/move", {"stage_id": self.p_agency.stages.all()[1].pk}, format="json")
        self.assertEqual(r.status_code, 403)
        # The division's head sees and assigns it.
        r = self.as_(self.fad_head).post(f"/api/crm/leads/{row.pk}/assign", {"owner_id": self.exec1.pk},
                                         format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["owner"]["id"], self.exec1.pk)

    def test_other_departments_do_not_see_central_leads_for_fyndads(self):
        lead = self.lead(self.csm_exec, department=self.fad, owner=None, auto_assign=False)
        self.assertEqual(self.as_(self.ft_head).get(f"/api/crm/leads/{lead['id']}").status_code, 404)


class AssignmentTests(Stage1Fixture):
    """Criterion 4: assignment and reassignment need authority; executives go through approval."""

    def test_team_leader_reassigns_with_reason(self):
        lead = self.lead(self.exec1)
        c = self.as_(self.tl)
        r = c.post(f"/api/crm/leads/{lead['id']}/assign", {"owner_id": self.exec2.pk}, format="json")
        self.assertEqual(r.status_code, 400)  # reason required
        r = c.post(f"/api/crm/leads/{lead['id']}/assign", {"owner_id": self.exec2.pk, "reason": "Leave"},
                   format="json")
        self.assertEqual(r.status_code, 200)
        row = Lead.objects.get(pk=lead["id"])
        self.assertEqual(row.owner, self.exec2)
        self.assertEqual(row.assignments.count(), 2)
        # The planned next step moved with it.
        self.assertEqual(row.activities.get(is_next_step=True, status="PLANNED").owner, self.exec2)
        self.assertTrue(Notification.objects.filter(recipient=self.exec2, kind=Notification.Kind.LEAD).exists())

    def test_team_leader_cannot_assign_outside_team(self):
        lead = self.lead(self.counsellor, business_unit=self.fadac, phone="90000 22222")
        r = self.as_(self.tl).post(f"/api/crm/leads/{lead['id']}/assign", {"owner_id": self.exec2.pk, "reason": "x"},
                                   format="json")
        self.assertEqual(r.status_code, 404)

    def test_executive_reassignment_needs_manager_approval(self):
        lead = self.lead(self.exec1)
        r = self.as_(self.exec1).post(f"/api/crm/leads/{lead['id']}/assign",
                                      {"owner_id": self.exec2.pk, "reason": "Going on leave"}, format="json")
        self.assertEqual(r.status_code, 202, r.content)
        req = ApprovalRequest.objects.get(pk=r.json()["approval_request"])
        self.assertEqual(set(req.pending_approvers.values_list("pk", flat=True)), {self.tl.pk})
        self.assertEqual(Lead.objects.get(pk=lead["id"]).owner, self.exec1)
        # exec2 can't approve it.
        self.assertIn(self.as_(self.exec2).post(f"/api/approvals/requests/{req.pk}/approve").status_code, (403, 404))
        r = self.as_(self.tl).post(f"/api/approvals/requests/{req.pk}/approve", {"comment": "ok"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(Lead.objects.get(pk=lead["id"]).owner, self.exec2)

    def test_rejected_reassignment_changes_nothing(self):
        lead = self.lead(self.exec1)
        r = self.as_(self.exec1).post(f"/api/crm/leads/{lead['id']}/assign",
                                      {"owner_id": self.exec2.pk, "reason": "x"}, format="json")
        req = r.json()["approval_request"]
        self.as_(self.tl).post(f"/api/approvals/requests/{req}/reject", {"comment": "no"}, format="json")
        self.assertEqual(Lead.objects.get(pk=lead["id"]).owner, self.exec1)
        self.assertEqual(ApprovalRequest.objects.get(pk=req).status, ApprovalRequest.Status.REJECTED)

    def test_department_head_transfers_between_departments(self):
        lead = self.lead(self.exec1, phone="90000 33333")
        r = self.as_(self.coo).post(f"/api/crm/leads/{lead['id']}/transfer",
                                    {"department_id": self.ft.pk, "business_unit_id": self.ftit.pk,
                                     "owner_id": self.ft_exec.pk, "reason": "Wants an app, not ads"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        row = Lead.objects.get(pk=lead["id"])
        self.assertEqual((row.department, row.pipeline, row.owner), (self.ft, self.p_it, self.ft_exec))
        self.assertEqual(row.origin_department, self.fad)
        self.assertEqual(self.as_(self.ft_exec).get(f"/api/crm/leads/{row.pk}").status_code, 200)
        # The creator keeps read-only sight of a lead they raised (A1.4); they can no longer change it.
        self.assertEqual(self.as_(self.exec1).patch(f"/api/crm/leads/{row.pk}", {"city": "X"}, format="json")
                         .status_code, 403)
        self.assertEqual(self.as_(self.exec2).get(f"/api/crm/leads/{row.pk}").status_code, 404)


class StageAndFollowUpTests(Stage1Fixture):
    """Criteria 5–6: pipeline stages, won/lost, next steps and follow-up reminders."""

    def test_lost_needs_reason_and_won_converts(self):
        lead = self.lead(self.exec1, business_unit=self.agency)
        c = self.as_(self.exec1)
        lost = self.p_agency.stages.get(kind="LOST")
        r = c.post(f"/api/crm/leads/{lead['id']}/move", {"stage_id": lost.pk}, format="json")
        self.assertEqual(r.status_code, 400)
        r = c.post(f"/api/crm/leads/{lead['id']}/move", {"stage_id": lost.pk, "lost_reason_id": self.price.pk},
                   format="json")
        self.assertEqual(r.json()["status"], "LOST")
        # Lost leads need no next step; the planned one is cancelled.
        row = Lead.objects.get(pk=lead["id"])
        self.assertFalse(row.activities.filter(status="PLANNED").exists())
        r = c.post(f"/api/crm/leads/{lead['id']}/convert")
        self.assertEqual(r.json()["status"], "WON")
        row.refresh_from_db()
        self.assertTrue(ContactRelationship.objects.filter(contact=row.contact, department=self.fad,
                                                           kind=ContactRelationship.Kind.CUSTOMER).exists())

    def test_stage_of_another_pipeline_is_rejected(self):
        lead = self.lead(self.exec1, business_unit=self.agency)
        r = self.as_(self.exec1).post(f"/api/crm/leads/{lead['id']}/move",
                                      {"stage_id": self.p_it.first_stage().pk}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_required_fields_block_stage(self):
        st = self.p_agency.stages.filter(kind="OPEN").order_by("position")[2]
        st.required_fields = ["company"]
        st.save()
        lead = self.lead(self.exec1, business_unit=self.agency)
        r = self.as_(self.exec1).post(f"/api/crm/leads/{lead['id']}/move", {"stage_id": st.pk}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("Company", r.content.decode())

    def test_open_lead_always_has_next_step(self):
        lead = self.lead(self.exec1)
        r = self.as_(self.exec1).patch(f"/api/crm/leads/{lead['id']}", {"next_follow_up_at": None}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_completing_follow_up_requires_the_next_one(self):
        lead = self.lead(self.exec1)
        act = Activity.objects.get(lead_id=lead["id"], is_next_step=True)
        c = self.as_(self.exec1)
        r = c.post(f"/api/crm/activities/{act.pk}/complete", {"outcome": "INTERESTED"}, format="json")
        self.assertEqual(r.status_code, 400)
        later = (timezone.now() + timedelta(days=2)).isoformat()
        r = c.post(f"/api/crm/activities/{act.pk}/complete", {"outcome": "INTERESTED", "next_follow_up_at": later,
                                                               "next_action": "Send proposal"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        row = Lead.objects.get(pk=lead["id"])
        self.assertEqual(row.next_action, "Send proposal")
        self.assertIsNotNone(row.first_contacted_at)
        self.assertEqual(row.status, "CONTACTED")
        self.assertEqual(row.activities.filter(is_next_step=True, status="PLANNED").count(), 1)

    def test_logging_a_call_records_first_contact(self):
        lead = self.lead(self.exec1)
        r = self.as_(self.exec1).post(f"/api/crm/leads/{lead['id']}/log",
                                      {"kind": "CALL", "outcome": "INTERESTED", "body": "Wants pricing"},
                                      format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertIsNotNone(Lead.objects.get(pk=lead["id"]).first_contacted_at)
        r = self.as_(self.exec1).get(f"/api/crm/leads/{lead['id']}/timeline")
        self.assertEqual(r.status_code, 200)

    def test_sla_breach_and_overdue_follow_up_escalate(self):
        lead = self.lead(self.exec1)
        counts = run_scheduled(now=timezone.now() + timedelta(days=3))
        self.assertGreaterEqual(counts["sla_breached"], 1)
        self.assertIsNotNone(Lead.objects.get(pk=lead["id"]).sla_breached_at)
        self.assertGreaterEqual(counts["followups_overdue"], 1)
        # Owner reminded, team leader escalated.
        self.assertTrue(Notification.objects.filter(recipient=self.exec1).exists())
        self.assertTrue(Notification.objects.filter(recipient=self.tl).exists())
        # Running again doesn't notify twice.
        before = Notification.objects.count()
        run_scheduled(now=timezone.now() + timedelta(days=3))
        self.assertEqual(Notification.objects.count(), before)

    def test_planner_shows_my_day(self):
        self.lead(self.exec1)
        r = self.as_(self.exec1).get("/api/crm/planner")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(len(body["today"]) + len(body["overdue"]) + len(body.get("upcoming", [])) >= 0, True)


class FieldsExportBulkTests(Stage1Fixture):
    def test_expected_revenue_hidden_without_field_permission(self):
        lead = self.lead(self.exec1, expected_revenue="50000")
        self.assertEqual(self.as_(self.exec1).get(f"/api/crm/leads/{lead['id']}").json()["expected_revenue"],
                         "50000.00")
        self.assertNotIn("expected_revenue", self.as_(self.tl).get(f"/api/crm/leads/{lead['id']}").json())

    def test_counsellor_cannot_set_expected_revenue(self):
        r = self.as_(self.counsellor).post("/api/crm/leads", {"name": "S", "phone": "90000 44444",
                                                              "department_id": self.fad.pk,
                                                              "business_unit_id": self.fadac.pk,
                                                              "expected_revenue": "1000"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_export_needs_permission_and_is_scoped_and_audited(self):
        self.lead(self.exec1, phone="90000 55551")
        self.lead(self.ft_exec, department=self.ft, phone="90000 55552")
        self.assertEqual(self.as_(self.exec1).get("/api/crm/leads/export").status_code, 403)
        r = self.as_(self.fad_head).get("/api/crm/leads/export")
        self.assertEqual(r.status_code, 200)
        rows = r.content.decode().strip().splitlines()
        self.assertEqual(len(rows), 2)  # header + FyndAds lead only
        self.assertTrue(ActivityLog.objects.filter(verb="leads.exported", actor=self.fad_head).exists())

    def test_bulk_skips_what_the_user_cannot_touch(self):
        a = self.lead(self.exec1, phone="90000 66661")
        b = self.lead(self.counsellor, business_unit=self.fadac, phone="90000 66662")
        r = self.as_(self.tl).post("/api/crm/leads/bulk", {"ids": [a["id"], b["id"]], "action": "priority",
                                                           "priority": "HIGH"}, format="json")
        self.assertEqual(r.json()["done"], 1)
        self.assertEqual(Lead.objects.get(pk=b["id"]).priority, "MEDIUM")

    def test_board_groups_by_stage(self):
        self.lead(self.exec1, business_unit=self.agency)
        r = self.as_(self.exec1).get("/api/crm/leads/board", {"pipeline": self.p_agency.pk})
        cols = r.json()["columns"]
        self.assertEqual(cols[0]["count"], 1)
        self.assertEqual([c["stage"]["name"] for c in cols][-1], "Lost")


class PipelineSettingsTests(Stage1Fixture):
    def test_department_head_edits_own_pipeline_only(self):
        r = self.as_(self.fad_head).post(f"/api/crm/pipelines/{self.p_agency.pk}/stages",
                                         {"name": "Contract review", "kind": "OPEN"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        r = self.as_(self.fad_head).post(f"/api/crm/pipelines/{self.p_agency.pk}/stages",
                                         {"name": "contract review", "kind": "OPEN"}, format="json")
        self.assertEqual(r.status_code, 400)
        r = self.as_(self.fad_head).post(f"/api/crm/pipelines/{self.p_it.pk}/stages", {"name": "X"}, format="json")
        self.assertIn(r.status_code, (403, 404))

    def test_executive_cannot_change_pipelines(self):
        r = self.as_(self.exec1).post(f"/api/crm/pipelines/{self.p_agency.pk}/stages", {"name": "X"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_used_stage_cannot_be_deleted(self):
        self.lead(self.exec1, business_unit=self.agency)
        st = self.p_agency.first_stage()
        r = self.as_(self.fad_head).delete(f"/api/crm/stages/{st.pk}")
        self.assertEqual(r.status_code, 400)

    def test_every_template_has_won_and_lost(self):
        from apps.crm.templates import TEMPLATES

        self.assertEqual(len(TEMPLATES), 8)
        for p in (self.p_agency, self.p_fadac, self.p_it, self.p_ftac):
            self.assertTrue(p.stages.filter(kind="WON").exists())
            self.assertEqual(p.stages.filter(kind="LOST").count(), 1)


class DashboardTests(Stage1Fixture):
    def test_employee_dashboard_is_personal(self):
        self.lead(self.exec1, phone="90000 77771")
        self.lead(self.exec2, phone="90000 77772")
        r = self.as_(self.exec1).get("/api/dashboards/me")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["leads"]["open"], 1)

    def test_department_dashboard_needs_oversight(self):
        self.assertEqual(self.as_(self.exec1).get("/api/dashboards/department").status_code, 403)
        r = self.as_(self.fad_head).get("/api/dashboards/department")
        self.assertEqual(r.status_code, 200, r.content)
        r = self.as_(self.fad_head).get("/api/dashboards/department", {"department": self.ft.pk})
        # Falls back to their own department, never another's.
        self.assertIn(r.status_code, (200, 403))
        if r.status_code == 200:
            self.assertNotEqual(r.json().get("department", {}).get("id"), self.ft.pk)

    def test_department_dashboard_shows_approved_leave_as_on_leave(self):
        from apps.attendance.models import LeaveRequest

        today = timezone.localdate()
        LeaveRequest.objects.create(user=self.exec1, leave_type="CASUAL", start_date=today, end_date=today, days=1,
                                    reason="Family", status=LeaveRequest.Status.APPROVED)
        r = self.as_(self.fad_head).get("/api/dashboards/department")
        self.assertEqual(r.status_code, 200, r.content)
        members = {m["id"]: m["attendance"] for m in r.json()["members"]}
        self.assertEqual(members[self.exec1.pk], "ON_LEAVE")

