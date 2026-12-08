from django.apps import AppConfig


class AcademyConfig(AppConfig):
    name = "apps.academy"
    label = "academy"
    verbose_name = "Academy"

    def ready(self):
        from django.db.models import Q

        from apps.approvals import engine as approvals
        from apps.approvals.models import Kind
        from apps.core import entities, search

        from . import services
        from .models import Batch, Course, Enrolment, Student

        entities.register("academy.student", Student, label="Student", href="/academy/students/{id}")
        entities.register("academy.batch", Batch, label="Batch", href="/academy/batches/{id}")
        entities.register("academy.course", Course, label="Course", href="/academy/courses/{id}")
        entities.register("academy.enrolment", Enrolment, label="Enrolment", href="/academy/students/{student_id}")
        approvals.register(Kind.DISCOUNT, on_approved=services.apply_discount, on_rejected=services.reject_discount)
        approvals.register(Kind.REFUND, on_approved=services.approve_refund, on_rejected=services.reject_refund)

        search.register(search.Provider(
            features=("academy",),
            type="student", label="Students", model=Student, fields=("contact__name",),
            extra_q=lambda q: Q(code__iexact=q.strip()), base=lambda qs: qs.select_related("contact", "academy"),
            to_result=lambda s: {"title": s.contact.name, "subtitle": f"{s.code} · {s.academy.name}",
                                 "href": f"/academy/students/{s.pk}"},
        ))
        search.register(search.Provider(
            features=("academy",),
            type="batch", label="Batches", model=Batch, fields=("name", "code"), base=lambda qs: qs.select_related("course"),
            to_result=lambda b: {"title": b.name or b.code, "subtitle": f"{b.code} · {b.course.name}",
                                 "href": f"/academy/batches/{b.pk}"},
        ))
