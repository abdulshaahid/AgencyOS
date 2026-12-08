from django.apps import AppConfig


class ApprovalsConfig(AppConfig):
    name = "apps.approvals"
    label = "approvals"
    verbose_name = "Approvals"

    def ready(self):
        from apps.core import entities

        from .models import ApprovalRequest

        # Supporting documents attach to requests (SRS §9).
        entities.register("approvals.request", ApprovalRequest, label="Approval request",
                          href="/approvals?request={id}")
