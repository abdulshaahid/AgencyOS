from django.apps import AppConfig


class RecruitmentConfig(AppConfig):
    name = "apps.recruitment"
    label = "recruitment"
    verbose_name = "Recruitment"

    def ready(self):
        from django.db.models import Q

        from apps.core import entities, search
        from apps.documents import services as docs
        from apps.documents.views import identity_guard

        from .models import Candidate, CandidateDocument, Employer, Placement, Vacancy, VisaCase

        entities.register("recruitment.candidate", Candidate, label="Candidate", href="/recruitment/candidates/{id}")
        entities.register("recruitment.employer", Employer, label="Employer", href="/recruitment/employers/{id}")
        entities.register("recruitment.vacancy", Vacancy, label="Vacancy", href="/recruitment/vacancies/{id}")
        entities.register("recruitment.placement", Placement, label="Placement",
                          href="/recruitment/candidates/{candidate_id}")
        entities.register("recruitment.visa", VisaCase, label="Visa case", href="/recruitment/candidates/{candidate_id}")
        entities.register("recruitment.document", CandidateDocument, label="Candidate document",
                          href="/recruitment/candidates/{candidate_id}", department_field=None,
                          guard=identity_guard("recruitment.id_documents"))
        docs.register(CandidateDocument, "candidate", lambda d: {
            "assignee": d.candidate.owner, "department": d.candidate.department,
            "business_unit": d.candidate.business_unit, "person": d.candidate.contact.name,
            "link": f"/recruitment/candidates/{d.candidate_id}"})

        search.register(search.Provider(
            features=("recruitment",),
            type="candidate", label="Candidates", model=Candidate, fields=("contact__name", "headline"),
            extra_q=lambda q: Q(code__iexact=q.strip()), base=lambda qs: qs.select_related("contact"),
            to_result=lambda c: {"title": c.contact.name, "subtitle": f"{c.code} · {c.get_status_display()}",
                                 "href": f"/recruitment/candidates/{c.pk}"},
        ))
        search.register(search.Provider(
            features=("recruitment",),
            type="employer", label="Employers", model=Employer, fields=("name",),
            to_result=lambda e: {"title": e.name, "subtitle": f"{e.code} · {e.city or e.country}",
                                 "href": f"/recruitment/employers/{e.pk}"},
        ))
        search.register(search.Provider(
            features=("recruitment",),
            type="vacancy", label="Vacancies", model=Vacancy, fields=("title",),
            extra_q=lambda q: Q(code__iexact=q.strip()), base=lambda qs: qs.select_related("employer"),
            to_result=lambda v: {"title": v.title, "subtitle": f"{v.code} · {v.employer.name}",
                                 "href": f"/recruitment/vacancies/{v.pk}"},
        ))
