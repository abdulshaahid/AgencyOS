from django.apps import AppConfig


class SupportConfig(AppConfig):
    name = "apps.support"
    label = "support"
    verbose_name = "Support tickets"

    def ready(self):
        from django.db.models import Q

        from apps.core import entities, search

        from .models import SupportTicket

        entities.register("support.ticket", SupportTicket, label="Support ticket", href="/support/{id}")
        search.register(search.Provider(
            features=("it-projects",),
            type="ticket", label="Support tickets", model=SupportTicket, fields=("subject",),
            extra_q=lambda q: Q(number__iexact=q.strip()), base=lambda qs: qs.select_related("client"),
            to_result=lambda t: {"title": t.subject, "subtitle": f"{t.number} · {t.get_status_display()}",
                                 "href": f"/support/{t.pk}"},
        ))
