"""Bulk import (SRS Module 1: Excel/CSV, mapping, validation, duplicates, rollback) and shared contacts."""

import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from openpyxl import Workbook

from apps.crm.models import ContactRelationship, ImportJob, Lead

from .fixtures import Stage1Fixture

CSV = (
    "Customer name,Mobile,Email,City,Course,Follow up\n"
    "Anita Rao,+91 98450 12345,anita@example.com,Kochi,SEO,\n"
    "Bad Row,,,Kochi,SEO,\n"
    "Anita again,9845012345,,Kochi,SEO,\n"
    "Vikram,98450 54321,vikram@example.com,Pune,Ads,2030-01-05 10:00\n"
)


class ImportTests(Stage1Fixture):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media)
        self.override.enable()

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media, ignore_errors=True)

    def upload(self, user, content=CSV, name="leads.csv"):
        f = SimpleUploadedFile(name, content if isinstance(content, bytes) else content.encode(), "text/csv")
        return self.as_(user).post("/api/crm/imports", {"file": f}, format="multipart")

    def test_upload_suggests_mapping_then_runs_and_rolls_back(self):
        r = self.upload(self.fad_head)
        self.assertEqual(r.status_code, 201, r.content)
        job = r.json()
        self.assertEqual(job["total_rows"], 4)
        self.assertEqual(job["mapping"].get("name"), "Customer name")
        self.assertEqual(job["mapping"].get("phone"), "Mobile")
        c = self.as_(self.fad_head)
        r = c.patch(f"/api/crm/imports/{job['id']}", {"mapping": job["mapping"], "options": {
            "department_id": self.fad.pk, "business_unit_id": self.agency.pk, "duplicates": "SKIP"}}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        preview = c.get(f"/api/crm/imports/{job['id']}/preview").json()
        self.assertTrue(preview)
        with self.captureOnCommitCallbacks(execute=True):
            r = c.post(f"/api/crm/imports/{job['id']}/run")
        self.assertEqual(r.status_code, 202)
        done = ImportJob.objects.get(pk=job["id"])
        self.assertEqual(done.status, ImportJob.Status.COMPLETED)
        self.assertEqual(done.created_count, 2)  # Anita and Vikram
        self.assertEqual(done.duplicate_count, 1)  # "Anita again" shares a phone
        self.assertEqual(len(done.errors), 1)  # "Bad Row" has no phone or email
        self.assertEqual(Lead.objects.filter(import_job=done).count(), 2)
        r = c.get(f"/api/crm/imports/{job['id']}/errors.csv")
        self.assertIn("3", r.content.decode())
        r = c.post(f"/api/crm/imports/{job['id']}/rollback")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(Lead.objects.filter(import_job=done).count(), 0)

    def test_xlsx_is_read(self):
        wb = Workbook()
        ws = wb.active
        ws.append(["Name", "Phone"])
        ws.append(["Sara", "98450 11111"])
        buf = io.BytesIO()
        wb.save(buf)
        r = self.upload(self.fad_head, buf.getvalue(), "leads.xlsx")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["total_rows"], 1)

    def test_rejects_other_file_types(self):
        r = self.upload(self.fad_head, b"MZ\x90\x00", "leads.exe")
        self.assertEqual(r.status_code, 400)

    def test_import_needs_permission(self):
        self.assertEqual(self.upload(self.exec1).status_code, 403)

    def test_cannot_import_into_another_department(self):
        job = self.upload(self.fad_head).json()
        r = self.as_(self.fad_head).patch(f"/api/crm/imports/{job['id']}", {"mapping": job["mapping"], "options": {
            "department_id": self.ft.pk}}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_import_jobs_are_private_to_scope(self):
        job = self.upload(self.fad_head).json()
        self.assertEqual(self.as_(self.ft_head).get(f"/api/crm/imports/{job['id']}").status_code, 404)


class ContactTests(Stage1Fixture):
    def test_same_person_is_linked_not_duplicated(self):
        r = self.as_(self.exec1).post("/api/crm/contacts", {"name": "Meera", "phone": "98450 22222",
                                                            "department_id": self.fad.pk}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        cid = r.json()["id"]
        r = self.as_(self.ftac_counsellor).post("/api/crm/contacts", {"name": "Meera K", "phone": "+91 9845022222",
                                                                      "department_id": self.ft.pk,
                                                                      "business_unit_id": self.ftac.pk,
                                                                      "kind": "STUDENT"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()["matched_existing"])
        self.assertEqual(r.json()["id"], cid)
        self.assertEqual(ContactRelationship.objects.filter(contact_id=cid).count(), 2)

    def test_contact_list_is_scoped(self):
        self.lead(self.exec1, phone="98450 33333", name="Only FyndAds")
        names = {c["name"] for c in self.as_(self.ft_head).get("/api/crm/contacts").json()["results"]}
        self.assertNotIn("Only FyndAds", names)
        names = {c["name"] for c in self.as_(self.fad_head).get("/api/crm/contacts").json()["results"]}
        self.assertIn("Only FyndAds", names)

    def test_history_shows_only_visible_divisions(self):
        a = self.lead(self.exec1, phone="98450 44444", name="Two Divisions")
        self.lead(self.ft_exec, department=self.ft, business_unit=self.ftit, phone="98450 44444", name="Two Divisions")
        cid = Lead.objects.get(pk=a["id"]).contact_id
        r = self.as_(self.fad_head).get(f"/api/crm/contacts/{cid}/history")
        self.assertEqual(r.status_code, 200, r.content)
        body = r.content.decode()
        self.assertIn("FAD-L-", body)
        self.assertNotIn("FT-L-", body)
