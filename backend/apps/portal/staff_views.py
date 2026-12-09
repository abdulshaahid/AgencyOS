"""Staff side of the portal: invite a customer, resend, disable. You can invite anyone whose record you can edit
(their CRM contact, student, candidate or applicant record), and link a client company you can edit."""

from django.db import transaction
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.flags import feature_required
from apps.rbac.engine import access_for

from . import services
from .models import PortalAccount

# (feature flag or None, permission module, model, field holding the contact id)
PEOPLE = ((None, "contacts", "crm.Contact", "pk"), ("academy", "academy", "academy.Student", "contact_id"),
          ("recruitment", "recruitment", "recruitment.Candidate", "contact_id"),
          ("admissions", "admissions", "admissions.Applicant", "contact_id"))


def _contacts(user, action: str) -> set[int]:
    from django.apps import apps as registry

    from apps.core.flags import is_enabled

    acc = access_for(user)
    ids: set[int] = set()
    for flag, module, label, field in PEOPLE:
        if (flag is None or is_enabled(flag, user)) and acc.has(f"{module}.{action}"):
            ids |= set(acc.filter(registry.get_model(label).objects.all(), action).values_list(field, flat=True))
    return ids


class PortalAccountSerializer(serializers.ModelSerializer):
    contact = serializers.SerializerMethodField()
    client = serializers.SerializerMethodField()
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = PortalAccount
        fields = ["id", "contact", "client", "email", "status", "status_label", "invite_expires_at", "last_login_at",
                  "locked_until", "created_at"]

    def get_contact(self, o):
        return {"id": o.contact_id, "name": o.contact.name}

    def get_client(self, o):
        return {"id": o.client_id, "name": o.client.name} if o.client_id else None


class PortalAccountViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = PortalAccountSerializer
    permission_classes = [IsAuthenticated, feature_required("client-portal")]
    search_fields = ["email", "contact__name"]

    def get_queryset(self):
        qs = PortalAccount.objects.filter(contact_id__in=_contacts(self.request.user, "view")).select_related(
            "contact", "client")
        if v := self.request.query_params.get("status"):
            qs = qs.filter(status__in=v.split(","))
        if v := self.request.query_params.get("contact"):
            qs = qs.filter(contact_id=v)
        return qs

    def _editable(self, contact_id) -> None:
        try:
            cid = int(contact_id)
        except (TypeError, ValueError):
            raise ValidationError({"contact_id": "Choose a person."})
        if cid not in _contacts(self.request.user, "edit"):
            raise PermissionDenied("You can only invite people whose records you manage.")
        return cid

    def create(self, request):
        from apps.clients.models import Client
        from apps.crm.models import Contact

        contact = Contact.objects.get(pk=self._editable(request.data.get("contact_id")))
        client = None
        if cid := request.data.get("client_id"):
            client = Client.objects.filter(pk=cid).first()
            if client is None or not access_for(request.user).can("edit", client):
                raise ValidationError({"client_id": "Choose a client you manage."})
        with transaction.atomic():
            acc = services.invite(contact, request.user, client=client, email=request.data.get("email", ""))
        return Response(self.get_serializer(acc).data, status=201)

    @action(detail=True, methods=["post"])
    def resend(self, request, pk=None):
        acc = self.get_object()
        self._editable(acc.contact_id)
        if acc.status == PortalAccount.Status.ACTIVE:
            raise ValidationError("They've already set a password.")
        with transaction.atomic():
            acc = services.invite(acc.contact, request.user, client=acc.client, email=acc.email)
        return Response(self.get_serializer(acc).data)

    @action(detail=True, methods=["post"])
    def disable(self, request, pk=None):
        acc = self.get_object()
        self._editable(acc.contact_id)
        services.disable(acc, request.user)
        acc.refresh_from_db()
        return Response(self.get_serializer(acc).data)
