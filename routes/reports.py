"""Reports (sales / profit / stock / collection / outstanding), GST reports, accounts-book exports."""
from datetime import date
from flask import Blueprint, jsonify, request, g, send_file
from models.db import query, scalar, dicts, get_setting, current_rates
from utils.auth import can
from utils.billing import metal_rate_for
from utils.exporters import to_xlsx, to_pdf
from routes.billing import book_rows

bp = Blueprint("reports", __name__)

# report name -> module that may open it
REPORT_MODULE = {"sales": "reports", "profit": "reports", "stock": "reports", "collection": "reports", "outstanding": "reports",
                 "gstr1": "gst", "gstr3b": "gst", "hsn": "gst", "daybook": "accounts", "cashbook": "accounts", "bankbook": "accounts"}
C = lambda key, label, type="text": dict(key=key, label=label, type=type)


def sum_cols(rows, keys):
    return {k: round(sum(r.get(k) or 0 for r in rows), 3) for k in keys}


def build(name, frm, to):
    sub = f"{frm} to {to}"
    if name == "sales":
        rows = dicts(query("""SELECT s.sale_date, s.invoice_no, c.name customer, b.name branch, s.taxable, s.gst_metal+s.gst_making gst,
                              s.total, s.paid, s.balance FROM sales s JOIN customers c ON c.id=s.customer_id JOIN branches b ON b.id=s.branch_id
                              WHERE s.status='active' AND s.sale_date BETWEEN ? AND ? ORDER BY s.sale_date, s.id""", (frm, to)))
        cols = [C("sale_date", "Date"), C("invoice_no", "Invoice"), C("customer", "Customer"), C("branch", "Branch"), C("taxable", "Taxable", "inr"),
                C("gst", "GST", "inr"), C("total", "Total", "inr"), C("paid", "Paid", "inr"), C("balance", "Balance", "inr")]
        return dict(title="Sales Report", subtitle=sub, columns=cols, rows=rows, totals=sum_cols(rows, ["taxable", "gst", "total", "paid", "balance"]))
    if name == "profit":
        rows = dicts(query("""SELECT sale_date, COUNT(*) invoices, SUM(taxable) sales, SUM(cost) cost, SUM(profit) profit,
                              CASE WHEN SUM(taxable)>0 THEN SUM(profit)*100.0/SUM(taxable) ELSE 0 END margin FROM sales
                              WHERE status='active' AND sale_date BETWEEN ? AND ? GROUP BY sale_date ORDER BY sale_date""", (frm, to)))
        cols = [C("sale_date", "Date"), C("invoices", "Invoices", "num"), C("sales", "Sales (ex-GST)", "inr"), C("cost", "Est. Cost", "inr"),
                C("profit", "Profit", "inr"), C("margin", "Margin", "pct")]
        t = sum_cols(rows, ["invoices", "sales", "cost", "profit"])
        t["margin"] = round(t["profit"] * 100 / t["sales"], 2) if t["sales"] else 0
        return dict(title="Profit Report", subtitle=sub + " (cost is estimated)", columns=cols, rows=rows, totals=t)
    if name == "stock":
        rates = current_rates()
        rows = []
        for i in query("""SELECT i.*, c.name cat, b.name branch FROM items i JOIN categories c ON c.id=i.category_id
                          LEFT JOIN branches b ON b.id=i.branch_id WHERE i.is_active=1 ORDER BY c.id, i.name"""):
            rate = metal_rate_for(i["cat"], i["purity"], rates)
            rows.append(dict(tag_no=i["tag_no"], name=i["name"], cat=i["cat"], purity=i["purity"], qty=i["stock_qty"], net_wt=i["net_wt"],
                             total_wt=i["net_wt"] * i["stock_qty"], value=i["stock_qty"] * (i["net_wt"] * rate + (i["stone_charge"] or 0)),
                             branch=i["branch"]))
        cols = [C("tag_no", "Tag"), C("name", "Item"), C("cat", "Category"), C("purity", "Purity"), C("qty", "Qty", "num"), C("net_wt", "Net wt/pc", "wt"),
                C("total_wt", "Total net wt", "wt"), C("value", "Stock value", "inr"), C("branch", "Branch")]
        return dict(title="Stock Report", subtitle="as on " + date.today().isoformat(), columns=cols, rows=rows,
                    totals=sum_cols(rows, ["qty", "total_wt", "value"]))
    if name == "collection":
        rows = dicts(query("""SELECT pay_date,
              SUM(CASE WHEN mode='Cash' THEN amount ELSE 0 END) cash, SUM(CASE WHEN mode='UPI/QR' THEN amount ELSE 0 END) upi,
              SUM(CASE WHEN mode='Card' THEN amount ELSE 0 END) card, SUM(CASE WHEN mode='Bank Transfer' THEN amount ELSE 0 END) bank,
              SUM(amount) total FROM payments WHERE direction='in' AND pay_date BETWEEN ? AND ? GROUP BY pay_date ORDER BY pay_date""", (frm, to)))
        cols = [C("pay_date", "Date"), C("cash", "Cash", "inr"), C("upi", "UPI/QR", "inr"), C("card", "Card", "inr"), C("bank", "Bank Transfer", "inr"), C("total", "Total", "inr")]
        return dict(title="Collection Report", subtitle=sub, columns=cols, rows=rows, totals=sum_cols(rows, ["cash", "upi", "card", "bank", "total"]))
    if name == "outstanding":
        rows = dicts(query("""SELECT * FROM (SELECT c.name, c.phone,
              COALESCE((SELECT SUM(total) FROM sales WHERE customer_id=c.id AND status='active' AND sale_date<=?),0) billed,
              COALESCE((SELECT SUM(balance) FROM sales WHERE customer_id=c.id AND status='active' AND sale_date<=?),0)
              - COALESCE((SELECT SUM(amount) FROM payments WHERE ref_type='receipt' AND party_id=c.id AND pay_date<=?),0) outstanding
              FROM customers c WHERE c.id<>1) WHERE outstanding>0.5 ORDER BY outstanding DESC""", (to, to, to)))
        cols = [C("name", "Customer"), C("phone", "Phone"), C("billed", "Total billed", "inr"), C("outstanding", "Outstanding", "inr")]
        return dict(title="Customer Outstanding", subtitle="as on " + to, columns=cols, rows=rows, totals=sum_cols(rows, ["billed", "outstanding"]))
    if name == "gstr1":
        rows = []
        for s in query("""SELECT s.*, c.name customer, c.gstin FROM sales s JOIN customers c ON c.id=s.customer_id
                          WHERE s.status='active' AND s.sale_date BETWEEN ? AND ? ORDER BY s.sale_date, s.id""", (frm, to)):
            g_ = s["gst_metal"] + s["gst_making"]
            rows.append(dict(date=s["sale_date"], invoice=s["invoice_no"], customer=s["customer"], gstin=s["gstin"] or "B2C (unregistered)",
                             taxable=s["taxable"], cgst=round(g_ / 2, 2), sgst=round(g_ / 2, 2), gst=round(g_, 2), total=s["total"]))
        cols = [C("date", "Date"), C("invoice", "Invoice"), C("customer", "Customer"), C("gstin", "Customer GSTIN"), C("taxable", "Taxable value", "inr"),
                C("cgst", "CGST", "inr"), C("sgst", "SGST", "inr"), C("gst", "Total GST", "inr"), C("total", "Invoice value", "inr")]
        return dict(title="GSTR-1 (Outward supplies, invoice-wise)", subtitle=sub, columns=cols, rows=rows,
                    totals=sum_cols(rows, ["taxable", "cgst", "sgst", "gst", "total"]))
    if name == "gstr3b":
        o = query("""SELECT SUM(taxable) t, SUM(gst_metal) gm, SUM(gst_making) gk FROM sales WHERE status='active' AND sale_date BETWEEN ? AND ?""", (frm, to), one=True)
        p = query("SELECT SUM(subtotal) t, SUM(gst_amount) g FROM purchases WHERE purchase_date BETWEEN ? AND ?", (frm, to), one=True)
        out_t, out_g = o["t"] or 0, (o["gm"] or 0) + (o["gk"] or 0)
        in_t, in_g = p["t"] or 0, p["g"] or 0
        rows = [dict(section="3.1(a) Outward taxable supplies (3% metal slab)", taxable=None, cgst=round((o["gm"] or 0) / 2, 2), sgst=round((o["gm"] or 0) / 2, 2)),
                dict(section="3.1(a) Outward taxable supplies (5% making slab)", taxable=None, cgst=round((o["gk"] or 0) / 2, 2), sgst=round((o["gk"] or 0) / 2, 2)),
                dict(section="3.1(a) Total outward taxable value / tax", taxable=round(out_t, 2), cgst=round(out_g / 2, 2), sgst=round(out_g / 2, 2)),
                dict(section="4(A) Eligible ITC - inward supplies (purchases)", taxable=round(in_t, 2), cgst=round(in_g / 2, 2), sgst=round(in_g / 2, 2)),
                dict(section="6.1 Net tax payable in cash (output tax - ITC)", taxable=None, cgst=round((out_g - in_g) / 2, 2), sgst=round((out_g - in_g) / 2, 2))]
        cols = [C("section", "Particulars"), C("taxable", "Taxable value", "inr"), C("cgst", "Central tax (CGST)", "inr"), C("sgst", "State tax (SGST)", "inr")]
        return dict(title="GSTR-3B Summary", subtitle=sub + " (intra-state, summary only)", columns=cols, rows=rows)
    if name == "hsn":
        agg = {}
        gm, gk = float(get_setting("gst_metal", "3")), float(get_setting("gst_making", "5"))
        for r in query("""SELECT si.hsn, si.qty, si.net_wt, si.metal_value, si.wastage_amount, si.stone_charge, si.making_amount, si.line_total,
                          s.subtotal, s.taxable FROM sale_items si JOIN sales s ON s.id=si.sale_id
                          WHERE s.status='active' AND s.sale_date BETWEEN ? AND ?""", (frm, to)):
            f = (r["taxable"] / r["subtotal"]) if r["subtotal"] else 1
            a = agg.setdefault(r["hsn"] or "7113", dict(hsn=r["hsn"] or "7113", desc="Articles of jewellery & parts", uqc="GMS", qty=0, wt=0, taxable=0, g=0))
            a["qty"] += r["qty"]; a["wt"] += r["net_wt"]; a["taxable"] += r["line_total"] * f
            a["g"] += ((r["metal_value"] + r["wastage_amount"] + r["stone_charge"]) * gm / 100 + r["making_amount"] * gk / 100) * f
        rows = [dict(hsn=a["hsn"], desc=a["desc"], uqc=a["uqc"], qty=a["qty"], wt=round(a["wt"], 3), taxable=round(a["taxable"], 2),
                     cgst=round(a["g"] / 2, 2), sgst=round(a["g"] / 2, 2), total=round(a["taxable"] + a["g"], 2)) for a in agg.values()]
        cols = [C("hsn", "HSN"), C("desc", "Description"), C("uqc", "UQC"), C("qty", "Qty", "num"), C("wt", "Net wt (g)", "wt"), C("taxable", "Taxable value", "inr"),
                C("cgst", "CGST", "inr"), C("sgst", "SGST", "inr"), C("total", "Total", "inr")]
        return dict(title="HSN-wise Summary", subtitle=sub, columns=cols, rows=rows, totals=sum_cols(rows, ["qty", "wt", "taxable", "cgst", "sgst", "total"]))
    if name in ("daybook", "cashbook", "bankbook"):
        book = {"daybook": "day", "cashbook": "cash", "bankbook": "bank"}[name]
        opening, rows = book_rows(book, frm, to)
        cols = [C("date", "Date"), C("particulars", "Particulars"), C("mode", "Mode"), C("receipt", "Receipts", "inr"), C("payment", "Payments", "inr"), C("balance", "Balance", "inr")]
        return dict(title={"day": "Day Book", "cash": "Cash Book", "bank": "Bank Book"}[book], subtitle=sub + f" (opening {opening:,.2f})", columns=cols, rows=rows,
                    totals=sum_cols(rows, ["receipt", "payment"]))
    return None


@bp.route("/api/reports/<name>")
def report(name):
    if g.user is None:
        return jsonify(ok=False, error="Please sign in"), 401
    mod = REPORT_MODULE.get(name)
    if not mod:
        return jsonify(ok=False, error="Unknown report"), 404
    if not can(g.user["role"], mod):
        return jsonify(ok=False, error="Your role cannot open this report"), 403
    today = date.today()
    frm = request.args.get("from") or today.replace(day=1).isoformat()
    to = request.args.get("to") or today.isoformat()
    rep = build(name, frm, to)
    fmt = request.args.get("format", "json")
    shop = get_setting("shop_name", "JBSM")
    if fmt == "xlsx":
        return send_file(to_xlsx(rep, shop), download_name=f"{name}_{frm}_{to}.xlsx", as_attachment=True,
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if fmt == "pdf":
        return send_file(to_pdf(rep, shop), download_name=f"{name}_{frm}_{to}.pdf", as_attachment=True, mimetype="application/pdf")
    return jsonify(ok=True, **rep)
