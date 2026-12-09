"""Academy rules: admissions, fees, refunds, batches, attendance, results and certificates."""

import secrets
import string
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.approvals import engine as approvals
from apps.approvals.models import Kind as ApprovalKind
from apps.automation.engine import emit
from apps.automation.models import Trigger
from apps.core.numbering import financial_year, next_code
from apps.core.services import log_activity

from .models import (Academy, Assessment, AssessmentResult, Batch, Certificate, Enrolment, FeeInstallment, FeePayment,
                     Refund, Session, Student, StudentAttendance)

ZERO = Decimal("0.00")
E = Enrolment.Status
I = FeeInstallment.Status


def money(v) -> Decimal:
    return Decimal(str(v or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# ------------------------------------------------------------------ admission
def _split(total: Decimal, count: int, first_due, every_days: int = 30) -> list[dict]:
    count = max(1, min(int(count or 1), 24))
    base = (total / count).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    rows = [{"due_date": first_due + timedelta(days=every_days * i), "amount": base} for i in range(count)]
    rows[-1]["amount"] = total - base * (count - 1)
    return rows


def _write_schedule(enr: Enrolment, plan: list[dict]) -> None:
    """Replace unpaid instalments with ``plan``; amounts must add up to what's still owed."""
    paid = [i for i in enr.installments.all() if i.paid_amount > 0]
    owed = enr.net_fee - sum((i.amount for i in paid), ZERO)
    total = sum((money(r["amount"]) for r in plan), ZERO)
    if plan and total != owed:
        raise ValidationError({"installments": f"Instalments add up to ₹{total:,.2f} but ₹{owed:,.2f} is due."})
    enr.installments.filter(paid_amount=0).delete()
    start = max((i.number for i in paid), default=0)
    FeeInstallment.objects.bulk_create([
        FeeInstallment(enrolment=enr, number=start + n + 1, due_date=r["due_date"], amount=money(r["amount"]))
        for n, r in enumerate(plan) if money(r["amount"]) > 0])


@transaction.atomic
def admit(by, *, academy: Academy, course, contact=None, lead=None, batch=None, owner=None, fee=None,
          discount=ZERO, discount_reason: str = "", installments: list[dict] | None = None,
          installment_count: int = 1, first_due=None, student_fields: dict | None = None) -> Enrolment:
    """Register a person on a course: Student (once per academy), Enrolment and the fee schedule."""
    from apps.crm import services as crm
    from apps.crm.models import ContactRelationship

    if course.academy_id != academy.pk:
        raise ValidationError({"course_id": "This course belongs to another academy."})
    if not course.is_active:
        raise ValidationError({"course_id": "This course isn't open for admissions."})
    if batch is not None and batch.course_id != course.pk:
        raise ValidationError({"batch_id": "That batch is for a different course."})
    contact = contact or (lead.contact if lead else None)
    if contact is None:
        raise ValidationError({"contact_id": "Choose the person to admit."})
    owner = owner or (lead.owner if lead else None) or by
    today = timezone.localdate()
    student = Student.objects.filter(academy=academy, contact=contact).first()
    if student is None:
        student = Student(academy=academy, contact=contact, lead=lead, owner=owner, registered_on=today,
                          code=next_code(f"student:{academy.code}", f"{academy.code}-S-", 5), created_by=by,
                          updated_by=by, **(student_fields or {}))
        student._place(academy)
        student.save()
    elif student.status in (Student.Status.DROPPED, Student.Status.ALUMNI, Student.Status.COMPLETED):
        student.status = Student.Status.ACTIVE
        student.save(update_fields=["status", "updated_at"])
    if student.enrolments.filter(course=course, status__in=Enrolment.ACTIVE).exists():
        raise ValidationError({"course_id": f"{contact.name} is already enrolled on {course.name}."})
    fee = money(course.fee if fee is None else fee)
    enr = Enrolment(academy=academy, student=student, course=course, batch=None, enrolled_on=today, fee=fee,
                    owner=owner, team=getattr(owner, "team", None), status=E.PAYMENT_PENDING if fee else E.CONFIRMED,
                    admission_confirmed_at=None if fee else timezone.now(), created_by=by, updated_by=by)
    enr._place(academy)
    enr.save()
    discount = money(discount)
    plan = installments or _split(fee, installment_count, first_due or today)
    if fee:
        _write_schedule(enr, [{"due_date": r["due_date"], "amount": money(r["amount"])} for r in plan])
    if discount > 0:
        request_discount(by, enr, discount, discount_reason)
    if batch is not None:
        allocate_batch(enr, batch, by)
    crm.ensure_relationship(contact, academy.department, academy.business_unit, ContactRelationship.Kind.STUDENT,
                            owner)
    log_activity(by, "academy.enrolled", enr, label=f"{student.code} · {course.name}", fee=fee)
    if not fee:
        _admission_confirmed(enr, by)
    return enr


def request_discount(by, enr: Enrolment, amount, reason: str):
    amount = money(amount)
    if amount <= 0 or amount >= enr.fee:
        raise ValidationError({"discount": "The discount must be more than zero and less than the fee."})
    if not reason.strip():
        raise ValidationError({"discount_reason": "Say why the discount is given."})
    if enr.discount_status == Enrolment.Discount.PENDING:
        raise ValidationError({"discount": "A discount request is already waiting for approval."})
    enr.requested_discount, enr.discount_reason = amount, reason
    enr.discount_status = Enrolment.Discount.PENDING
    enr.save(update_fields=["requested_discount", "discount_reason", "discount_status", "updated_at"])
    return approvals.submit(
        ApprovalKind.DISCOUNT, requester=by, subject=enr, amount=amount, department=enr.department,
        business_unit=enr.business_unit, title=f"₹{amount:,.0f} discount for {enr.student.contact.name}",
        description=reason, subject_label=f"{enr.student.code} · {enr.course.name}",
        subject_link=f"/academy/students/{enr.student_id}", payload={"discount": str(amount)})


def apply_discount(request, enr: Enrolment, approver):
    if enr is None:
        return
    amount = money(request.payload.get("discount", enr.requested_discount))
    enr.discount, enr.discount_status = amount, Enrolment.Discount.APPROVED
    enr.save(update_fields=["discount", "discount_status", "updated_at"])
    owed_now = enr.net_fee - (enr.installments.filter(paid_amount__gt=0).aggregate(t=Sum("amount"))["t"] or ZERO)
    unpaid = list(enr.installments.filter(paid_amount=0).order_by("number"))
    if unpaid:
        _write_schedule(enr, _split(max(owed_now, ZERO), len(unpaid), unpaid[0].due_date))
    log_activity(approver, "academy.discount_applied", enr, amount=amount)


def reject_discount(request, enr: Enrolment, approver):
    if enr is not None:
        enr.discount_status = Enrolment.Discount.REJECTED
        enr.save(update_fields=["discount_status", "updated_at"])


def _admission_confirmed(enr: Enrolment, by) -> None:
    """First payment (or a free course) confirms the admission; the source lead converts."""
    from apps.crm import services as crm
    from apps.crm.models import PipelineStage

    enr.status = E.CONFIRMED if enr.batch_id is None or enr.batch.status == Batch.Status.PLANNED else E.IN_TRAINING
    enr.admission_confirmed_at = timezone.now()
    enr.save(update_fields=["status", "admission_confirmed_at", "updated_at"])
    lead = enr.student.lead
    if lead is not None and lead.is_open:
        stage = lead.pipeline.stages.filter(kind=PipelineStage.Kind.WON, is_archived=False,
                                            name__icontains="admission").first() or lead.pipeline.terminal(
            PipelineStage.Kind.WON)
        if stage is not None:
            crm.move_stage(lead, stage, by)
    emit(Trigger.ACADEMY_ADMISSION, enr, actor=by, student=enr.student, course=enr.course,
         link=f"/academy/students/{enr.student_id}")


# ------------------------------------------------------------------ payments and refunds
def receipt_no(academy: Academy, day=None) -> str:
    fy = financial_year(day)
    return next_code(f"receipt:{academy.code}:{fy}", f"RCPT/{academy.code}/{fy}/", 5)


@transaction.atomic
def record_payment(by, enr: Enrolment, *, amount, paid_on=None, mode=FeePayment.Mode.UPI, reference: str = "",
                   notes: str = "") -> FeePayment:
    enr = Enrolment.objects.select_for_update().get(pk=enr.pk)
    amount = money(amount)
    if amount <= 0:
        raise ValidationError({"amount": "Enter an amount above zero."})
    balance = enr.balance()
    if amount > balance:
        raise ValidationError({"amount": f"Only ₹{balance:,.2f} is outstanding."})
    if enr.status in (E.CANCELLED, E.DROPPED):
        raise ValidationError("This enrolment is closed.")
    paid_on = paid_on or timezone.localdate()
    if paid_on > timezone.localdate():
        raise ValidationError({"paid_on": "The payment date can't be in the future."})
    first_payment = not enr.payments.exists()
    remaining = amount
    first_inst = None
    for inst in enr.installments.exclude(status__in=[I.PAID, I.WAIVED]).order_by("number"):
        if remaining <= 0:
            break
        take = min(remaining, inst.amount - inst.paid_amount)
        inst.paid_amount += take
        inst.status = I.PAID if inst.paid_amount >= inst.amount else I.PARTIAL
        inst.save(update_fields=["paid_amount", "status", "updated_at"])
        remaining -= take
        first_inst = first_inst or inst
    pay = FeePayment.objects.create(enrolment=enr, installment=first_inst, receipt_no=receipt_no(enr.academy, paid_on),
                                    amount=amount, paid_on=paid_on, mode=mode, reference=reference, notes=notes,
                                    received_by=by)
    log_activity(by, "academy.payment_recorded", enr, label=f"{pay.receipt_no} · ₹{amount:,.2f}", amount=amount,
                 receipt=pay.receipt_no)
    from apps.finance import posting

    posting.academy_fee_payment(pay, by)
    if first_payment and enr.status in (E.REGISTERED, E.PAYMENT_PENDING):
        _admission_confirmed(enr, by)
    return pay


def request_refund(by, enr: Enrolment, amount, reason: str) -> Refund:
    amount = money(amount)
    paid = enr.paid_total()
    pending = enr.refunds.filter(status__in=[Refund.Status.REQUESTED, Refund.Status.APPROVED]).aggregate(
        t=Sum("amount"))["t"] or ZERO
    if amount <= 0 or amount > paid - pending:
        raise ValidationError({"amount": f"You can refund at most ₹{max(paid - pending, ZERO):,.2f}."})
    if not reason.strip():
        raise ValidationError({"reason": "Say why the refund is due."})
    with transaction.atomic():
        refund = Refund.objects.create(enrolment=enr, amount=amount, reason=reason, requested_by=by)
        approvals.submit(ApprovalKind.REFUND, requester=by, subject=refund, amount=amount, department=enr.department,
                         business_unit=enr.business_unit, title=f"₹{amount:,.0f} refund to {enr.student.contact.name}",
                         description=reason, subject_label=f"{enr.student.code} · {enr.course.name}",
                         subject_link=f"/academy/students/{enr.student_id}")
        log_activity(by, "academy.refund_requested", enr, amount=amount)
    refund.refresh_from_db()
    return refund


def approve_refund(request, refund: Refund, approver):
    if refund is not None and refund.status == Refund.Status.REQUESTED:
        refund.status = Refund.Status.APPROVED
        refund.save(update_fields=["status", "updated_at"])


def reject_refund(request, refund: Refund, approver):
    if refund is not None and refund.status == Refund.Status.REQUESTED:
        refund.status = Refund.Status.REJECTED
        refund.save(update_fields=["status", "updated_at"])


@transaction.atomic
def pay_refund(by, refund: Refund, *, mode: str, reference: str = "", paid_on=None) -> Refund:
    if refund.status != Refund.Status.APPROVED:
        raise ValidationError("Only approved refunds can be paid out.")
    refund.status, refund.mode, refund.reference = Refund.Status.PAID, mode, reference
    refund.paid_on = paid_on or timezone.localdate()
    refund.save()
    log_activity(by, "academy.refund_paid", refund.enrolment, amount=refund.amount)
    from apps.finance import posting

    posting.academy_refund(refund, by)
    return refund


# ------------------------------------------------------------------ batches and timetable
@transaction.atomic
def allocate_batch(enr: Enrolment, batch: Batch | None, by) -> Enrolment:
    if batch is not None:
        if batch.course_id != enr.course_id:
            raise ValidationError({"batch_id": "That batch is for a different course."})
        if batch.status in (Batch.Status.COMPLETED, Batch.Status.CANCELLED):
            raise ValidationError({"batch_id": "That batch is closed."})
        taken = batch.enrolments.filter(status__in=Enrolment.ACTIVE).exclude(pk=enr.pk).count()
        if taken >= batch.capacity:
            raise ValidationError({"batch_id": f"{batch} is full ({batch.capacity} seats)."})
    enr.batch = batch
    if batch is not None and batch.status == Batch.Status.ONGOING and enr.status == E.CONFIRMED:
        enr.status = E.IN_TRAINING
    enr.save(update_fields=["batch", "status", "updated_at"])
    log_activity(by, "academy.batch_allocated", enr, batch=str(batch) if batch else None)
    return enr


DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def generate_sessions(batch: Batch, by) -> int:
    """Create timetable slots on the batch's days between its dates, skipping holidays and existing slots."""
    from apps.orgs.models import Holiday

    if not batch.end_date or not batch.days:
        raise ValidationError("Set the batch's end date and class days first.")
    holidays = set(Holiday.objects.filter(date__gte=batch.start_date, date__lte=batch.end_date, is_optional=False)
                   .values_list("date", flat=True))
    existing = set(batch.sessions.values_list("date", flat=True))
    modules = list(batch.course.modules.order_by("position"))
    rows, day = [], batch.start_date
    while day <= batch.end_date:
        if DAYS[day.weekday()] in batch.days and day not in holidays and day not in existing:
            rows.append(Session(batch=batch, date=day, start_time=batch.start_time, end_time=batch.end_time,
                                trainer=batch.trainer))
        day += timedelta(days=1)
    if modules and rows:  # spread modules evenly across the slots
        for n, s in enumerate(rows):
            m = modules[min(n * len(modules) // len(rows), len(modules) - 1)]
            s.module, s.topic = m, m.title
    Session.objects.bulk_create(rows)
    log_activity(by, "academy.timetable_generated", batch, sessions=len(rows))
    return len(rows)


@transaction.atomic
def mark_attendance(session: Session, marks: dict[int, str], by) -> int:
    valid = set(session.batch.enrolments.filter(status__in=Enrolment.ACTIVE + (E.COMPLETED,)).values_list("pk", flat=True))
    n = 0
    for enr_id, status in marks.items():
        if int(enr_id) not in valid:
            raise ValidationError({"marks": "One of the students isn't in this batch."})
        if status not in StudentAttendance.Status.values:
            raise ValidationError({"marks": f"Unknown status {status}."})
        StudentAttendance.objects.update_or_create(session=session, enrolment_id=int(enr_id),
                                                   defaults={"status": status, "marked_by": by})
        n += 1
    session.attendance_taken = True
    session.save(update_fields=["attendance_taken", "updated_at"])
    return n


@transaction.atomic
def record_results(assessment: Assessment, results: list[dict], by) -> int:
    valid = set(assessment.batch.enrolments.values_list("pk", flat=True))
    for r in results:
        if int(r["enrolment_id"]) not in valid:
            raise ValidationError({"results": "One of the students isn't in this batch."})
        marks = r.get("marks")
        if marks not in (None, "") and not (0 <= Decimal(str(marks)) <= assessment.max_marks):
            raise ValidationError({"results": f"Marks must be between 0 and {assessment.max_marks}."})
        AssessmentResult.objects.update_or_create(
            assessment=assessment, enrolment_id=int(r["enrolment_id"]),
            defaults={"marks": None if marks in (None, "") else Decimal(str(marks)),
                      "status": r.get("status", "SUBMITTED"), "feedback": r.get("feedback", ""), "graded_by": by})
    log_activity(by, "academy.results_recorded", assessment.batch, assessment=assessment.title, count=len(results))
    return len(results)


def score(enr: Enrolment) -> Decimal | None:
    """Weighted percentage over graded assessments (exempt ones ignored, missing ones count as zero)."""
    total_w, acc = 0, Decimal(0)
    results = {r.assessment_id: r for r in enr.results.all()}
    for a in Assessment.objects.filter(batch_id=enr.batch_id) if enr.batch_id else []:
        r = results.get(a.pk)
        if r is not None and r.status == "EXEMPT":
            continue
        pct = (r.marks / a.max_marks * 100) if (r is not None and r.marks is not None and a.max_marks) else Decimal(0)
        acc += pct * a.weight
        total_w += a.weight
    return (acc / total_w).quantize(Decimal("0.01")) if total_w else None


def attendance_rate(enr: Enrolment) -> float | None:
    marks = list(enr.attendance.values_list("status", flat=True))
    if not marks:
        return None
    return round(sum(m in ("PRESENT", "LATE", "EXCUSED") for m in marks) * 100 / len(marks), 1)


@transaction.atomic
def complete(enr: Enrolment, by) -> Enrolment:
    if enr.status not in (E.CONFIRMED, E.IN_TRAINING):
        raise ValidationError("Only confirmed students in training can complete the course.")
    enr.status, enr.completed_on, enr.final_score = E.COMPLETED, timezone.localdate(), score(enr)
    enr.save(update_fields=["status", "completed_on", "final_score", "updated_at"])
    student = enr.student
    if not student.enrolments.filter(status__in=Enrolment.ACTIVE).exists():
        student.status = Student.Status.COMPLETED
        student.save(update_fields=["status", "updated_at"])
    log_activity(by, "academy.course_completed", enr, score=enr.final_score)
    return enr


def _grade(pct) -> str:
    if pct is None:
        return ""
    return "Distinction" if pct >= 85 else "First class" if pct >= 70 else "Second class" if pct >= 55 else "Pass"


@transaction.atomic
def issue_certificate(enr: Enrolment, by) -> Certificate:
    if enr.status != E.COMPLETED:
        raise ValidationError("Mark the course as completed first.")
    if hasattr(enr, "certificate"):
        raise ValidationError("A certificate has already been issued.")
    if enr.final_score is not None and enr.final_score < enr.course.pass_percentage:
        raise ValidationError(f"The final score ({enr.final_score}%) is below the pass mark "
                              f"({enr.course.pass_percentage}%).")
    if enr.balance() > 0:
        raise ValidationError(f"₹{enr.balance():,.2f} of fees is still outstanding.")
    today = timezone.localdate()
    alphabet = string.ascii_uppercase + string.digits
    cert = Certificate.objects.create(
        enrolment=enr, issued_on=today, issued_by=by, grade=_grade(enr.final_score),
        number=next_code(f"cert:{enr.academy.code}:{today.year}", f"CERT/{enr.academy.code}/{today.year}/", 5),
        verification_code="".join(secrets.choice(alphabet) for _ in range(10)))
    log_activity(by, "academy.certificate_issued", enr, label=cert.number)
    return cert


def certificate_pdf(cert: Certificate) -> bytes:
    import io

    import qrcode
    from django.conf import settings
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    enr = cert.enrolment
    academy, student, course = enr.academy, enr.student, enr.course
    url = f"{settings.APP_URL}/verify/{cert.verification_code}"
    buf = io.BytesIO()
    w, h = landscape(A4)
    c = canvas.Canvas(buf, pagesize=(w, h))
    c.setTitle(f"Certificate {cert.number}")
    ink, muted, line = HexColor("#37352f"), HexColor("#787774"), HexColor("#e9e9e7")
    c.setStrokeColor(line)
    c.setLineWidth(1)
    c.rect(28, 28, w - 56, h - 56)
    c.setFillColor(muted)
    c.setFont("Helvetica", 11)
    c.drawCentredString(w / 2, h - 95, academy.name.upper())
    c.setFillColor(ink)
    c.setFont("Helvetica-Bold", 34)
    c.drawCentredString(w / 2, h - 150, "Certificate of Completion")
    c.setFillColor(muted)
    c.setFont("Helvetica", 13)
    c.drawCentredString(w / 2, h - 195, "This is to certify that")
    c.setFillColor(ink)
    c.setFont("Helvetica-Bold", 26)
    c.drawCentredString(w / 2, h - 235, student.contact.name)
    c.setFillColor(muted)
    c.setFont("Helvetica", 13)
    c.drawCentredString(w / 2, h - 270, "has successfully completed the course")
    c.setFillColor(ink)
    c.setFont("Helvetica-Bold", 18)
    c.drawCentredString(w / 2, h - 300, course.name)
    c.setFont("Helvetica", 12)
    c.setFillColor(muted)
    details = [f"Issued {cert.issued_on:%d %B %Y}"]
    if cert.grade:
        details.insert(0, f"Grade: {cert.grade}")
    if enr.batch_id:
        details.append(f"Batch {enr.batch.code}")
    c.drawCentredString(w / 2, h - 330, "  ·  ".join(details))
    c.setFillColor(ink)
    c.setFont("Helvetica", 11)
    c.drawString(80, 110, academy.certificate_signatory or "Head of Academy")
    c.setFillColor(muted)
    c.drawString(80, 95, academy.certificate_signatory_title or academy.name)
    c.setStrokeColor(line)
    c.line(80, 128, 280, 128)
    qr = qrcode.make(url, box_size=4, border=1)
    img = io.BytesIO()
    qr.save(img, format="PNG")
    img.seek(0)
    c.drawImage(ImageReader(img), w - 180, 70, 100, 100)
    c.setFont("Helvetica", 8)
    c.drawRightString(w - 80, 60, f"{cert.number} · verify at {url}")
    c.showPage()
    c.save()
    return buf.getvalue()


# ------------------------------------------------------------------ reports
def academy_report(academy: Academy, start, end) -> dict:
    from django.db.models import Avg, Count, Q
    from django.db.models.functions import TruncMonth

    from .models import AcademyExpense, Placement

    pays = FeePayment.objects.filter(enrolment__academy=academy, paid_on__gte=start, paid_on__lte=end)
    refunds = Refund.objects.filter(enrolment__academy=academy, status=Refund.Status.PAID, paid_on__gte=start,
                                    paid_on__lte=end)
    expenses = AcademyExpense.objects.filter(academy=academy, date__gte=start, date__lte=end)
    collected = pays.aggregate(t=Sum("amount"))["t"] or ZERO
    refunded = refunds.aggregate(t=Sum("amount"))["t"] or ZERO
    spent = expenses.aggregate(t=Sum("amount"))["t"] or ZERO
    months: dict[str, dict] = {}
    for r in pays.annotate(m=TruncMonth("paid_on")).values("m").annotate(t=Sum("amount")):
        months.setdefault(r["m"].strftime("%Y-%m"), {"revenue": ZERO, "expenses": ZERO})["revenue"] += r["t"]
    for r in refunds.annotate(m=TruncMonth("paid_on")).values("m").annotate(t=Sum("amount")):
        months.setdefault(r["m"].strftime("%Y-%m"), {"revenue": ZERO, "expenses": ZERO})["revenue"] -= r["t"]
    for r in expenses.annotate(m=TruncMonth("date")).values("m").annotate(t=Sum("amount")):
        months.setdefault(r["m"].strftime("%Y-%m"), {"revenue": ZERO, "expenses": ZERO})["expenses"] += r["t"]
    enrols = Enrolment.objects.filter(academy=academy)
    in_period = enrols.filter(enrolled_on__gte=start, enrolled_on__lte=end)
    outstanding = sum((e.balance() for e in enrols.filter(status__in=Enrolment.ACTIVE + (E.COMPLETED,))
                       .prefetch_related("payments")), ZERO)
    finished = enrols.filter(status__in=[E.COMPLETED, E.DROPPED])
    completed = finished.filter(status=E.COMPLETED)
    passed = completed.filter(Q(final_score__isnull=True) | Q(final_score__gte=F("course__pass_percentage")))
    att = StudentAttendance.objects.filter(enrolment__academy=academy, session__date__gte=start, session__date__lte=end)
    att_total = att.count()
    att_ok = att.filter(status__in=["PRESENT", "LATE", "EXCUSED"]).count()
    by_course = list(in_period.values("course__name").annotate(n=Count("pk"), admitted=Count(
        "pk", filter=Q(admission_confirmed_at__isnull=False))).order_by("-n"))
    return {
        "academy": {"id": academy.pk, "name": academy.name, "code": academy.code},
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "revenue": {"collected": str(collected), "refunded": str(refunded), "net": str(collected - refunded),
                    "outstanding": str(outstanding)},
        "expenses": {"total": str(spent), "by_category": [
            {"category": r["category"], "amount": str(r["t"])}
            for r in expenses.values("category").annotate(t=Sum("amount")).order_by("-t")]},
        "result": str(collected - refunded - spent),
        "monthly": [{"month": k, "revenue": str(v["revenue"]), "expenses": str(v["expenses"])}
                    for k, v in sorted(months.items())],
        "students": {
            "enquiries_converted": in_period.filter(student__lead__isnull=False).count(),
            "new_enrolments": in_period.count(),
            "admissions": in_period.filter(admission_confirmed_at__isnull=False).count(),
            "active": enrols.filter(status__in=Enrolment.ACTIVE).count(),
            "completed": enrols.filter(status=E.COMPLETED, completed_on__gte=start, completed_on__lte=end).count(),
            "dropped": enrols.filter(status=E.DROPPED, updated_at__date__gte=start, updated_at__date__lte=end).count(),
            "by_course": by_course,
        },
        "performance": {
            "average_score": str(completed.aggregate(a=Avg("final_score"))["a"] or "") or None,
            "pass_rate": round(passed.count() * 100 / completed.count(), 1) if completed.count() else None,
            "completion_rate": round(completed.count() * 100 / finished.count(), 1) if finished.count() else None,
            "attendance_rate": round(att_ok * 100 / att_total, 1) if att_total else None,
            "certificates": Certificate.objects.filter(enrolment__academy=academy, issued_on__gte=start,
                                                       issued_on__lte=end, revoked_at__isnull=True).count(),
            "placed": Placement.objects.filter(academy=academy, status=Placement.Status.PLACED).count(),
        },
    }
