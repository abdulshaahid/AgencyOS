from django.contrib import admin

from .models import AttendanceRecord, LeaveRequest

admin.site.register(AttendanceRecord, list_display=["user", "date", "status", "check_in", "check_out"])
admin.site.register(LeaveRequest, list_display=["user", "leave_type", "start_date", "end_date", "status"])
