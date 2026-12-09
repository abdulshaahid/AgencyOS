"""Authentication security: lockout, login history, MFA, mandatory enrolment, sessions and mobile tokens."""

from datetime import timedelta

import pyotp
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import LoginEvent, MFADevice, User, UserSession
from apps.core.models import ActivityLog, FeatureFlag

PW = "Str0ng-pass!"


def login(c, email, password=PW):
    return c.post("/api/auth/login", {"email": email, "password": password}, format="json")


def totp_now(user, offset=0):
    secret = MFADevice.objects.get(user=user).secret
    return pyotp.TOTP(secret).at(timezone.now() + timedelta(seconds=offset))


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.emp = User.objects.create_user(email="emp@x.dev", password=PW, first_name="Emp", role="EMPLOYEE")
        cls.admin = User.objects.create_user(email="admin@x.dev", password=PW, first_name="Ad", role="ADMIN")

    def enrol(self, user):
        c = APIClient()
        c.force_authenticate(user)
        setup = c.post("/api/auth/mfa/setup").data
        self.assertIn("<svg", setup["qr_svg"])
        code = pyotp.TOTP(setup["secret"]).now()
        r = c.post("/api/auth/mfa/confirm", {"code": code}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(len(r.data["recovery_codes"]), 10)
        # Move the replay window past the enrolment code.
        MFADevice.objects.filter(user=user).update(last_used_step=0)
        return r.data["recovery_codes"]


class LockoutTests(Base):
    def test_five_failures_lock_the_account(self):
        c = APIClient()
        for _ in range(5):
            self.assertEqual(login(c, "emp@x.dev", "wrong").status_code, 400)
        r = login(c, "emp@x.dev", "wrong")
        self.emp.refresh_from_db()
        self.assertTrue(self.emp.is_locked)
        # Even the right password is refused while locked
        r = login(c, "emp@x.dev")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.data["code"], "locked")
        self.assertTrue(ActivityLog.objects.filter(verb="auth.locked_out").exists())

    def test_lock_expires(self):
        User.objects.filter(pk=self.emp.pk).update(locked_until=timezone.now() - timedelta(seconds=1))
        self.assertEqual(login(APIClient(), "emp@x.dev").status_code, 200)

    def test_admin_can_unlock(self):
        User.objects.filter(pk=self.emp.pk).update(locked_until=timezone.now() + timedelta(minutes=10))
        c = APIClient()
        c.force_authenticate(self.admin)
        self.assertEqual(c.post(f"/api/users/{self.emp.pk}/unlock").status_code, 200)
        self.assertEqual(login(APIClient(), "emp@x.dev").status_code, 200)

    def test_login_history_is_recorded(self):
        login(APIClient(), "emp@x.dev", "wrong")
        c = APIClient()
        login(c, "emp@x.dev")
        outcomes = list(LoginEvent.objects.filter(user=self.emp).values_list("outcome", flat=True))
        self.assertIn(LoginEvent.Outcome.FAILED, outcomes)
        self.assertIn(LoginEvent.Outcome.SUCCESS, outcomes)
        hist = c.get("/api/auth/login-history").data
        self.assertGreaterEqual(len(hist), 2)

    def test_unknown_email_gives_same_error(self):
        r = login(APIClient(), "nobody@x.dev")
        self.assertEqual(r.data["code"], "invalid_credentials")


