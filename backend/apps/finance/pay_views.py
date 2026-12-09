"""Payment links (staff), the gateway webhook and the public pay page (Part C.20)."""

from django.db.models import Q
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.core.flags import is_enabled
from apps.rbac.engine import access_for

from . import gateway
from .models import Invoice, PaymentLink


class PaymentLinkSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = PaymentLink
        fields = ["id", "kind", "invoice", "installment", "amount", "description", "customer_name", "customer_email",
                  "provider", "url", "status", "status_label", "expires_at", "paid_at", "provider_payment_id",
                  "receipt", "fee_payment", "error", "created_at"]
        read_only_fields = fields


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


class PaymentLinkViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Links for invoices you can see (finance) and fee instalments of enrolments you can see (academy)."""

    serializer_class = PaymentLinkSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        from apps.academy.models import Enrolment

        user = self.request.user
        acc = access_for(user)
        q = Q(pk__in=[])
        if is_enabled("finance", user) and acc.has("finance.view"):
            q |= Q(invoice__in=acc.filter(Invoice.objects.all(), "view"))
        if is_enabled("academy", user) and acc.has("academy.view"):
            q |= Q(installment__enrolment__in=acc.filter(Enrolment.objects.all(), "view"))
        qs = PaymentLink.objects.filter(q)
        p = self.request.query_params
        if v := _int(p.get("invoice")):
            qs = qs.filter(invoice_id=v)
        if v := _int(p.get("installment")):
            qs = qs.filter(installment_id=v)
        if v := _int(p.get("enrolment")):
            qs = qs.filter(installment__enrolment_id=v)
        if v := p.get("status"):
            qs = qs.filter(status__in=v.split(","))
        return qs

    def create(self, request):
        """``{"invoice_id": n}`` or ``{"installment_id": n}``: the open link for it, made if there isn't one."""
        from apps.academy.models import FeeInstallment

        user = request.user
        acc = access_for(user)
        if inv_id := _int(request.data.get("invoice_id")):
            inv = Invoice.objects.filter(pk=inv_id).first()
            if inv is None or not is_enabled("finance", user) or not acc.can("view", inv):
                raise ValidationError({"invoice_id": "Choose an invoice you can see."})
            if not (acc.can("edit", inv) or acc.has("finance.create")):
                raise PermissionDenied("You can't request payment for this invoice.")
            link = gateway.link_for_invoice(inv, user)
        elif inst_id := _int(request.data.get("installment_id")):
            inst = FeeInstallment.objects.select_related("enrolment").filter(pk=inst_id).first()
            if inst is None or not is_enabled("academy", user) or not acc.can("view", inst.enrolment):
                raise ValidationError({"installment_id": "Choose an instalment you can see."})
            if not acc.can("edit", inst.enrolment):
                raise PermissionDenied("You can't request payment for this enrolment.")
            link = gateway.link_for_installment(inst, user)
        else:
            raise ValidationError("Give invoice_id or installment_id.")
        return Response(self.get_serializer(link).data, status=201)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        link = self.get_object()
        acc = access_for(request.user)
        target = link.invoice if link.invoice_id else link.installment.enrolment
        if not acc.can("edit", target):
            raise PermissionDenied("You can't cancel this link.")
        return Response(self.get_serializer(gateway.cancel(link, request.user)).data)


class _PublicThrottle(AnonRateThrottle):
    rate = "30/min"


class RazorpayWebhookView(APIView):
    """Gateway → us. Authenticated by the HMAC signature, not by a session."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def post(self, request):
        status, outcome = gateway.handle(request.body, request.headers.get("X-Razorpay-Signature", ""),
                                         request.headers.get("X-Razorpay-Event-Id", ""))
        return Response({"detail": outcome}, status=status)


def _public(link: PaymentLink) -> dict:
    return {"description": link.description, "amount": link.amount, "status": link.status,
            "status_label": link.get_status_display(), "customer_name": link.customer_name.split(" ")[0],
            "paid_at": link.paid_at, "expires_at": link.expires_at, "test_mode": link.provider == "test",
            "pay_url": link.url if link.provider != "test" else ""}


class PublicPayView(APIView):
    """The customer's pay page. Shows only what the link already tells them."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [_PublicThrottle]

    def get(self, request, token):
        link = PaymentLink.objects.filter(token=token).first()
        if link is None:
            return Response({"detail": "This payment link isn't valid."}, status=404)
        gateway.expire_if_due(link)
        return Response(_public(link))


class PublicTestPayView(APIView):
    """Test mode only: simulate the customer paying, through the same signed webhook path as a real payment."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [_PublicThrottle]

    def post(self, request, token):
        link = PaymentLink.objects.filter(token=token).first()
        if link is None:
            return Response({"detail": "This payment link isn't valid."}, status=404)
        if link.provider != "test":
            return Response({"detail": "Pay through the gateway's page."}, status=400)
        gateway.expire_if_due(link)
        if link.status != PaymentLink.Status.CREATED:
            return Response({"detail": f"This link is {link.get_status_display().lower()}."}, status=400)
        body, sig, event_id = gateway.test_payment_payload(link)
        gateway.handle(body, sig, event_id)
        link.refresh_from_db()
        return Response(_public(link))
