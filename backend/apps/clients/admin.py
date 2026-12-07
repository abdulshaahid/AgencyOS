from django.contrib import admin

from .models import Client

admin.site.register(Client, list_display=["name", "status", "account_manager"], search_fields=["name"])
