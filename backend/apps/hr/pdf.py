import io
from xml.sax.saxutils import escape

from apps.finance.pdf import inr, rupees_in_words

from .models import Payslip


def payslip_pdf(p: Payslip) -> bytes:
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from apps.orgs.models import Organisation

    org = Organisation.default()
    u = p.employee.user
    ink, muted, line = HexColor("#37352f"), HexColor("#787774"), HexColor("#e9e9e7")
    base = ParagraphStyle("b", fontName="Helvetica", fontSize=9, leading=12, textColor=ink)
    small = ParagraphStyle("s", parent=base, fontSize=8, leading=10.5, textColor=muted)
    h1 = ParagraphStyle("h", parent=base, fontName="Helvetica-Bold", fontSize=16, leading=20)
    e = lambda s: escape(str(s or ""))  # noqa: E731
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=f"Payslip {p.number}")
    prof = p.employee
    who = [["Employee", e(u.full_name), "Payslip", e(p.number)],
           ["Employee code", e(u.employee_code or "—"), "Month", f"{p.run.month:%B %Y}"],
           ["Designation", e(u.job_title or "—"), "Days in month", str(p.days_in_month)],
           ["Department", e(p.department.name if p.department_id else "—"), "Loss of pay days", f"{p.lop_days.normalize()}"],
           ["PAN", f"XXXXXX{prof.pan_last4}" if prof.pan_last4 else "—", "Paid days", f"{p.paid_days.normalize()}"],
           ["UAN", e(prof.uan or "—"), "Bank account", f"XXXX{prof.bank_account_last4}" if prof.bank_account_last4 else "—"]]
    t1 = Table(who, colWidths=[30 * mm, 60 * mm, 32 * mm, 56 * mm])
    t1.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 8.5), ("TEXTCOLOR", (0, 0), (-1, -1), ink),
                            ("TEXTCOLOR", (0, 0), (0, -1), muted), ("TEXTCOLOR", (2, 0), (2, -1), muted)]))
    earn = [("Basic", p.basic), ("House rent allowance", p.hra), ("Special allowance", p.special_allowance),
            ("Other allowances", p.other_allowances)]
    ded = [("Provident fund", p.pf_employee), ("ESI", p.esi_employee), ("Professional tax", p.professional_tax),
           ("Income tax (TDS)", p.tds), ("Other deductions", p.other_deductions)]
    earn = [r for r in earn if r[1]]
    ded = [r for r in ded if r[1]]
    rows = [["Earnings", "Amount", "Deductions", "Amount"]]
    for i in range(max(len(earn), len(ded))):
        a = earn[i] if i < len(earn) else ("", None)
        b = ded[i] if i < len(ded) else ("", None)
        rows.append([a[0], inr(a[1]) if a[1] is not None else "", b[0], inr(b[1]) if b[1] is not None else ""])
    rows.append(["Gross earnings", inr(p.gross), "Total deductions", inr(p.total_deductions)])
    t2 = Table(rows, colWidths=[52 * mm, 37 * mm, 52 * mm, 37 * mm])
    t2.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 9), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5),
                            ("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 9), ("TEXTCOLOR", (0, 0), (-1, -1), ink),
                            ("TEXTCOLOR", (0, 0), (-1, 0), muted), ("LINEBELOW", (0, 0), (-1, -1), 0.5, line),
                            ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("ALIGN", (3, 0), (3, -1), "RIGHT")]))
    story = [Paragraph(e(org.legal_name or org.name), h1), Paragraph(f"Payslip for {p.run.month:%B %Y}", small),
             Spacer(1, 10), t1, Spacer(1, 10), t2, Spacer(1, 10),
             Paragraph(f"<b>Net pay: {inr(p.net_pay)}</b>", ParagraphStyle("n", parent=base, fontSize=11, leading=14)),
             Paragraph(rupees_in_words(p.net_pay), small), Spacer(1, 8)]
    if p.pf_employer or p.esi_employer:
        story.append(Paragraph(f"Employer contributions (not part of net pay): PF {inr(p.pf_employer)}"
                               + (f", ESI {inr(p.esi_employer)}" if p.esi_employer else ""), small))
    for n in p.notes or []:
        story.append(Paragraph(e(n), small))
    story += [Spacer(1, 14), Paragraph("This is a computer-generated payslip and needs no signature.", small)]
    doc.build(story)
    return buf.getvalue()
