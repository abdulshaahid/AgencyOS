from rest_framework import serializers

from . import registry
from .models import RecordShare, Role


class RoleSerializer(serializers.ModelSerializer):
    member_count = serializers.IntegerField(read_only=True, default=0)
    level_label = serializers.CharField(source="get_level_display", read_only=True)

    class Meta:
        model = Role
        fields = ["id", "code", "name", "description", "level", "level_label", "is_system", "is_privileged",
                  "is_active", "member_count", "updated_at"]
        read_only_fields = ["is_system"]

    def validate_code(self, value):
        if self.instance and self.instance.is_system and value != self.instance.code:
            raise serializers.ValidationError("Seeded roles keep their code.")
        return value


class RoleDetailSerializer(RoleSerializer):
    grants = serializers.SerializerMethodField()
    fields_access = serializers.SerializerMethodField()

    class Meta(RoleSerializer.Meta):
        fields = RoleSerializer.Meta.fields + ["grants", "fields_access"]

    def get_grants(self, obj):
        return {code: registry.SCOPES[scope] for code, scope in obj.grants.values_list("permission__code", "scope")}

    def get_fields_access(self, obj):
        return {key: ("edit" if edit else "view") for key, edit in obj.field_grants.values_list("field__key", "can_edit")}


class RecordShareSerializer(serializers.ModelSerializer):
    target = serializers.SerializerMethodField()
    shared_by = serializers.SerializerMethodField()

    class Meta:
        model = RecordShare
        fields = ["id", "access", "target", "reason", "expires_at", "shared_by", "created_at"]

    def get_target(self, obj):
        if obj.user_id:
            return {"type": "user", "id": obj.user_id, "name": obj.user.full_name, "initials": obj.user.initials}
        if obj.team_id:
            return {"type": "team", "id": obj.team_id, "name": obj.team.name}
        return {"type": "department", "id": obj.department_id, "name": obj.department.name}

    def get_shared_by(self, obj):
        return obj.shared_by.full_name if obj.shared_by_id else None
