"""Catalogue endpoints (document types, checklist templates) and the building blocks the owning apps use for
per-person documents and visa cases."""

from django.db.models import Q
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from apps.core.models import Attachment
from apps.core.numbering import next_code
from apps.core.services import diff_instance, log_activity, snapshot
from apps.crm.views import covers_unit
from apps.rbac.drf import check_version
from apps.rbac.engine import access_for
from apps.rbac.registry import ALL

from . import services
from .models import ChecklistTemplate, DocumentType
from .serializers import ChecklistTemplateSerializer, DocumentTypeSerializer, document_payload

MODULE_FOR = {ChecklistTemplate.AppliesTo.CANDIDATE: "recruitment", ChecklistTemplate.AppliesTo.APPLICANT: "admissions"}


class _CaseworkReader(BasePermission):
    message = "You don't have access to recruitment or admissions."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        acc = access_for(request.user)
        return acc.has("recruitment.view") or acc.has("admissions.view") or acc.has("settings.edit")


def _may_edit_catalogue(acc, module: str | None, department=None) -> bool:
    if acc.has("settings.edit") or acc.superuser:
        return True
    modules = [module] if module else list(MODULE_FOR.values())
    for m in modules:
        if department is None and acc.level(f"{m}.edit") >= ALL:
            return True
        if department is not None and covers_unit(acc, f"{m}.edit", department):
            return True
    return False


class DocumentTypeViewSet(viewsets.ModelViewSet):
    permission_classes = [_CaseworkReader]
    serializer_class = DocumentTypeSerializer
    pagination_class = None

    def get_queryset(self):
        qs = DocumentType.objects.all()
        if self.request.query_params.get("active") == "1":
            qs = qs.filter(is_active=True)
        return qs

    def _guard(self):
        if not _may_edit_catalogue(access_for(self.request.user), None):
            raise PermissionDenied("Only administrators can change document types.")

    def perform_create(self, serializer):
        self._guard()
        t = serializer.save()
        log_activity(self.request.user, "document_type.created", t, label=t.name)

    def perform_update(self, serializer):
        self._guard()
        before = snapshot(serializer.instance)
        t = serializer.save()
        log_activity(self.request.user, "document_type.updated", t, label=t.name, changes=diff_instance(before, t))

    def perform_destroy(self, instance):
        raise ValidationError("Document types can't be deleted; switch them off instead.")


class ChecklistTemplateViewSet(viewsets.ModelViewSet):
    """Who may read: anyone in recruitment or admissions. Who may change a department's checklists: department-wide
    editors of the matching module, or administrators."""

    permission_classes = [_CaseworkReader]
    serializer_class = ChecklistTemplateSerializer
    pagination_class = None

    def get_queryset(self):
        p = self.request.query_params
        qs = ChecklistTemplate.objects.select_related("department").prefetch_related("items__document_type")
        for f in ("department", "applies_to"):
            if v := p.get(f):
                qs = qs.filter(**{f"{f}_id" if f == "department" else f: v})
        return qs

    def _guard(self, applies_to, department):
        if not _may_edit_catalogue(access_for(self.request.user), MODULE_FOR.get(applies_to), department):
            raise PermissionDenied(f"You can't change checklists for {department.name}.")

    def perform_create(self, serializer):
        d = serializer.validated_data
        self._guard(d["applies_to"], d["department"])
        t = serializer.save()
        log_activity(self.request.user, "checklist.created", t, label=t.name)

    def perform_update(self, serializer):
        t = serializer.instance
        self._guard(t.applies_to, t.department)
        d = serializer.validated_data
        self._guard(d.get("applies_to", t.applies_to), d.get("department", t.department))
        t = serializer.save()
        log_activity(self.request.user, "checklist.updated", t, label=t.name)

    def perform_destroy(self, instance):
        self._guard(instance.applies_to, instance.department)
        log_activity(self.request.user, "checklist.deleted", instance, label=instance.name)
        instance.delete()

    @action(detail=False, methods=["get", "post"])
    def recommended(self, request):
        """GET: the recommended checklists. POST {department_id, preset}: add one to a department."""
        from apps.orgs.models import Department

        from .defaults import PRESETS, load_preset

        if request.method == "GET":
            return Response([{"key": k, "name": v[0], "applies_to": v[1], "track": v[2], "items": len(v[3])}
                             for k, v in PRESETS.items()])
        preset = request.data.get("preset")
        dept = Department.objects.filter(pk=request.data.get("department_id")).first()
        if preset not in PRESETS:
            raise ValidationError({"preset": "Choose a recommended checklist."})
        if dept is None:
            raise ValidationError({"department_id": "Choose a department."})
        self._guard(PRESETS[preset][1], dept)
        tpl = load_preset(dept, preset)
        log_activity(request.user, "checklist.loaded", tpl, label=tpl.name, department=dept.name)
        return Response(ChecklistTemplateSerializer(tpl).data, status=201)


