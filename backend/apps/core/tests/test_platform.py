"""Stage 0 platform services: audit log, optimistic concurrency, custom fields, feature flags, attachments,
global search, health checks and the OpenAPI schema."""

import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, InternalError, connection, transaction
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.clients.models import Client
from apps.core.audit import allow_purge
from apps.core.models import ActivityLog, Attachment, CustomFieldDefinition, FeatureFlag
from apps.orgs.models import Department
from apps.projects.models import Project

PW = "Str0ng-pass!"
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dept = Department.objects.create(name="Engineering", code="ENG")
        cls.other_dept = Department.objects.create(name="Academy", code="ACA")
        cls.admin = User.objects.create_user(email="admin@x.dev", password=PW, first_name="A", role="ADMIN")
        cls.mgr = User.objects.create_user(email="mgr@x.dev", password=PW, first_name="M", role="MANAGER",
                                           department=cls.dept)
        cls.emp = User.objects.create_user(email="emp@x.dev", password=PW, first_name="E", role="EMPLOYEE",
                                           department=cls.dept)
        cls.client_obj = Client.objects.create(name="Acme", account_manager=cls.mgr, department=cls.dept)
        cls.project = Project.objects.create(name="Site", key="SITE", client=cls.client_obj, manager=cls.mgr,
                                             department=cls.dept)

    def as_(self, user):
        c = APIClient()
        c.force_authenticate(User.objects.get(pk=user.pk))
        return c


class AuditLogTests(Base):
    def test_writes_are_audited_with_diff_and_request_context(self):
        r = self.as_(self.mgr).patch(f"/api/projects/{self.project.pk}", {"name": "New site"}, format="json",
                                     HTTP_X_REQUEST_ID="req-12345678", HTTP_USER_AGENT="pytest")
        self.assertEqual(r.status_code, 200, r.data)
        log = ActivityLog.objects.filter(target_type="project", target_id=self.project.pk).latest("created_at")
        self.assertEqual(log.changes.get("name"), ["Site", "New site"])
        self.assertEqual(log.request_id, "req-12345678")
        self.assertEqual(log.user_agent, "pytest")

    def test_audit_rows_cannot_be_updated_or_deleted(self):
        log = ActivityLog.objects.create(verb="x.test", target_type="x", target_id=1)
        with self.assertRaises(ValueError):
            log.save()
        for sql in ("UPDATE core_activitylog SET verb = 'tampered' WHERE id = %s",
                    "DELETE FROM core_activitylog WHERE id = %s"):
            with self.assertRaises((InternalError, IntegrityError, Exception)):
                with transaction.atomic(), connection.cursor() as cur:
                    cur.execute(sql, [log.pk])
        self.assertEqual(ActivityLog.objects.get(pk=log.pk).verb, "x.test")

    def test_purge_bypass_for_retention_jobs(self):
        log = ActivityLog.objects.create(verb="x.test", target_type="x", target_id=1)
        with allow_purge():
            ActivityLog.objects.filter(pk=log.pk).delete()
        self.assertFalse(ActivityLog.objects.filter(pk=log.pk).exists())

    def test_audit_view_requires_permission(self):
        self.assertEqual(self.as_(self.emp).get("/api/audit-log").status_code, 403)
        self.assertEqual(self.as_(self.admin).get("/api/audit-log").status_code, 200)

    def test_audit_export_csv(self):
        self.as_(self.mgr).patch(f"/api/projects/{self.project.pk}", {"name": "N"}, format="json")
        r = self.as_(self.admin).get("/api/audit-log/export")
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/csv", r["Content-Type"])


class ConcurrencyTests(Base):
    def test_stale_version_is_rejected(self):
        c = self.as_(self.mgr)
        v = c.get(f"/api/projects/{self.project.pk}").data["version"]
        self.assertEqual(c.patch(f"/api/projects/{self.project.pk}", {"name": "A", "version": v}, format="json")
                         .status_code, 200)
        stale = c.patch(f"/api/projects/{self.project.pk}", {"name": "B", "version": v}, format="json")
        self.assertEqual(stale.status_code, 409)
        self.project.refresh_from_db()
        self.assertEqual(self.project.name, "A")

    def test_if_match_header(self):
        c = self.as_(self.admin)
        r = c.patch(f"/api/clients/{self.client_obj.pk}", {"name": "X"}, format="json", HTTP_IF_MATCH='"999"')
        self.assertEqual(r.status_code, 409)


