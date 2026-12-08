"""Recruitment (SRS Module 6; acceptance criterion 10: candidates and vacancies tracked)."""

from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from apps.core.models import FeatureFlag, Notification
from apps.crm.models import ContactRelationship
from apps.recruitment.models import Application, Candidate, CandidateDocument, Interview, Placement, Vacancy

from .fixtures import Stage3Fixture


class RegistrationTests(Stage3Fixture):
    def test_register_applies_the_checklist_and_links_the_person(self):
        c = self.candidate(headline="Electrician", experience_years="6", skill_ids=[self.wiring.pk],
                           share_consent=True)
        self.assertEqual(c["code"], "FJC-C-00001")
        self.assertEqual(c["track"], "DOMESTIC")
        self.assertEqual(c["owner"]["id"], self.rec1.pk)
        self.assertTrue(c["share_consent"])
        docs = self.docs(self.rec1, "recruitment/candidates", c["id"])
        self.assertEqual(docs["summary"]["required"], 3)  # resume, Aadhaar, photo per the domestic checklist
        self.assertFalse(docs["summary"]["complete"])
        self.assertTrue(ContactRelationship.objects.filter(contact_id=c["contact"]["id"], department=self.fjc,
                                                           kind="CANDIDATE").exists())
        # the same person can't register twice in one division, but can with the overseas division
        r = self.as_(self.rec1).post("/api/recruitment/candidates", {"name": "Ravi K", "phone": "98450 11111"},
                                     format="json")
        self.assertEqual(r.status_code, 400)
        abroad = self.candidate(self.abroad_rec, name="Ravi K", phone="98450 11111")
        self.assertEqual(abroad["contact"]["id"], c["contact"]["id"])
        self.assertEqual(abroad["track"], "ABROAD")
        self.assertEqual(abroad["code"], "FAJ-C-00001")

    def test_scoping_and_leaks(self):
        c = self.candidate()
        other = self.candidate(self.rec2, name="Sita", phone="98450 22222")
        url = f"/api/recruitment/candidates/{c['id']}"
        self.assertEqual(self.as_(self.rec1).get("/api/recruitment/candidates").json()["count"], 1)  # own only
        self.assertEqual(self.as_(self.rec1).get(f"/api/recruitment/candidates/{other['id']}").status_code, 404)
        self.assertEqual(self.as_(self.fjc_head).get("/api/recruitment/candidates").json()["count"], 2)
        self.assertEqual(self.as_(self.abroad_rec).get(url).status_code, 404)  # other consultancy
        self.assertEqual(self.as_(self.faj_head).get(url).status_code, 404)
        self.assertEqual(self.as_(self.ft_head).get(url).status_code, 404)
        self.assertEqual(self.as_(self.sa_counsellor).get("/api/recruitment/candidates").status_code, 403)
        self.assertEqual(self.as_(self.exec1).get("/api/recruitment/vacancies").status_code, 403)
        self.assertEqual(self.as_(self.coo).get(url).status_code, 200)
        # can't edit someone else's candidate even when a team leader can see it
        self.assertEqual(self.as_(self.rec2).patch(url, {"headline": "x"}, format="json").status_code, 404)
        # module switched off
        FeatureFlag.objects.filter(key="recruitment").update(enabled=False)
        self.assertEqual(self.as_(self.fjc_head).get("/api/recruitment/candidates").status_code, 403)

    def test_search_finds_candidates_only_within_scope(self):
        self.candidate(name="Zubin Mistry", phone="98450 33333")
        hits = self.as_(self.fjc_head).get("/api/search?q=Zubin").json()
        self.assertTrue(any(h["type"] == "candidate" for h in hits.get("results", hits)))
        hits = self.as_(self.faj_head).get("/api/search?q=Zubin").json()
        self.assertFalse(any(h["type"] == "candidate" for h in hits.get("results", hits)))


