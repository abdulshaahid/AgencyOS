from datetime import timedelta

from django.conf import settings
from django.contrib.auth import logout
from django.http import JsonResponse
from django.utils import timezone

from .models import UserSession

# While a privileged user still has to enrol in MFA, only these endpoints work.
MFA_SETUP_ALLOWED = ("/api/auth/me", "/api/auth/mfa", "/api/auth/logout", "/api/auth/csrf", "/api/health")


class SessionSecurityMiddleware:
    """Web sessions: revocation, idle timeout, last-seen tracking and mandatory MFA enrolment."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            sid = request.session.get("fb_session_id")
            if sid:
                sess = UserSession.objects.filter(pk=sid).only("revoked_at", "last_seen_at").first()
                now = timezone.now()
                idle = timedelta(minutes=settings.SECURITY["SESSION_IDLE_MINUTES"])
                if sess is None or sess.revoked_at or now - sess.last_seen_at > idle:
                    if sess and not sess.revoked_at:
                        UserSession.objects.filter(pk=sid).update(revoked_at=now)
                    logout(request)
                elif now - sess.last_seen_at > timedelta(seconds=60):
                    UserSession.objects.filter(pk=sid).update(last_seen_at=now)
            if (request.user.is_authenticated and request.session.get("mfa_setup_required")
                    and request.path.startswith("/api/") and not request.path.startswith(MFA_SETUP_ALLOWED)):
                return JsonResponse({"detail": "Set up two-factor authentication to continue.",
                                     "code": "mfa_setup_required"}, status=403)
        return self.get_response(request)
