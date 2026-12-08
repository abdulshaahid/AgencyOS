from django.apps import AppConfig


class SalesConfig(AppConfig):
    name = "apps.sales"
    label = "sales"
    verbose_name = "Quotations & contracts"

    def ready(self):
        from django.db.models import Q

        from apps.approvals import engine as approvals
        from apps.approvals.models import Kind
        from apps.core import entities, search

        from . import services
        from .models import Contract, Quotation

        entities.register("sales.quotation", Quotation, label="Quotation", href="/quotations/{id}")
        entities.register("sales.contract", Contract, label="Contract", href="/contracts/{id}")
        approvals.register(Kind.QUOTATION, on_approved=services.quotation_approved,
                           on_rejected=services.quotation_rejected, model=Quotation)
        approvals.register(Kind.CONTRACT, on_approved=services.contract_approved,
                           on_rejected=services.contract_rejected, model=Contract)
        search.register(search.Provider(
            features=("it-projects",),
            type="quotation", label="Quotations", model=Quotation, fields=("title",),
            extra_q=lambda q: Q(number__iexact=q.strip()), base=lambda qs: qs.select_related("client", "lead"),
            to_result=lambda x: {"title": x.title, "subtitle": f"{x.number} · {x.get_status_display()}",
                                 "href": f"/quotations/{x.pk}"},
        ))