# ------------------------------------------------------------------ per-person documents
class DocumentActionsMixin:
    """Adds ``documents`` endpoints to a person viewset (candidate, applicant). The viewset sets ``doc_model``,
    ``doc_owner_field``, ``identity_field`` (the sensitive-field key for ID numbers and scans) and implements
    ``checklist_args(obj)`` → dict(department, applies_to, track, country)."""

    doc_model = None
    doc_owner_field = ""
    identity_field = ""

    def checklist_args(self, obj) -> dict:  # pragma: no cover - overridden
        raise NotImplementedError

    def _docs(self, obj):
        return self.doc_model.objects.filter(**{self.doc_owner_field: obj}).select_related(
            "document_type", "attachment", "verified_by")

    def _doc_out(self, request, obj):
        acc = access_for(request.user)
        see = acc.can_view_field(self.identity_field)
        docs = list(self._docs(obj))
        return {"summary": services.summary(docs),
                "results": [document_payload(d, can_see_identity=see) for d in docs]}

    def _editable(self, request):
        obj = self.get_object()
        if not access_for(request.user).can("edit", obj):
            raise PermissionDenied("You can't change this record's documents.")
        return obj

    def _doc(self, obj, doc_id):
        doc = self._docs(obj).filter(pk=doc_id).first()
        if doc is None:
            raise ValidationError({"document": "Unknown document."})
        return doc

    def _identity_guard(self, request, doc, writing: bool):
        if not doc.document_type.is_identity:
            return
        acc = access_for(request.user)
        ok = acc.can_edit_field(self.identity_field) if writing else acc.can_view_field(self.identity_field)
        if not ok:
            raise PermissionDenied("You aren't allowed to handle ID documents.")

    @action(detail=True, methods=["get", "post"], url_path="documents")
    def documents(self, request, pk=None):
        if request.method == "GET":
            return Response(self._doc_out(request, self.get_object()))
        obj = self._editable(request)
        t = DocumentType.objects.filter(pk=request.data.get("document_type_id"), is_active=True).first()
        if t is None:
            raise ValidationError({"document_type_id": "Choose a document type."})
        services.add_document(obj, doc_model=self.doc_model, owner_field=self.doc_owner_field, document_type=t,
                              by=request.user, is_required=bool(request.data.get("is_required")))
        return Response(self._doc_out(request, obj), status=201)

    @action(detail=True, methods=["post"], url_path="documents/apply-checklist")
    def apply_checklist(self, request, pk=None):
        obj = self._editable(request)
        services.apply_checklist(obj, doc_model=self.doc_model, owner_field=self.doc_owner_field, by=request.user,
                                 **self.checklist_args(obj))
        return Response(self._doc_out(request, obj))

    @action(detail=True, methods=["patch", "delete"], url_path=r"documents/(?P<doc_id>\d+)")
    def document(self, request, pk=None, doc_id=None):
        obj = self._editable(request)
        doc = self._doc(obj, doc_id)
        if request.method == "DELETE":
            if doc.is_required or doc.status != doc.Status.PENDING or doc.attachment_id:
                raise ValidationError("Only optional documents that haven't been collected can be removed; "
                                      "mark it as not needed instead.")
            name = doc.document_type.name
            doc.delete()
            log_activity(request.user, "documents.removed", obj, document=name)
            return Response(self._doc_out(request, obj))
        self._identity_guard(request, doc, writing=True)
        data = {}
        for f in ("number", "issuing_country", "note", "received", "reopen"):
            if f in request.data:
                data[f] = request.data[f]
        for f in ("issued_on", "expires_on"):
            if f in request.data:
                data[f] = services._day(request.data[f], f)
        if "attachment_id" in request.data:
            aid = request.data.get("attachment_id")
            data["attachment"] = Attachment.objects.filter(pk=aid).first() if aid else None
            if aid and data["attachment"] is None:
                raise ValidationError({"attachment_id": "Unknown file."})
        services.update_document(doc, request.user, data)
        return Response(self._doc_out(request, obj))

    @action(detail=True, methods=["post"], url_path=r"documents/(?P<doc_id>\d+)/(?P<verb>verify|reject|waive)")
    def document_decision(self, request, pk=None, doc_id=None, verb=None):
        obj = self._editable(request)
        doc = self._doc(obj, doc_id)
        self._identity_guard(request, doc, writing=False)
        reason = request.data.get("reason", "")
        {"verify": lambda: services.verify(doc, request.user), "reject": lambda: services.reject(doc, request.user, reason),
         "waive": lambda: services.waive(doc, request.user, reason)}[verb]()
        return Response(self._doc_out(request, obj))


