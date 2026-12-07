from django.contrib import admin

from .models import TimeEntry, Timesheet

admin.site.register(Timesheet, list_display=["user", "week_start", "status"], list_filter=["status"])
admin.site.register(TimeEntry, list_display=["user", "project", "date", "minutes"])
