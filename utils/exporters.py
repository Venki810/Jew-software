"""Excel / PDF export of any report table: {title, subtitle, columns:[{key,label,type}], rows:[dict], totals:{}}"""
import io
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from utils.format import inr, wt


def fmt_cell(val, typ):
    if val is None:
        return ""
    if typ == "inr":
        return inr(val, 2, symbol=False)   # standard PDF fonts have no rupee glyph
    if typ == "wt":
        return wt(val)
    if typ == "pct":
        return f"{val:.2f}%"
    return str(val)


def to_xlsx(rep, shop_name=""):
    wb = Workbook()
    ws = wb.active
    ws.title = rep["title"][:30]
    ws["A1"] = shop_name or "JBSM"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = rep["title"] + (" - " + rep["subtitle"] if rep.get("subtitle") else "")
    ws["A2"].font = Font(bold=True, color="0B1F4B")
    hdr = 4
    thin = Side(style="thin", color="D0D0D0")
    for i, c in enumerate(rep["columns"], 1):
        cell = ws.cell(row=hdr, column=i, value=c["label"])
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0B1F4B")
        cell.alignment = Alignment(horizontal="center")
    r = hdr
    for row in rep["rows"]:
        r += 1
        for i, c in enumerate(rep["columns"], 1):
            v = row.get(c["key"])
            cell = ws.cell(row=r, column=i, value=v)
            cell.border = Border(bottom=thin)
            if c.get("type") == "inr":
                cell.number_format = '[>=10000000]"₹ "##\\,##\\,##\\,##0.00;[>=100000]"₹ "##\\,##\\,##0.00;"₹ "#,##0.00'
            elif c.get("type") == "wt":
                cell.number_format = "#,##0.000"
            elif c.get("type") == "pct":
                cell.number_format = '0.00"%"'
    if rep.get("totals"):
        r += 1
        for i, c in enumerate(rep["columns"], 1):
            v = rep["totals"].get(c["key"])
            cell = ws.cell(row=r, column=i, value=v if v is not None else ("TOTAL" if i == 1 else None))
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="F3E7B3")
            if c.get("type") == "inr":
                cell.number_format = '"₹ "#,##0.00'
            elif c.get("type") == "wt":
                cell.number_format = "#,##0.000"
    for i, c in enumerate(rep["columns"], 1):
        width = max([len(str(c["label"]))] + [len(str(row.get(c["key"], ""))) for row in rep["rows"][:200]]) + 3
        ws.column_dimensions[get_column_letter(i)].width = min(max(width, 10), 42)
    ws.freeze_panes = ws.cell(row=hdr + 1, column=1)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def to_pdf(rep, shop_name=""):
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
                            title=rep["title"])
    st = getSampleStyleSheet()
    els = [Paragraph(f"<b>{shop_name or 'JBSM'}</b>", st["Title"]),
           Paragraph(rep["title"] + (" &mdash; " + rep["subtitle"] if rep.get("subtitle") else ""), st["Heading3"]), Spacer(1, 4)]
    data = [[c["label"] for c in rep["columns"]]]
    for row in rep["rows"]:
        data.append([fmt_cell(row.get(c["key"]), c.get("type")) for c in rep["columns"]])
    if rep.get("totals"):
        data.append([fmt_cell(rep["totals"].get(c["key"]), c.get("type")) if rep["totals"].get(c["key"]) is not None else ("TOTAL" if i == 0 else "")
                     for i, c in enumerate(rep["columns"])])
    t = Table(data, repeatRows=1)
    style = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B1F4B")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
             ("FONTSIZE", (0, 0), (-1, -1), 7.5), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CCCCCC")),
             ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F6F6F2")])]
    for i, c in enumerate(rep["columns"]):
        if c.get("type") in ("inr", "wt", "pct", "num"):
            style.append(("ALIGN", (i, 1), (i, -1), "RIGHT"))
    if rep.get("totals"):
        style += [("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"), ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#F3E7B3"))]
    t.setStyle(TableStyle(style))
    els.append(t)
    doc.build(els)
    buf.seek(0)
    return buf
