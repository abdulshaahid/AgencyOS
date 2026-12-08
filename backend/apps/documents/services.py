"""Shared rules for document checklists and visa cases. Works on any concrete ``PersonDocument`` /
``VisaCaseBase`` subclass; each owning app registers its models with ``register()`` for the expiry sweep."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Callable

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.exceptions import ValidationError

from apps.core.services import log_activity

from .models import ChecklistTemplate, DocStatus, DocumentType, VisaStatus

S = DocStatus
V = VisaStatus


def add_months(day: date, months: int) -> date:
    m = day.month - 1 + months
    y, m = day.year + m // 12, m % 12 + 1
    for d in (day.day, 30, 29, 28):
        try:
            return date(y, m, d)
        except ValueError:
            continue
    return date(y, m, 28)


# ------------------------------------------------------------------ registry (expiry sweep)
@dataclass(frozen=True)
class Owned:
    model: type
    owner_field: str  # FK on the document pointing at the person record
    context: Callable  # doc -> dict(assignee=…, department=…, business_unit=…, person=…, link=…)


_DOCS: list[Owned] = []


def register(model, owner_field: str, context: Callable) -> None:
    if not any(o.model is model for o in _DOCS):
        _DOCS.append(Owned(model, owner_field, context))


def owned_for(model) -> Owned | None:
    return next((o for o in _DOCS if o.model is model), None)


# ------------------------------------------------------------------ checklists
def templates_for(department, applies_to: str, track: str = "", country: str = ""):
    qs = ChecklistTemplate.objects.filter(department=department, applies_to=applies_to, is_active=True)
    qs = qs.filter(Q(track="") | Q(track__iexact=track or ""))
    return qs.filter(Q(country="") | Q(country__iexact=(country or "").strip())).prefetch_related(
        "items__document_type")


@transaction.atomic
def apply_checklist(owner, *, doc_model, owner_field: str, department, applies_to: str, track: str = "",
                    country: str = "", by=None) -> int:
    """Add the documents the matching checklists ask for and the person doesn't have yet."""
    have = set(doc_model.objects.filter(**{owner_field: owner}).values_list("document_type_id", flat=True))
    rows = []
    for tpl in templates_for(department, applies_to, track, country):
        for item in tpl.items.all():
            if item.document_type_id in have or not item.document_type.is_active:
                continue
            have.add(item.document_type_id)
            rows.append(doc_model(**{owner_field: owner}, document_type=item.document_type,
                                  is_required=item.is_required, min_validity_months=item.min_validity_months,
                                  note=item.instructions))
    doc_model.objects.bulk_create(rows)
    if rows and by is not None:
        log_activity(by, "documents.checklist_applied", owner, added=len(rows))
    return len(rows)


def add_document(owner, *, doc_model, owner_field: str, document_type: DocumentType, by, is_required=False):
    if doc_model.objects.filter(**{owner_field: owner}, document_type=document_type).exists():
        raise ValidationError({"document_type_id": f"{document_type.name} is already on the checklist."})
    doc = doc_model.objects.create(**{owner_field: owner}, document_type=document_type, is_required=is_required)
    log_activity(by, "documents.added", owner, document=document_type.name)
    return doc


def _expiring_soon(doc, today: date, days: int = 30) -> bool:
    return bool(doc.expires_on and today <= doc.expires_on <= today + timedelta(days=days))


def summary(docs) -> dict:
    today = timezone.localdate()
    docs = list(docs)
    required = [d for d in docs if d.is_required and d.status != S.WAIVED]
    verified = [d for d in required if d.status == S.VERIFIED]
    return {
        "total": len(docs),
        "required": len(required),
        "verified": len(verified),
        "outstanding": [d.document_type.name for d in required if d.status != S.VERIFIED],
        "expired": sum(1 for d in docs if d.status == S.EXPIRED),
        "expiring_soon": sum(1 for d in docs if d.status in (S.RECEIVED, S.VERIFIED) and _expiring_soon(d, today)),
        "rejected": sum(1 for d in docs if d.status == S.REJECTED),
        "complete": len(verified) == len(required),
    }


def outstanding(docs) -> list[str]:
    return summary(docs)["outstanding"]


KEY_FIELDS = ("number", "issued_on", "expires_on", "issuing_country", "attachment")


