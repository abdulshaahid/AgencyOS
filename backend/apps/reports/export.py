"""Write a report result as CSV, Excel or PDF."""

import csv
import io
from datetime import date
from decimal import Decimal


def _cell(v, kind):
    if v is None:
        return ""
    if kind in ("money",) and v != "":
        return Decimal(str(v))
    return v


def to_csv(result: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    cols = result["columns"]
    w.writerow([c["label"] for c in cols])
    for r in result["rows"]:
        w.writerow([r.get(c["key"], "") if r.get(c["key"]) is not None else "" for c in cols])
    for k, v in (result.get("totals") or {}).items():
        w.writerow([k.replace("_", " ").capitalize(), v])
    return ("﻿" + buf.getvalue()).encode()  # BOM: Excel opens UTF-8 (₹, names) correctly


def to_xlsx(result: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = result["label"][:31]
    cols = result["columns"]
    ws.append([c["label"] for c in cols])
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for r in result["rows"]:
        row = []
        for c in cols:
            v = _cell(r.get(c["key"]), c["type"])
            if c["type"] in ("money", "number", "percent") and isinstance(v, str) and v:
                try:
                    v = Decimal(v)
                except Exception:  # noqa: BLE001 - keep text such as "3/5"
                    pass
            row.append(float(v) if isinstance(v, Decimal) else v)
        ws.append(row)
    for i, c in enumerate(cols, 1):
        if c["type"] == "money":
            for (cell,) in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                cell.number_format = "#,##,##0.00"
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = max(12, min(40, len(c["label"]) + 4))
    if result.get("totals"):
        ws.append([])
        for k, v in result["totals"].items():
            ws.append([k.replace("_", " ").capitalize(), v])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def to_pdf(result: dict) -> bytes:
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from apps.finance.pdf import inr

    ink, muted, line = HexColor("#37352f"), HexColor("#787774"), HexColor("#e9e9e7")
    cell = ParagraphStyle("c", fontName="Helvetica", fontSize=7.5, leading=9, textColor=ink)
    h1 = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=14, leading=18, textColor=ink)
    small = ParagraphStyle("s", fontName="Helvetica", fontSize=8, leading=10, textColor=muted)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm,
                            bottomMargin=12 * mm, title=result["label"])
    p = result.get("params", {})
    cols = result["columns"]

    def fmt(v, kind):
        if v is None or v == "":
            return ""
        if kind == "money":
            return inr(Decimal(str(v))).replace("Rs. ", "")
        if isinstance(v, date):
            return v.strftime("%d %b %Y")
        return str(v)

    data = [[Paragraph(f"<b>{c['label']}</b>", cell) for c in cols]]
    for r in result["rows"][:5000]:
        data.append([Paragraph(fmt(r.get(c["key"]), c["type"]), cell) for c in cols])
    width = (297 - 24) * mm / max(1, len(cols))
    t = Table(data, colWidths=[width] * len(cols), repeatRows=1)
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, line), ("VALIGN", (0, 0), (-1, -1), "TOP")]
                          + [("ALIGN", (i, 0), (i, -1), "RIGHT") for i, c in enumerate(cols)
                             if c["type"] in ("money", "number", "percent")]))
    story = [Paragraph(result["label"], h1),
             Paragraph(f"{p.get('from')} to {p.get('to')}" + (" · rows capped at 5,000"
                                                             if len(result["rows"]) > 5000 else ""), small),
             Spacer(1, 6), t]
    if result.get("totals"):
        story += [Spacer(1, 6)] + [Paragraph(f"{k.replace('_', ' ').capitalize()}: {v}", small)
                                   for k, v in result["totals"].items()]
    doc.build(story)
    return buf.getvalue()


WRITERS = {"csv": (to_csv, "text/csv"),
           "xlsx": (to_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
           "pdf": (to_pdf, "application/pdf")}
