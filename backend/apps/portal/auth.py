"""Portal sessions: ``Authorization: Portal <token>``, a signed, timestamped token naming the account and its
``token_version``. Logging out, a password change or disabling the account bumps the version, which kills every
outstanding token at once."""

from django.core import signing
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission

from .models import PortalAccount

SALT = "fyndbiz.portal.session"
MAX_AGE = 12 * 60 * 60


def issue(account: PortalAccount) -> str:
    return signing.dumps({"a": account.pk, "v": account.token_version}, salt=SALT, compress=True)


class PortalUser:
    """What ``request.user`` is on portal endpoints. Never a staff user, never ``is_staff``."""

    is_authenticated = True
    is_active = True
    is_staff = is_superuser = False
    pk = id = None

    def __init__(self, account: PortalAccount):
        self.account = account


class PortalAuthentication(BaseAuthentication):
    keyword = b"portal"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != self.keyword:
            return None
        if len(parts) != 2:
            raise AuthenticationFailed("Malformed portal token.")
        try:
            data = signing.loads(parts[1].decode(), salt=SALT, max_age=MAX_AGE)
        except signing.SignatureExpired:
            raise AuthenticationFailed("Your session has expired. Please sign in again.")
        except (signing.BadSignature, UnicodeDecodeError):
            raise AuthenticationFailed("Invalid portal token.")
        acc = PortalAccount.objects.select_related("contact", "client").filter(pk=data.get("a")).first()
        if acc is None or acc.status != PortalAccount.Status.ACTIVE or acc.token_version != data.get("v"):
            raise AuthenticationFailed("Your session has ended. Please sign in again.")
        return PortalUser(acc), None

    def authenticate_header(self, request):
        return "Portal"


class IsPortalUser(BasePermission):
    message = "Sign in to the portal."

    def has_permission(self, request, view):
        from apps.core.models import FeatureFlag

        if not FeatureFlag.objects.filter(key="client-portal", enabled=True).exists():
            self.message = "The portal isn't available."
            return False
        return isinstance(request.user, PortalUser)
