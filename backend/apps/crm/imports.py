"""Lead import from CSV or Excel: upload → inspect (headers, sample, suggested mapping) → preview (row-level
validation and duplicate check, nothing saved) → run (background job) → optional rollback."""

import csv
import io
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.core.services import log_activity

from . import normalize
from .models import ImportJob, Lead, LeadAssignment, LeadSource, Tag

MAX_ROWS = 10_000
FIELDS = {
    "name": ("Customer name", True), "phone": ("Phone", False), "email": ("Email", False),
    "company": ("Company", False), "city": ("City", False), "interest": ("Interested in", False),
    "expected_revenue": ("Expected revenue", False), "priority": ("Priority", False),
    "source": ("Lead source", False), "owner_email": ("Assigned to (email)", False),
    "next_follow_up_at": ("Next follow-up", False), "next_action": ("Next action", False),
    "notes": ("Notes", False), "tags": ("Tags (comma separated)", False), "utm_source": ("UTM source", False),
    "utm_medium": ("UTM medium", False), "utm_campaign": ("UTM campaign", False),
}
SYNONYMS = {
    "name": ("name", "full name", "customer", "customer name", "lead name", "student name", "candidate name"),
    "phone": ("phone", "mobile", "phone number", "mobile number", "contact number", "whatsapp"),
    "email": ("email", "email address", "e-mail", "mail"),
    "company": ("company", "organisation", "organization", "business"),
    "city": ("city", "location", "town"),
    "interest": ("interest", "course", "service", "requirement", "interested in"),
    "expected_revenue": ("expected revenue", "budget", "deal value", "value", "amount"),
    "priority": ("priority",), "source": ("source", "lead source"), "owner_email": ("owner", "assigned to", "owner email", "assigned to (email)"),
    "next_follow_up_at": ("follow up", "next follow up", "next follow-up", "follow-up date"), "next_action": ("next action",),
    "notes": ("notes", "remarks", "comments"), "tags": ("tags", "labels", "tags (comma separated)"),
    "utm_source": ("utm_source", "utm source"), "utm_medium": ("utm_medium", "utm medium"),
    "utm_campaign": ("utm_campaign", "utm campaign", "campaign"),
}


def _clean_header(h) -> str:
    return re.sub(r"\s+", " ", str(h or "").strip())


def read_table(fh, filename: str) -> tuple[list[str], list[dict]]:
    name = filename.lower()
    if name.endswith((".xlsx", ".xlsm")):
        from openpyxl import load_workbook

        wb = load_workbook(fh, read_only=True, data_only=True)
        ws = wb.worksheets[0]
        it = ws.iter_rows(values_only=True)
        headers = [_clean_header(h) for h in next(it, [])]
        rows = []
        for r in it:
            if r is None or all(v in (None, "") for v in r):
                continue
            rows.append({h: ("" if v is None else v) for h, v in zip(headers, r) if h})
            if len(rows) > MAX_ROWS:
                break
        return [h for h in headers if h], rows
    if name.endswith(".csv"):
        raw = fh.read()
        text = raw.decode("utf-8-sig", errors="replace") if isinstance(raw, bytes) else raw
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(io.StringIO(text), dialect=dialect)
        headers = [_clean_header(h) for h in (reader.fieldnames or [])]
        reader.fieldnames = headers
        rows = []
        for r in reader:
            if not any((v or "").strip() for v in r.values() if isinstance(v, str)):
                continue
            rows.append({k: v for k, v in r.items() if k})
            if len(rows) > MAX_ROWS:
                break
        return [h for h in headers if h], rows
    raise ValidationError({"file": "Upload a .csv or .xlsx file."})


def suggest_mapping(headers: list[str]) -> dict:
    out = {}
    for field, names in SYNONYMS.items():
        for h in headers:
            if h.lower().strip() in names and h not in out.values():
                out[field] = h
                break
    return out


def inspect(job: ImportJob) -> ImportJob:
    with default_storage.open(job.file.name, "rb") as fh:
        headers, rows = read_table(fh, job.original_name)
    if not headers:
        raise ValidationError({"file": "The file has no header row."})
    if len(rows) > MAX_ROWS:
        raise ValidationError({"file": f"Import at most {MAX_ROWS:,} rows at a time."})
    job.headers, job.total_rows = headers, len(rows)
    job.sample = [{h: str(r.get(h, "")) for h in headers} for r in rows[:5]]
    job.mapping = job.mapping or suggest_mapping(headers)
    job.save(update_fields=["headers", "total_rows", "sample", "mapping", "updated_at"])
    return job


