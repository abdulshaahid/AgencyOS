from django.contrib import admin

from .models import Project, Task

admin.site.register(Project, list_display=["name", "key", "client", "manager", "status"], search_fields=["name"])
admin.site.register(Task, list_display=["title", "project", "status", "assignee", "due_date"],
                    list_filter=["status", "priority"], search_fields=["title"])
