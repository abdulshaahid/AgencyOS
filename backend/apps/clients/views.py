from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from apps.core.services import diff_instance, log_activity, snapshot
from apps.projects.models import Project
from apps.rbac.drf import check_version, requires
from apps.rbac.engine import access_for

from .models import Client
from .serializers import ClientSerializer


class ClientViewSet(viewsets.ModelViewSet):
    """Scoped by ``clients.view``: by default managers see accounts they own or run/join projects for."""

    serializer_class = ClientSerializer
    permission_classes = [requires("clients.view")]
    search_fields = ["name", "industry", "contact_name", "contact_email"]
    ordering_fields = ["name", "created_at", "monthly_retainer"]
    filterset_fields = ["status", "account_manager", "department", "business_unit"]

    def get_queryset(self):
        qs = Client.objects.select_related("account_manager", "department", "business_unit").annotate(
            project_count=Count("projects", distinct=True),
            active_project_count=Count("projects", filter=Q(projects__status=Project.Status.ACTIVE), distinct=True),
            logged_minutes=Coalesce(Sum("projects__time_entries__minutes"), 0),
        )
        return access_for(self.request.user).filter(qs, "view").order_by("name")

    def perform_create(self, serializer):
        user = self.request.user
        acc = access_for(user)
        if not acc.has("clients.create"):
            raise PermissionDenied("You don't have permission to add clients.")
        extra = {"created_by": user, "updated_by": user}
        if not acc.has("clients.assign"):
            extra["account_manager"] = user  # people who can't assign accounts own the clients they add
        with transaction.atomic():
            client = serializer.save(**extra)
            if not acc.can("view", client):
                raise PermissionDenied("You can only add clients inside your own scope.")
        log_activity(user, "client.created", client)

    def perform_update(self, serializer):
        acc = access_for(self.request.user)
        if not acc.can("edit", serializer.instance):
            raise PermissionDenied("Only the account manager or an administrator can edit this client.")
        check_version(self.request, serializer.instance)
        if not acc.has("clients.assign"):
            serializer.validated_data.pop("account_manager", None)
        before = snapshot(serializer.instance)
        client = serializer.save(updated_by=self.request.user)
        log_activity(self.request.user, "client.updated", client, changes=diff_instance(before, client))

    def destroy(self, request, *args, **kwargs):
        client = self.get_object()
        if not access_for(request.user).can("delete", client):
            raise PermissionDenied("You don't have permission to delete clients.")
        if client.projects.exists():
            return Response(
                {"detail": "This client still has projects. Mark it as churned instead.", "code": "conflict"},
                status=409,
            )
        log_activity(request.user, "client.deleted", client)
        client.delete()
        return Response(status=204)
