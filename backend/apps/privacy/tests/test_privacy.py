"""DPDP workflows (build brief C.21): consent log, access export, erasure, retention, breaches and the notice."""

from datetime import timedelta

from django.core.files.base import ContentFile
from django.utils import timezone

from apps.core.models import ActivityLog, Attachment, Notification
from apps.crm.models import Activity, Contact, Lead
from apps.crm.tests.fixtures import Stage1Fixture
from apps.privacy import retention
from apps.privacy.models import (
    ConsentRecord,
    DataRequest,
    PrivacyNotice,
    RetentionPolicy,
)
from apps.privacy.services import access_export, anonymise_contact


class PrivacyFixture(Stage1Fixture):
    def ok(self, r, status=200):
        self.assertEqual(r.status_code, status, r.content[:600])
        return r.json() if r.content and r["Content-Type"].startswith("application/json") else r

    def person(self, name="Asha Menon", **kw):
        c = Contact.objects.create(name=name, phone="+919800000011", phone_normalized="9800000011",
                                   email="asha@example.com", email_normalized="asha@example.com",
                                   department=self.fad, owner=self.exec1, address="12 MG Road", **kw)
        lead = Lead.objects.create(code=f"T-{c.pk}", name=name, phone=c.phone, email=c.email, contact=c,
                                   department=self.fad, business_unit=self.agency, pipeline=self.p_agency,
                                   stage=self.p_agency.stages.first(), owner=self.exec1, notes="Called twice")
        return c, lead


class ConsentTests(PrivacyFixture):
    def test_consent_is_logged_and_mirrored_and_scoped(self):
        c, _ = self.person()
        api = self.as_(self.exec1)
        self.ok(api.post("/api/privacy/consents", {"contact": c.pk, "purpose": "MARKETING", "granted": True,
                                                   "method": "WEB_FORM", "evidence": "Website form"}, format="json"), 201)
        c.refresh_from_db()
        self.assertTrue(c.marketing_consent)
        self.ok(api.post("/api/privacy/consents", {"contact": c.pk, "purpose": "MARKETING", "granted": False},
                         format="json"), 201)
        data = self.ok(api.get("/api/privacy/consents", {"contact": c.pk}))
        current = {x["purpose"]: x["granted"] for x in data["current"]}
        self.assertFalse(current["MARKETING"])
        self.assertEqual(len(data["history"]), 2)  # append-only: the grant is still on record
        c.refresh_from_db()
        self.assertFalse(c.marketing_consent)
        # Someone from another department can't see or change it.
        self.assertEqual(self.as_(self.ft_exec).get("/api/privacy/consents", {"contact": c.pk}).status_code, 400)

    def test_contact_edit_writes_the_consent_log(self):
        c, _ = self.person()
        self.ok(self.as_(self.exec1).patch(f"/api/crm/contacts/{c.pk}", {"marketing_consent": True}, format="json"))
        self.assertTrue(ConsentRecord.objects.filter(contact=c, purpose="MARKETING", granted=True).exists())


