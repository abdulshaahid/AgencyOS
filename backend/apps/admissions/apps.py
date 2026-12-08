from django.apps import AppConfig


class AdmissionsConfig(AppConfig):
    name = "apps.admissions"
    label = "admissions"
    verbose_name = "Education admissions"

    def ready(self):
        from django.db.models import Q

        from apps.core import entities, search
        from apps.documents import services as docs
        from apps.documents.views import identity_guard

        from .models import AdmissionApplication, Applicant, ApplicantDocument, Institution, StudentVisa

        entities.register("admissions.student", Applicant, label="Education student", href="/admissions/students/{id}")
        entities.register("admissions.institution", Institution, label="Institution",
                          href="/admissions/institutions/{id}")
        entities.register("admissions.application", AdmissionApplication, label="Admission application",
                          href="/admissions/students/{applicant_id}")
        entities.register("admissions.visa", StudentVisa, label="Student visa", href="/admissions/students/{applicant_id}")
        entities.register("admissions.document", ApplicantDocument, label="Student document",
                          href="/admissions/students/{applicant_id}", department_field=None,
                          guard=identity_guard("admissions.id_documents"))
        docs.register(ApplicantDocument, "applicant", lambda d: {
            "assignee": d.applicant.owner, "department": d.applicant.department,
            "business_unit": d.applicant.business_unit, "person": d.applicant.contact.name,
            "link": f"/admissions/students/{d.applicant_id}"})

        search.register(search.Provider(
            features=("admissions",),
            type="edu_student", label="Education students", model=Applicant, fields=("contact__name",),
            extra_q=lambda q: Q(code__iexact=q.strip()), base=lambda qs: qs.select_related("contact"),
            to_result=lambda a: {"title": a.contact.name, "subtitle": f"{a.code} · {a.get_status_display()}",
                                 "href": f"/admissions/students/{a.pk}"},
        ))
        search.register(search.Provider(
            features=("admissions",),
            type="institution", label="Institutions", model=Institution, fields=("name",),
            to_result=lambda i: {"title": i.name, "subtitle": f"{i.city + ', ' if i.city else ''}{i.country}",
                                 "href": f"/admissions/institutions/{i.pk}"},
        ))