@transaction.atomic
def update_document(doc, by, data: dict):
    """Record what was collected. Changing what a verified document says sends it back for verification."""
    today = timezone.localdate()
    if doc.status == S.WAIVED and not data.get("reopen"):
        raise ValidationError("This document was marked as not needed. Reopen it first.")
    changed = []
    for f in ("number", "issuing_country", "note"):
        if f in data:
            v = str(data[f] or "").strip()[:doc._meta.get_field(f).max_length]
            if v != getattr(doc, f):
                setattr(doc, f, v)
                changed.append(f)
    for f in ("issued_on", "expires_on"):
        if f in data:
            v = data[f]
            if v != getattr(doc, f):
                setattr(doc, f, v)
                changed.append(f)
    if "attachment" in data and data["attachment"] != doc.attachment:
        att = data["attachment"]
        if att is not None and (att.content_type_id != ContentType.objects.get_for_model(type(doc)).pk
                                or att.object_id != doc.pk):
            raise ValidationError({"attachment_id": "Upload the file to this document first."})
        doc.attachment = att
        changed.append("attachment")
    if doc.issued_on and doc.issued_on > today:
        raise ValidationError({"issued_on": "The issue date can't be in the future."})
    if doc.issued_on and doc.expires_on and doc.expires_on <= doc.issued_on:
        raise ValidationError({"expires_on": "The expiry date must be after the issue date."})
    key_changed = any(f in changed for f in KEY_FIELDS)
    if data.get("reopen") and doc.status == S.WAIVED:
        doc.status = S.PENDING
    if data.get("received") or key_changed:
        if doc.status in (S.PENDING, S.REJECTED, S.EXPIRED) or (doc.status == S.VERIFIED and key_changed):
            doc.status = S.RECEIVED
            doc.received_at = timezone.now()
            doc.verified_at = doc.verified_by = None
            doc.rejection_reason = ""
    if doc.expires_on and doc.expires_on < today and doc.status in (S.RECEIVED, S.VERIFIED):
        doc.status = S.EXPIRED
    doc.save()
    owner = _owner(doc)
    log_activity(by, "documents.updated", owner, document=doc.document_type.name, status=doc.status,
                 fields=sorted(set(changed) - {"number"}))
    return doc


def _owner(doc):
    o = owned_for(type(doc))
    return getattr(doc, o.owner_field) if o else doc


def verify(doc, by):
    today = timezone.localdate()
    t = doc.document_type
    if doc.status not in (S.RECEIVED, S.REJECTED):
        raise ValidationError("Record the document as received before verifying it.")
    if t.has_number and not doc.number:
        raise ValidationError({"number": f"Enter the {t.name.lower()} number."})
    if t.has_expiry:
        if not doc.expires_on:
            raise ValidationError({"expires_on": "Enter the expiry date."})
        need = add_months(today, doc.min_validity_months) if doc.min_validity_months else today
        if doc.expires_on <= need:
            msg = (f"Must be valid for at least {doc.min_validity_months} more months."
                   if doc.min_validity_months else "This document has expired.")
            raise ValidationError({"expires_on": msg})
    doc.status, doc.verified_at, doc.verified_by, doc.rejection_reason = S.VERIFIED, timezone.now(), by, ""
    doc.save(update_fields=["status", "verified_at", "verified_by", "rejection_reason", "updated_at"])
    log_activity(by, "documents.verified", _owner(doc), document=t.name)
    return doc


def reject(doc, by, reason: str):
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError({"reason": "Say what's wrong so it can be fixed."})
    if doc.status == S.WAIVED:
        raise ValidationError("This document isn't needed.")
    doc.status, doc.rejection_reason, doc.verified_at, doc.verified_by = S.REJECTED, reason[:300], None, None
    doc.save(update_fields=["status", "rejection_reason", "verified_at", "verified_by", "updated_at"])
    log_activity(by, "documents.rejected", _owner(doc), document=doc.document_type.name, reason=reason)
    return doc


def waive(doc, by, reason: str):
    reason = (reason or "").strip()
    if doc.is_required and not reason:
        raise ValidationError({"reason": "Say why a required document isn't needed."})
    doc.status, doc.note = S.WAIVED, (reason or doc.note)[:300]
    doc.save(update_fields=["status", "note", "updated_at"])
    log_activity(by, "documents.waived", _owner(doc), document=doc.document_type.name, reason=reason)
    return doc


def sweep_expiry(now=None) -> int:
    """Mark lapsed documents expired and alert owners ahead of expiry (once per expiry date)."""
    from apps.automation.engine import _rules, build_context, run_rule
    from apps.automation.models import Trigger

    today = timezone.localdate(now)
    rules = _rules(Trigger.DOCUMENT_EXPIRING)
    horizon = max([int(r.params.get("days_before", 30)) for r in rules] or [30])
    n = 0
    for o in _DOCS:
        o.model.objects.filter(expires_on__lt=today, status__in=[S.RECEIVED, S.VERIFIED]).update(status=S.EXPIRED)
        due = o.model.objects.filter(status__in=[S.RECEIVED, S.VERIFIED, S.EXPIRED], expires_on__isnull=False,
                                     expires_on__lte=today + timedelta(days=horizon),
                                     expires_on__gte=today - timedelta(days=1)) \
            .exclude(expiry_alerted_on=F("expires_on")).select_related("document_type")
        for doc in due:
            extra = o.context(doc)
            ctx = build_context(doc, document=doc, days_left=(doc.expires_on - today).days, **extra)
            fired = False
            for r in rules:
                if (doc.expires_on - today).days > int(r.params.get("days_before", 30)):
                    continue
                if run_rule(r, ctx, dedupe=f"docexp:{o.model._meta.label_lower}:{doc.pk}:{doc.expires_on}"):
                    fired = True
            if fired:
                n += 1
            o.model.objects.filter(pk=doc.pk).update(expiry_alerted_on=doc.expires_on)
    return n


