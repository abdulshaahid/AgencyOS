from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.db.models import Count, Q
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.core.permissions import read_any_write_roles
from apps.core.services import log_activity

from .models import Department, Role, User
from .serializers import (
    DepartmentSerializer,
    MeSerializer,
    PasswordChangeSerializer,
    ProfileUpdateSerializer,
    UserSerializer,
    UserWriteSerializer,
)


class LoginThrottle(AnonRateThrottle):
    scope = "login"


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrfToken": get_token(request)})


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]

    def post(self, request):
        email = (request.data.get("email") or "").strip().lower()
        password = request.data.get("password") or ""
        if not email or not password:
            return Response({"detail": "Email and password are required.", "code": "invalid"}, status=400)
        user = authenticate(request, email=email, password=password)
        if user is None:
            return Response({"detail": "Invalid email or password.", "code": "invalid_credentials"}, status=400)
        login(request, user)
        log_activity(user, "auth.login", user)
        return Response(MeSerializer(user, context={"request": request}).data)


class LogoutView(APIView):
    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    def get(self, request):
        return Response(MeSerializer(request.user, context={"request": request}).data)

    def patch(self, request):
        ser = ProfileUpdateSerializer(request.user, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(MeSerializer(request.user, context={"request": request}).data)


class ChangePasswordView(APIView):
    def post(self, request):
        ser = PasswordChangeSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        request.user.set_password(ser.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        update_session_auth_hash(request, request.user)
        return Response({"detail": "Password updated."})


class UserViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                  mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """People directory. Everyone can browse; only Admin/HR can create or edit."""

    permission_classes = [IsAuthenticated, read_any_write_roles(Role.ADMIN, Role.HR)]
    search_fields = ["first_name", "last_name", "email", "job_title", "employee_code"]
    ordering_fields = ["first_name", "joined_on", "role"]
    filterset_fields = {"role": ["exact"], "department": ["exact"], "manager": ["exact"], "is_active": ["exact"]}

    def get_queryset(self):
        qs = (
            User.objects.select_related("department", "manager")
            .annotate(direct_report_count=Count("direct_reports", filter=Q(direct_reports__is_active=True)))
        )
        user, params = self.request.user, self.request.query_params
        if not (user.is_admin or user.is_hr):
            qs = qs.filter(is_active=True)
        elif self.action == "list" and "is_active" not in params and params.get("include_inactive") != "1":
            qs = qs.filter(is_active=True)
        if params.get("scope") == "team":
            qs = qs.filter(pk__in=user.team_ids())
        return qs

    def get_serializer_class(self):
        if self.action in ("create", "update", "partial_update"):
            return UserWriteSerializer
        return UserSerializer

    def perform_create(self, serializer):
        user = serializer.save()
        log_activity(self.request.user, "user.created", user, role=user.role)

    def perform_update(self, serializer):
        user = serializer.save()
        log_activity(self.request.user, "user.updated", user, fields=sorted(serializer.validated_data.keys()))

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        self.perform_create(ser)
        return Response(UserSerializer(ser.instance, context={"request": request}).data, status=201)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        ser = self.get_serializer(instance, data=request.data, partial=partial)
        ser.is_valid(raise_exception=True)
        self.perform_update(ser)
        return Response(UserSerializer(self.get_queryset().get(pk=instance.pk), context={"request": request}).data)

    @action(detail=False, methods=["get"], url_path="picker")
    def picker(self, request):
        """Lightweight list of active people for pickers."""
        qs = User.objects.filter(is_active=True).only("id", "first_name", "last_name", "email", "job_title", "role")
        role = request.query_params.get("role")
        if role:
            qs = qs.filter(role__in=role.split(","))
        return Response([
            {"id": u.id, "full_name": u.full_name, "initials": u.initials, "email": u.email,
             "job_title": u.job_title, "role": u.role}
            for u in qs
        ])


class DepartmentViewSet(viewsets.ModelViewSet):
    serializer_class = DepartmentSerializer
    permission_classes = [IsAuthenticated, read_any_write_roles(Role.ADMIN, Role.HR)]
    search_fields = ["name", "code"]
    pagination_class = None

    def get_queryset(self):
        return Department.objects.select_related("head").annotate(
            member_count=Count("members", filter=Q(members__is_active=True), distinct=True),
            project_count=Count("projects", distinct=True),
        )

    def perform_create(self, serializer):
        dept = serializer.save()
        log_activity(self.request.user, "department.created", dept)

    def perform_update(self, serializer):
        dept = serializer.save()
        log_activity(self.request.user, "department.updated", dept)

    def destroy(self, request, *args, **kwargs):
        dept = self.get_object()
        if dept.members.filter(is_active=True).exists():
            return Response(
                {"detail": "Move or deactivate this department's members before deleting it.", "code": "conflict"},
                status=409,
            )
        log_activity(request.user, "department.deleted", dept)
        dept.delete()
        return Response(status=204)
