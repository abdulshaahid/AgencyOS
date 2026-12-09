from django.contrib.auth import login, logout, update_session_auth_hash
from django.db.models import Count, Prefetch, Q
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.flags import is_enabled
from apps.core.models import Notification
from apps.core.services import diff_instance, log_activity, notify, snapshot
from apps.orgs.models import BusinessUnit, Department, Team
from apps.rbac.engine import access_for
from apps.rbac.models import Role, UserDepartmentAccess, UserRole
from apps.rbac.services import ensure_can_manage_user, set_user_roles

from . import security
from .models import LoginEvent, User, UserSession
from .serializers import (
    LoginEventSerializer,
    MeSerializer,
    PasswordChangeSerializer,
    ProfileUpdateSerializer,
    UserSerializer,
    UserSessionSerializer,
    UserWriteSerializer,
)

ROLE_PREFETCH = Prefetch("role_assignments",
                         queryset=UserRole.objects.select_related("role", "department", "business_unit", "team"))


class LoginThrottle(AnonRateThrottle):
    scope = "login"


class MfaThrottle(AnonRateThrottle):
    scope = "mfa"


def _me(request, user):
    user = User.objects.select_related("department", "business_unit", "team", "manager", "organisation") \
        .prefetch_related(ROLE_PREFETCH).get(pk=user.pk)
    return MeSerializer(user, context={"request": request}).data


def _complete_web_login(request, user, channel=LoginEvent.Channel.WEB):
    login(request, user)  # signal → security.track_web_session
    security.clear_failures(user)
    security.record(user, user.email, LoginEvent.Outcome.SUCCESS, channel)
    log_activity(user, "auth.login", user)
    return Response(_me(request, user))


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrfToken": get_token(request)})


class LoginView(APIView):
    """Password step. Users with an authenticator get an ``mfa_token`` to complete with /auth/login/mfa."""

    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]

    def post(self, request):
        user = security.check_credentials(request, request.data.get("email"), request.data.get("password") or "")
        if security.mfa_enrolled(user):
            return Response({"mfa_required": True,
                             "mfa_token": security.challenge_token(user, LoginEvent.Channel.WEB)})
        return _complete_web_login(request, user)


class LoginMfaView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [MfaThrottle]

    def post(self, request):
        user, _channel = security.read_challenge(request.data.get("mfa_token"))
        if user.is_locked:
            raise security.AuthFailed("Too many failed attempts. Try again later.", "locked")
        if not security.verify_second_factor(user, request.data.get("code", "")):
            security.record(user, user.email, LoginEvent.Outcome.MFA_FAILED)
            security._register_failure(user)
            raise ValidationError({"code": "That code isn't right. Check your authenticator app and try again."})
        return _complete_web_login(request, user)


class LogoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        if request.user.is_authenticated:
            sid = request.session.get("fb_session_id")
            if sid:
                UserSession.objects.filter(pk=sid).update(revoked_at=timezone.now())
            security.record(request.user, request.user.email, LoginEvent.Outcome.LOGOUT)
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    def get(self, request):
        return Response(_me(request, request.user))

    def patch(self, request):
        ser = ProfileUpdateSerializer(request.user, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(_me(request, request.user))


class ChangePasswordView(APIView):
    def post(self, request):
        ser = PasswordChangeSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        request.user.set_password(ser.validated_data["new_password"])
        request.user.password_changed_at = timezone.now()
        request.user.save(update_fields=["password", "password_changed_at"])
        update_session_auth_hash(request, request.user)
        # A password change signs every other browser and device out.
        security.revoke_all(request.user, except_session_id=request.session.get("fb_session_id"))
        log_activity(request.user, "auth.password_changed", request.user)
        return Response({"detail": "Password updated. Other sessions have been signed out."})


# --- MFA ------------------------------------------------------------------------------------------

class MfaStatusView(APIView):
    def get(self, request):
        from .models import RecoveryCode

        return Response({
            "enrolled": security.mfa_enrolled(request.user),
            "required": security.mfa_required(request.user),
            "recovery_codes_left": RecoveryCode.objects.filter(user=request.user, used_at__isnull=True).count(),
        })


class MfaSetupView(APIView):
    """Start enrolment: returns a fresh secret and QR code (replaces any unconfirmed one)."""

    def post(self, request):
        if security.mfa_enrolled(request.user):
            raise ValidationError({"detail": "Two-factor authentication is already on. Turn it off first to "
                                             "move to a new device."})
        return Response(security.start_enrolment(request.user))


class MfaConfirmView(APIView):
    throttle_classes = [UserRateThrottle]

    def post(self, request):
        codes = security.confirm_enrolment(request.user, request.data.get("code", ""))
        if codes is None:
            raise ValidationError({"code": "That code isn't right. Make sure your phone's clock is correct."})
        request.session.pop("mfa_setup_required", None)
        log_activity(request.user, "auth.mfa_enabled", request.user)
        return Response({"recovery_codes": codes})


class MfaDisableView(APIView):
    def post(self, request):
        if security.mfa_required(request.user):
            raise PermissionDenied("Your role requires two-factor authentication, so it can't be turned off.")
        if not request.user.check_password(request.data.get("password") or ""):
            raise ValidationError({"password": "Password is incorrect."})
        security.disable_mfa(request.user)
        log_activity(request.user, "auth.mfa_disabled", request.user)
        return Response(status=204)


class MfaRecoveryCodesView(APIView):
    def post(self, request):
        if not security.verify_second_factor(request.user, request.data.get("code", "")):
            raise ValidationError({"code": "Enter a current code from your authenticator app."})
        log_activity(request.user, "auth.recovery_codes_regenerated", request.user)
        return Response({"recovery_codes": security.regenerate_recovery_codes(request.user)})


# --- Sessions and history -------------------------------------------------------------------------

class MySessionsViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = UserSessionSerializer
    pagination_class = None

    def get_queryset(self):
        return UserSession.objects.filter(user=self.request.user, revoked_at__isnull=True)

    @action(detail=True, methods=["post"])
    def revoke(self, request, pk=None):
        sess = self.get_object()
        security.revoke(sess)
        log_activity(request.user, "auth.session_revoked", request.user, session=sess.pk, device=sess.device_name)
        return Response(status=204)

    @action(detail=False, methods=["post"], url_path="revoke-others")
    def revoke_others(self, request):
        n = security.revoke_all(request.user, except_session_id=request.session.get("fb_session_id"))
        log_activity(request.user, "auth.sessions_revoked", request.user, count=n)
        return Response({"revoked": n})


class MyLoginHistoryView(APIView):
    def get(self, request):
        qs = LoginEvent.objects.filter(user=request.user)[:50]
        return Response(LoginEventSerializer(qs, many=True).data)


# --- Mobile (JWT) ---------------------------------------------------------------------------------

def _issue_tokens(request, user, device_name: str):
    if not is_enabled("mobile-app", user):
        raise PermissionDenied("Mobile app access isn't enabled for your department yet.")
    from apps.core import context

    ctx = context.current()
    sess = UserSession.objects.create(user=user, kind=UserSession.Kind.MOBILE, device_name=device_name[:120] or
                                      "Mobile device", ip=ctx.ip if ctx else None,
                                      user_agent=ctx.user_agent if ctx else "")
    refresh = RefreshToken.for_user(user)
    refresh["sid"] = sess.pk
    sess.refresh_jti = refresh["jti"]
    sess.save(update_fields=["refresh_jti"])
    security.clear_failures(user)
    security.record(user, user.email, LoginEvent.Outcome.SUCCESS, LoginEvent.Channel.MOBILE)
    log_activity(user, "auth.login", user, channel="mobile", device=sess.device_name)
    return Response({"access": str(refresh.access_token), "refresh": str(refresh), "session_id": sess.pk})


class TokenObtainView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [LoginThrottle]

    def post(self, request):
        user = security.check_credentials(request, request.data.get("email"), request.data.get("password") or "",
                                          LoginEvent.Channel.MOBILE)
        if security.mfa_enrolled(user):
            return Response({"mfa_required": True,
                             "mfa_token": security.challenge_token(user, LoginEvent.Channel.MOBILE)})
        if security.mfa_required(user):
            raise PermissionDenied("Set up two-factor authentication on the web app before signing in on mobile.")
        return _issue_tokens(request, user, request.data.get("device_name") or "")


class TokenMfaView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [MfaThrottle]

    def post(self, request):
        user, _ = security.read_challenge(request.data.get("mfa_token"))
        if not security.verify_second_factor(user, request.data.get("code", "")):
            security.record(user, user.email, LoginEvent.Outcome.MFA_FAILED, LoginEvent.Channel.MOBILE)
            security._register_failure(user)
            raise ValidationError({"code": "That code isn't right."})
        return _issue_tokens(request, user, request.data.get("device_name") or "")


class TokenRefreshView(APIView):
    """Rotates the refresh token. The old one is blacklisted; revoked devices can't refresh."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        from rest_framework_simplejwt.serializers import TokenRefreshSerializer

        try:
            old = RefreshToken(request.data.get("refresh") or "")
        except TokenError:
            raise security.AuthFailed("Your session has expired. Sign in again.", "token_invalid")
        sess = UserSession.objects.filter(pk=old.get("sid"), revoked_at__isnull=True).first()
        if sess is None or not sess.user.is_active:
            raise security.AuthFailed("This device has been signed out.", "session_revoked")
        ser = TokenRefreshSerializer(data={"refresh": str(old)})
        try:
            ser.is_valid(raise_exception=True)
        except (TokenError, serializers.ValidationError):
            raise security.AuthFailed("Your session has expired. Sign in again.", "token_invalid")
        new_refresh = ser.validated_data.get("refresh")
        if new_refresh:
            sess.refresh_jti = RefreshToken(new_refresh)["jti"]
        sess.last_seen_at = timezone.now()
        sess.save(update_fields=["refresh_jti", "last_seen_at"])
        return Response(ser.validated_data)


class TokenRevokeView(APIView):
    """Sign this device out (called by the app's sign-out button)."""

    def post(self, request):
        auth = request.auth
        sid = auth.get("sid") if auth is not None and hasattr(auth, "get") else None
        sess = UserSession.objects.filter(pk=sid, user=request.user).first() if sid else None
        if sess:
            security.revoke(sess)
        return Response(status=204)


# --- People directory -----------------------------------------------------------------------------

class UserViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                  mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """People directory, scoped by ``people.view``; account changes need ``people.edit`` over the person."""

    search_fields = ["first_name", "last_name", "email", "job_title", "employee_code"]
    ordering_fields = ["first_name", "joined_on"]
    filterset_fields = {"department": ["exact"], "business_unit": ["exact"], "team": ["exact"],
                        "manager": ["exact"], "is_active": ["exact"]}

    @property
    def access(self):
        return access_for(self.request.user)

    def get_queryset(self):
        acc, params = self.access, self.request.query_params
        qs = (
            User.objects.select_related("department", "business_unit", "team", "manager")
            .prefetch_related(ROLE_PREFETCH)
            .annotate(direct_report_count=Count("direct_reports", filter=Q(direct_reports__is_active=True)))
        )
        if not acc.has("people.view"):
            qs = qs.filter(pk=self.request.user.pk)
        else:
            qs = acc.filter(qs, "view")
        can_see_inactive = acc.has("people.edit")
        if not can_see_inactive:
            qs = qs.filter(is_active=True)
        elif self.action == "list" and "is_active" not in params and params.get("include_inactive") != "1":
            qs = qs.filter(is_active=True)
        if params.get("scope") == "team":
            qs = qs.filter(pk__in=self.request.user.team_ids())
        if role := params.get("role"):
            qs = qs.filter(role_assignments__role__code__in=role.split(",")).distinct()
        return qs

    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return UserWriteSerializer
        return UserSerializer

    def retrieve(self, request, *args, **kwargs):
        """Adds what the viewer may open about this person, so the page asks only for what it can show."""
        from apps.attendance.views import attendance_scope_ids
        from apps.timesheets.views import viewable_user_ids

        resp = super().retrieve(request, *args, **kwargs)
        pk, me = resp.data["id"], request.user.pk
        time_ids, leave_ids = viewable_user_ids(request.user), attendance_scope_ids(request.user, "leave.view")
        resp.data["viewer_can"] = {
            "time": pk == me or time_ids is None or pk in time_ids,
            "leave": pk == me or leave_ids is None or pk in leave_ids,
        }
        return resp

    def _guard_edit(self, target):
        if not self.access.can("edit", target):
            raise PermissionDenied("You don't have permission to change this person's account.")
        ensure_can_manage_user(self.request.user, target)

    def _out(self, pk):
        return UserSerializer(self.get_queryset().model.objects.select_related(
            "department", "business_unit", "team", "manager").prefetch_related(ROLE_PREFETCH).get(pk=pk),
            context={"request": self.request}).data

    def create(self, request, *args, **kwargs):
        if not self.access.has("people.create"):
            raise PermissionDenied("You don't have permission to add people.")
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = ser.save()
        log_activity(request.user, "user.created", user, roles=[a.role.code for a in user.role_assignments.all()])
        return Response(self._out(user.pk), status=201)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        self._guard_edit(instance)
        before = snapshot(instance)
        ser = self.get_serializer(instance, data=request.data, partial=partial)
        ser.is_valid(raise_exception=True)
        user = ser.save()
        log_activity(request.user, "user.updated", user, changes=diff_instance(before, user),
                     fields=sorted(k for k in ser.validated_data.keys() if not k.startswith("_")))
        if user.pk != request.user.pk and "is_active" in ser.validated_data and not user.is_active:
            security.revoke_all(user)
        return Response(self._out(user.pk))

    @action(detail=False, methods=["get"], url_path="picker")
    def picker(self, request):
        """Lightweight list of active people for pickers. ``?permission=projects.create`` narrows it."""
        qs = User.objects.filter(is_active=True).prefetch_related(ROLE_PREFETCH) \
            .only("id", "first_name", "last_name", "email", "job_title")
        if perm := request.query_params.get("permission"):
            qs = qs.filter(pk__in=User.objects.with_permission(perm).values("pk"))
        if dept := request.query_params.get("department"):
            qs = qs.filter(department_id=dept)
        out = []
        for u in qs:
            r = min((a.role for a in u.role_assignments.all() if a.role.is_active), key=lambda r: (r.level, r.name),
                    default=None)
            out.append({"id": u.id, "full_name": u.full_name, "initials": u.initials, "email": u.email,
                        "job_title": u.job_title, "role": r.code if r else None, "role_name": r.name if r else ""})
        return Response(out)

    # --- access management -------------------------------------------------------------------
    @action(detail=True, methods=["get", "put"])
    def roles(self, request, pk=None):
        user = self.get_object()
        if request.method == "GET":
            return Response(_assignments(user))
        if not self.access.has("rbac.edit") and not self.access.has("people.edit"):
            raise PermissionDenied("You can't change roles.")
        self._guard_edit(user)
        items = []
        for raw in request.data.get("assignments") or []:
            try:
                items.append({
                    "role": Role.objects.get(pk=raw["role_id"]),
                    "department": Department.objects.get(pk=raw["department_id"]) if raw.get("department_id") else None,
                    "business_unit": BusinessUnit.objects.get(pk=raw["business_unit_id"])
                    if raw.get("business_unit_id") else None,
                    "team": Team.objects.get(pk=raw["team_id"]) if raw.get("team_id") else None,
                })
            except (KeyError, TypeError, Role.DoesNotExist, Department.DoesNotExist, BusinessUnit.DoesNotExist,
                    Team.DoesNotExist):
                raise ValidationError({"assignments": "Each assignment needs a valid role and anchors."})
        set_user_roles(request.user, user, items)
        notify(user, actor=request.user, kind=Notification.Kind.SECURITY, link="/settings",
               title="Your access was updated", body="Your roles changed. Some pages may look different.")
        return Response(_assignments(user))

    @action(detail=True, methods=["get", "post"], url_path="department-access")
    def department_access(self, request, pk=None):
        user = self.get_object()
        if request.method == "GET":
            return Response(_dept_access(user))
        if not self.access.has("rbac.edit"):
            raise PermissionDenied("You can't grant department access.")
        self._guard_edit(user)
        try:
            dept = Department.objects.get(pk=request.data.get("department_id"))
            bu = BusinessUnit.objects.get(pk=request.data["business_unit_id"]) \
                if request.data.get("business_unit_id") else None
        except (Department.DoesNotExist, BusinessUnit.DoesNotExist, ValueError, TypeError):
            raise ValidationError({"department_id": "Choose a department."})
        if bu and bu.department_id != dept.pk:
            raise ValidationError({"business_unit_id": f"{bu.name} isn't part of {dept.name}."})
        if not self.access.has("org.view", 5) and dept.pk not in _my_departments(request.user):
            raise PermissionDenied("You can only grant access to departments you can see.")
        expires = serializers.DateTimeField(allow_null=True).to_internal_value(request.data["expires_at"]) \
            if request.data.get("expires_at") else None
        grant = UserDepartmentAccess.objects.create(user=user, department=dept, business_unit=bu, expires_at=expires,
                                                    reason=(request.data.get("reason") or "")[:255],
                                                    granted_by=request.user)
        log_activity(request.user, "user.department_access_granted", user, department=dept.name,
                     business_unit=bu.name if bu else None, grant=grant.pk)
        return Response(_dept_access(user), status=201)

    @action(detail=True, methods=["delete"], url_path=r"department-access/(?P<grant_id>\d+)")
    def revoke_department_access(self, request, pk=None, grant_id=None):
        user = self.get_object()
        if not self.access.has("rbac.edit"):
            raise PermissionDenied("You can't change department access.")
        self._guard_edit(user)
        deleted, _ = UserDepartmentAccess.objects.filter(pk=grant_id, user=user).delete()
        if deleted:
            log_activity(request.user, "user.department_access_revoked", user, grant=int(grant_id))
        return Response(_dept_access(user))

    @action(detail=True, methods=["get"])
    def sessions(self, request, pk=None):
        user = self.get_object()
        self._guard_edit(user)
        qs = UserSession.objects.filter(user=user, revoked_at__isnull=True)
        return Response(UserSessionSerializer(qs, many=True, context={"request": request}).data)

    @action(detail=True, methods=["post"], url_path="revoke-sessions")
    def revoke_sessions(self, request, pk=None):
        user = self.get_object()
        self._guard_edit(user)
        n = security.revoke_all(user)
        log_activity(request.user, "user.sessions_revoked", user, count=n)
        return Response({"revoked": n})

    @action(detail=True, methods=["get"], url_path="login-history")
    def login_history(self, request, pk=None):
        user = self.get_object()
        self._guard_edit(user)
        return Response(LoginEventSerializer(LoginEvent.objects.filter(user=user)[:100], many=True).data)

    @action(detail=True, methods=["post"])
    def unlock(self, request, pk=None):
        user = self.get_object()
        self._guard_edit(user)
        User.objects.filter(pk=user.pk).update(locked_until=None, failed_login_count=0)
        log_activity(request.user, "user.unlocked", user)
        return Response(self._out(user.pk))

    @action(detail=True, methods=["post"], url_path="reset-mfa")
    def reset_mfa(self, request, pk=None):
        user = self.get_object()
        self._guard_edit(user)
        if user.pk == request.user.pk:
            raise PermissionDenied("Use your own security settings instead.")
        security.disable_mfa(user)
        security.revoke_all(user)
        log_activity(request.user, "user.mfa_reset", user)
        return Response(status=204)


def _my_departments(user) -> set[int]:
    ids = {user.department_id} if user.department_id else set()
    ids |= {a.department_id for a in user.role_assignments.all() if a.department_id}
    return ids


def _assignments(user):
    from .serializers import RoleAssignmentSerializer

    qs = user.role_assignments.select_related("role", "department", "business_unit", "team")
    return RoleAssignmentSerializer(qs, many=True).data


def _dept_access(user):
    return [{"id": g.id, "department": {"id": g.department_id, "name": g.department.name},
             "business_unit": {"id": g.business_unit_id, "name": g.business_unit.name} if g.business_unit_id else None,
             "reason": g.reason, "expires_at": g.expires_at, "created_at": g.created_at,
             "granted_by": g.granted_by.full_name if g.granted_by_id else None}
            for g in UserDepartmentAccess.objects.active().filter(user=user)
            .select_related("department", "business_unit", "granted_by")]
