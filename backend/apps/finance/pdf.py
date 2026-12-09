"""Tax invoice, credit note and debit note PDFs (GST rule 46 particulars) and payslips are rendered here."""

import io
from decimal import Decimal
from xml.sax.saxutils import escape

from . import defaults
from .models import Invoice

WORDS = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve",
         "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two(n: int) -> str:
    return WORDS[n] if n < 20 else (TENS[n // 10] + (" " + WORDS[n % 10] if n % 10 else ""))


def _three(n: int) -> str:
    h, r = divmod(n, 100)
    return ((WORDS[h] + " Hundred" + (" " if r else "")) if h else "") + (_two(r) if r else "")


def rupees_in_words(amount: Decimal) -> str:
    """Indian numbering: 1,23,45,678 → One Crore Twenty Three Lakh Forty Five Thousand Six Hundred Seventy Eight."""
    n = int(amount)
    paise = int((Decimal(amount) - n) * 100)
    if n == 0:
        words = "Zero"
    else:
        parts = []
        for div, name in ((10 ** 7, "Crore"), (10 ** 5, "Lakh"), (1000, "Thousand")):
            q, n = divmod(n, div)
            if q:
                parts.append(f"{_three(q) if q >= 100 else _two(q)} {name}")
        if n:
            parts.append(_three(n))
        words = " ".join(parts)
    return f"Rupees {words}" + (f" and {_two(paise)} Paise" if paise else "") + " Only"


def inr(v) -> str:  # the base PDF fonts have no rupee glyph
    v = Decimal(v or 0)
    s = f"{abs(v):.2f}"
    whole, frac = s.split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"{'-' if v < 0 else ''}Rs. {whole}.{frac}"


def invoice_pdf(inv: Invoice) -> bytes:
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    org = inv.organisation
    ink, muted, line = HexColor("#37352f"), HexColor("#787774"), HexColor("#e9e9e7")
    base = ParagraphStyle("b", fontName="Helvetica", fontSize=9, leading=12, textColor=ink)
    small = ParagraphStyle("s", parent=base, fontSize=8, leading=10.5, textColor=muted)
    h1 = ParagraphStyle("h", parent=base, fontName="Helvetica-Bold", fontSize=18, leading=22)
    buf = io.BytesIO()
    title = {Invoice.Kind.INVOICE: "Tax invoice", Invoice.Kind.CREDIT_NOTE: "Credit note",
             Invoice.Kind.DEBIT_NOTE: "Debit note"}[inv.kind]
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=f"{title} {inv.number or 'draft'}")
    e = lambda s: escape(s or "")  # noqa: E731
    division = inv.business_unit.name if inv.business_unit_id else (inv.department.name if inv.department_id else "")
    pos = defaults.STATES.get(inv.place_of_supply, inv.place_of_supply)
    seller = (f"<b>{e(org.legal_name or org.name)}</b>" + (f"<br/>{e(division)}" if division else "")
              + (f"<br/>{e(getattr(org, 'address', '') or '')}" if getattr(org, "address", "") else "")
              + (f"<br/>GSTIN {org.gstin}" if org.gstin else "")
              + (f"<br/>State {defaults.STATES.get(org.state_code, '')} ({org.state_code})" if org.state_code else ""))
    buyer = (f"<b>Bill to</b><br/>{e(inv.bill_to_name)}"
             + (f"<br/>{e(inv.bill_to_address).replace(chr(10), '<br/>')}" if inv.bill_to_address else "")
             + (f"<br/>GSTIN {inv.bill_to_gstin}" if inv.bill_to_gstin else "<br/>Unregistered")
             + f"<br/>Place of supply: {e(pos)} ({inv.place_of_supply})")
    meta = (f"<b>{title}</b> {e(inv.number) if inv.number else '(draft)'}<br/>Date {inv.date:%d %b %Y}"
            + (f"<br/>Due {inv.due_date:%d %b %Y}" if inv.due_date and inv.kind == Invoice.Kind.INVOICE else "")
            + (f"<br/>Against invoice {inv.against.number} of {inv.against.date:%d %b %Y}" if inv.against_id else "")
            + ("<br/>Reverse charge: Yes" if inv.reverse_charge else "")
            + (f"<br/>IRN {inv.irn}" if inv.irn else ""))
    story = [Paragraph(title, h1), Spacer(1, 6),
             Table([[Paragraph(seller, base), Paragraph(meta, base)]], colWidths=[100 * mm, 78 * mm]),
             Spacer(1, 6), Paragraph(buyer, base), Spacer(1, 10)]
    interstate = bool(inv.igst)
    head = ["#", "Description", "HSN/SAC", "Qty", "Rate", "Taxable", "GST"] + (["IGST"] if interstate else
                                                                                 ["CGST", "SGST"]) + ["Amount"]
    rows = [head]
    for i, ln in enumerate(inv.lines.all(), 1):
        rows.append([str(i), Paragraph(e(ln.description), base), ln.hsn_sac, f"{ln.quantity.normalize()}",
                     inr(ln.rate).replace("Rs. ", ""), inr(ln.taxable_value).replace("Rs. ", ""),
                     f"{ln.tax_rate.normalize()}%"]
                    + ([inr(ln.igst).replace("Rs. ", "")] if interstate else
                       [inr(ln.cgst).replace("Rs. ", ""), inr(ln.sgst).replace("Rs. ", "")])
                    + [inr(ln.amount).replace("Rs. ", "")])
    widths = [7, 55, 16, 11, 20, 22, 12] + ([20] if interstate else [17, 17]) + [24]
    if interstate:
        widths[1] += 14
    t = Table(rows, colWidths=[w * mm for w in widths], repeatRows=1)
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 7.5), ("FONT", (0, 1), (-1, -1), "Helvetica", 8),
                           ("TEXTCOLOR", (0, 0), (-1, -1), ink), ("TEXTCOLOR", (0, 0), (-1, 0), muted),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.5, line), ("ALIGN", (3, 0), (-1, -1), "RIGHT"),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story += [t, Spacer(1, 6)]
    totals = [["Taxable value", inr(inv.taxable_value)]]
    if interstate:
        totals.append(["IGST", inr(inv.igst)])
    else:
        totals += [["CGST", inr(inv.cgst)], ["SGST", inr(inv.sgst)]]
    if inv.round_off:
        totals.append(["Rounding", inr(inv.round_off)])
    totals.append(["Total", inr(inv.total)])
    if inv.kind == Invoice.Kind.INVOICE and inv.paid_amount:
        totals += [["Paid", inr(inv.paid_amount)], ["Balance due", inr(inv.balance)]]
    tt = Table(totals, colWidths=[38 * mm, 34 * mm], hAlign="RIGHT")
    tt.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 9), ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                            ("TEXTCOLOR", (0, 0), (-1, -1), ink),
                            ("FONT", (0, len(totals) - (3 if inv.kind == Invoice.Kind.INVOICE and inv.paid_amount
                                                        else 1)), (-1, -1), "Helvetica-Bold", 9.5)]))
    story += [tt, Spacer(1, 6), Paragraph(f"<b>Amount in words:</b> {rupees_in_words(inv.total)}", base),
              Spacer(1, 10)]
    if inv.payment_link_url and inv.status in Invoice.OPEN:
        story += [Paragraph(f"<b>Pay online:</b> {e(inv.payment_link_url)}", base), Spacer(1, 6)]
    if inv.notes:
        story += [Paragraph(e(inv.notes).replace("\n", "<br/>"), base), Spacer(1, 6)]
    if inv.terms:
        story += [Paragraph("<b>Terms</b>", base), Paragraph(e(inv.terms).replace("\n", "<br/>"), small)]
    story += [Spacer(1, 18), Paragraph(f"For {e(org.legal_name or org.name)}<br/><br/>Authorised signatory", base),
              Spacer(1, 10), Paragraph("This is a computer-generated document.", small)]
    doc.build(story)
    return buf.getvalue()
