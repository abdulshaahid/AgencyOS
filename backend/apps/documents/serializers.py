from django.db import transaction
from rest_framework import serializers

from apps.accounts.serializers import UserMiniSerializer
from apps.orgs.models import Department

from .models import ChecklistItem, ChecklistTemplate, DocumentType, PersonDocument


class DocumentTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentType
        fields = ["id", "code", "name", "category", "description", "has_number", "has_expiry", "is_identity",
                  "is_active"]


class ChecklistItemSerializer(serializers.ModelSerializer):
    document_type_id = serializers.PrimaryKeyRelatedField(source="document_type",
                                                          queryset=DocumentType.objects.filter(is_active=True))
    document_type = DocumentTypeSerializer(read_only=True)

    class Meta:
        model = ChecklistItem
        fields = ["id", "document_type_id", "document_type", "is_required", "min_validity_months", "instructions",
                  "position"]


class ChecklistTemplateSerializer(serializers.ModelSerializer):
    department_id = serializers.PrimaryKeyRelatedField(source="department", queryset=Department.objects.all())
    department = serializers.SerializerMethodField()
    items = ChecklistItemSerializer(many=True)

    class Meta:
        model = ChecklistTemplate
        fields = ["id", "name", "department_id", "department", "applies_to", "track", "country", "description",
                  "is_active", "items"]

    def get_department(self, obj):
        return {"id": obj.department_id, "name": obj.department.name, "code": obj.department.code}

    def validate_items(self, items):
        seen = set()
        for i in items:
            if i["document_type"].pk in seen:
                raise serializers.ValidationError(f"{i['document_type'].name} is listed twice.")
            seen.add(i["document_type"].pk)
        return items

    def validate_track(self, v):
        v = (v or "").upper().strip()
        if v and v not in ("DOMESTIC", "ABROAD", "INDIA"):
            raise serializers.ValidationError("Use DOMESTIC, ABROAD or INDIA, or leave it empty.")
        return v

    @transaction.atomic
    def create(self, data):
        items = data.pop("items", [])
        tpl = ChecklistTemplate.objects.create(**data)
        self._items(tpl, items)
        return tpl

    @transaction.atomic
    def update(self, tpl, data):
        items = data.pop("items", None)
        for k, v in data.items():
            setattr(tpl, k, v)
        tpl.save()
        if items is not None:
            tpl.items.all().delete()
            self._items(tpl, items)
        return tpl

    def _items(self, tpl, items):
        ChecklistItem.objects.bulk_create([ChecklistItem(template=tpl, position=n, **{k: v for k, v in i.items()
                                                                                       if k != "position"})
                                           for n, i in enumerate(items)])


def document_payload(doc: PersonDocument, *, can_see_identity: bool) -> dict:
    t = doc.document_type
    hidden = t.is_identity and not can_see_identity
    att = doc.attachment
    return {
        "id": doc.pk,
        "document_type": DocumentTypeSerializer(t).data,
        "status": doc.status,
        "is_required": doc.is_required,
        "min_validity_months": doc.min_validity_months,
        "number": None if hidden else doc.number,
        "issuing_country": doc.issuing_country,
        "issued_on": doc.issued_on,
        "expires_on": doc.expires_on,
        "attachment": None if hidden or att is None else {"id": att.pk, "name": att.name, "size": att.size,
                                                          "scan_status": att.scan_status},
        "has_attachment": att is not None,
        "restricted": hidden,
        "note": doc.note,
        "rejection_reason": doc.rejection_reason,
        "received_at": doc.received_at,
        "verified_at": doc.verified_at,
        "verified_by": UserMiniSerializer(doc.verified_by).data if doc.verified_by_id else None,
    }


class VisaSerializerBase(serializers.ModelSerializer):
    """Subclass with ``class Meta(VisaSerializerBase.Meta): model = …`` and add the owner field."""

    owner = UserMiniSerializer(read_only=True)
    department = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    is_open = serializers.BooleanField(read_only=True)
    days_to_expiry = serializers.SerializerMethodField()

    class Meta:
        fields = ["id", "number", "country", "visa_type", "category", "status", "reference_number", "submitted_on",
                  "appointment_at", "decision_on", "valid_from", "valid_until", "refusal_reason", "travel_date",
                  "travel_details", "arrived_on", "notes", "owner", "department", "can_edit", "is_open",
                  "days_to_expiry", "created_at", "updated_at", "version"]
        read_only_fields = ["number", "status", "submitted_on", "decision_on", "valid_from", "valid_until",
                            "refusal_reason", "travel_date", "arrived_on", "version"]

    def get_department(self, obj):
        return {"id": obj.department_id, "name": obj.department.name} if obj.department_id else None

    def get_can_edit(self, obj):
        from apps.rbac.engine import access_for

        req = self.context.get("request")
        return bool(req and access_for(req.user).can("edit", obj))

    def get_days_to_expiry(self, obj):
        from django.utils import timezone

        return (obj.valid_until - timezone.localdate()).days if obj.valid_until else None
