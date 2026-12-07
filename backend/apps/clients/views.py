from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.core.permissions import IsAdminOrManager
from apps.core.services import log_activity
from apps.projects.models import Project

from .models import Client
from .serializers import ClientSerializer


class ClientViewSet(viewsets.ModelViewSet):
    """Clients are visible to admins, and to managers who own the account or run/join one of its projects."""

    serializer_class = ClientSerializer
    permission_classes = [IsAdminOrManager]
    search_fields = ["name", "industry", "contact_name", "contact_email"]
    ordering_fields = ["name", "created_at", "monthly_retainer"]
    filterset_fields = ["status", "account_manager"]

    def get_queryset(self):
        user = self.request.user
        qs = Client.objects.select_related("account_manager").annotate(
            project_count=Count("projects", distinct=True),
            active_project_count=Count("projects", filter=Q(projects__status=Project.Status.ACTIVE), distinct=True),
            logged_minutes=Coalesce(Sum("projects__time_entries__minutes"), 0),
        )
        qs = qs.order_by("name")
        if not user.is_admin:
            qs = qs.filter(
                Q(account_manager=user) | Q(projects__manager=user) | Q(projects__members=user)
            ).distinct()
        return qs

    def _check_edit(self, client):
        user = self.request.user
        if not (user.is_admin or client.account_manager_id == user.pk):
            raise PermissionDenied("Only the account manager or an administrator can edit this client.")

    def perform_create(self, serializer):
        user = self.request.user
        extra = {"created_by": user}
        if not user.is_admin:
            extra["account_manager"] = user  # managers always own the clients they add
        client = serializer.save(**extra)
        log_activity(user, "client.created", client)

    def perform_update(self, serializer):
        self._check_edit(serializer.instance)
        if not self.request.user.is_admin:
            serializer.validated_data.pop("account_manager", None)
        client = serializer.save()
        log_activity(self.request.user, "client.updated", client)

    def destroy(self, request, *args, **kwargs):
        client = self.get_object()
        if not request.user.is_admin:
            raise PermissionDenied("Only administrators can delete clients.")
        if client.projects.exists():
            return Response(
                {"detail": "This client still has projects. Mark it as churned instead.", "code": "conflict"},
                status=409,
            )
        log_activity(request.user, "client.deleted", client)
        client.delete()
        return Response(status=204)
