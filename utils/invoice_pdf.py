"""A4 and 80 mm thermal invoice PDFs (reportlab). Standard PDF fonts have no rupee glyph, so 'Rs.' is used."""
import io
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
from utils.format import inr, wt, amount_in_words

NAVY = colors.HexColor("#0B1F4B")
GOLD = colors.HexColor("#D4AF37")


def money(v, d=2):
    return "Rs. " + inr(v, d, symbol=False)


def build_invoice_pdf(inv, shop, fmt="a4"):
    s, items, pays = inv["sale"], inv["items"], inv["payments"]
    buf = io.BytesIO()
    st = getSampleStyleSheet()
    thermal = fmt == "thermal"
    base = 7 if thermal else 9
    def P(t, **kw):
        size = kw.pop("size", None) or kw.pop("fontSize", None) or base
        kw.pop("fontSize", None)
        kw.setdefault("leading", size + 3)
        return Paragraph(t, ParagraphStyle("x", parent=st["Normal"], fontSize=size, **kw))
    center = dict(alignment=1)

    if thermal:
        height = (95 + 17 * len(items) + 8 * len(pays)) * mm
        doc = SimpleDocTemplate(buf, pagesize=(80 * mm, height), leftMargin=3 * mm, rightMargin=3 * mm, topMargin=3 * mm, bottomMargin=3 * mm)
        els = [P(f"<b>{shop.get('shop_name', '')}</b>", alignment=1, fontSize=10), P(shop.get("shop_address", ""), **center),
               P(f"Ph: {shop.get('shop_phone', '')}  GSTIN: {shop.get('gstin', '')}", **center),
               HRFlowable(width="100%", color=colors.black, dash=(2, 2)),
               P(f"<b>TAX INVOICE</b> {s['invoice_no']}", **center),
               P(f"{s['sale_date']} {s['sale_time'] or ''} | {s['customer']}", **center), HRFlowable(width="100%", color=colors.black, dash=(2, 2))]
        data = [["Item", "Net g", "Amount"]]
        for it in items:
            data.append([f"{it['description']}\n{it['purity'] or ''} @{it['rate']:,.0f}", wt(it["net_wt"]), inr(it["line_total"], 2, symbol=False)])
        t = Table(data, colWidths=[34 * mm, 14 * mm, 22 * mm])
        t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 6.5), ("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.black),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        els.append(t)
        rows = [["Taxable", inr(s["taxable"], 2, symbol=False)], ["GST 3% (metal)", inr(s["gst_metal"], 2, symbol=False)],
                ["GST 5% (making)", inr(s["gst_making"], 2, symbol=False)]]
        if s["old_gold_value"]:
            rows.append(["Old gold", "-" + inr(s["old_gold_value"], 2, symbol=False)])
        if s["round_off"]:
            rows.append(["Round off", f"{s['round_off']:+.2f}"])
        rows += [["TOTAL", inr(s["total"], 2, symbol=False)], ["Paid", inr(s["paid"], 2, symbol=False)], ["Balance", inr(s["balance"], 2, symbol=False)]]
        t2 = Table(rows, colWidths=[44 * mm, 26 * mm])
        t2.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 7), ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("FONTNAME", (0, -3), (-1, -3), "Helvetica-Bold")]))
        els += [Spacer(1, 3), t2, Spacer(1, 3), P(amount_in_words(s["total"]), **center), P("Thank you! Visit again.", **center)]
        doc.build(els)
        buf.seek(0)
        return buf

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=14 * mm, rightMargin=14 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
                            title=f"Invoice {s['invoice_no']}")
    head = Table([[Paragraph(f"<font size=17 color='#0B1F4B'><b>{shop.get('shop_name', '')}</b></font><br/>{shop.get('shop_address', '')}<br/>"
                             f"Ph: {shop.get('shop_phone', '')} | {shop.get('shop_email', '')}<br/><b>GSTIN:</b> {shop.get('gstin', '')}", st["Normal"]),
                   Paragraph(f"<para align=right><font size=14><b>TAX INVOICE</b></font><br/>No: <b>{s['invoice_no']}</b><br/>Date: {s['sale_date']} {s['sale_time'] or ''}"
                             f"<br/>Branch: {s['branch']}</para>", st["Normal"])]], colWidths=[110 * mm, 72 * mm])
    head.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), 1.5, GOLD), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    cust = Paragraph(f"<b>Bill to:</b> {s['customer']}<br/>{s['caddr'] or ''} {s['ccity'] or ''}<br/>Phone: {s['cphone'] or '-'}"
                     f"{'  |  GSTIN: ' + s['cgstin'] if s['cgstin'] else ''}", st["Normal"])
    data = [["#", "Tag", "Description", "Purity", "Gross g", "Net g", "Stone g", "Rate/g", "Making", "Wastage", "Amount"]]
    for n, it in enumerate(items, 1):
        mk = f"{it['making_value']:g}%" if it["making_type"] == "%" else f"Rs.{it['making_value']:g}/g"
        data.append([n, it["tag_no"] or "", it["description"], it["purity"] or "", wt(it["gross_wt"]), wt(it["net_wt"]), wt(it["stone_wt"]),
                     inr(it["rate"], 2, symbol=False), mk, f"{it['wastage_pct']:g}%", inr(it["line_total"], 2, symbol=False)])
    t = Table(data, repeatRows=1, colWidths=[7 * mm, 15 * mm, 42 * mm, 12 * mm, 16 * mm, 16 * mm, 14 * mm, 18 * mm, 14 * mm, 13 * mm, 22 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                           ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#BBBBBB")), ("ALIGN", (4, 1), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    tot = [["Sub-total", money(s["subtotal"])], ["Discount", "- " + money(s["discount"])], ["Taxable value", money(s["taxable"])],
           ["CGST 1.5% + SGST 1.5% (metal)", money(s["gst_metal"])], ["CGST 2.5% + SGST 2.5% (making)", money(s["gst_making"])]]
    if s["old_gold_value"]:
        tot.append([f"Old gold exchange ({wt(s['old_gold_wt'])} g {s['old_gold_purity'] or ''})", "- " + money(s["old_gold_value"])])
    tot += [["Round off", f"{s['round_off']:+.2f}"], ["GRAND TOTAL", money(s["total"])], ["Paid", money(s["paid"])], ["Balance (outstanding)", money(s["balance"])]]
    tt = Table(tot, colWidths=[62 * mm, 36 * mm])
    tt.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 8.5), ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("FONTNAME", (0, -3), (-1, -3), "Helvetica-Bold"),
                            ("BACKGROUND", (0, -3), (-1, -3), colors.HexColor("#F3E7B3")), ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#DDDDDD"))]))
    pay_txt = ", ".join(f"{p['mode']}: {money(p['amount'])}" for p in pays) or "-"
    left = [Paragraph(f"<b>Amount in words:</b><br/>{amount_in_words(s['total'])}", st["Normal"]), Spacer(1, 6),
            Paragraph(f"<b>Payment:</b> {pay_txt}", st["Normal"]), Spacer(1, 6),
            Paragraph(f"<b>Bank:</b> {shop.get('bank_details', '')}", st["Normal"])]
    foot = Table([[left, tt]], colWidths=[84 * mm, 98 * mm])
    foot.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    els = [head, Spacer(1, 6), cust, Spacer(1, 8), t, Spacer(1, 8), foot, Spacer(1, 14),
           Paragraph(f"<font size=7.5><b>Terms:</b> {shop.get('terms', '')}</font>", st["Normal"]), Spacer(1, 22),
           Paragraph("<para align=right>Authorised signatory</para>", st["Normal"])]
    doc.build(els)
    buf.seek(0)
    return buf