class MfaTests(Base):
    def test_login_requires_second_factor_after_enrolment(self):
        self.enrol(self.emp)
        c = APIClient()
        r = login(c, "emp@x.dev")
        self.assertTrue(r.data["mfa_required"])
        self.assertEqual(c.get("/api/auth/me").status_code, 403)  # not signed in yet
        bad = c.post("/api/auth/login/mfa", {"mfa_token": r.data["mfa_token"], "code": "000000"}, format="json")
        self.assertEqual(bad.status_code, 400)
        ok = c.post("/api/auth/login/mfa", {"mfa_token": r.data["mfa_token"], "code": totp_now(self.emp)},
                    format="json")
        self.assertEqual(ok.status_code, 200, ok.data)
        self.assertEqual(c.get("/api/auth/me").status_code, 200)

    def test_development_test_code_signs_in_only_in_development(self):
        from unittest import mock

        from django.conf import settings
        from django.test import override_settings

        self.enrol(self.emp)
        with mock.patch.dict(settings.SECURITY, {"MFA_TEST_CODE": "000000"}):
            for env, expected in (("production", 400), ("staging", 400), ("development", 200)):
                with override_settings(APP_ENV=env):
                    c = APIClient()
                    t = login(c, "emp@x.dev").data["mfa_token"]
                    r = c.post("/api/auth/login/mfa", {"mfa_token": t, "code": "000000"}, format="json")
                    self.assertEqual(r.status_code, expected, env)
        c = APIClient()  # and not at all once the setting is empty, as in every automated test run
        t = login(c, "emp@x.dev").data["mfa_token"]
        self.assertEqual(c.post("/api/auth/login/mfa", {"mfa_token": t, "code": "000000"}, format="json").status_code,
                         400)

    def test_totp_code_cannot_be_replayed(self):
        self.enrol(self.emp)
        code = totp_now(self.emp)
        c1, c2 = APIClient(), APIClient()
        t1 = login(c1, "emp@x.dev").data["mfa_token"]
        t2 = login(c2, "emp@x.dev").data["mfa_token"]
        self.assertEqual(c1.post("/api/auth/login/mfa", {"mfa_token": t1, "code": code}, format="json").status_code, 200)
        self.assertEqual(c2.post("/api/auth/login/mfa", {"mfa_token": t2, "code": code}, format="json").status_code, 400)

    def test_recovery_code_works_once(self):
        codes = self.enrol(self.emp)
        c = APIClient()
        t = login(c, "emp@x.dev").data["mfa_token"]
        self.assertEqual(c.post("/api/auth/login/mfa", {"mfa_token": t, "code": codes[0]}, format="json").status_code, 200)
        c2 = APIClient()
        t2 = login(c2, "emp@x.dev").data["mfa_token"]
        self.assertEqual(c2.post("/api/auth/login/mfa", {"mfa_token": t2, "code": codes[0]}, format="json").status_code,
                         400)

    def test_tampered_challenge_rejected(self):
        self.enrol(self.emp)
        r = APIClient().post("/api/auth/login/mfa", {"mfa_token": "forged", "code": "123456"}, format="json")
        self.assertEqual(r.data["code"], "mfa_expired")

    def test_secret_is_encrypted_at_rest(self):
        self.enrol(self.emp)
        from django.db import connection

        with connection.cursor() as cur:
            cur.execute("SELECT secret FROM accounts_mfadevice WHERE user_id = %s", [self.emp.pk])
            raw = cur.fetchone()[0]
        self.assertNotEqual(raw, MFADevice.objects.get(user=self.emp).secret)

    def test_admin_reset_mfa(self):
        self.enrol(self.emp)
        c = APIClient()
        c.force_authenticate(self.admin)
        self.assertEqual(c.post(f"/api/users/{self.emp.pk}/reset-mfa").status_code, 204)
        self.assertFalse(MFADevice.objects.filter(user=self.emp).exists())
        self.assertTrue(login(APIClient(), "emp@x.dev").data.get("id"))