class CustomFieldTests(Base):
    def test_only_settings_editors_define_fields(self):
        body = {"entity": "clients.client", "key": "gst_number", "label": "GST number", "type": "TEXT"}
        self.assertEqual(self.as_(self.mgr).post("/api/settings/custom-fields", body, format="json").status_code, 403)
        self.assertEqual(self.as_(self.admin).post("/api/settings/custom-fields", body, format="json").status_code,
                         201)

    def test_values_are_validated_and_stored(self):
        CustomFieldDefinition.objects.create(entity="clients.client", key="tier", label="Tier", type="SELECT",
                                             options=["Gold", "Silver"], required=False)
        CustomFieldDefinition.objects.create(entity="clients.client", key="seats", label="Seats", type="NUMBER")
        c = self.as_(self.admin)
        bad = c.patch(f"/api/clients/{self.client_obj.pk}", {"custom_fields": {"tier": "Platinum"}}, format="json")
        self.assertEqual(bad.status_code, 400)
        unknown = c.patch(f"/api/clients/{self.client_obj.pk}", {"custom_fields": {"nope": 1}}, format="json")
        self.assertEqual(unknown.status_code, 400)
        ok = c.patch(f"/api/clients/{self.client_obj.pk}", {"custom_fields": {"tier": "Gold", "seats": "12"}},
                     format="json")
        self.assertEqual(ok.status_code, 200, ok.data)
        self.assertEqual(ok.data["custom_fields"], {"tier": "Gold", "seats": 12})

    def test_department_specific_field(self):
        CustomFieldDefinition.objects.create(entity="clients.client", key="batch", label="Batch",
                                             department=self.other_dept)
        r = self.as_(self.admin).patch(f"/api/clients/{self.client_obj.pk}", {"custom_fields": {"batch": "B1"}},
                                       format="json")
        self.assertEqual(r.status_code, 400)  # not defined for Engineering

    def test_select_needs_options(self):
        r = self.as_(self.admin).post("/api/settings/custom-fields", {"entity": "clients.client", "key": "k",
                                                                     "label": "K", "type": "SELECT"}, format="json")
        self.assertEqual(r.status_code, 400)


