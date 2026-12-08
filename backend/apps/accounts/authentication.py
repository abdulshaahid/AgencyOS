from datetime import timedelta

from django.utils import timezone
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed

from .models import UserSession


class SessionBoundJWTAuthentication(JWTAuthentication):
    """Bearer tokens for the mobile app. Every token carries ``sid``; revoking that device session
    invalidates its access tokens immediately (refresh tokens are blacklisted too)."""

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        sid = validated_token.get("sid")
        sess = UserSession.objects.filter(pk=sid, user=user).only("revoked_at", "last_seen_at").first() if sid else None
        if sess is None or sess.revoked_at:
            raise AuthenticationFailed("This device has been signed out.", code="session_revoked")
        if timezone.now() - sess.last_seen_at > timedelta(seconds=60):
            UserSession.objects.filter(pk=sess.pk).update(last_seen_at=timezone.now())
        return user
