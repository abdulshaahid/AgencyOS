from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import Department, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ["first_name"]
    list_display = ["email", "full_name", "role", "department", "manager", "is_active"]
    list_filter = ["role", "department", "is_active"]
    search_fields = ["email", "first_name", "last_name", "employee_code"]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Profile", {"fields": ("first_name", "last_name", "employee_code", "job_title", "phone")}),
        ("Organisation", {"fields": ("role", "department", "manager", "employment_type", "hourly_cost",
                                     "weekly_capacity_hours", "joined_on")}),
        ("Access", {"fields": ("is_active", "is_staff", "is_superuser")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "first_name", "role", "password1", "password2")}),)


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "head", "is_active"]
