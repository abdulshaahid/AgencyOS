"""``/api/portal/...``: the customer's own view (Part C.22). Every query starts from the signed-in account's
contact (and, for a client contact, their company); nothing takes an id that isn't re-checked against that."""

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from apps.core.services import log_activity, notify

from . import auth, services
from .auth import IsPortalUser, PortalAuthentication
from .models import PortalAccount


class _AuthThrottle(AnonRateThrottle):
    rate = "20/min"


class _Public(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [_AuthThrottle]

    def _enabled(self):
        from apps.core.models import FeatureFlag

        if not FeatureFlag.objects.filter(key="client-portal", enabled=True).exists():
            raise NotFound("The portal isn't available.")


def _session(acc: PortalAccount) -> dict:
    acc.refresh_from_db(fields=["token_version"])
    return {"token": auth.issue(acc), "expires_in": auth.MAX_AGE, "name": acc.contact.name}


class AcceptView(_Public):
    def post(self, request):
        self._enabled()
        acc = services.accept(request.data.get("token", ""), request.data.get("password", ""))
        return Response(_session(acc))


class LoginView(_Public):
    def post(self, request):
        self._enabled()
        acc = services.login(request.data.get("email", ""), request.data.get("password", ""))
        return Response(_session(acc))


class _Portal(APIView):
    authentication_classes = [PortalAuthentication]
    permission_classes = [IsPortalUser]

    @property
    def account(self) -> PortalAccount:
        return self.request.user.account

    @property
    def contact(self):
        return self.account.contact

    # ---- what belongs to this person
    def invoices(self):
        from apps.finance.models import Invoice

        q = Q(contact=self.contact)
        if self.account.client_id:
            q |= Q(client_id=self.account.client_id)
        return Invoice.objects.filter(q).exclude(status__in=[Invoice.Status.DRAFT]).order_by("-date", "-id")

    def enrolments(self):
        from apps.academy.models import Enrolment

        return Enrolment.objects.filter(student__contact=self.contact).select_related("course", "academy", "batch")

    def candidates(self):
        from apps.recruitment.models import Candidate

        return Candidate.objects.filter(contact=self.contact)

    def applicants(self):
        from apps.admissions.models import Applicant

        return Applicant.objects.filter(contact=self.contact)


class LogoutView(_Portal):
    def post(self, request):
        services.end_sessions(self.account)
        return Response(status=204)


class MeView(_Portal):
    def get(self, request):
        c = self.contact
        return Response({"name": c.name, "email": self.account.email, "phone": c.phone,
                         "client": self.account.client.name if self.account.client_id else None,
                         "has": {"invoices": self.invoices().exists(), "fees": self.enrolments().exists(),
                                 "jobs": self.candidates().exists(), "admissions": self.applicants().exists()}})


def _money(v):
    return str(v) if v is not None else None


class InvoicesView(_Portal):
    def get(self, request):
        from apps.finance.models import Invoice

        out = []
        for inv in self.invoices()[:200]:
            out.append({"id": inv.pk, "number": inv.number, "kind": inv.kind, "date": inv.date,
                        "due_date": inv.due_date, "total": _money(inv.total), "balance": _money(inv.balance),
                        "status": inv.status, "status_label": inv.get_status_display(),
                        "payable": inv.kind == Invoice.Kind.INVOICE and inv.status in Invoice.OPEN and inv.balance > 0})
        return Response({"results": out})


class InvoicePdfView(_Portal):
    def get(self, request, pk):
        from apps.finance.pdf import invoice_pdf

        inv = self.invoices().filter(pk=pk).first()
        if inv is None:
            raise NotFound()
        log_activity(None, "portal.invoice_downloaded", inv, label=inv.number)
        resp = HttpResponse(invoice_pdf(inv), content_type="application/pdf")
        resp["Content-Disposition"] = f'inline; filename="{inv.number.replace("/", "-")}.pdf"'
        return resp


class InvoicePayView(_Portal):
    def post(self, request, pk):
        from apps.finance import gateway

        inv = self.invoices().filter(pk=pk).first()
        if inv is None:
            raise NotFound()
        link = gateway.link_for_invoice(inv, inv.owner)
        return Response({"url": link.url, "amount": _money(link.amount)})


class FeesView(_Portal):
    def get(self, request):
        out = []
        for enr in self.enrolments().prefetch_related("installments"):
            out.append({"id": enr.pk, "course": enr.course.name, "academy": enr.academy.name,
                        "batch": enr.batch.name if enr.batch_id else None, "status": enr.status,
                        "fee": _money(enr.net_fee), "balance": _money(enr.balance()),
                        "installments": [{"id": i.pk, "number": i.number, "due_date": i.due_date,
                                          "amount": _money(i.amount), "paid": _money(i.paid_amount),
                                          "status": i.status, "status_label": i.get_status_display(),
                                          "payable": i.status not in ("PAID", "WAIVED") and i.amount > i.paid_amount}
                                         for i in enr.installments.all()]})
        return Response({"results": out})


class FeePayView(_Portal):
    def post(self, request, pk):
        from apps.academy.models import FeeInstallment
        from apps.finance import gateway

        inst = FeeInstallment.objects.filter(pk=pk, enrolment__in=self.enrolments()).select_related(
            "enrolment").first()
        if inst is None:
            raise NotFound()
        link = gateway.link_for_installment(inst, inst.enrolment.owner)
        return Response({"url": link.url, "amount": _money(link.amount)})


class CertificatesView(_Portal):
    def get(self, request):
        from django.conf import settings

        from apps.academy.models import Certificate

        certs = Certificate.objects.filter(enrolment__in=self.enrolments(), revoked_at__isnull=True).select_related(
            "enrolment__course")
        return Response({"results": [{"id": c.pk, "number": c.number, "course": c.enrolment.course.name,
                                      "issued_on": c.issued_on, "grade": c.grade,
                                      "verify_url": f"{settings.APP_URL}/verify/{c.verification_code}"}
                                     for c in certs]})


class CertificatePdfView(_Portal):
    def get(self, request, pk):
        from apps.academy import services as academy
        from apps.academy.models import Certificate

        cert = Certificate.objects.filter(pk=pk, enrolment__in=self.enrolments(), revoked_at__isnull=True).first()
        if cert is None:
            raise NotFound()
        resp = HttpResponse(academy.certificate_pdf(cert), content_type="application/pdf")
        resp["Content-Disposition"] = f'inline; filename="{cert.number.replace("/", "-")}.pdf"'
        return resp


class ApplicationsView(_Portal):
    """Job applications, study-abroad applications and visa cases: status only, no internal notes."""

    def get(self, request):
        from apps.admissions.models import AdmissionApplication, StudentVisa
        from apps.recruitment.models import Application, VisaCase

        jobs = Application.objects.filter(candidate__in=self.candidates()).select_related("vacancy")
        study = AdmissionApplication.objects.filter(applicant__in=self.applicants()).select_related(
            "program", "institution")
        visas = list(VisaCase.objects.filter(candidate__in=self.candidates())) + list(
            StudentVisa.objects.filter(applicant__in=self.applicants()))
        return Response({
            "jobs": [{"id": a.pk, "title": a.vacancy.title, "location": ", ".join(
                x for x in (a.vacancy.location, a.vacancy.country) if x), "stage": a.stage,
                "stage_label": a.get_stage_display(), "updated": a.stage_changed_at or a.created_at} for a in jobs],
            "admissions": [{"id": a.pk, "program": a.program.name, "institution": a.institution.name,
                            "intake": a.intake, "status": a.status, "status_label": a.get_status_display(),
                            "offer_expires_on": a.offer_expires_on} for a in study],
            "visas": [{"number": v.number, "country": v.country, "type": v.get_visa_type_display(),
                       "status": v.status, "status_label": v.get_status_display(),
                       "appointment_at": v.appointment_at, "decision_on": v.decision_on} for v in visas]})


def _person_docs(view):
    from apps.admissions.models import ApplicantDocument
    from apps.recruitment.models import CandidateDocument

    return [("candidate", d) for d in CandidateDocument.objects.filter(
        candidate__in=view.candidates()).select_related("document_type", "candidate__owner")] + [
        ("applicant", d) for d in ApplicantDocument.objects.filter(
            applicant__in=view.applicants()).select_related("document_type", "applicant__owner")]


class DocumentsView(_Portal):
    """The documents we've asked for. The customer can upload a file for one that's still outstanding; staff
    verify it as usual. ID numbers and verification notes stay internal."""

    def get(self, request):
        return Response({"results": [
            {"kind": kind, "id": d.pk, "name": d.document_type.name, "required": d.is_required, "status": d.status,
             "status_label": d.get_status_display(), "has_file": bool(d.attachment_id),
             "rejection_reason": d.rejection_reason if d.status == "REJECTED" else "",
             "uploadable": d.status in ("PENDING", "REJECTED", "EXPIRED")}
            for kind, d in _person_docs(self)]})


class DocumentUploadView(_Portal):
    def post(self, request, kind, pk):
        from django.conf import settings

        from apps.core import files
        from apps.core.models import Attachment
        from apps.documents import services as docs

        doc = next((d for k, d in _person_docs(self) if k == kind and d.pk == int(pk)), None)
        if doc is None:
            raise NotFound()
        if doc.status not in ("PENDING", "REJECTED", "EXPIRED"):
            raise ValidationError("We already have this document.")
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": "Choose a file to upload."})
        files.validate_upload(upload)
        needs_scan = bool(settings.UPLOADS["CLAMAV_HOST"])
        with transaction.atomic():
            att = Attachment.objects.create(
                content_type=ContentType.objects.get_for_model(type(doc)), object_id=doc.pk, file=upload,
                name=upload.name[:255], size=upload.size, mime_type=files.guess_mime(upload.name),
                sha256=files.sha256_of(upload), uploaded_by=None,
                scan_status=Attachment.Scan.PENDING if needs_scan else Attachment.Scan.SKIPPED)
            docs.update_document(doc, None, {"attachment": att, "received": True,
                                             "note": "Uploaded by the customer through the portal"})
            if needs_scan:
                from apps.core.tasks import scan_attachment

                transaction.on_commit(lambda: scan_attachment.delay(att.pk))
        person = getattr(doc, kind)
        if person.owner_id:
            notify(person.owner, kind="SHARE", title=f"{self.contact.name} uploaded {doc.document_type.name}",
                   body="Uploaded through the portal; please verify it.",
                   link=f"/{'recruitment/candidates' if kind == 'candidate' else 'admissions/students'}/{person.pk}")
        return Response({"id": doc.pk, "status": doc.status}, status=201)
