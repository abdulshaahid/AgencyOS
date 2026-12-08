from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.core.services import diff_instance, log_activity, snapshot
from apps.rbac.drf import requires
from apps.rbac.engine import access_for

from .engine import RECIPIENTS, SETTABLE
from .models import SCHEDULED_TRIGGERS, AutomationRule, Trigger
from .serializers import ACTION_TYPES, OPS, RuleSerializer, RunSerializer

PARAMS = {"followup.due": ["minutes_before"], "followup.overdue": ["hours_overdue"],
          "project.deadline_approaching": ["days_before"], "payment.overdue": ["grace_days"]}
FIELDS = {
    "lead": ["lead.priority", "lead.status", "lead.source.name", "lead.stage.name", "lead.department.code",
             "lead.business_unit.code", "lead.expected_revenue", "lead.city", "lead.interest"],
    "activity": ["activity.kind", "activity.lead.priority", "activity.department.code"],
}


class AutomationRuleViewSet(viewsets.ModelViewSet):
    serializer_class = RuleSerializer
    permission_classes = [requires("automation.view", "automation.edit")]
    pagination_class = None
    queryset = AutomationRule.objects.select_related("department").prefetch_related("runs")

    def _need(self):
        if not access_for(self.request.user).has("automation.edit"):
            raise PermissionDenied("You can't change automation rules.")

    def perform_create(self, serializer):
        self._need()
        r = serializer.save(updated_by=self.request.user)
        log_activity(self.request.user, "automation_rule.created", r, label=r.name)

    def perform_update(self, serializer):
        self._need()
        before = snapshot(serializer.instance)
        r = serializer.save(updated_by=self.request.user)
        log_activity(self.request.user, "automation_rule.updated", r, changes=diff_instance(before, r))

    def perform_destroy(self, r):
        self._need()
        if r.is_system:
            raise ValidationError("Built-in rules can be switched off but not deleted.")
        log_activity(self.request.user, "automation_rule.deleted", r, label=r.name)
        r.delete()

    @action(detail=True, methods=["get"])
    def runs(self, request, pk=None):
        return Response(RunSerializer(self.get_object().runs.all()[:50], many=True).data)

    @action(detail=False, methods=["get"])
    def catalogue(self, request):
        return Response({
            "triggers": [{"value": t.value, "label": t.label, "scheduled": t in SCHEDULED_TRIGGERS,
                          "params": PARAMS.get(t.value, []),
                          "fields": FIELDS["lead"] if t.value.startswith("lead.") else
                          FIELDS["activity"] if t.value.startswith("followup.") else []} for t in Trigger],
            "recipients": [{"value": k, "label": v} for k, v in RECIPIENTS.items()],
            "actions": sorted(ACTION_TYPES), "ops": sorted(OPS),
            "settable": sorted(set().union(*SETTABLE.values())),
        })