def _rows(job: ImportJob) -> list[dict]:
    with default_storage.open(job.file.name, "rb") as fh:
        return read_table(fh, job.original_name)[1]


def _parse_dt(value):
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value if timezone.is_aware(value) else timezone.make_aware(value)
    s = str(value).strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return timezone.make_aware(datetime.strptime(s, fmt))
        except ValueError:
            continue
    raise ValueError("isn't a date (use YYYY-MM-DD or DD/MM/YYYY)")


class _Ctx:
    """Lookups shared across rows."""

    def __init__(self, job: ImportJob):
        from apps.accounts.models import User

        self.sources = {s.name.lower(): s for s in LeadSource.objects.all()}
        self.users = {u.email.lower(): u for u in User.objects.filter(is_active=True)}
        self.tags = {t.name.lower(): t for t in Tag.objects.all()}
        self.import_source = next((s for s in self.sources.values() if s.kind == LeadSource.Kind.IMPORT), None)


def build(job: ImportJob, row: dict, ctx: _Ctx) -> tuple[dict, list[str]]:
    from apps.orgs.models import BusinessUnit, Department

    m, opts, errors = job.mapping, job.options, []

    def val(field):
        col = m.get(field)
        v = row.get(col, "") if col else ""
        return v.strip() if isinstance(v, str) else v

    data: dict = {"name": str(val("name") or "").strip()[:160]}
    if not data["name"]:
        errors.append("Customer name is empty")
    for f in ("phone", "email", "company", "city", "interest", "notes", "next_action"):
        v = val(f)
        if v not in (None, ""):
            data[f] = str(v).strip()[:200 if f != "notes" else 5000]
    if isinstance(data.get("phone"), str) and data["phone"].endswith(".0"):
        data["phone"] = data["phone"][:-2]  # Excel stores numbers as floats
    if not normalize.phone(data.get("phone")) and not normalize.email(data.get("email")):
        errors.append("Needs a phone number or email")
    if data.get("email") and "@" not in data["email"]:
        errors.append(f"Email “{data['email']}” isn't valid")
    rev = val("expected_revenue")
    if rev not in (None, ""):
        try:
            data["expected_revenue"] = Decimal(str(rev).replace(",", "").replace("₹", "").strip())
        except InvalidOperation:
            errors.append(f"Expected revenue “{rev}” isn't a number")
    pr = str(val("priority") or "").upper()
    if pr:
        if pr in Lead.Priority.values:
            data["priority"] = pr
        else:
            errors.append(f"Priority “{pr.title()}” isn't one of Low, Medium, High, Urgent")
    src = str(val("source") or "").lower()
    data["source"] = ctx.sources.get(src) if src else None
    if src and data["source"] is None:
        errors.append(f"Unknown lead source “{val('source')}”")
    if data["source"] is None:
        data["source"] = LeadSource.objects.filter(pk=opts.get("source_id")).first() if opts.get("source_id") \
            else ctx.import_source
    try:
        dt = _parse_dt(val("next_follow_up_at"))
        if dt:
            data["next_follow_up_at"] = dt
    except ValueError as exc:
        errors.append(f"Next follow-up {exc}")
    owner_email = str(val("owner_email") or "").lower()
    if owner_email:
        data["owner"] = ctx.users.get(owner_email)
        if data["owner"] is None:
            errors.append(f"No active user with email {owner_email}")
    utm = {k: str(val(k)) for k in ("utm_source", "utm_medium", "utm_campaign") if val(k)}
    if utm:
        data["utm"] = utm
    tags = [t.strip() for t in str(val("tags") or "").split(",") if t.strip()]
    data["tags"] = [ctx.tags[t.lower()] for t in tags if t.lower() in ctx.tags]
    data["department"] = Department.objects.filter(pk=opts.get("department_id")).first() if opts.get("department_id") \
        else None
    data["business_unit"] = BusinessUnit.objects.filter(pk=opts.get("business_unit_id")).first() \
        if opts.get("business_unit_id") else None
    if data["department"] is None:
        errors.append("No department chosen for the import")
    return data, errors


