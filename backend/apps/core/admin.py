from django.contrib import admin

from .models import ActivityLog, Notification

admin.site.register(ActivityLog, list_display=["created_at", "actor", "verb", "target_label"])
admin.site.register(Notification, list_display=["created_at", "recipient", "title", "read_at"])
