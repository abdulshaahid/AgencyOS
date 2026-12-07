from rest_framework import serializers

from apps.accounts.models import Role, User
from apps.accounts.serializers import UserMiniSerializer

from .models import Client


class ClientSerializer(serializers.ModelSerializer):
    account_manager = UserMiniSerializer(read_only=True)
    account_manager_id = serializers.PrimaryKeyRelatedField(
        source="account_manager",
        queryset=User.objects.filter(is_active=True, role__in=[Role.ADMIN, Role.MANAGER]),
        allow_null=True, required=False, write_only=True,
    )
    project_count = serializers.IntegerField(read_only=True, default=0)
    active_project_count = serializers.IntegerField(read_only=True, default=0)
    logged_minutes = serializers.IntegerField(read_only=True, default=0)
    can_edit = serializers.SerializerMethodField()

    class Meta:
        model = Client
        fields = [
            "id", "name", "industry", "status", "contact_name", "contact_email", "contact_phone", "website",
            "address", "notes", "account_manager", "account_manager_id", "monthly_retainer", "project_count",
            "active_project_count", "logged_minutes", "can_edit", "created_at", "updated_at",
        ]

    def get_can_edit(self, obj):
        user = self.context["request"].user
        return user.is_admin or obj.account_manager_id == user.pk