class MatchingTests(Stage3Fixture):
    def setUp(self):
        self.emp = self.employer()
        self.vac = self.ok(self.as_(self.fjc_head).post("/api/recruitment/vacancies", {
            "employer_id": self.emp["id"], "title": "Maintenance electrician", "category_id": self.electrical.pk,
            "location": "Pune", "experience_min": "3", "qualification_min": "ITI", "salary_max": "40000",
            "salary_period": "MONTH", "recruiter_ids": [self.rec1.pk], "requirements": [
                {"kind": "SKILL", "skill_id": self.wiring.pk, "is_mandatory": True, "weight": 5},
                {"kind": "LANGUAGE", "value": "Marathi", "weight": 2}]}, format="json"), 201)
        self.good = self.candidate(experience_years="6", highest_qualification="ITI", skill_ids=[self.wiring.pk],
                                   category_ids=[self.electrical.pk], preferred_locations=["Pune"],
                                   languages=["Hindi", "Marathi"], expected_salary="420000")
        self.weak = self.candidate(name="Anil", phone="98450 44444", experience_years="1",
                                   highest_qualification="CLASS_10", preferred_locations=["Delhi"],
                                   willing_to_relocate=False)

    def test_vacancy_ranks_candidates_with_reasons(self):
        self.assertEqual(self.vac["code"], "FJC-V-0001")
        self.assertEqual(self.vac["status"], "OPEN")
        rows = self.ok(self.as_(self.fjc_head).get(f"/api/recruitment/vacancies/{self.vac['id']}/matches"))
        self.assertEqual([r["candidate"]["id"] for r in rows], [self.good["id"], self.weak["id"]])
        best, worst = rows
        self.assertEqual(best["score"], 100)
        self.assertTrue(best["eligible"])
        self.assertFalse(worst["eligible"])
        self.assertIn("Industrial wiring", worst["missing"])
        self.assertLess(worst["score"], 30)
        # and from the candidate's side
        rows = self.ok(self.as_(self.rec1).get(f"/api/recruitment/candidates/{self.good['id']}/matches"))
        self.assertEqual(rows[0]["vacancy"]["id"], self.vac["id"])

    def test_shortlisting_a_poor_match_needs_a_reason(self):
        c = self.as_(self.rec1)
        r = c.post("/api/recruitment/applications", {"candidate_id": self.weak["id"], "vacancy_id": self.vac["id"]},
                   format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("override_reason", r.json()["errors"])
        app = self.ok(c.post("/api/recruitment/applications", {
            "candidate_id": self.weak["id"], "vacancy_id": self.vac["id"],
            "override_reason": "Employer will train on site"}, format="json"), 201)
        self.assertEqual(app["stage"], "SHORTLISTED")
        self.assertEqual(app["override_reason"], "Employer will train on site")
        # a vacancy in another division is invisible
        r = self.as_(self.abroad_rec).post("/api/recruitment/applications", {
            "candidate_id": self.good["id"], "vacancy_id": self.vac["id"]}, format="json")
        self.assertEqual(r.status_code, 400)


class DomesticPlacementTests(Stage3Fixture):
    def test_shortlist_to_placement(self):
        emp = self.employer()
        vac = self.ok(self.as_(self.fjc_head).post("/api/recruitment/vacancies", {
            "employer_id": emp["id"], "title": "Python developer", "location": "Kochi", "openings": 1,
            "recruiter_ids": [self.rec1.pk],
            "requirements": [{"kind": "SKILL", "skill_id": self.python.pk, "is_mandatory": True}]}, format="json"), 201)
        cand = self.candidate(skill_ids=[self.python.pk], preferred_locations=["Kochi"])
        other_vac = self.ok(self.as_(self.fjc_head).post("/api/recruitment/vacancies", {
            "employer_id": emp["id"], "title": "Backend developer", "recruiter_ids": [self.rec1.pk]},
            format="json"), 201)
        c = self.as_(self.rec1)
        app = self.ok(c.post("/api/recruitment/applications", {"candidate_id": cand["id"], "vacancy_id": vac["id"]},
                             format="json"), 201)
        other = self.ok(c.post("/api/recruitment/applications", {"candidate_id": cand["id"],
                                                                "vacancy_id": other_vac["id"]}, format="json"), 201)
        url = f"/api/recruitment/applications/{app['id']}"
        # can't submit an unverified profile without consent
        r = c.post(f"{url}/stage", {"stage": "SUBMITTED"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("verify the candidate", r.json()["errors"]["stage"])
        # verifying needs the resume
        self.assertEqual(c.post(f"/api/recruitment/candidates/{cand['id']}/verify").status_code, 400)
        resume = next(d for d in self.docs(self.rec1, "recruitment/candidates", cand["id"])["results"]
                      if d["document_type"]["code"] == "resume")
        self.ok(c.patch(f"/api/recruitment/candidates/{cand['id']}/documents/{resume['id']}", {"received": True},
                        format="json"))
        self.ok(c.post(f"/api/recruitment/candidates/{cand['id']}/verify"))
        self.ok(c.post(f"/api/recruitment/candidates/{cand['id']}/consent", {"given": True}, format="json"))
        self.assertEqual(self.ok(c.post(f"{url}/stage", {"stage": "SUBMITTED"}, format="json"))["stage"], "SUBMITTED")
        # interview: tells the candidate owner (the rule), not the actor
        at = timezone.now() + timedelta(days=2)
        app_ = self.ok(self.as_(self.fjc_head).post(f"{url}/interviews", {
            "scheduled_at": at.isoformat(), "mode": "VIDEO", "interviewer": "Ms Rao"}, format="json"), 201)
        self.assertEqual(app_["stage"], "INTERVIEW")
        self.assertTrue(Notification.objects.filter(recipient=self.rec1, kind="RECRUITMENT",
                                                    title__contains="Ravi Kumar").exists())
        iv = app_["interviews"][0]
        # clash: a second interview at the same time for the same candidate
        r = c.post(f"/api/recruitment/applications/{other['id']}/interviews", {"scheduled_at": at.isoformat()},
                   format="json")
        self.assertEqual(r.status_code, 400)  # other isn't submitted yet
        # can't mark it held before it happens
        self.assertEqual(c.post(f"/api/recruitment/interviews/{iv['id']}/close",
                                {"status": "COMPLETED", "result": "PASSED"}, format="json").status_code, 400)
        Interview.objects.filter(pk=iv["id"]).update(scheduled_at=timezone.now() - timedelta(hours=2))
        self.ok(c.post(f"/api/recruitment/interviews/{iv['id']}/close", {"status": "COMPLETED", "result": "PASSED"},
                       format="json"))
        self.ok(c.post(f"/api/recruitment/interviews/{iv['id']}/feedback", {
            "source": "EMPLOYER", "rating": 4, "recommendation": "YES", "strengths": "Clean code"}, format="json"))
        # feedback choices and ratings are validated (no 500s on bad input)
        fb = f"/api/recruitment/interviews/{iv['id']}/feedback"
        self.assertEqual(c.post(fb, {"recommendation": "HIRE", "strengths": "x"}, format="json").status_code, 400)
        self.assertEqual(c.post(fb, {"rating": "great"}, format="json").status_code, 400)
        self.assertEqual(c.post(fb, {"source": "BOSS", "strengths": "x"}, format="json").status_code, 400)
        # one candidate's applications carry their interviews; the general list doesn't
        mine = self.ok(c.get("/api/recruitment/applications", {"candidate": cand["id"]}))["results"]
        self.assertEqual(next(x for x in mine if x["id"] == app["id"])["interviews"][0]["result"], "PASSED")
        self.assertIsNone(self.ok(c.get("/api/recruitment/applications"))["results"][0]["interviews"])
        self.ok(c.post(f"{url}/stage", {"stage": "SELECTED"}, format="json"))
        # offer, acceptance, joining
        self.assertEqual(c.post(f"{url}/join").status_code, 400)
        self.ok(c.post(f"{url}/offer", {"salary": "600000", "joining_date": str(timezone.localdate())},
                       format="json"))
        self.ok(c.post(f"{url}/offer/respond", {"accepted": True}, format="json"))
        done = self.ok(c.post(f"{url}/join"))
        self.assertEqual(done["stage"], "JOINED")
        p = Placement.objects.get(pk=done["placement_id"])
        self.assertEqual(p.placement_fee, Decimal("49980.00"))  # 8.33% of ₹6,00,000
        self.assertEqual(p.check_ins.count(), 3)
        self.assertEqual(Candidate.objects.get(pk=cand["id"]).status, "PLACED")
        self.assertEqual(Vacancy.objects.get(pk=vac["id"]).status, "FILLED")
        self.assertEqual(Application.objects.get(pk=other["id"]).stage, "WITHDRAWN")
        self.assertTrue(Notification.objects.filter(recipient=self.fjc_head, title__startswith="Joined:").exists())
        # the team leader can't see the placement fee; the department head can
        self.assertNotIn("placement_fee", self.ok(self.as_(self.fjc_tl).get(f"/api/recruitment/placements/{p.pk}")))
        self.assertEqual(self.as_(self.fjc_head).get(f"/api/recruitment/placements/{p.pk}").json()["placement_fee"],
                         "49980.00")
        # leaves within the guarantee period: replacement due, vacancy reopens, candidate back in the pool
        ci = p.check_ins.first()
        self.ok(c.post(f"/api/recruitment/placements/{p.pk}/check-ins/{ci.pk}", {"outcome": "LEFT",
                                                                                "note": "Relocated"}, format="json"))
        p.refresh_from_db()
        self.assertTrue(p.replacement_due)
        self.assertEqual(Vacancy.objects.get(pk=vac["id"]).status, "OPEN")
        self.assertEqual(Candidate.objects.get(pk=cand["id"]).status, "VERIFIED")
        summary = self.ok(self.as_(self.fjc_head).get("/api/recruitment/summary"))
        self.assertEqual(summary["kpis"]["placements"], 1)
        self.assertEqual(summary["kpis"]["submissions"], 1)
        self.assertEqual(summary["kpis"]["interviews"], 1)


class OverseasTests(Stage3Fixture):
    def setUp(self):
        self.emp = self.employer(self.faj_head, name="Gulf Power LLC", country="United Arab Emirates")
        self.vac = self.ok(self.as_(self.faj_head).post("/api/recruitment/vacancies", {
            "employer_id": self.emp["id"], "title": "HVAC technician", "country": "United Arab Emirates",
            "location": "Dubai", "salary_max": "3500", "salary_currency": "AED", "salary_period": "MONTH",
            "recruiter_ids": [self.abroad_rec.pk]},
            format="json"), 201)
        self.cand = self.candidate(self.abroad_rec, preferred_locations=["Dubai"], share_consent=True)
        self.base = "recruitment/candidates"

    def test_documents_eligibility_visa_travel_and_joining(self):
        c = self.as_(self.abroad_rec)
        cid = self.cand["id"]
        docs = self.docs(self.abroad_rec, self.base, cid)
        passport = next(d for d in docs["results"] if d["document_type"]["code"] == "passport")
        self.assertEqual(passport["min_validity_months"], 6)
        # a passport expiring in 3 months can't be verified
        soon = str(timezone.localdate() + timedelta(days=90))
        self.ok(c.patch(f"/api/{self.base}/{cid}/documents/{passport['id']}", {"number": "Z1234567",
                                                                                "expires_on": soon}, format="json"))
        r = c.post(f"/api/{self.base}/{cid}/documents/{passport['id']}/verify")
        self.assertEqual(r.status_code, 400)
        self.assertIn("6 more months", r.json()["errors"]["expires_on"])
        # not eligible until every required document is verified
        r = c.post(f"/api/{self.base}/{cid}/eligibility", {"eligible": True}, format="json")
        self.assertEqual(r.status_code, 400)
        self.collect_all(self.abroad_rec, self.base, cid)
        self.ok(c.post(f"/api/{self.base}/{cid}/verify"))
        self.ok(c.post(f"/api/{self.base}/{cid}/eligibility", {"eligible": True}, format="json"))
        app = self.ok(c.post("/api/recruitment/applications", {"candidate_id": cid, "vacancy_id": self.vac["id"]},
                             format="json"), 201)
        url = f"/api/recruitment/applications/{app['id']}"
        r = c.post(f"{url}/stage", {"stage": "SUBMITTED"}, format="json")
        self.assertIn("demand letter", r.json()["errors"]["stage"])  # unverified vacancy
        self.ok(self.as_(self.faj_head).post(f"/api/recruitment/vacancies/{self.vac['id']}/verify",
                                             {"note": "Attested demand letter"}, format="json"))
        self.ok(c.post(f"{url}/stage", {"stage": "SUBMITTED"}, format="json"))
        self.ok(c.post(f"{url}/stage", {"stage": "SELECTED"}, format="json"))
        self.ok(c.post(f"{url}/offer", {"salary": "3200", "salary_currency": "AED", "salary_period": "MONTH"},
                       format="json"))
        self.ok(c.post(f"{url}/offer/respond", {"accepted": True}, format="json"))
        r = c.post(f"{url}/join")
        self.assertEqual(r.status_code, 400)
        self.assertIn("visa", r.json()["detail"])
        # the visa case
        visa = self.ok(c.post("/api/recruitment/visas", {"candidate_id": cid, "country": "United Arab Emirates",
                                                        "visa_type": "EMPLOYMENT", "application_id": app["id"]},
                              format="json"), 201)
        self.assertEqual(visa["number"], "FAJ-VISA-00001")
        vurl = f"/api/recruitment/visas/{visa['id']}"
        self.assertEqual(c.post(f"{vurl}/status", {"status": "APPROVED"}, format="json").status_code, 400)
        self.ok(c.post(f"{vurl}/status", {"status": "SUBMITTED", "reference_number": "VFS-1"}, format="json"))
        self.assertEqual(c.post(f"{vurl}/status", {"status": "BIOMETRICS", "appointment_at": "soon"},
                                format="json").status_code, 400)
        bio = self.ok(c.post(f"{vurl}/status", {"status": "BIOMETRICS", "appointment_at": "2030-01-05T10:30"},
                             format="json"))
        self.assertTrue(bio["appointment_at"].startswith("2030-01-05T10:30"))
        self.assertEqual(c.post(f"{vurl}/status", {"status": "APPROVED"}, format="json").status_code, 400)  # no expiry
        valid = str(timezone.localdate() + timedelta(days=700))
        v = self.ok(c.post(f"{vurl}/status", {"status": "APPROVED", "valid_until": valid}, format="json"))
        self.assertEqual(v["status"], "APPROVED")
        self.assertTrue(Notification.objects.filter(recipient=self.faj_head, title__startswith="Visa Approved").exists())
        self.assertEqual(c.post(f"{url}/join").status_code, 400)  # travel not recorded
        self.ok(c.post(f"{vurl}/travel", {"travel_date": str(timezone.localdate()), "travel_details": "EK 531"},
                       format="json"))
        done = self.ok(c.post(f"{url}/join"))
        self.assertEqual(done["stage"], "JOINED")
        p = Placement.objects.get(pk=done["placement_id"])
        self.assertEqual(p.salary_currency, "AED")
        # domestic candidates can't open visa cases
        dom = self.candidate(name="Dom", phone="98450 55555")
        r = self.as_(self.fjc_head).post("/api/recruitment/visas", {"candidate_id": dom["id"], "country": "Oman"},
                                         format="json")
        self.assertEqual(r.status_code, 400)

    def test_id_documents_are_restricted_and_expiry_is_tracked(self):
        from apps.documents import services as docs

        cid = self.cand["id"]
        self.collect_all(self.abroad_rec, self.base, cid)
        passport = next(d for d in self.docs(self.abroad_rec, self.base, cid)["results"]
                        if d["document_type"]["code"] == "passport")
        self.assertEqual(passport["number"], "P1234567")
        # the COO sees the candidate but not the passport number (no ID-documents permission)
        seen = next(d for d in self.docs(self.coo, self.base, cid)["results"]
                    if d["document_type"]["code"] == "passport")
        self.assertIsNone(seen["number"])
        self.assertTrue(seen["restricted"])
        r = self.as_(self.coo).patch(f"/api/{self.base}/{cid}/documents/{passport['id']}", {"number": "X"},
                                     format="json")
        self.assertIn(r.status_code, (403, 404))
        # and can't list its scans
        r = self.as_(self.coo).get(f"/api/attachments?entity=recruitment.document&object_id={passport['id']}")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.as_(self.abroad_rec).get(
            f"/api/attachments?entity=recruitment.document&object_id={passport['id']}").status_code, 200)
        # PCC expires in 20 days: one alert to the owner; past expiry it lapses
        pcc = CandidateDocument.objects.get(candidate_id=cid, document_type__code="pcc")
        CandidateDocument.objects.filter(pk=pcc.pk).update(expires_on=timezone.localdate() + timedelta(days=20))
        self.assertEqual(docs.sweep_expiry(), 1)
        self.assertEqual(docs.sweep_expiry(), 0)
        self.assertTrue(Notification.objects.filter(recipient=self.abroad_rec, kind="RECRUITMENT",
                                                    title__startswith="Police clearance").exists())
        CandidateDocument.objects.filter(pk=pcc.pk).update(expires_on=timezone.localdate() - timedelta(days=1))
        docs.sweep_expiry()
        pcc.refresh_from_db()
        self.assertEqual(pcc.status, "EXPIRED")
        summary = self.docs(self.abroad_rec, self.base, cid)["summary"]
        self.assertFalse(summary["complete"])
        self.assertIn("Police clearance certificate", summary["outstanding"])


class FeeTests(Stage3Fixture):
    def test_charges_are_capped_acknowledged_receipted_and_hidden_without_permission(self):
        cand = self.candidate(self.abroad_rec)
        c = self.as_(self.abroad_rec)
        url = f"/api/recruitment/candidates/{cand['id']}/fees"
        r = c.post(url, {"kind": "SERVICE", "amount": "20000"}, format="json")
        self.assertIn("acknowledged", r.json()["errors"])
        fee = self.ok(c.post(url, {"kind": "SERVICE", "amount": "20000", "acknowledged": True}, format="json"), 201)
        self.assertIn("Emigration Act", fee["legal_note"])
        r = c.post(url, {"kind": "DOCUMENTATION", "amount": "15000", "acknowledged": True}, format="json")
        self.assertEqual(r.status_code, 400)  # ₹30,000 cap for overseas candidates
        self.assertIn("limit", r.json()["errors"]["amount"])
        pay = f"/api/recruitment/fees/{fee['id']}/pay"
        first = self.ok(c.post(pay, {"mode": "UPI", "reference": "UTR1"}, format="json", HTTP_IDEMPOTENCY_KEY="k1"))
        again = self.ok(c.post(pay, {"mode": "UPI", "reference": "UTR1"}, format="json", HTTP_IDEMPOTENCY_KEY="k1"))
        self.assertEqual(first["receipt_number"], again["receipt_number"])
        self.assertTrue(first["receipt_number"].startswith("FAJ/RF/"))
        self.assertEqual(c.post(pay, {"mode": "UPI"}, format="json").status_code, 400)  # already paid
        # refunds need a reason and free up the cap
        self.assertEqual(c.post(f"/api/recruitment/fees/{fee['id']}/close", {"status": "REFUNDED"},
                                format="json").status_code, 400)
        self.ok(c.post(f"/api/recruitment/fees/{fee['id']}/close", {"status": "REFUNDED", "reason": "Visa refused"},
                       format="json"))
        self.ok(c.post(url, {"kind": "DOCUMENTATION", "amount": "15000", "acknowledged": True}, format="json"), 201)
        # a team leader who can see candidates but not fees gets no amounts and can't record charges
        dom = self.candidate(name="Dom", phone="98450 55555")
        self.ok(self.as_(self.rec1).post(f"/api/recruitment/candidates/{dom['id']}/fees",
                                         {"amount": "500", "acknowledged": True}, format="json"), 201)
        rows = self.ok(self.as_(self.fjc_tl).get("/api/recruitment/fees"))["results"]
        self.assertTrue(rows)
        self.assertTrue(all("amount" not in r for r in rows))
