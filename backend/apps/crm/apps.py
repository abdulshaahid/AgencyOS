from django.apps import AppConfig
from django.db.models import Q


class CrmConfig(AppConfig):
    name = "apps.crm"
    label = "crm"
    verbose_name = "CRM"

    def ready(self):
        from apps.approvals import engine as approvals
        from apps.approvals.models import Kind
        from apps.core import entities, search

        from . import normalize, services
        from .models import Contact, Lead

        entities.register("crm.lead", Lead, label="Lead", href="/leads/{id}")
        entities.register("crm.contact", Contact, label="Contact", href="/contacts/{id}")
        approvals.register(Kind.LEAD_REASSIGNMENT, on_approved=services.apply_reassignment)

        def lead_q(q):
            p = normalize.phone(q)
            out = Q(code__iexact=q.strip()) | Q(email_normalized=normalize.email(q))
            return out | Q(phone_normalized__endswith=p[-10:]) if p and len(p) >= 8 else out

        search.register(search.Provider(
            features=("crm", "central-sales"),
            type="lead", label="Leads", model=Lead, fields=("name", "company"), extra_q=lead_q, limit=6,
            base=lambda qs: qs.select_related("stage"),
            to_result=lambda l: {"title": l.name, "subtitle": f"{l.code} · {l.stage.name}", "href": f"/leads/{l.pk}"},
        ))
        search.register(search.Provider(
            features=("crm", "central-sales"),
            type="contact", label="Contacts", model=Contact, fields=("name", "company"),
            extra_q=lambda q: Q(email_normalized=normalize.email(q)) | (
                Q(phone_normalized__endswith=normalize.phone(q)[-10:]) if len(normalize.phone(q)) >= 8 else Q(pk__in=[])),
            to_result=lambda c: {"title": c.name, "subtitle": c.phone or c.email, "href": f"/contacts/{c.pk}"},
        ))
