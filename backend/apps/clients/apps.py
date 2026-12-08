from django.apps import AppConfig


class ClientsConfig(AppConfig):
    name = "apps.clients"

    def ready(self):
        from apps.core import entities, search

        from .models import Client

        entities.register("clients.client", Client, label="Client", href="/clients/{id}")
        search.register(search.Provider(
            type="client", label="Clients", model=Client, fields=("name",),
            to_result=lambda c: {"title": c.name, "subtitle": c.industry, "href": f"/clients/{c.pk}"},
        ))