# ------------------------------------------------------------------ visas
TRANSITIONS = {
    V.PREPARING: {V.SUBMITTED, V.WITHDRAWN},
    V.SUBMITTED: {V.BIOMETRICS, V.UNDER_REVIEW, V.APPROVED, V.REFUSED, V.WITHDRAWN},
    V.BIOMETRICS: {V.UNDER_REVIEW, V.APPROVED, V.REFUSED, V.WITHDRAWN},
    V.UNDER_REVIEW: {V.BIOMETRICS, V.APPROVED, V.REFUSED, V.WITHDRAWN},
    V.APPROVED: set(),
    V.REFUSED: set(),
    V.WITHDRAWN: set(),
}


def _day(value, field):
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        raise ValidationError({field: "Use YYYY-MM-DD."})


@transaction.atomic
def move_visa(case, by, status: str, data: dict, *, missing_docs: list[str] | None = None, context: dict | None = None):
    """Advance a visa case. ``missing_docs``: required documents not yet verified (blocks submission)."""
    from apps.automation.engine import emit
    from apps.automation.models import Trigger

    if status not in V.values:
        raise ValidationError({"status": "Unknown status."})
    if status not in TRANSITIONS[case.status]:
        raise ValidationError({"status": f"A case that is {case.get_status_display().lower()} can't move to "
                                         f"{V(status).label.lower()}."})
    today = timezone.localdate()
    if status == V.SUBMITTED:
        if missing_docs:
            raise ValidationError({"status": "Verify these documents first: " + ", ".join(missing_docs) + "."})
        case.submitted_on = _day(data.get("submitted_on"), "submitted_on") or today
        case.reference_number = (data.get("reference_number") or case.reference_number or "")[:60]
    if status == V.BIOMETRICS and data.get("appointment_at"):
        at = data["appointment_at"]
        if not isinstance(at, datetime):
            at = parse_datetime(str(at))
            if at is None:
                raise ValidationError({"appointment_at": "Use a date and time."})
        case.appointment_at = at if timezone.is_aware(at) else timezone.make_aware(at)
    if status in (V.APPROVED, V.REFUSED):
        case.decision_on = _day(data.get("decision_on"), "decision_on") or today
        if case.decision_on > today:
            raise ValidationError({"decision_on": "The decision date can't be in the future."})
    if status == V.APPROVED:
        case.valid_from = _day(data.get("valid_from"), "valid_from") or case.decision_on
        case.valid_until = _day(data.get("valid_until"), "valid_until")
        if case.valid_until is None:
            raise ValidationError({"valid_until": "Enter the date the visa is valid until."})
        if case.valid_until <= case.valid_from:
            raise ValidationError({"valid_until": "Must be after the valid-from date."})
    if status == V.REFUSED:
        reason = (data.get("refusal_reason") or "").strip()
        if not reason:
            raise ValidationError({"refusal_reason": "Record the reason given for the refusal."})
        case.refusal_reason = reason[:300]
    if status == V.WITHDRAWN and data.get("note"):
        case.notes = f"{case.notes}\n\nWithdrawn: {data['note']}".strip()
    before = case.status
    case.status, case.updated_by = status, by
    case.save()
    log_activity(by, "visa.status_changed", case, label=case.number, **{"from": before, "to": status})
    if status in (V.APPROVED, V.REFUSED):
        emit(Trigger.VISA_DECIDED, case, actor=by, visa=case, **(context or {}))
    return case


def record_travel(case, by, data: dict):
    if case.status != V.APPROVED:
        raise ValidationError("Travel can be recorded once the visa is approved.")
    travel = _day(data.get("travel_date"), "travel_date") if "travel_date" in data else case.travel_date
    arrived = _day(data.get("arrived_on"), "arrived_on") if "arrived_on" in data else case.arrived_on
    if travel and case.valid_until and travel > case.valid_until:
        raise ValidationError({"travel_date": "The visa expires before this travel date."})
    if travel and case.valid_from and travel < case.valid_from:
        raise ValidationError({"travel_date": "The visa isn't valid yet on this date."})
    if arrived and travel and arrived < travel:
        raise ValidationError({"arrived_on": "Arrival can't be before departure."})
    if arrived and arrived > timezone.localdate():
        raise ValidationError({"arrived_on": "Arrival can't be in the future."})
    case.travel_date, case.arrived_on = travel, arrived
    if "travel_details" in data:
        case.travel_details = str(data.get("travel_details") or "")[:300]
    case.updated_by = by
    case.save()
    log_activity(by, "visa.travel", case, label=case.number, travel_date=str(travel or ""),
                 arrived_on=str(arrived or ""))
    return case
