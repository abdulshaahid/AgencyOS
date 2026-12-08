"""Quotation and contract workflows.

Quotation: DRAFT → (submit) PENDING_APPROVAL → APPROVED → (send) SENT → ACCEPTED / DECLINED / EXPIRED.
A rejected or withdrawn approval returns it to DRAFT. A revision copies it into a new draft and cancels the old one.
Accepting a quotation can start a project: contract value, payment schedule and client come from the quotation.

Contract: DRAFT → (submit) PENDING_APPROVAL → APPROVED → (sign) ACTIVE → COMPLETED / TERMINATED / EXPIRED.
"""

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.approvals import engine as approvals
from apps.approvals.models import Kind as ApprovalKind
from apps.core.numbering import financial_year, next_code
from apps.core.services import log_activity

from .models import Contract, Quotation, QuotationLine

Q = Quotation.Status
C = Contract.Status
ZERO = Decimal("0")
PLAN_KINDS = {"ADVANCE", "MILESTONE", "FINAL", "RETAINER", "OTHER"}


def money(v) -> Decimal:
    return Decimal(str(v or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _prefix(department) -> str:
    return getattr(department, "code", None) or "FB"


def quotation_number(department) -> str:
    fy = financial_year()
    return next_code(f"quote:{_prefix(department)}:{fy}", f"{_prefix(department)}-Q-{fy}-", 4)


def contract_number(department) -> str:
    fy = financial_year()
    return next_code(f"contract:{_prefix(department)}:{fy}", f"{_prefix(department)}-C-{fy}-", 4)


# ------------------------------------------------------------------ quotations
def validate_plan(plan) -> list[dict]:
    if not plan:
        return []
    if not isinstance(plan, list):
        raise ValidationError({"payment_plan": "Send a list of instalments."})
    out, total = [], ZERO
    for i, row in enumerate(plan):
        label = str((row or {}).get("label", "")).strip()
        kind = str(row.get("kind", "MILESTONE")).upper()
        try:
            pct = Decimal(str(row.get("percent")))
        except Exception:  # noqa: BLE001
            raise ValidationError({"payment_plan": f"Line {i + 1}: give a percentage."})
        if not label or kind not in PLAN_KINDS or pct <= 0 or pct > 100:
            raise ValidationError({"payment_plan": f"Line {i + 1}: needs a label, a type and a percentage "
                                                   "between 0 and 100."})
        total += pct
        out.append({"label": label[:160], "kind": kind, "percent": str(pct.normalize())})
    if total != 100:
        raise ValidationError({"payment_plan": f"The instalments add up to {total.normalize()}%, not 100%."})
    return out


def set_lines(q: Quotation, lines: list[dict]) -> None:
    q.lines.all().delete()
    for i, ln in enumerate(lines or []):
        desc = str(ln.get("description", "")).strip()
        if not desc:
            continue
        qty, rate = money(ln.get("quantity", 1)), money(ln.get("rate", 0))
        if qty <= 0 or rate < 0:
            raise ValidationError({"lines": f"Line {i + 1}: quantity must be positive and the rate not negative."})
        QuotationLine.objects.create(quotation=q, position=i, description=desc[:300],
                                     sac_code=str(ln.get("sac_code", ""))[:10], quantity=qty,
                                     unit=str(ln.get("unit") or "Nos")[:20], rate=rate, amount=money(qty * rate))


def recalc(q: Quotation) -> Quotation:
    q.subtotal = money(sum((ln.amount for ln in q.lines.all()), ZERO))
    if q.discount > q.subtotal:
        raise ValidationError({"discount": "The discount can't be more than the subtotal."})
    q.tax_amount = money(q.taxable * q.tax_rate / 100)
    q.total = money(q.taxable + q.tax_amount)
    Quotation.objects.filter(pk=q.pk).update(subtotal=q.subtotal, tax_amount=q.tax_amount, total=q.total)
    return q


def _need(q: Quotation, *statuses, verb: str):
    if q.status not in statuses:
        raise ValidationError(f"A {q.get_status_display().lower()} quotation can't be {verb}.")


@transaction.atomic
def submit_quotation(q: Quotation, by) -> Quotation:
    _need(q, Q.DRAFT, verb="sent for approval")
    if not q.lines.exists() or q.total <= 0:
        raise ValidationError("Add at least one priced line first.")
    if not (q.client_id or q.lead_id or q.contact_id):
        raise ValidationError("Link the quotation to a client, lead or contact.")
    q.status = Q.PENDING_APPROVAL
    q.save(update_fields=["status", "updated_at"])
    req = approvals.submit(
        ApprovalKind.QUOTATION, requester=by, subject=q, amount=q.total, department=q.department,
        business_unit=q.business_unit, title=f"Quotation {q.number}: {q.title}",
        description=f"{_party(q)} · ₹{q.total:,.2f} incl. GST", subject_label=f"{q.number} {q.title}",
        subject_link=f"/quotations/{q.pk}")
    Quotation.objects.filter(pk=q.pk).update(approval=req)
    q.refresh_from_db()
    log_activity(by, "quotation.submitted", q, label=q.number, total=str(q.total))
    return q


def _party(q: Quotation) -> str:
    if q.client_id:
        return q.client.name
    if q.lead_id:
        return q.lead.company or q.lead.name
    return q.contact.name if q.contact_id else ""


def quotation_approved(request, q: Quotation | None, approver):
    if q is not None and q.status == Q.PENDING_APPROVAL:
        q.status = Q.APPROVED
        q.save(update_fields=["status", "updated_at"])


def quotation_rejected(request, q: Quotation | None, approver):
    if q is not None and q.status == Q.PENDING_APPROVAL:
        q.status = Q.DRAFT
        last = request.actions.exclude(comment="").order_by("-created_at").first()
        q.decision_note = getattr(last, "comment", "") or q.decision_note
        q.save(update_fields=["status", "decision_note", "updated_at"])


@transaction.atomic
def send_quotation(q: Quotation, by) -> Quotation:
    _need(q, Q.APPROVED, verb="sent")
    q.status, q.sent_at = Q.SENT, timezone.now()
    if not q.valid_until:
        q.valid_until = timezone.localdate() + timedelta(days=30)
    q.save(update_fields=["status", "sent_at", "valid_until", "updated_at"])
    _note_on_lead(q, by, f"Quotation {q.number} sent · ₹{q.total:,.0f} incl. GST")
    log_activity(by, "quotation.sent", q, label=q.number)
    return q


def _note_on_lead(q: Quotation, by, text: str) -> None:
    if not q.lead_id:
        return
    from apps.crm.models import Activity

    lead = q.lead
    Activity.objects.create(kind=Activity.Kind.NOTE, subject=text[:200], lead=lead, contact=lead.contact,
                            owner=by, department=lead.department, business_unit=lead.business_unit,
                            status=Activity.Status.DONE, completed_at=timezone.now(), completed_by=by,
                            created_by=by)


@transaction.atomic
def decide_quotation(q: Quotation, by, *, accepted: bool, note: str = "") -> Quotation:
    _need(q, Q.SENT, Q.APPROVED, verb="accepted or declined")
    if not accepted and not note.strip():
        raise ValidationError({"note": "Say why the client declined."})
    q.status = Q.ACCEPTED if accepted else Q.DECLINED
    q.decided_at, q.decision_note = timezone.now(), note.strip()
    q.save(update_fields=["status", "decided_at", "decision_note", "updated_at"])
    _note_on_lead(q, by, f"Quotation {q.number} {'accepted' if accepted else 'declined'}"
                         + (f": {note.strip()}" if note.strip() else ""))
    log_activity(by, "quotation.accepted" if accepted else "quotation.declined", q, label=q.number)
    return q


@transaction.atomic
def revise_quotation(q: Quotation, by) -> Quotation:
    _need(q, Q.APPROVED, Q.SENT, Q.DECLINED, Q.EXPIRED, verb="revised")
    base = q.number.split("/R")[0]
    new = Quotation.objects.create(
        number=f"{base}/R{q.revision + 1}", title=q.title, revision=q.revision + 1, previous=q, lead=q.lead,
        client=q.client, contact=q.contact, project=q.project, currency=q.currency, discount=q.discount,
        tax_rate=q.tax_rate, payment_plan=q.payment_plan, terms=q.terms, notes=q.notes,
        valid_until=timezone.localdate() + timedelta(days=30), organisation=q.organisation, department=q.department,
        business_unit=q.business_unit, team=q.team, owner=by, created_by=by, updated_by=by)
    set_lines(new, [{"description": ln.description, "sac_code": ln.sac_code, "quantity": ln.quantity,
                     "unit": ln.unit, "rate": ln.rate} for ln in q.lines.all()])
    recalc(new)
    if q.status in (Q.APPROVED, Q.SENT):
        q.status, q.decision_note = Q.CANCELLED, f"Replaced by revision {new.number}"
        q.save(update_fields=["status", "decision_note", "updated_at"])
    log_activity(by, "quotation.revised", new, label=new.number, previous=q.number)
    return new


@transaction.atomic
def cancel_quotation(q: Quotation, by, note: str = "") -> Quotation:
    _need(q, Q.DRAFT, Q.APPROVED, Q.SENT, verb="cancelled")
    q.status, q.decision_note = Q.CANCELLED, note.strip()
    q.save(update_fields=["status", "decision_note", "updated_at"])
    log_activity(by, "quotation.cancelled", q, label=q.number)
    return q


def expire_quotations(now=None) -> int:
    today = timezone.localdate(now)
    return Quotation.objects.filter(status__in=[Q.APPROVED, Q.SENT], valid_until__lt=today).update(
        status=Q.EXPIRED, updated_at=timezone.now())


@transaction.atomic
def start_project(q: Quotation, by, *, name: str, key: str, manager, start_date=None, due_date=None,
                  member_ids=()) -> "Project":  # noqa: F821
    """Turn an accepted quotation into a project: client, contract value and payment schedule carry over."""
    from apps.clients.models import Client
    from apps.projects.models import Project, ProjectPayment

    _need(q, Q.ACCEPTED, verb="turned into a project")
    if q.project_id:
        raise ValidationError("This quotation already has a project.")
    client = q.client
    if client is None:
        name_for = (q.lead.company if q.lead_id else "") or _party(q)
        client = Client.objects.filter(name__iexact=name_for).first()
        if client is None:
            lead = q.lead
            client = Client.objects.create(
                name=name_for, status=Client.Status.ACTIVE, contact_name=getattr(lead, "name", "")[:120],
                contact_email=getattr(lead, "email", ""), contact_phone=getattr(lead, "phone", "")[:40],
                account_manager=by, department=q.department, business_unit=q.business_unit, created_by=by)
        Quotation.objects.filter(pk=q.pk).update(client=client)
        if q.lead_id and not q.lead.account_id:
            type(q.lead).objects.filter(pk=q.lead_id).update(account=client)
    from apps.projects.serializers import ProjectSerializer

    if not (key or "").strip():
        raise ValidationError({"key": "Give the project a short key, e.g. WEB."})
    try:
        key = ProjectSerializer().validate_key(key)
    except Exception as exc:  # serializer ValidationError → field error
        raise ValidationError({"key": getattr(exc, "detail", str(exc))})
    project = Project.objects.create(
        name=name.strip() or q.title, key=key, client=client, department=q.department, business_unit=q.business_unit,
        manager=manager, status=Project.Status.PLANNING, start_date=start_date, due_date=due_date,
        billing_type=Project.Billing.FIXED, contract_value=q.taxable, lead=q.lead, qa_required=True,
        description=f"From quotation {q.number}: {q.title}", created_by=by, updated_by=by)
    if member_ids:
        project.members.set(member_ids)
    for i, row in enumerate(q.payment_plan or []):
        amount = money(q.taxable * Decimal(str(row["percent"])) / 100)
        ProjectPayment.objects.create(
            project=project, kind=row.get("kind", "MILESTONE"), label=row["label"], amount=amount, position=i,
            due_date=(start_date or timezone.localdate()) if row.get("kind") == "ADVANCE" else None, created_by=by)
    Quotation.objects.filter(pk=q.pk).update(project=project)
    Contract.objects.filter(quotation=q, project__isnull=True).update(project=project)
    log_activity(by, "project.created", project, project=project, quotation=q.number)
    return project


# ------------------------------------------------------------------ contracts
def _need_c(c: Contract, *statuses, verb: str):
    if c.status not in statuses:
        raise ValidationError(f"A {c.get_status_display().lower()} contract can't be {verb}.")


@transaction.atomic
def submit_contract(c: Contract, by) -> Contract:
    _need_c(c, C.DRAFT, verb="sent for approval")
    if c.value <= 0 and c.kind != Contract.Kind.SUPPORT:
        raise ValidationError({"value": "Enter the contract value."})
    if c.end_date and c.start_date and c.end_date < c.start_date:
        raise ValidationError({"end_date": "The end date is before the start date."})
    c.status = C.PENDING_APPROVAL
    c.save(update_fields=["status", "updated_at"])
    req = approvals.submit(
        ApprovalKind.CONTRACT, requester=by, subject=c, amount=c.value, department=c.department,
        business_unit=c.business_unit, title=f"Contract {c.number}: {c.title}",
        description=f"{c.client.name} · {c.get_kind_display()} · ₹{c.value:,.2f}",
        subject_label=f"{c.number} {c.title}", subject_link=f"/contracts/{c.pk}")
    Contract.objects.filter(pk=c.pk).update(approval=req)
    c.refresh_from_db()
    log_activity(by, "contract.submitted", c, label=c.number)
    return c


def contract_approved(request, c: Contract | None, approver):
    if c is not None and c.status == C.PENDING_APPROVAL:
        c.status = C.APPROVED
        c.save(update_fields=["status", "updated_at"])


def contract_rejected(request, c: Contract | None, approver):
    if c is not None and c.status == C.PENDING_APPROVAL:
        c.status = C.DRAFT
        c.save(update_fields=["status", "updated_at"])


@transaction.atomic
def sign_contract(c: Contract, by, *, signed_on, signatory: str = "") -> Contract:
    _need_c(c, C.APPROVED, verb="signed")
    if signed_on > timezone.localdate():
        raise ValidationError({"signed_on": "The signing date can't be in the future."})
    c.status, c.signed_on, c.client_signatory = C.ACTIVE, signed_on, signatory.strip()[:120]
    c.start_date = c.start_date or signed_on
    c.save(update_fields=["status", "signed_on", "client_signatory", "start_date", "updated_at"])
    if c.project_id and c.kind == Contract.Kind.MAINTENANCE and c.end_date:
        from apps.projects.models import Project

        Project.objects.filter(pk=c.project_id).update(maintenance_until=c.end_date)
    log_activity(by, "contract.signed", c, label=c.number)
    return c


@transaction.atomic
def end_contract(c: Contract, by, *, completed: bool, reason: str = "") -> Contract:
    _need_c(c, C.ACTIVE, verb="ended")
    if not completed and not reason.strip():
        raise ValidationError({"reason": "Say why the contract is terminated."})
    c.status = C.COMPLETED if completed else C.TERMINATED
    c.ended_on, c.end_reason = timezone.localdate(), reason.strip()
    c.save(update_fields=["status", "ended_on", "end_reason", "updated_at"])
    log_activity(by, "contract.completed" if completed else "contract.terminated", c, label=c.number)
    return c


def active_support_contract(client=None, project=None) -> Contract | None:
    today = timezone.localdate()
    qs = Contract.objects.filter(status=C.ACTIVE, kind__in=[Contract.Kind.MAINTENANCE, Contract.Kind.SUPPORT]) \
        .exclude(end_date__lt=today).order_by("-start_date")
    if project is not None:
        hit = qs.filter(project=project).first()
        if hit:
            return hit
    return qs.filter(client=client).first() if client is not None else None


# ------------------------------------------------------------------ PDF
def quotation_pdf(q: Quotation) -> bytes:
    import io

    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from apps.orgs.models import Organisation

    org = Organisation.objects.first()
    ink, muted, line = HexColor("#37352f"), HexColor("#787774"), HexColor("#e9e9e7")
    base = ParagraphStyle("b", fontName="Helvetica", fontSize=9.5, leading=13, textColor=ink)
    small = ParagraphStyle("s", parent=base, fontSize=8.5, textColor=muted)
    h1 = ParagraphStyle("h", parent=base, fontName="Helvetica-Bold", fontSize=20, leading=24)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm,
                            bottomMargin=18 * mm, title=f"Quotation {q.number}")

    def inr(v):  # the base PDF fonts have no rupee glyph
        return f"Rs. {v:,.2f}"

    seller = q.department.name if q.department_id else (org.name if org else "")
    party = _party(q)
    story = [
        Paragraph(f"{org.name if org else ''} · {seller}", small),
        Spacer(1, 4), Paragraph("Quotation", h1), Spacer(1, 8),
        Table([[Paragraph(f"<b>Quotation</b> {q.number}<br/>Date {q.issue_date:%d %b %Y}"
                          + (f"<br/>Valid until {q.valid_until:%d %b %Y}" if q.valid_until else ""), base),
                Paragraph(f"<b>Prepared for</b><br/>{party}"
                          + (f"<br/>{q.client.address}" if q.client_id and q.client.address else ""), base)]],
              colWidths=[85 * mm, 89 * mm]),
        Spacer(1, 10), Paragraph(f"<b>{q.title}</b>", base), Spacer(1, 6),
    ]
    rows = [["#", "Description", "SAC/HSN", "Qty", "Rate", "Amount"]]
    for i, ln in enumerate(q.lines.all(), 1):
        rows.append([str(i), Paragraph(ln.description, base), ln.sac_code, f"{ln.quantity.normalize()} {ln.unit}",
                     inr(ln.rate), inr(ln.amount)])
    t = Table(rows, colWidths=[8 * mm, 74 * mm, 18 * mm, 22 * mm, 25 * mm, 27 * mm], repeatRows=1)
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5), ("FONT", (0, 1), (-1, -1), "Helvetica", 9),
                           ("TEXTCOLOR", (0, 0), (-1, -1), ink), ("TEXTCOLOR", (0, 0), (-1, 0), muted),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.5, line), ("ALIGN", (3, 0), (-1, -1), "RIGHT"),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story += [t, Spacer(1, 6)]
    totals = [["Subtotal", inr(q.subtotal)]]
    if q.discount:
        totals.append(["Discount", f"- {inr(q.discount)}"])
    totals += [[f"GST @ {q.tax_rate.normalize()}%", inr(q.tax_amount)], ["Total", inr(q.total)]]
    tt = Table(totals, colWidths=[40 * mm, 32 * mm], hAlign="RIGHT")
    tt.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 9.5), ("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 10),
                            ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("TEXTCOLOR", (0, 0), (-1, -1), ink),
                            ("LINEABOVE", (0, -1), (-1, -1), 0.5, line)]))
    story += [tt, Spacer(1, 10)]
    if q.payment_plan:
        story.append(Paragraph("<b>Payment schedule</b>", base))
        for row in q.payment_plan:
            story.append(Paragraph(f"{row['label']}: {row['percent']}% ({inr(money(q.total * Decimal(row['percent']) / 100))})",
                                   base))
        story.append(Spacer(1, 8))
    if q.terms:
        story += [Paragraph("<b>Terms</b>", base), Paragraph(q.terms.replace("\n", "<br/>"), base)]
    story += [Spacer(1, 14), Paragraph("GST is shown at a single rate; the CGST/SGST or IGST split appears on the tax "
                                       "invoice.", small)]
    doc.build(story)
    return buf.getvalue()
