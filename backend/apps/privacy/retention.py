"""Retention schedules (DPDP s.8(7): erase personal data once its purpose is served).

Each rule names the records it covers, the default period and what happens when the period runs out. The
period and on/off switch are stored in ``RetentionPolicy`` so an administrator can change them; the rule
itself is code, so nothing outside these rules can ever be purged.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta

from django.db.models import Exists, Max, OuterRef, Q
from django.utils import timezone

from .models import RetentionPolicy


@dataclass(frozen=True)
class Rule:
    key: str
    label: str
    description: str
    default_days: int
    action: str  # "anonymise" | "delete"
    candidates: Callable  # cutoff -> queryset of records due
    apply: Callable  # (queryset, user) -> int


def _dormant_contacts(cutoff):
    """People who only ever enquired: no student, applicant, candidate, invoice, portal account or referral record,
    no open enquiry, and nothing touched since the cutoff."""
    from apps.academy.models import Student
    from apps.admissions.models import Applicant
    from apps.crm.models import Contact, Lead
    from apps.finance.models import Invoice
    from apps.portal.models import PortalAccount
    from apps.recruitment.models import Candidate

    open_lead = Lead.all_objects.filter(contact=OuterRef("pk")).exclude(status__in=["WON", "LOST"])
    return (Contact.all_objects.filter(anonymised_at__isnull=True, updated_at__lt=cutoff)
            .annotate(last_lead=Max("leads__updated_at"))
            .filter(Q(last_lead__isnull=True) | Q(last_lead__lt=cutoff))
            .exclude(Exists(open_lead))
            .exclude(Exists(Student.objects.filter(contact=OuterRef("pk"))))
            .exclude(Exists(Applicant.objects.filter(contact=OuterRef("pk"))))
            .exclude(Exists(Candidate.objects.filter(contact=OuterRef("pk"))))
            .exclude(Exists(Invoice.objects.filter(contact=OuterRef("pk"))))
            .exclude(Exists(PortalAccount.objects.filter(contact=OuterRef("pk"))))
            .exclude(referral__isnull=False))


def _anonymise(qs, user):
    from .services import anonymise_contact

    n = 0
    for contact in qs.iterator(chunk_size=200):
        anonymise_contact(contact, by=user, reason="Retention schedule")
        n += 1
    return n


def _read_notifications(cutoff):
    from apps.core.models import Notification

    return Notification.objects.filter(read_at__isnull=False, created_at__lt=cutoff)


def _report_files(cutoff):
    from apps.reports.models import ReportJob

    return ReportJob.objects.filter(created_at__lt=cutoff)


def _privacy_exports(cutoff):
    from .models import DataRequest

    return DataRequest.objects.filter(completed_at__lt=cutoff).exclude(export_file="")


def _import_files(cutoff):
    from apps.crm.models import ImportJob

    return ImportJob.objects.filter(created_at__lt=cutoff).exclude(file="")


def _delete(qs, user):
    return qs.delete()[0]


def _delete_with_file(field: str):
    def run(qs, user):
        n = 0
        for obj in qs.iterator(chunk_size=200):
            getattr(obj, field).delete(save=False)
            obj.delete()
            n += 1
        return n
    return run


def _drop_file(field: str):
    def run(qs, user):
        n = 0
        for obj in qs.iterator(chunk_size=200):
            getattr(obj, field).delete(save=False)
            obj.save(update_fields=[field])
            n += 1
        return n
    return run


RULES: tuple[Rule, ...] = (
    Rule("dormant_enquiries", "Enquiries that never became customers",
         "People who only enquired, with no open enquiry, course, application, candidacy or invoice. "
         "Their details are erased; enquiry counts stay in reports.",
         3 * 365, "anonymise", _dormant_contacts, _anonymise),
    Rule("import_files", "Uploaded lead spreadsheets",
         "The original files behind lead imports. The imported leads are kept.",
         90, "delete file", _import_files, _drop_file("file")),
    Rule("report_files", "Generated report downloads",
         "Report files built in the background for someone to download.",
         30, "delete", _report_files, _delete_with_file("file")),
    Rule("privacy_exports", "Data copies sent to people",
         "The files produced for access requests, once the request is complete.",
         30, "delete file", _privacy_exports, _drop_file("export_file")),
    Rule("read_notifications", "Read notifications",
         "In-app notifications someone has already read.",
         180, "delete", _read_notifications, _delete),
)
RULES_BY_KEY = {r.key: r for r in RULES}


def ensure_policies() -> dict[str, RetentionPolicy]:
    have = {p.key: p for p in RetentionPolicy.objects.all()}
    for r in RULES:
        if r.key not in have:
            have[r.key] = RetentionPolicy.objects.create(key=r.key, keep_days=r.default_days)
    return have


def due(rule: Rule, policy: RetentionPolicy):
    return rule.candidates(timezone.now() - timedelta(days=policy.keep_days))


def run(keys: list[str] | None = None, *, user=None, dry_run: bool = False) -> dict[str, int]:
    """Apply every active policy (or just ``keys``). Returns the number of records handled per rule."""
    from apps.core.services import log_activity

    policies = ensure_policies()
    out = {}
    for rule in RULES:
        if keys is not None and rule.key not in keys:
            continue
        p = policies[rule.key]
        if keys is None and not p.active:
            continue
        qs = due(rule, p)
        if dry_run:
            out[rule.key] = qs.count()
            continue
        n = rule.apply(qs, user)
        p.last_run_at, p.last_count = timezone.now(), n
        p.save(update_fields=["last_run_at", "last_count", "updated_at"])
        if n:
            log_activity(user, "privacy.retention_applied", p, label=rule.label, count=n)
        out[rule.key] = n
    return out
