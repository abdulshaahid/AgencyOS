from collections import defaultdict
from datetime import date, timedelta

from django.db import transaction
from django.db.models import IntegerField, OuterRef, Subquery, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.accounts.models import Role, User
from apps.core.capabilities import can
from apps.core.exceptions import Conflict
from apps.core.models import Notification
from apps.core.services import log_activity, notify

from .models import TimeEntry, Timesheet, week_start_for
from .serializers import TimeEntrySerializer, TimesheetSerializer


def _parse_date(value: str | None, field: str) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValidationError({field: "Use YYYY-MM-DD."})


def viewable_user_ids(user) -> set[int] | None:
    """Whose time the viewer can see. ``None`` means everyone."""
    if user.is_admin or user.is_hr:
        return None
    return {user.pk} | (user.team_ids() if user.is_manager else set())


class TimeEntryViewSet(viewsets.ModelViewSet):
    serializer_class = TimeEntrySerializer
    filterset_fields = ["project", "task", "billable"]
    search_fields = ["description"]
    ordering_fields = ["date", "minutes", "created_at"]

    def get_queryset(self):
        user, params = self.request.user, self.request.query_params
        qs = TimeEntry.objects.select_related("user", "project", "task__project")
        target = params.get("user")
        if target and target != "me":
            allowed = viewable_user_ids(user)
            if allowed is not None and int(target) not in allowed:
                raise PermissionDenied("You can't view this person's time.")
            qs = qs.filter(user_id=target)
        elif params.get("scope") == "team":
            allowed = viewable_user_ids(user)
            if allowed is not None:
                qs = qs.filter(user_id__in=allowed)
        else:
            qs = qs.filter(user=user)
        if d := _parse_date(params.get("date_from"), "date_from"):
            qs = qs.filter(date__gte=d)
        if d := _parse_date(params.get("date_to"), "date_to"):
            qs = qs.filter(date__lte=d)
        return qs

    def _check_owner(self, entry):
        if entry.user_id != self.request.user.pk:
            raise PermissionDenied("You can only change your own time entries.")

    def perform_create(self, serializer):
        if not can(self.request.user, "log_time"):
            raise PermissionDenied("Your role doesn't log project time.")
        serializer.save(user=self.request.user)

    def perform_update(self, serializer):
        self._check_owner(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self._check_owner(instance)
        sheet = Timesheet.objects.filter(user=instance.user, week_start=week_start_for(instance.date)).first()
        if sheet and sheet.is_locked:
            raise Conflict("This week is locked. Recall the timesheet first.")
        instance.delete()


class TimesheetViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = TimesheetSerializer
    filterset_fields = ["status"]
    ordering_fields = ["week_start", "submitted_at"]

    def get_queryset(self):
        user, params = self.request.user, self.request.query_params
        total = TimeEntry.objects.filter(
            user=OuterRef("user"), date__gte=OuterRef("week_start"), date__lte=OuterRef("week_start") + timedelta(days=6)
        ).values("user").annotate(t=Sum("minutes")).values("t")[:1]
        billable = TimeEntry.objects.filter(
            user=OuterRef("user"), billable=True,
            date__gte=OuterRef("week_start"), date__lte=OuterRef("week_start") + timedelta(days=6),
        ).values("user").annotate(t=Sum("minutes")).values("t")[:1]
        qs = Timesheet.objects.select_related("user", "reviewer").annotate(
            total_minutes=Coalesce(Subquery(total, output_field=IntegerField()), 0),
            billable_minutes=Coalesce(Subquery(billable, output_field=IntegerField()), 0),
        )
        qs = qs.order_by("-week_start", "user__first_name")
        scope = params.get("scope", "mine")
        if scope == "approvals":
            qs = qs.filter(status=Timesheet.Status.SUBMITTED).exclude(user=user)
            if not user.is_admin:
                qs = qs.filter(user_id__in=user.team_ids()) if user.is_manager else qs.none()
        elif scope == "team":
            allowed = viewable_user_ids(user)
            if allowed is not None:
                qs = qs.filter(user_id__in=allowed)
            if uid := params.get("user"):
                qs = qs.filter(user_id=uid)
        else:
            qs = qs.filter(user=user)
        return qs

    def get_object(self):
        # Detail endpoints can see any sheet the viewer is entitled to.
        obj = Timesheet.objects.select_related("user", "reviewer").filter(pk=self.kwargs["pk"]).first()
        if obj is None:
            from django.http import Http404
            raise Http404
        allowed = viewable_user_ids(self.request.user)
        if allowed is not None and obj.user_id not in allowed:
            raise PermissionDenied("You can't view this timesheet.")
        return obj

    def _payload(self, sheet: Timesheet):
        entries = list(sheet.entries().select_related("user", "project", "task__project").order_by("date", "created_at"))
        locked = {sheet.week_start} if sheet.is_locked else set()
        ctx = {"request": self.request, "locked_weeks": locked}
        days = [sheet.week_start + timedelta(days=i) for i in range(7)]
        by_day = defaultdict(int)
        by_project: dict[int, dict] = {}
        for e in entries:
            by_day[e.date] += e.minutes
            row = by_project.setdefault(e.project_id, {
                "project": {"id": e.project_id, "name": e.project.name, "key": e.project.key, "color": e.project.color},
                "minutes": 0, "days": defaultdict(int),
            })
            row["minutes"] += e.minutes
            row["days"][e.date.isoformat()] += e.minutes
        sheet_data = TimesheetSerializer(sheet, context=ctx).data
        sheet_data["total_minutes"] = sum(e.minutes for e in entries)
        sheet_data["billable_minutes"] = sum(e.minutes for e in entries if e.billable)
        capacity = sheet.user.weekly_capacity_hours * 60
        return {
            "timesheet": sheet_data,
            "entries": TimeEntrySerializer(entries, many=True, context=ctx).data,
            "days": [{"date": d.isoformat(), "minutes": by_day.get(d, 0)} for d in days],
            "projects": [{**r, "days": dict(r["days"])} for r in by_project.values()],
            "capacity_minutes": capacity,
            "can_edit": sheet.user_id == self.request.user.pk and not sheet.is_locked,
        }

    def retrieve(self, request, *args, **kwargs):
        return Response(self._payload(self.get_object()))

    @action(detail=False, methods=["get"])
    def week(self, request):
        """The current user's sheet for a week (created lazily)."""
        ref = _parse_date(request.query_params.get("date"), "date") or timezone.localdate()
        sheet, _ = Timesheet.objects.get_or_create(user=request.user, week_start=week_start_for(ref))
        return Response(self._payload(sheet))

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        sheet = self.get_object()
        if sheet.user_id != request.user.pk:
            raise PermissionDenied("You can only submit your own timesheet.")
        if sheet.status not in (Timesheet.Status.DRAFT, Timesheet.Status.REJECTED):
            raise Conflict("This timesheet has already been submitted.")
        if not sheet.entries().exists():
            raise ValidationError({"detail": "Log some time before submitting this week."})
        if sheet.week_start > timezone.localdate():
            raise ValidationError({"detail": "You can't submit a future week."})
        sheet.status = Timesheet.Status.SUBMITTED
        sheet.submitted_at = timezone.now()
        sheet.review_note = ""
        sheet.reviewer = None
        sheet.reviewed_at = None
        sheet.save()
        log_activity(request.user, "timesheet.submitted", sheet, label=f"Week of {sheet.week_start}")
        approvers = [request.user.manager] if request.user.manager and request.user.manager.role in (
            Role.ADMIN, Role.MANAGER) else list(User.objects.filter(role=Role.ADMIN, is_active=True))
        notify(approvers, actor=request.user, kind=Notification.Kind.TIMESHEET, link="/approvals?tab=timesheets",
               title=f"{request.user.full_name} submitted a timesheet",
               body=f"Week of {sheet.week_start:%b %d}")
        return Response(self._payload(sheet))

    @action(detail=True, methods=["post"])
    def recall(self, request, pk=None):
        sheet = self.get_object()
        if sheet.user_id != request.user.pk:
            raise PermissionDenied("You can only recall your own timesheet.")
        if sheet.status != Timesheet.Status.SUBMITTED:
            raise Conflict("Only submitted timesheets that haven't been reviewed can be recalled.")
        sheet.status = Timesheet.Status.DRAFT
        sheet.submitted_at = None
        sheet.save()
        log_activity(request.user, "timesheet.recalled", sheet, label=f"Week of {sheet.week_start}")
        return Response(self._payload(sheet))

    def _review(self, request, approve: bool):
        with transaction.atomic():
            sheet = Timesheet.objects.select_for_update().select_related("user").get(pk=self.get_object().pk)
            if not request.user.can_approve_for(sheet.user):
                raise PermissionDenied("You aren't this person's approver.")
            if sheet.status != Timesheet.Status.SUBMITTED:
                raise Conflict("This timesheet isn't awaiting review.")
            note = (request.data.get("note") or "").strip()
            if not approve and not note:
                raise ValidationError({"note": "Tell them what needs fixing."})
            sheet.status = Timesheet.Status.APPROVED if approve else Timesheet.Status.REJECTED
            sheet.reviewer, sheet.reviewed_at, sheet.review_note = request.user, timezone.now(), note
            sheet.save()
        verb = "approved" if approve else "returned"
        log_activity(request.user, f"timesheet.{verb}", sheet, label=f"{sheet.user.full_name} · week of {sheet.week_start}")
        notify(sheet.user, actor=request.user, kind=Notification.Kind.TIMESHEET,
               link=f"/time?week={sheet.week_start.isoformat()}",
               title=f"Your timesheet for {sheet.week_start:%b %d} was {verb}", body=note)
        return Response(self._payload(sheet))

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        return self._review(request, True)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        return self._review(request, False)