def preview(job: ImportJob, user, limit: int = 50) -> dict:
    from .services import duplicates

    ctx = _Ctx(job)
    rows = _rows(job)
    out, ok, bad, dups = [], 0, 0, 0
    seen: set[str] = set()
    for i, row in enumerate(rows, start=2):
        data, errors = build(job, row, ctx)
        key = normalize.phone(data.get("phone")) or normalize.email(data.get("email"))
        dup = None
        if not errors:
            d = duplicates(user, phone=data.get("phone", ""), email=data.get("email", ""))
            if d["visible"] or d["hidden_count"]:
                dup = d
            elif key and key in seen:
                dup = {"visible": [], "hidden_count": 0, "in_file": True}
        if key:
            seen.add(key)
        ok += not errors
        bad += bool(errors)
        dups += bool(dup)
        if len(out) < limit:
            out.append({"row": i, "name": data.get("name"), "phone": data.get("phone", ""),
                        "email": data.get("email", ""), "errors": errors, "duplicate": dup})
    return {"total": len(rows), "valid": ok, "invalid": bad, "duplicates": dups, "rows": out}


def run(job: ImportJob, by) -> ImportJob:
    from apps.marketing.distribution import pick_owner

    from .services import create_lead

    job.status = ImportJob.Status.RUNNING
    job.save(update_fields=["status", "updated_at"])
    ctx = _Ctx(job)
    policy = job.options.get("duplicates", ImportJob.Duplicates.SKIP)
    default_owner_id = job.options.get("owner_id")
    errors, created, updated, dup_count = [], 0, 0, 0
    seen: set[str] = set()
    try:
        rows = _rows(job)
        for i, row in enumerate(rows, start=2):
            data, problems = build(job, row, ctx)
            if problems:
                errors.append({"row": i, "errors": problems})
                continue
            key = normalize.phone(data.get("phone")) or normalize.email(data.get("email"))
            if key in seen and policy != ImportJob.Duplicates.CREATE:
                dup_count += 1
                continue
            seen.add(key)
            existing = Lead.objects.filter(department=data["department"], status__in=Lead.OPEN_STATUSES).filter(
                **({"phone_normalized": normalize.phone(data.get("phone"))} if data.get("phone")
                   else {"email_normalized": normalize.email(data.get("email"))})).first()
            if existing is not None and policy != ImportJob.Duplicates.CREATE:
                dup_count += 1
                if policy == ImportJob.Duplicates.UPDATE:
                    for f in ("email", "company", "city", "interest", "notes"):
                        if data.get(f) and not getattr(existing, f):
                            setattr(existing, f, data[f])
                    existing.save()
                    updated += 1
                continue
            method = LeadAssignment.Method.IMPORT
            if data.get("owner") is None:
                owner, rule_method = (None, None)
                if job.options.get("distribute"):
                    owner, rule_method = pick_owner(data)
                if owner is None and default_owner_id:
                    owner = next((u for u in ctx.users.values() if u.pk == default_owner_id), None)
                data["owner"] = owner
                method = rule_method or method
            try:
                with transaction.atomic():
                    create_lead(by, data, method=method, allow_duplicate=True, import_job=job)
                created += 1
            except ValidationError as exc:
                detail = exc.detail if isinstance(exc.detail, dict) else {"": exc.detail}
                errors.append({"row": i, "errors": [str(v[0] if isinstance(v, list) else v) for v in detail.values()]})
            job.processed_rows = i - 1
        job.status = ImportJob.Status.COMPLETED
    except Exception as exc:  # noqa: BLE001 — a broken file fails the job, not the worker
        job.status = ImportJob.Status.FAILED
        errors.append({"row": 0, "errors": [f"Import stopped: {exc}"]})
    job.created_count, job.updated_count, job.duplicate_count = created, updated, dup_count
    job.error_count, job.errors, job.finished_at = len(errors), errors[:1000], timezone.now()
    job.save()
    log_activity(by, "leads.imported", job, label=job.original_name, created=created, duplicates=dup_count,
                 errors=len(errors))
    return job


@transaction.atomic
def rollback(job: ImportJob, by) -> int:
    if job.status != ImportJob.Status.COMPLETED:
        raise ValidationError("Only completed imports can be rolled back.")
    leads = list(Lead.objects.filter(import_job=job))
    for lead in leads:
        lead.activities.filter(status="PLANNED").update(status="CANCELLED")
        lead.soft_delete(by)
    job.status, job.rolled_back_at = ImportJob.Status.ROLLED_BACK, timezone.now()
    job.save(update_fields=["status", "rolled_back_at", "updated_at"])
    log_activity(by, "leads.import_rolled_back", job, label=job.original_name, removed=len(leads))
    return len(leads)