class FeatureFlagTests(Base):
    def test_defaults_seeded_and_department_rollout(self):
        self.assertTrue(FeatureFlag.objects.filter(key="crm").exists())
        self.assertFalse(self.as_(self.emp).get("/api/features").data["crm"])
        r = self.as_(self.admin).patch("/api/settings/features/crm", {"department_ids": [self.dept.pk]},
                                       format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertTrue(self.as_(self.emp).get("/api/features").data["crm"])
        self.assertTrue(self.as_(self.emp).get("/api/auth/me").data["features"]["crm"])
        self.assertTrue(ActivityLog.objects.filter(verb="feature.updated").exists())

    def test_only_settings_editors_toggle(self):
        self.assertEqual(self.as_(self.mgr).patch("/api/settings/features/crm", {"enabled": True}, format="json")
                         .status_code, 403)


class AttachmentTests(Base):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media)
        self.override.enable()

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media, ignore_errors=True)

    def upload(self, user, name="brief.pdf", data=PDF, obj=None):
        obj = obj or self.project
        return self.as_(user).post("/api/attachments", {"entity": "projects.project", "object_id": obj.pk,
                                                        "file": SimpleUploadedFile(name, data)}, format="multipart")

    def test_upload_list_download(self):
        r = self.upload(self.mgr)
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["sha256"].__len__(), 64)
        listing = self.as_(self.mgr).get("/api/attachments", {"entity": "projects.project",
                                                              "object_id": self.project.pk})
        self.assertEqual(len(listing.data["results"] if "results" in listing.data else listing.data), 1)
        url = self.as_(self.mgr).get(f"/api/attachments/{r.data['id']}/download").data["url"]
        resp = self.as_(self.mgr).get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(b"".join(resp.streaming_content), PDF)

    def test_outsider_cannot_list_upload_or_download(self):
        att = self.upload(self.mgr).data
        outsider = User.objects.create_user(email="o@x.dev", password=PW, first_name="O", role="EMPLOYEE",
                                            department=self.other_dept)
        c = self.as_(outsider)
        self.assertEqual(c.get("/api/attachments", {"entity": "projects.project",
                                                    "object_id": self.project.pk}).status_code, 404)
        self.assertEqual(self.upload(outsider).status_code, 404)
        self.assertEqual(c.get(f"/api/attachments/{att['id']}/download").status_code, 404)
        # Even holding a signed URL, the record must be visible
        self.assertEqual(c.get(att["download_url"]).status_code, 404)

    def test_member_without_edit_cannot_upload(self):
        self.project.members.add(self.emp)
        self.assertEqual(self.upload(self.emp).status_code, 403)

    def test_rejects_disallowed_and_disguised_files(self):
        self.assertEqual(self.upload(self.mgr, "run.exe", b"MZ\x90\x00").status_code, 400)
        self.assertEqual(self.upload(self.mgr, "fake.pdf", b"MZ\x90\x00 not a pdf").status_code, 400)
        self.assertEqual(self.upload(self.mgr, "fake.png", b"hello").status_code, 400)

    def test_forged_token_rejected(self):
        self.assertEqual(self.as_(self.mgr).get("/api/files/forged-token").status_code, 404)

    def test_infected_file_not_downloadable(self):
        att_id = self.upload(self.mgr).data["id"]
        Attachment.objects.filter(pk=att_id).update(scan_status=Attachment.Scan.INFECTED)
        self.assertEqual(self.as_(self.mgr).get(f"/api/attachments/{att_id}/download").status_code, 403)


class SearchTests(Base):
    def test_task_code_and_scoping(self):
        from apps.projects.models import Task

        t = Task.objects.create(project=self.project, title="Homepage hero", reporter=self.mgr)
        res = self.as_(self.mgr).get("/api/search", {"q": f"SITE-{t.number}"}).data["results"]
        self.assertIn(t.pk, [r["id"] for r in res if r["type"] == "task"])
        res = self.as_(self.emp).get("/api/search", {"q": "Homepage"}).data["results"]
        self.assertEqual([r for r in res if r["type"] == "task"], [])

    def test_fuzzy_match(self):
        res = self.as_(self.admin).get("/api/search", {"q": "Acm"}).data["results"]
        self.assertTrue(any(r["type"] == "client" and r["title"] == "Acme" for r in res))


class OrgTests(Base):
    def test_tree_and_edit_permissions(self):
        r = self.as_(self.emp).get("/api/organisation/tree")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.as_(self.emp).post("/api/departments", {"name": "X", "code": "X"}).status_code, 403)
        ok = self.as_(self.admin).post("/api/business-units", {"name": "Agency", "code": "AGY",
                                                               "department_id": self.dept.pk}, format="json")
        self.assertEqual(ok.status_code, 201, ok.data)
        self.assertEqual(self.as_(self.emp).patch("/api/organisation", {"name": "X"}, format="json").status_code, 403)
        self.assertEqual(self.as_(self.admin).patch("/api/organisation", {"gstin": "29ABCDE1234F1Z5"},
                                                    format="json").status_code, 200)


class InfraTests(Base):
    def test_health(self):
        self.assertEqual(APIClient().get("/api/health").status_code, 200)
        r = APIClient().get("/api/health/ready")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["checks"]["database"], "ok")

    def test_request_id_header(self):
        r = self.as_(self.emp).get("/api/auth/me")
        self.assertTrue(r.headers.get("X-Request-ID"))

    def test_openapi_schema(self):
        r = self.as_(self.emp).get("/api/schema", HTTP_ACCEPT="application/json")
        self.assertEqual(r.status_code, 200)
