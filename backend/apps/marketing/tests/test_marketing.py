"""Central Sales & Marketing: campaigns, lead distribution and targets (SRS Modules 9–10, §8)."""

from datetime import date
from decimal import Decimal

from apps.crm.models import Lead
from apps.crm.tests.fixtures import Stage1Fixture
from apps.marketing.metrics import campaign_stats
from apps.marketing.models import Campaign, DistributionRule, SalesTarget


class DistributionTests(Stage1Fixture):
    def rule(self, method="ROUND_ROBIN", **conditions):
        r = DistributionRule.objects.create(name="Agency web", department=self.fad, business_unit=self.agency,
                                            method=method, conditions=conditions, owner=self.fad_head)
        r.members.set([self.exec1, self.exec2])
        return r

    def test_round_robin_spreads_new_leads(self):
        self.rule()
        owners = [self.lead(self.csm_exec, business_unit=self.agency, phone=f"90011 0000{i}")["owner"]["id"]
                  for i in range(4)]
        self.assertEqual(owners, [self.exec1.pk, self.exec2.pk, self.exec1.pk, self.exec2.pk])
        self.assertEqual(Lead.objects.filter(assignments__method="ROUND_ROBIN").distinct().count(), 4)

    def test_lowest_workload(self):
        self.rule(method="LOAD")
        self.lead(self.exec1, business_unit=self.agency, phone="90012 00001")
        lead = self.lead(self.csm_exec, business_unit=self.agency, phone="90012 00002")
        self.assertEqual(lead["owner"]["id"], self.exec2.pk)

    def test_conditions_must_match(self):
        self.rule(cities=["Kochi"])
        lead = self.lead(self.csm_exec, business_unit=self.agency, phone="90013 00001", city="Pune",
                         auto_assign=True)
        self.assertIsNone(lead["owner"])

    def test_dry_run_and_permissions(self):
        self.rule()
        r = self.as_(self.fad_head).post("/api/marketing/distribution-rules/test",
                                         {"department_id": self.fad.pk, "business_unit_id": self.agency.pk},
                                         format="json")
        self.assertEqual(r.json()["user"]["id"], self.exec1.pk)
        self.assertEqual(self.as_(self.exec1).get("/api/marketing/distribution-rules").status_code, 403)
        r = self.as_(self.ft_head).post("/api/marketing/distribution-rules", {
            "name": "Steal", "department_id": self.fad.pk, "method": "FIXED", "member_ids": [self.ft_exec.pk]},
            format="json")
        self.assertIn(r.status_code, (400, 403))


class CampaignTests(Stage1Fixture):
    def test_central_sales_runs_campaigns_and_sees_cpl_and_cac(self):
        r = self.as_(self.csm_head).post("/api/marketing/campaigns", {
            "name": "Diwali ads", "code": "diwali-26", "channel": "META_ADS", "spend": "10000",
            "target_department_ids": [self.fad.pk]}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        camp = Campaign.objects.get(pk=r.json()["id"])
        a = self.lead(self.csm_exec, business_unit=self.agency, phone="90020 00001", campaign_id=camp.pk,
                      expected_revenue="20000")
        self.lead(self.csm_exec, business_unit=self.agency, phone="90020 00002", campaign_id=camp.pk)
        from apps.crm import services

        services.convert(Lead.objects.get(pk=a["id"]), self.fad_head)
        s = campaign_stats([camp])[camp.pk]
        self.assertEqual((s["leads"], s["won"]), (2, 1))
        self.assertEqual(Decimal(s["cost_per_lead"]), Decimal("5000"))
        self.assertEqual(Decimal(s["cac"]), Decimal("10000"))
        # Target departments can see the campaign; others can't.
        self.assertEqual(self.as_(self.fad_head).get(f"/api/marketing/campaigns/{camp.pk}").status_code, 200)
        self.assertEqual(self.as_(self.ft_head).get(f"/api/marketing/campaigns/{camp.pk}").status_code, 404)

    def test_employees_cannot_see_campaigns(self):
        self.assertEqual(self.as_(self.exec1).get("/api/marketing/campaigns").status_code, 403)


class TargetTests(Stage1Fixture):
    def test_head_sets_targets_and_people_see_their_own(self):
        start = date.today().replace(day=1)
        r = self.as_(self.fad_head).post("/api/targets", {
            "period": "MONTH", "period_start": start.isoformat(), "metric": "NEW_LEADS", "target_value": "10",
            "department_id": self.fad.pk, "user_id": self.exec1.pk}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.lead(self.exec1, phone="90030 00001")
        mine = self.as_(self.exec1).get("/api/targets").json()
        rows = mine["results"] if isinstance(mine, dict) else mine
        self.assertEqual(len(rows), 1)
        self.assertEqual(Decimal(str(rows[0]["progress"]["actual"])), Decimal("1"))
        theirs = self.as_(self.exec2).get("/api/targets").json()
        self.assertEqual(len(theirs["results"] if isinstance(theirs, dict) else theirs), 0)
        # Executives can't set targets; other departments' heads can't either.
        r = self.as_(self.exec1).post("/api/targets", {"period": "MONTH", "period_start": start.isoformat(),
                                                       "metric": "CALLS", "target_value": "1"}, format="json")
        self.assertEqual(r.status_code, 403)
        r = self.as_(self.ft_head).post("/api/targets", {"period": "MONTH", "period_start": start.isoformat(),
                                                         "metric": "CALLS", "target_value": "1",
                                                         "department_id": self.fad.pk}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(SalesTarget.objects.count(), 1)