class MandatoryMfaTests(Base):
    @override_settings(SECURITY={**__import__("django.conf").conf.settings.SECURITY,
                                 "MFA_REQUIRED_FOR_PRIVILEGED": True})
    def test_privileged_user_must_enrol_before_using_the_api(self):
        c = APIClient()
        r = login(c, "admin@x.dev")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["mfa"]["setup_required"])
        blocked = c.get("/api/projects")
        self.assertEqual(blocked.status_code, 403)
        self.assertEqual(blocked.json()["code"], "mfa_setup_required")
        setup = c.post("/api/auth/mfa/setup")
        self.assertEqual(setup.status_code, 200)
        done = c.post("/api/auth/mfa/confirm", {"code": pyotp.TOTP(setup.data["secret"]).now()}, format="json")
        self.assertEqual(done.status_code, 200)
        self.assertEqual(c.get("/api/projects").status_code, 200)

    def test_employee_is_not_forced(self):
        c = APIClient()
        r = login(c, "emp@x.dev")
        self.assertFalse(r.data["mfa"]["setup_required"])
        self.assertEqual(c.get("/api/projects").status_code, 200)


class SessionTests(Base):
    def test_sessions_listed_and_revocable(self):
        a, b = APIClient(), APIClient()
        login(a, "emp@x.dev")
        login(b, "emp@x.dev")
        sessions = a.get("/api/auth/sessions").data
        rows = sessions["results"] if isinstance(sessions, dict) else sessions
        self.assertEqual(len(rows), 2)
        other = next(s for s in rows if not s["is_current"])
        self.assertEqual(a.post(f"/api/auth/sessions/{other['id']}/revoke").status_code, 204)
        self.assertEqual(b.get("/api/auth/me").status_code, 403)
        self.assertEqual(a.get("/api/auth/me").status_code, 200)

    def test_password_change_signs_out_other_sessions(self):
        a, b = APIClient(), APIClient()
        login(a, "emp@x.dev")
        login(b, "emp@x.dev")
        r = a.post("/api/auth/password", {"current_password": PW, "new_password": "An0ther-pass!"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(b.get("/api/auth/me").status_code, 403)
        self.assertEqual(a.get("/api/auth/me").status_code, 200)

    def test_idle_session_expires(self):
        c = APIClient()
        login(c, "emp@x.dev")
        UserSession.objects.update(last_seen_at=timezone.now() - timedelta(days=2))
        self.assertEqual(c.get("/api/auth/me").status_code, 403)

    def test_cannot_revoke_someone_elses_session(self):
        a = APIClient()
        login(a, "admin@x.dev")
        theirs = UserSession.objects.get(user=self.admin)
        c = APIClient()
        login(c, "emp@x.dev")
        self.assertEqual(c.post(f"/api/auth/sessions/{theirs.pk}/revoke").status_code, 404)


class MobileTokenTests(Base):
    def setUp(self):
        FeatureFlag.objects.filter(key="mobile-app").update(enabled=True)

    def obtain(self, email="emp@x.dev"):
        return APIClient().post("/api/auth/token", {"email": email, "password": PW, "device_name": "Pixel"},
                                format="json")

    def test_obtain_refresh_revoke(self):
        r = self.obtain()
        self.assertEqual(r.status_code, 200, r.data)
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        self.assertEqual(c.get("/api/auth/me").status_code, 200)
        ref = APIClient().post("/api/auth/token/refresh", {"refresh": r.data["refresh"]}, format="json")
        self.assertEqual(ref.status_code, 200, ref.data)
        # The rotated-out refresh token can't be used again
        again = APIClient().post("/api/auth/token/refresh", {"refresh": r.data["refresh"]}, format="json")
        self.assertEqual(again.status_code, 400)
        self.assertEqual(c.post("/api/auth/token/revoke").status_code, 204)
        gone = c.get("/api/auth/me")
        self.assertIn(gone.status_code, (401, 403))
        self.assertIn("signed out", str(gone.data["detail"]))
        dead = APIClient().post("/api/auth/token/refresh", {"refresh": ref.data["refresh"]}, format="json")
        self.assertIn(dead.data["code"], ("session_revoked", "token_invalid"))

    def test_mobile_disabled_by_feature_flag(self):
        FeatureFlag.objects.filter(key="mobile-app").update(enabled=False)
        self.assertEqual(self.obtain().status_code, 403)

    def test_privileged_without_mfa_cannot_use_mobile(self):
        self.assertEqual(self.obtain("admin@x.dev").status_code, 403)