class RequestTests(PrivacyFixture):
    def new_request(self, kind, contact=None):
        return self.ok(self.as_(self.admin).post("/api/privacy/requests", {
            "kind": kind, "requester_name": "Asha Menon", "requester_email": "asha@example.com",
            "contact": contact.pk if contact else None}, format="json"), 201)

    def test_only_privacy_staff_reach_requests(self):
        self.assertEqual(self.as_(self.fad_head).get("/api/privacy/requests").status_code, 403)
        self.assertEqual(self.as_(self.exec1).get("/api/privacy/summary").status_code, 403)
        self.ok(self.as_(self.admin).get("/api/privacy/requests"))

    def test_access_request_builds_a_copy_and_needs_it_to_complete(self):
        c, lead = self.person()
        r = self.new_request("ACCESS", c)
        self.assertEqual(r["due_on"], str(timezone.localdate() + timedelta(days=30)))
        api = self.as_(self.admin)
        bad = api.post(f"/api/privacy/requests/{r['id']}/close", {"outcome": "COMPLETED", "resolution": "Sent"},
                       format="json")
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(api.post(f"/api/privacy/requests/{r['id']}/export").status_code, 400)  # identity first
        self.ok(api.patch(f"/api/privacy/requests/{r['id']}", {"identity_verified": True}, format="json"))
        self.ok(api.post(f"/api/privacy/requests/{r['id']}/export"))
        dl = api.get(f"/api/privacy/requests/{r['id']}/download")
        self.assertEqual(dl.status_code, 200)
        body = b"".join(dl.streaming_content).decode()
        self.assertIn("Asha Menon", body)
        self.assertIn(lead.code, body)
        self.assertNotIn("password", body)
        self.ok(api.post(f"/api/privacy/requests/{r['id']}/close", {"outcome": "COMPLETED", "resolution": "Emailed"},
                         format="json"))
        self.assertEqual(api.patch(f"/api/privacy/requests/{r['id']}", {"details": "x"}, format="json").status_code,
                         400)

    def test_erasure_anonymises_everything_but_keeps_records(self):
        c, lead = self.person()
        Activity.objects.create(kind="CALL", subject="Call Asha", body="Wants evening batch", lead=lead, contact=c,
                                department=self.fad, owner=self.exec1)
        att = Attachment.objects.create(content_type_id=__import__("django.contrib.contenttypes.models", fromlist=["x"])
                                        .ContentType.objects.get_for_model(Contact).pk, object_id=c.pk,
                                        file=ContentFile(b"id", name="id.pdf"), name="id.pdf", size=2)
        r = self.new_request("ERASURE", c)
        api = self.as_(self.admin)
        preview = self.ok(api.get(f"/api/privacy/requests/{r['id']}/preview"))
        self.assertEqual(preview["anonymised"]["enquiries"], 1)
        self.ok(api.patch(f"/api/privacy/requests/{r['id']}", {"identity_verified": True}, format="json"))
        out = self.ok(api.post(f"/api/privacy/requests/{r['id']}/erase"))
        self.assertEqual(out["status"], "COMPLETED")
        self.assertEqual(out["result"]["files"], 1)
        c.refresh_from_db()
        lead.refresh_from_db()
        self.assertTrue(c.name.startswith("Erased person"))
        self.assertEqual((c.phone, c.email, c.address, c.phone_normalized), ("", "", "", ""))
        self.assertIsNotNone(c.anonymised_at)
        self.assertEqual((lead.name, lead.phone, lead.email, lead.notes), (c.name, "", "", ""))
        self.assertEqual(Activity.objects.get(lead=lead).body, "")
        self.assertFalse(Attachment.objects.filter(pk=att.pk).exists())
        self.assertTrue(Lead.objects.filter(pk=lead.pk).exists())  # still counted in reports
        self.assertTrue(ActivityLog.objects.filter(verb="privacy.erased").exists())
        # Erasing twice is harmless, and the erased person can't be re-consented.
        self.assertEqual(anonymise_contact(c), {"already": True})
        self.assertEqual(self.as_(self.admin).post("/api/privacy/consents", {
            "contact": c.pk, "purpose": "MARKETING", "granted": True}, format="json").status_code, 400)

    def test_only_an_erasure_request_erases(self):
        c, _ = self.person()
        r = self.new_request("ACCESS", c)
        self.ok(self.as_(self.admin).patch(f"/api/privacy/requests/{r['id']}", {"identity_verified": True},
                                           format="json"))
        self.assertEqual(self.as_(self.admin).post(f"/api/privacy/requests/{r['id']}/erase").status_code, 400)
        c.refresh_from_db()
        self.assertIsNone(c.anonymised_at)

    def test_request_needs_a_way_to_reach_the_person(self):
        r = self.as_(self.admin).post("/api/privacy/requests", {"kind": "GRIEVANCE", "requester_name": "X"},
                                      format="json")
        self.assertEqual(r.status_code, 400)

    def test_due_requests_notify_privacy_staff(self):
        from apps.privacy.tasks import remind_overdue_requests

        DataRequest.objects.create(number="DPR/T/1", kind="ACCESS", requester_name="A", requester_email="a@x.in",
                                   received_at=timezone.now() - timedelta(days=29))
        self.assertGreater(remind_overdue_requests(), 0)
        self.assertTrue(Notification.objects.filter(recipient=self.admin, title__startswith="Privacy request").exists())

    def test_export_skips_internal_fields(self):
        c, _ = self.person()
        data = access_export(c)
        self.assertNotIn("phone_normalized", data["person"])
        self.assertEqual(len(data["enquiries"]), 1)


