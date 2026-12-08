from rest_framework import serializers

from apps.accounts.models import User
from apps.accounts.serializers import UserMiniSerializer
from apps.orgs.models import BusinessUnit, Department

from . import files
from .models import ActivityLog, Attachment, CustomFieldDefinition, FeatureFlag, Notification, SystemSetting


class ActivityLogSerializer(serializers.ModelSerializer):
    actor = UserMiniSerializer(read_only=True)

    class Meta:
        model = ActivityLog
        fields = ["id", "actor", "verb", "target_type", "target_id", "target_label", "project", "department_id",
                  "meta", "changes", "ip", "user_agent", "request_id", "created_at"]


class NotificationSerializer(serializers.ModelSerializer):
    actor = UserMiniSerializer(read_only=True)
    is_read = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = ["id", "actor", "kind", "title", "body", "link", "is_read", "read_at", "created_at"]

    def get_is_read(self, obj):
        return obj.read_at is not None


class AttachmentSerializer(serializers.ModelSerializer):
    uploaded_by = UserMiniSerializer(read_only=True)
    download_url = serializers.SerializerMethodField()
    is_downloadable = serializers.SerializerMethodField()

    class Meta:
        model = Attachment
        fields = ["id", "name", "size", "mime_type", "sha256", "scan_status", "scan_detail", "uploaded_by",
                  "created_at", "is_downloadable", "download_url"]

    def get_is_downloadable(self, obj):
        return files.is_downloadable(obj)

    def get_download_url(self, obj):
        return files.signed_url(obj) if files.is_downloadable(obj) else None


class CustomFieldDefinitionSerializer(serializers.ModelSerializer):
    department_id = serializers.PrimaryKeyRelatedField(source="department", queryset=Department.objects.all(),
                                                       allow_null=True, required=False)

    class Meta:
        model = CustomFieldDefinition
        fields = ["id", "entity", "department_id", "key", "label", "type", "options", "required", "help_text",
                  "position", "is_active", "created_at"]

    def validate_entity(self, value):
        from . import entities

        entities.get(value)
        return value

    def validate(self, attrs):
        t = attrs.get("type", getattr(self.instance, "type", None))
        opts = attrs.get("options", getattr(self.instance, "options", []))
        if t in (CustomFieldDefinition.Type.SELECT, CustomFieldDefinition.Type.MULTI_SELECT):
            if not isinstance(opts, list) or not opts or not all(isinstance(o, str) and o.strip() for o in opts):
                raise serializers.ValidationError({"options": "Add at least one option."})
        if self.instance and "key" in attrs and attrs["key"] != self.instance.key:
            raise serializers.ValidationError({"key": "A field's key can't change once created."})
        if self.instance and "entity" in attrs and attrs["entity"] != self.instance.entity:
            raise serializers.ValidationError({"entity": "A field can't move to another record type."})
        return attrs


class FeatureFlagSerializer(serializers.ModelSerializer):
    department_ids = serializers.PrimaryKeyRelatedField(source="departments", many=True, required=False,
                                                        queryset=Department.objects.all())
    business_unit_ids = serializers.PrimaryKeyRelatedField(source="business_units", many=True, required=False,
                                                           queryset=BusinessUnit.objects.all())
    user_ids = serializers.PrimaryKeyRelatedField(source="users", many=True, required=False,
                                                  queryset=User.objects.filter(is_active=True))

    class Meta:
        model = FeatureFlag
        fields = ["id", "key", "name", "description", "enabled", "department_ids", "business_unit_ids", "user_ids",
                  "updated_at"]
        read_only_fields = ["key"]


class SystemSettingSerializer(serializers.ModelSerializer):
    class Meta:
        model = SystemSetting
        fields = ["key", "value", "description", "updated_at"]
        read_only_fields = ["key", "description"]