def identity_guard(field_key: str):
    """Entity guard for the attachments endpoint: scans of ID documents need the ID-documents field."""

    def guard(user, doc, writing=False):
        if doc.document_type.is_identity:
            acc = access_for(user)
            if not (acc.can_edit_field(field_key) if writing else acc.can_view_field(field_key)):
                raise PermissionDenied("You aren't allowed to see ID documents.")

    return guard


# ------------------------------------------------------------------ visa cases
class VisaViewSetBase(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Visa cases of one owning app. Subclasses set ``model``, ``owner_model``, ``owner_field``, ``module``,
    ``serializer_class`` and implement ``missing_docs(owner)``, ``context(case)``, ``place(owner)`` → dict."""

    model = owner_model = None
    owner_field = ""
    module = ""
    search_fields = ["number", "country", "reference_number"]
    ordering_fields = ["created_at", "decision_on", "valid_until", "travel_date"]

    def missing_docs(self, owner) -> list[str]:
        return []

    def context(self, case) -> dict:
        return {}

    def get_queryset(self):
        p = self.request.query_params
        qs = access_for(self.request.user).filter(self.model.objects.all(), "view").select_related(
            "owner", "department", self.owner_field, f"{self.owner_field}__contact")
        if v := p.get("status"):
            qs = qs.filter(status__in=v.split(","))
        if p.get("open") == "1":
            qs = qs.filter(status__in=self.model.OPEN)
        if v := p.get(self.owner_field):
            qs = qs.filter(**{f"{self.owner_field}_id": v})
        if v := p.get("country"):
            qs = qs.filter(country__iexact=v)
        if p.get("mine") == "1":
            qs = qs.filter(Q(owner=self.request.user) | Q(**{f"{self.owner_field}__owner": self.request.user}))
        return qs.order_by("-created_at", "-id") if not p.get("ordering") else qs

    def _out(self, case, status=200):
        return Response(self.get_serializer(self.get_queryset().get(pk=case.pk)).data, status=status)

    def _edit(self, request):
        case = self.get_object()
        if not access_for(request.user).can("edit", case):
            raise PermissionDenied("You can't change this visa case.")
        return case

    def create(self, request, *args, **kwargs):
        acc = access_for(request.user)
        owner = self.owner_model.objects.filter(pk=request.data.get(f"{self.owner_field}_id")).first()
        if owner is None or not acc.can("view", owner):
            raise ValidationError({f"{self.owner_field}_id": "Unknown person."})
        if not acc.can("edit", owner):
            raise PermissionDenied("You can't open a visa case for this person.")
        self.check_owner(owner)
        country = (request.data.get("country") or "").strip()
        if not country:
            raise ValidationError({"country": "Which country is the visa for?"})
        if self.model.objects.filter(**{self.owner_field: owner}, country__iexact=country,
                                     status__in=self.model.OPEN).exists():
            raise ValidationError({"country": f"There's already an open {country} visa case for this person."})
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        dept = owner.department
        case = s.save(**{self.owner_field: owner}, number=next_code(f"visa:{dept.code}", f"{dept.code}-VISA-", 5),
                      department=dept, business_unit=owner.business_unit, team=owner.team, owner=owner.owner,
                      created_by=request.user, updated_by=request.user)
        log_activity(request.user, "visa.opened", case, label=case.number, country=case.country)
        return self._out(case, 201)

    def check_owner(self, owner) -> None:
        """Hook: refuse owners that can't have a visa (e.g. a domestic candidate)."""

    def partial_update(self, request, pk=None):
        case = self._edit(request)
        if not case.is_open and set(request.data) - {"notes", "version"}:
            raise ValidationError("A decided case can only take notes; record travel separately.")
        check_version(request, case)
        before = snapshot(case)
        s = self.get_serializer(case, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        case = s.save(updated_by=request.user)
        log_activity(request.user, "visa.updated", case, label=case.number, changes=diff_instance(before, case))
        return self._out(case)

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        case = self._edit(request)
        owner = getattr(case, self.owner_field)
        services.move_visa(case, request.user, request.data.get("status", ""), request.data,
                           missing_docs=self.missing_docs(owner), context=self.context(case))
        return self._out(case)

    @action(detail=True, methods=["post"])
    def travel(self, request, pk=None):
        case = self._edit(request)
        services.record_travel(case, request.user, request.data)
        return self._out(case)