class RetentionTests(PrivacyFixture):
    def test_dormant_enquiries_are_erased_but_customers_are_not(self):
        old = timezone.now() - timedelta(days=4 * 365)
        dormant, lead = self.person("Old enquiry")
        Lead.all_objects.filter(pk=lead.pk).update(status="LOST", updated_at=old)
        Contact.all_objects.filter(pk=dormant.pk).update(updated_at=old)
        live, live_lead = self.person("Still talking")
        Contact.all_objects.filter(pk=live.pk).update(updated_at=old)
        Lead.all_objects.filter(pk=live_lead.pk).update(updated_at=old)  # open enquiry: kept
        preview = retention.run(["dormant_enquiries"], dry_run=True)
        self.assertEqual(preview["dormant_enquiries"], 1)
        self.assertEqual(retention.run()["dormant_enquiries"], 1)
        dormant.refresh_from_db()
        live.refresh_from_db()
        self.assertIsNotNone(dormant.anonymised_at)
        self.assertIsNone(live.anonymised_at)
        self.assertEqual(RetentionPolicy.objects.get(key="dormant_enquiries").last_count, 1)
        self.assertEqual(retention.run()["dormant_enquiries"], 0)  # idempotent

    def test_inactive_policy_is_skipped_and_limits_are_checked(self):
        api = self.as_(self.admin)
        rows = self.ok(api.get("/api/privacy/retention"))
        self.assertEqual({r["key"] for r in rows}, {r.key for r in retention.RULES})
        self.assertEqual(api.patch("/api/privacy/retention", {"key": "read_notifications", "keep_days": 1},
                                   format="json").status_code, 400)
        self.ok(api.patch("/api/privacy/retention", {"key": "read_notifications", "active": False}, format="json"))
        Notification.objects.create(recipient=self.admin, title="old", read_at=timezone.now())
        Notification.objects.filter(title="old").update(created_at=timezone.now() - timedelta(days=400))
        self.assertNotIn("read_notifications", retention.run())
        self.ok(api.post("/api/privacy/retention", {"key": "read_notifications"}, format="json"))
        self.assertFalse(Notification.objects.filter(title="old").exists())


class BreachAndNoticeTests(PrivacyFixture):
    def test_breach_log_and_board_deadline(self):
        api = self.as_(self.admin)
        b = self.ok(api.post("/api/privacy/breaches", {"title": "Laptop stolen", "severity": "HIGH",
                                                       "data_categories": "names, phones"}, format="json"), 201)
        self.assertTrue(b["number"].startswith("BR/"))
        self.assertIsNotNone(b["board_due_at"])
        future = (timezone.now() + timedelta(days=2)).isoformat()
        self.assertEqual(api.patch(f"/api/privacy/breaches/{b['id']}", {"detected_at": future}, format="json")
                         .status_code, 400)
        closed = self.ok(api.patch(f"/api/privacy/breaches/{b['id']}", {"status": "CLOSED"}, format="json"))
        self.assertIsNotNone(closed["closed_at"])
        self.assertEqual(self.as_(self.fad_head).post("/api/privacy/breaches", {"title": "x"}, format="json")
                         .status_code, 403)

    def test_notice_publishing_freezes_it_and_is_public(self):
        api = self.as_(self.admin)
        self.assertIsNone(self.client.get("/api/privacy/notice").json()["version"])
        n = self.ok(api.post("/api/privacy/notices", {"version": "1.0", "body": "We collect…"}, format="json"), 201)
        self.ok(api.post(f"/api/privacy/notices/{n['id']}/publish"))
        self.assertEqual(api.patch(f"/api/privacy/notices/{n['id']}", {"body": "changed"}, format="json")
                         .status_code, 400)
        public = self.client.get("/api/privacy/notice").json()
        self.assertEqual(public["version"], "1.0")
        c, _ = self.person()
        self.ok(api.post("/api/privacy/consents", {"contact": c.pk, "purpose": "MARKETING", "granted": True},
                         format="json"), 201)
        self.assertEqual(ConsentRecord.objects.get(contact=c).notice_version, "1.0")
        self.assertEqual(PrivacyNotice.current().version, "1.0")
