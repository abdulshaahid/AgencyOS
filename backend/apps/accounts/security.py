"""Authentication rules: lockout, login history, MFA (TOTP + recovery codes) and session tracking."""

import hashlib
import io
import secrets
from datetime import timedelta

import pyotp
import qrcode
import qrcode.image.svg
from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.sessions.models import Session
from django.core import signing
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException

from apps.core import context

from .models import LoginEvent, MFADevice, RecoveryCode, User, UserSession

SEC = settings.SECURITY
MFA_SALT = "fb360.mfa-challenge"


class AuthFailed(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Invalid email or password."
    default_code = "invalid_credentials"

    def __init__(self, detail=None, code=None):
        super().__init__(detail, code)
        self.default_code = code or self.default_code


def record(user, email, outcome, channel=LoginEvent.Channel.WEB) -> LoginEvent:
    ctx = context.current()
    return LoginEvent.objects.create(user=user, email=(email or "")[:254], outcome=outcome, channel=channel,
                                     ip=ctx.ip if ctx else None, user_agent=ctx.user_agent if ctx else "")


def _register_failure(user: User) -> None:
    window = timezone.now() - timedelta(minutes=SEC["LOCKOUT_WINDOW_MINUTES"])
    recent = LoginEvent.objects.filter(user=user, outcome__in=[LoginEvent.Outcome.FAILED, LoginEvent.Outcome.MFA_FAILED],
                                       created_at__gte=window).count()
    fields = {"failed_login_count": user.failed_login_count + 1}
    if recent >= SEC["LOCKOUT_THRESHOLD"]:
        fields["locked_until"] = timezone.now() + timedelta(minutes=SEC["LOCKOUT_MINUTES"])
        from apps.core.services import log_activity

        log_activity(None, "auth.locked_out", user, label=user.email, failures=recent)
    User.objects.filter(pk=user.pk).update(**fields)


def check_credentials(request, email: str, password: str, channel=LoginEvent.Channel.WEB) -> User:
    """Return the user for valid credentials, applying lockout and recording every attempt."""
    email = (email or "").strip().lower()
    if not email or not password:
        raise AuthFailed("Email and password are required.", "invalid")
    candidate = User.objects.filter(email__iexact=email).first()
    if candidate and candidate.is_locked:
        record(candidate, email, LoginEvent.Outcome.LOCKED, channel)
        minutes = max(1, int((candidate.locked_until - timezone.now()).total_seconds() // 60) + 1)
        raise AuthFailed(f"Too many failed attempts. Try again in {minutes} minute{'s' if minutes > 1 else ''}.",
                         "locked")
    user = authenticate(request, email=email, password=password)
    if user is None:
        if candidate and not candidate.is_active and candidate.check_password(password):
            record(candidate, email, LoginEvent.Outcome.INACTIVE, channel)
            raise AuthFailed("This account has been deactivated.", "inactive")
        record(candidate, email, LoginEvent.Outcome.FAILED, channel)
        if candidate:
            _register_failure(candidate)
        raise AuthFailed()
    return user


def clear_failures(user: User) -> None:
    if user.failed_login_count or user.locked_until:
        User.objects.filter(pk=user.pk).update(failed_login_count=0, locked_until=None)


# --- MFA ------------------------------------------------------------------------------------------

def mfa_enrolled(user) -> bool:
    return MFADevice.objects.filter(user=user, confirmed_at__isnull=False).exists()


def mfa_required(user) -> bool:
    from apps.rbac.engine import access_for

    return SEC["MFA_REQUIRED_FOR_PRIVILEGED"] and access_for(user).is_privileged


def challenge_token(user, channel: str) -> str:
    return signing.dumps({"u": user.pk, "c": channel}, salt=MFA_SALT)


def read_challenge(token: str) -> tuple[User, str]:
    try:
        data = signing.loads(token or "", salt=MFA_SALT, max_age=SEC["MFA_CHALLENGE_SECONDS"])
    except signing.BadSignature:
        raise AuthFailed("Your sign-in attempt expired. Enter your password again.", "mfa_expired")
    user = User.objects.filter(pk=data.get("u"), is_active=True).first()
    if user is None:
        raise AuthFailed("Your sign-in attempt expired. Enter your password again.", "mfa_expired")
    return user, data.get("c", LoginEvent.Channel.WEB)


def _totp(device: MFADevice) -> pyotp.TOTP:
    return pyotp.TOTP(device.secret, issuer=SEC["MFA_ISSUER"])


def _test_code(code: str) -> bool:
    """The development-only fixed code (settings.SECURITY["MFA_TEST_CODE"]); never set outside development."""
    fixed = SEC.get("MFA_TEST_CODE") or ""
    return bool(fixed) and settings.APP_ENV == "development" and secrets.compare_digest(code, fixed)


def _hash_code(user, code: str) -> str:
    return hashlib.sha256(f"{user.pk}:{code.replace('-', '').lower()}".encode()).hexdigest()


@transaction.atomic
def verify_second_factor(user, code: str) -> bool:
    """Accept a current TOTP code (once) or an unused recovery code."""
    code = (code or "").strip().replace(" ", "")
    device = MFADevice.objects.select_for_update().filter(user=user, confirmed_at__isnull=False).first()
    if device is None or not code:
        return False
    if _test_code(code):
        return True
    if code.isdigit() and len(code) == 6:
        totp = _totp(device)
        now = timezone.now()
        for drift in (0, -1, 1):
            at = now + timedelta(seconds=30 * drift)
            step = totp.timecode(at)
            if step > device.last_used_step and totp.verify(code, for_time=at):
                device.last_used_step = step
                device.save(update_fields=["last_used_step"])
                return True
        return False
    rc = RecoveryCode.objects.select_for_update().filter(user=user, code_hash=_hash_code(user, code),
                                                         used_at__isnull=True).first()
    if rc:
        rc.used_at = timezone.now()
        rc.save(update_fields=["used_at"])
        return True
    return False


def start_enrolment(user) -> dict:
    secret = pyotp.random_base32()
    MFADevice.objects.update_or_create(user=user, defaults={"secret": secret, "confirmed_at": None,
                                                            "last_used_step": 0})
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name=SEC["MFA_ISSUER"])
    img = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage, box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return {"secret": secret, "otpauth_uri": uri, "qr_svg": buf.getvalue().decode()}


@transaction.atomic
def confirm_enrolment(user, code: str) -> list[str] | None:
    device = MFADevice.objects.select_for_update().filter(user=user).first()
    code = (code or "").strip()
    if device is None or not (_test_code(code) or _totp(device).verify(code, valid_window=1)):
        return None
    device.confirmed_at = timezone.now()
    device.last_used_step = _totp(device).timecode(timezone.now())
    device.save(update_fields=["confirmed_at", "last_used_step"])
    return regenerate_recovery_codes(user)


def regenerate_recovery_codes(user) -> list[str]:
    RecoveryCode.objects.filter(user=user).delete()
    codes = [f"{secrets.token_hex(3)}-{secrets.token_hex(3)}" for _ in range(10)]
    RecoveryCode.objects.bulk_create([RecoveryCode(user=user, code_hash=_hash_code(user, c)) for c in codes])
    return codes


def disable_mfa(user) -> None:
    MFADevice.objects.filter(user=user).delete()
    RecoveryCode.objects.filter(user=user).delete()


# --- Sessions -------------------------------------------------------------------------------------

def track_web_session(request, user) -> UserSession | None:
    key = request.session.session_key if hasattr(request, "session") else None
    if not key:
        return None
    ctx = context.current()
    ua = (ctx.user_agent if ctx else request.META.get("HTTP_USER_AGENT", ""))[:300]
    sess, _ = UserSession.objects.update_or_create(
        session_key=key,
        defaults={"user": user, "kind": UserSession.Kind.WEB, "ip": ctx.ip if ctx else None, "user_agent": ua,
                  "device_name": describe_agent(ua), "last_seen_at": timezone.now(), "revoked_at": None},
    )
    request.session["fb_session_id"] = sess.pk
    if mfa_required(user) and not mfa_enrolled(user):
        request.session["mfa_setup_required"] = True
    return sess


def describe_agent(ua: str) -> str:
    ua_l = ua.lower()
    browser = next((b for k, b in (("edg/", "Edge"), ("chrome/", "Chrome"), ("firefox/", "Firefox"),
                                   ("safari/", "Safari"), ("okhttp", "Android app"), ("expo", "Mobile app"))
                    if k in ua_l), "Browser")
    os_name = next((o for k, o in (("windows", "Windows"), ("mac os", "macOS"), ("iphone", "iOS"), ("android", "Android"),
                                   ("linux", "Linux")) if k in ua_l), "")
    return f"{browser} on {os_name}" if os_name else browser


def revoke(sess: UserSession) -> None:
    if sess.revoked_at:
        return
    sess.revoked_at = timezone.now()
    sess.save(update_fields=["revoked_at"])
    if sess.session_key:
        Session.objects.filter(session_key=sess.session_key).delete()
    if sess.refresh_jti:
        from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

        for tok in OutstandingToken.objects.filter(jti=sess.refresh_jti):
            BlacklistedToken.objects.get_or_create(token=tok)


def revoke_all(user, except_session_id: int | None = None) -> int:
    n = 0
    for s in UserSession.objects.filter(user=user, revoked_at__isnull=True).exclude(pk=except_session_id):
        revoke(s)
        n += 1
    return n
