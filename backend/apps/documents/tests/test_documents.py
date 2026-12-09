"""Document checklists (Part C: checklist per pipeline with expiry tracking)."""

from apps.documents.models import ChecklistTemplate, DocumentType
from apps.recruitment.tests.fixtures import Stage3Fixture


class ChecklistTests(Stage3Fixture):
    def test_department_heads_manage_their_own_checklists(self):
        tpl = ChecklistTemplate.objects.get(department=self.fjc)
        url = f"/api/documents/checklists/{tpl.pk}"
        body = {"name": "Domestic registration (updated)"}
        self.assertEqual(self.as_(self.fjc_head).patch(url, body, format="json").status_code, 200)
        self.assertEqual(self.as_(self.faj_head).patch(url, body, format="json").status_code, 403)
        self.assertEqual(self.as_(self.rec1).patch(url, body, format="json").status_code, 403)
        # a recruitment head can't edit education checklists, and vice versa
        sac = ChecklistTemplate.objects.get(department=self.sac)
        self.assertEqual(self.as_(self.fjc_head).patch(f"/api/documents/checklists/{sac.pk}", body,
                                                       format="json").status_code, 403)
        # everyone in the modules can read them; outsiders can't
        self.assertEqual(self.as_(self.rec1).get("/api/documents/checklists").status_code, 200)
        self.assertEqual(self.as_(self.exec1).get("/api/documents/checklists").status_code, 403)

    def test_recommended_checklists_and_items(self):
        r = self.as_(self.admin).get("/api/documents/checklists/recommended")
        self.assertEqual({p["key"] for p in r.json()}, {"domestic_jobs", "abroad_jobs", "study_abroad",
                                                        "india_education", "employee_onboarding"})
        tpl = self.ok(self.as_(self.admin).post("/api/documents/checklists/recommended", {
            "department_id": self.fjc.pk, "preset": "abroad_jobs"}, format="json"), 201)
        self.assertEqual(tpl["track"], "ABROAD")
        passport = next(i for i in tpl["items"] if i["document_type"]["code"] == "passport")
        self.assertEqual(passport["min_validity_months"], 6)
        # replace the items: duplicates are refused
        pid = DocumentType.objects.get(code="passport").pk
        r = self.as_(self.fjc_head).patch(f"/api/documents/checklists/{tpl['id']}", {
            "items": [{"document_type_id": pid}, {"document_type_id": pid}]}, format="json")
        self.assertEqual(r.status_code, 400)
        # applying the checklist to an existing candidate only adds what's missing
        cand = self.candidate(track="ABROAD")
        before = len(self.docs(self.rec1, "recruitment/candidates", cand["id"])["results"])
        again = self.ok(self.as_(self.rec1).post(f"/api/recruitment/candidates/{cand['id']}/documents/apply-checklist"))
        self.assertEqual(len(again["results"]), before)

    def test_document_types_are_admin_only(self):
        self.assertEqual(self.as_(self.fjc_head).post("/api/documents/types", {
            "code": "x", "name": "X"}, format="json").status_code, 403)
        self.assertEqual(self.as_(self.admin).post("/api/documents/types", {
            "code": "seaman_book", "name": "Seaman's book", "has_expiry": True}, format="json").status_code, 201)
        self.assertGreaterEqual(len(self.as_(self.rec1).get("/api/documents/types").json()), 25)
