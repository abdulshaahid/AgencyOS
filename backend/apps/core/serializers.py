from rest_framework import serializers

from apps.accounts.serializers import UserMiniSerializer

from .models import ActivityLog, Notification


class ActivityLogSerializer(serializers.ModelSerializer):
    actor = UserMiniSerializer(read_only=True)

    class Meta:
        model = ActivityLog
        fields = ["id", "actor", "verb", "target_type", "target_id", "target_label", "project", "meta", "created_at"]


class NotificationSerializer(serializers.ModelSerializer):
    actor = UserMiniSerializer(read_only=True)
    is_read = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = ["id", "actor", "kind", "title", "body", "link", "is_read", "read_at", "created_at"]

    def get_is_read(self, obj):
        return obj.read_at is not None
