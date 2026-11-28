"""Invoices, purchases, receipts/supplier payments, ledgers and cash/bank books."""
from datetime import date, datetime
from flask import Blueprint, jsonify, request, g, render_template, send_file, abort
from models.db import query, execute, scalar, dicts, get_db, get_setting, current_rates
from utils.auth import module_required
from utils.billing import calc_invoice, metal_rate_for, est_cost, r2
from utils.format import inr

bp = Blueprint("billing", __name__)
MODES = ("Cash", "UPI/QR", "Card", "Bank Transfer")


def err(msg, code=400):
    return jsonify(ok=False, error=msg), code


def num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def clean_payments(lst):
    out = []
    for p in lst or []:
        amt = num(p.get("amount"))
        if amt > 0:
            if p.get("mode") not in MODES:
                raise ValueError("Invalid payment mode")
            out.append((p["mode"], round(amt, 2)))
    return out


def customer_outstanding(cid):
    return (scalar("SELECT SUM(balance) FROM sales WHERE customer_id=? AND status='active'", (cid,))
            - scalar("SELECT SUM(amount) FROM payments WHERE ref_type='receipt' AND party_id=?", (cid,)))


def supplier_payable(sid):
    return (scalar("SELECT SUM(balance) FROM purchases WHERE supplier_id=?", (sid,))
            - scalar("SELECT SUM(amount) FROM payments WHERE ref_type='supplier_payment' AND party_id=?", (sid,)))


# ======================= INVOICES =======================
@bp.route("/api/invoices", methods=["GET"])
@module_required("sales")
def list_invoices():
    sql = """SELECT s.id, s.invoice_no, s.sale_date, s.sale_time, c.name AS customer, b.name AS branch, s.total, s.paid, s.balance, s.status
             FROM sales s JOIN customers c ON c.id=s.customer_id JOIN branches b ON b.id=s.branch_id WHERE 1=1"""
    a = []
    q = (request.args.get("q") or "").strip()
    if q:
        sql += " AND (s.invoice_no LIKE ? OR c.name LIKE ?)"
        a += [f"%{q}%"] * 2
    if request.args.get("from"):
        sql += " AND s.sale_date>=?"; a.append(request.args["from"])
    if request.args.get("to"):
        sql += " AND s.sale_date<=?"; a.append(request.args["to"])
    if request.args.get("due") == "1":
        sql += " AND s.balance>0 AND s.status='active'"
    sql += " ORDER BY s.sale_date DESC, s.id DESC LIMIT 300"
    return jsonify(ok=True, rows=dicts(query(sql, a)))


def load_invoice(sid):
    s = query("""SELECT s.*, c.name AS customer, c.phone AS cphone, c.address AS caddr, c.city AS ccity, c.gstin AS cgstin,
                 b.name AS branch, u.full_name AS staff FROM sales s JOIN customers c ON c.id=s.customer_id
                 JOIN branches b ON b.id=s.branch_id LEFT JOIN users u ON u.id=s.user_id WHERE s.id=?""", (sid,), one=True)
    if not s:
        return None
    items = dicts(query("SELECT si.*, c.name AS category FROM sale_items si LEFT JOIN categories c ON c.id=si.category_id WHERE sale_id=?", (sid,)))
    pays = dicts(query("SELECT mode, amount FROM payments WHERE ref_type='sale' AND ref_id=?", (sid,)))
    return dict(sale=dict(s), items=items, payments=pays)


@bp.route("/api/invoices/<int:sid>")
@module_required("sales")
def get_invoice(sid):
    inv = load_invoice(sid)
    return jsonify(ok=True, **inv) if inv else err("Not found", 404)


@bp.route("/api/invoices", methods=["POST"])
@module_required("sales")
def create_invoice():
    d = request.get_json(silent=True) or {}
    items = d.get("items") or []
    if not items:
        return err("Add at least one item")
    cust = int(d.get("customer_id") or 1)
    if not query("SELECT 1 FROM customers WHERE id=? AND is_active=1", (cust,), one=True):
        return err("Customer not found")
    branch = int(d.get("branch_id") or g.user["branch_id"] or 1)
    rates = current_rates()
    gm, gk = num(get_setting("gst_metal", "3"), 3), num(get_setting("gst_making", "5"), 5)

    lines, stock_ids = [], {}
    for n, it in enumerate(items, 1):
        net, rate = num(it.get("net_wt")), num(it.get("rate"))
        if net <= 0 or rate <= 0:
            return err(f"Row {n}: net weight and rate must be greater than 0")
        if num(it.get("gross_wt")) < net:
            return err(f"Row {n}: gross weight cannot be less than net weight")
        if not (it.get("description") or "").strip():
            return err(f"Row {n}: item name is required")
        iid = it.get("item_id")
        if iid:
            row = query("SELECT stock_qty, name FROM items WHERE id=?", (iid,), one=True)
            stock_ids[iid] = stock_ids.get(iid, 0) + 1
            if not row or row["stock_qty"] < stock_ids[iid]:
                return err(f"Row {n}: '{it.get('description')}' is out of stock")
        lines.append(dict(it, net_wt=net, rate=rate, making_value=num(it.get("making_value")),
                          wastage_pct=num(it.get("wastage_pct")), stone_charge=num(it.get("stone_charge")),
                          making_type="gm" if it.get("making_type") == "gm" else "%"))

    # old-gold exchange value is always recomputed on the server from the live rate
    og_wt = num(d.get("old_gold_wt"))
    og_pur = d.get("old_gold_purity") or "22K"
    og_val = r2(og_wt * metal_rate_for("Gold", og_pur, rates)) if og_wt > 0 else 0.0
    calc = calc_invoice(lines, num(d.get("discount")), og_val, gm, gk)
    total = calc["total"]
    if total < 0:
        return err("Old-gold value is higher than the bill - reduce the exchange weight")
    try:
        pays = clean_payments(d.get("payments"))
    except ValueError as e:
        return err(str(e))
    paid = round(sum(a for _, a in pays), 2)
    if paid > total + 0.5:
        return err("Payments are more than the invoice total")
    balance = round(total - paid, 2)
    if balance > 0.5 and cust == 1:
        return err("Walk-in customers must pay in full - choose a customer to keep an outstanding balance")
    balance = max(balance, 0)

    cost = sum(est_cost(c) for c in calc["lines"])
    now = datetime.now()
    prefix = get_setting("invoice_prefix", "INV-")
    nxt = scalar("SELECT MAX(id) FROM sales") + 1
    inv_no = f"{prefix}{nxt:05d}"
    while query("SELECT 1 FROM sales WHERE invoice_no=?", (inv_no,), one=True):
        nxt += 1
        inv_no = f"{prefix}{nxt:05d}"
    sale_date = d.get("date") or date.today().isoformat()
    sid = execute("""INSERT INTO sales(invoice_no,sale_date,sale_time,customer_id,branch_id,user_id,subtotal,discount,taxable,gst_metal,
        gst_making,old_gold_wt,old_gold_purity,old_gold_value,round_off,total,paid,balance,cost,profit,notes)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (inv_no, sale_date, now.strftime("%H:%M"), cust, branch, g.user["id"], calc["subtotal"], calc["discount"],
                   calc["taxable"], calc["gst_metal"], calc["gst_making"], og_wt, og_pur if og_wt else None, og_val,
                   calc["round_off"], total, paid, balance, round(cost, 2), round(calc["taxable"] - cost, 2), d.get("notes")))
    for l, cl in zip(lines, calc["lines"]):
        cat_id = l.get("category_id") or None
        hsn = scalar("SELECT hsn FROM categories WHERE id=?", (cat_id,), "7113") if cat_id else "7113"
        execute("""INSERT INTO sale_items(sale_id,item_id,tag_no,description,category_id,purity,hsn,qty,gross_wt,net_wt,stone_wt,rate,
            making_type,making_value,wastage_pct,stone_charge,metal_value,making_amount,wastage_amount,line_total,cost)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (sid, l.get("item_id") or None, l.get("tag_no"), l["description"].strip(), cat_id, l.get("purity"), hsn, 1,
                 num(l.get("gross_wt")), l["net_wt"], num(l.get("stone_wt")), l["rate"], l["making_type"], l["making_value"],
                 l["wastage_pct"], l["stone_charge"], cl["metal_value"], cl["making_amount"], cl["wastage_amount"],
                 cl["line_total"], est_cost(cl)))
        if l.get("item_id"):
            execute("UPDATE items SET stock_qty=stock_qty-1 WHERE id=?", (l["item_id"],))
            execute("INSERT INTO stock_movements(item_id,movement_type,qty,net_wt,ref_type,ref_id,note,branch_id) VALUES(?,?,?,?,?,?,?,?)",
                    (l["item_id"], "out", 1, l["net_wt"], "sale", sid, f"Invoice {inv_no}", branch))
    for mode, amt in pays:
        execute("INSERT INTO payments(pay_date,ref_type,ref_id,party_type,party_id,mode,amount,direction,branch_id) VALUES(?,?,?,?,?,?,?,?,?)",
                (sale_date, "sale", sid, "customer", cust, mode, amt, "in", branch))
    return jsonify(ok=True, id=sid, invoice_no=inv_no, total=total, balance=balance)


@bp.route("/api/invoices/<int:sid>/cancel", methods=["POST"])
@module_required("sales")
def cancel_invoice(sid):
    if g.user["role"] not in ("Admin", "Manager"):
        return err("Only Admin or Manager can cancel an invoice", 403)
    s = query("SELECT * FROM sales WHERE id=?", (sid,), one=True)
    if not s or s["status"] != "active":
        return err("Invoice not found or already cancelled", 404)
    for si in query("SELECT item_id, net_wt FROM sale_items WHERE sale_id=? AND item_id IS NOT NULL", (sid,)):
        execute("UPDATE items SET stock_qty=stock_qty+1 WHERE id=?", (si["item_id"],))
        execute("INSERT INTO stock_movements(item_id,movement_type,qty,net_wt,ref_type,ref_id,note,branch_id) VALUES(?,?,?,?,?,?,?,?)",
                (si["item_id"], "in", 1, si["net_wt"], "sale", sid, f"Cancelled {s['invoice_no']}", s["branch_id"]))
    execute("DELETE FROM payments WHERE ref_type='sale' AND ref_id=?", (sid,))
    execute("UPDATE sales SET status='cancelled', paid=0, balance=0 WHERE id=?", (sid,))
    return jsonify(ok=True)


@bp.route("/api/item-lookup")
@module_required("sales")
def item_lookup():
    """Items for the billing screen with the live rate per gram already worked out."""
    rates = current_rates()
    q = (request.args.get("q") or "").strip()
    rows = query("""SELECT i.*, c.name AS category FROM items i JOIN categories c ON c.id=i.category_id
                    WHERE i.is_active=1 AND i.stock_qty>0 AND (i.name LIKE ? OR i.tag_no LIKE ? OR i.barcode LIKE ?)
                    ORDER BY i.name LIMIT 25""", (f"%{q}%",) * 3)
    out = []
    for r in rows:
        d = dict(r)
        d["rate"] = round(metal_rate_for(r["category"], r["purity"], rates), 2)
        out.append(d)
    return jsonify(ok=True, rows=out, rates=rates)


# ---- printable invoice page + PDFs ----
@bp.route("/invoice/<int:sid>")
@module_required("sales")
def invoice_page(sid):
    inv = load_invoice(sid)
    if not inv:
        abort(404)
    shop = {r["key"]: r["value"] for r in query("SELECT * FROM settings")}
    return render_template("invoice_view.html", shop=shop, fmt=request.args.get("format", shop.get("invoice_format", "A4")), **inv)


@bp.route("/invoice/<int:sid>/pdf")
@module_required("sales")
def invoice_pdf(sid):
    from utils.invoice_pdf import build_invoice_pdf
    inv = load_invoice(sid)
    if not inv:
        abort(404)
    shop = {r["key"]: r["value"] for r in query("SELECT * FROM settings")}
    fmt = "thermal" if request.args.get("format") == "thermal" else "a4"
    buf = build_invoice_pdf(inv, shop, fmt)
    return send_file(buf, mimetype="application/pdf", download_name=f"{inv['sale']['invoice_no']}-{fmt}.pdf",
                     as_attachment=request.args.get("download") == "1")


# ======================= RECEIPTS & SUPPLIER PAYMENTS =======================
@bp.route("/api/receipts", methods=["POST"])
@module_required("customers")
def create_receipt():
    d = request.get_json(silent=True) or {}
    cid, amt = int(d.get("customer_id") or 0), round(num(d.get("amount")), 2)
    if d.get("mode") not in MODES or amt <= 0:
        return err("Enter an amount and payment mode")
    if customer_outstanding(cid) + 0.5 < amt:
        return err(f"Amount is more than the outstanding ({inr(customer_outstanding(cid))})")
    rid = execute("INSERT INTO payments(pay_date,ref_type,party_type,party_id,mode,amount,direction,branch_id,note) VALUES(?,?,?,?,?,?,?,?,?)",
                  (d.get("date") or date.today().isoformat(), "receipt", "customer", cid, d["mode"], amt, "in",
                   g.user["branch_id"], d.get("note")))
    return jsonify(ok=True, id=rid)


@bp.route("/receipt/<int:rid>")
@module_required("customers")
def receipt_page(rid):
    r = query("""SELECT p.*, c.name customer, c.phone FROM payments p JOIN customers c ON c.id=p.party_id
                 WHERE p.id=? AND p.ref_type='receipt'""", (rid,), one=True)
    if not r:
        abort(404)
    shop = {x["key"]: x["value"] for x in query("SELECT * FROM settings")}
    return render_template("receipt_view.html", r=dict(r), shop=shop, outstanding=customer_outstanding(r["party_id"]))


@bp.route("/api/supplier-payments", methods=["POST"])
@module_required("suppliers")
def create_supplier_payment():
    d = request.get_json(silent=True) or {}
    sid, amt = int(d.get("supplier_id") or 0), round(num(d.get("amount")), 2)
    if d.get("mode") not in MODES or amt <= 0:
        return err("Enter an amount and payment mode")
    if supplier_payable(sid) + 0.5 < amt:
        return err(f"Amount is more than the payable ({inr(supplier_payable(sid))})")
    pid = execute("INSERT INTO payments(pay_date,ref_type,party_type,party_id,mode,amount,direction,branch_id,note) VALUES(?,?,?,?,?,?,?,?,?)",
                  (d.get("date") or date.today().isoformat(), "supplier_payment", "supplier", sid, d["mode"], amt, "out",
                   g.user["branch_id"], d.get("note")))
    return jsonify(ok=True, id=pid)


# ======================= PURCHASES =======================
@bp.route("/api/purchases", methods=["GET"])
@module_required("purchase")
def list_purchases():
    rows = query("""SELECT p.id, p.bill_no, p.purchase_date, s.name AS supplier, p.subtotal, p.gst_amount, p.total, p.paid, p.balance
                    FROM purchases p JOIN suppliers s ON s.id=p.supplier_id ORDER BY p.purchase_date DESC, p.id DESC LIMIT 300""")
    return jsonify(ok=True, rows=dicts(rows))


@bp.route("/api/purchases/<int:pid>")
@module_required("purchase")
def get_purchase(pid):
    p = query("SELECT p.*, s.name supplier FROM purchases p JOIN suppliers s ON s.id=p.supplier_id WHERE p.id=?", (pid,), one=True)
    if not p:
        return err("Not found", 404)
    its = dicts(query("SELECT pi.*, c.name category FROM purchase_items pi LEFT JOIN categories c ON c.id=pi.category_id WHERE purchase_id=?", (pid,)))
    return jsonify(ok=True, purchase=dict(p), items=its)


@bp.route("/api/purchases", methods=["POST"])
@module_required("purchase")
def create_purchase():
    d = request.get_json(silent=True) or {}
    sup = int(d.get("supplier_id") or 0)
    if not query("SELECT 1 FROM suppliers WHERE id=?", (sup,), one=True):
        return err("Choose a supplier")
    lines = d.get("items") or []
    if not lines:
        return err("Add at least one line")
    sub, rows = 0.0, []
    for n, l in enumerate(lines, 1):
        net, rate, qty = num(l.get("net_wt")), num(l.get("rate")), max(int(num(l.get("qty"), 1)), 1)
        if net <= 0 or rate <= 0:
            return err(f"Line {n}: weight and rate must be greater than 0")
        amount = round(net * rate + num(l.get("charges")), 2)
        sub += amount
        rows.append((l, net, rate, qty, amount))
    gst = round(sub * num(d.get("gst_pct"), 3) / 100, 2)
    total = float(round(sub + gst))
    try:
        pays = clean_payments(d.get("payments"))
    except ValueError as e:
        return err(str(e))
    paid = round(sum(a for _, a in pays), 2)
    if paid > total + 0.5:
        return err("Payments are more than the bill total")
    pdate = d.get("date") or date.today().isoformat()
    pid = execute("INSERT INTO purchases(bill_no,purchase_date,supplier_id,branch_id,subtotal,gst_amount,total,paid,balance,notes) VALUES(?,?,?,?,?,?,?,?,?,?)",
                  ((d.get("bill_no") or "").strip() or f"PB-{scalar('SELECT MAX(id) FROM purchases') + 1:04d}", pdate, sup,
                   g.user["branch_id"], round(sub, 2), gst, total, paid, max(total - paid, 0), d.get("notes")))
    for l, net, rate, qty, amount in rows:
        execute("""INSERT INTO purchase_items(purchase_id,item_id,description,category_id,purity,qty,gross_wt,net_wt,rate,charges,amount)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (pid, l.get("item_id") or None, l.get("description") or "Metal purchase", l.get("category_id") or None, l.get("purity"),
                 qty, num(l.get("gross_wt"), net), net, rate, num(l.get("charges")), amount))
        if l.get("item_id"):   # restock a catalogue item
            execute("UPDATE items SET stock_qty=stock_qty+? WHERE id=?", (qty, l["item_id"]))
            execute("INSERT INTO stock_movements(item_id,movement_type,qty,net_wt,ref_type,ref_id,note,branch_id) VALUES(?,?,?,?,?,?,?,?)",
                    (l["item_id"], "in", qty, net, "purchase", pid, "Purchase bill", g.user["branch_id"]))
    for mode, amt in pays:
        execute("INSERT INTO payments(pay_date,ref_type,ref_id,party_type,party_id,mode,amount,direction,branch_id) VALUES(?,?,?,?,?,?,?,?,?)",
                (pdate, "purchase", pid, "supplier", sup, mode, amt, "out", g.user["branch_id"]))
    return jsonify(ok=True, id=pid, total=total)


# ======================= LEDGERS =======================
def ledger(kind, pid):
    entries = []
    if kind == "customer":
        who = query("SELECT * FROM customers WHERE id=?", (pid,), one=True)
        for s in query("SELECT id, invoice_no, sale_date, total FROM sales WHERE customer_id=? AND status='active'", (pid,)):
            entries.append((s["sale_date"], 0, f"Invoice {s['invoice_no']}", s["total"], 0, f"/invoice/{s['id']}"))
        for p in query("SELECT id, pay_date, ref_type, mode, amount FROM payments WHERE party_type='customer' AND party_id=?", (pid,)):
            lab = "Paid at billing" if p["ref_type"] == "sale" else f"Receipt RCT-{p['id']:05d}"
            entries.append((p["pay_date"], 1, f"{lab} ({p['mode']})", 0, p["amount"],
                            f"/receipt/{p['id']}" if p["ref_type"] == "receipt" else None))
    else:
        who = query("SELECT * FROM suppliers WHERE id=?", (pid,), one=True)
        for s in query("SELECT id, bill_no, purchase_date, total FROM purchases WHERE supplier_id=?", (pid,)):
            entries.append((s["purchase_date"], 0, f"Bill {s['bill_no']}", s["total"], 0, None))
        for p in query("SELECT id, pay_date, ref_type, mode, amount FROM payments WHERE party_type='supplier' AND party_id=?", (pid,)):
            lab = "Paid with bill" if p["ref_type"] == "purchase" else "Payment"
            entries.append((p["pay_date"], 1, f"{lab} ({p['mode']})", 0, p["amount"], None))
    entries.sort(key=lambda e: (e[0], e[1]))
    bal, out = 0.0, []
    for dt_, _, desc, dr, cr, url in entries:
        bal += dr - cr
        out.append(dict(date=dt_, desc=desc, debit=dr, credit=cr, balance=round(bal, 2), url=url))
    return who, out, round(bal, 2)


@bp.route("/api/ledger/<kind>/<int:pid>")
def api_ledger(kind, pid):
    from utils.auth import can
    if g.user is None:
        return err("Please sign in", 401)
    if kind not in ("customer", "supplier"):
        return err("Unknown ledger", 404)
    if not can(g.user["role"], "suppliers" if kind == "supplier" else "customers"):
        return err("Not allowed", 403)
    who, rows, bal = ledger(kind, pid)
    if not who:
        return err("Not found", 404)
    return jsonify(ok=True, party=dict(who), rows=rows, balance=bal)


# ======================= ACCOUNT BOOKS =======================
def book_rows(book, frm, to):
    """Day book (everything), cash book (cash only) or bank book (UPI/card/bank transfer)."""
    cond = {"day": "1=1", "cash": "mode='Cash'", "bank": "mode<>'Cash'"}[book]
    items = []
    for p in query(f"""SELECT p.id, p.pay_date d, p.ref_type, p.mode, p.amount, p.direction, p.ref_id,
                       COALESCE(cu.name, su.name, '') party, s.invoice_no
                       FROM payments p LEFT JOIN customers cu ON p.party_type='customer' AND cu.id=p.party_id
                       LEFT JOIN suppliers su ON p.party_type='supplier' AND su.id=p.party_id
                       LEFT JOIN sales s ON p.ref_type='sale' AND s.id=p.ref_id
                       WHERE {cond.replace('mode', 'p.mode')} AND p.pay_date<=?""", (to,)):
        label = {"sale": f"Sale {p['invoice_no'] or ''}", "receipt": "Receipt", "purchase": "Purchase payment",
                 "supplier_payment": "Supplier payment"}[p["ref_type"]]
        items.append((p["d"], p["id"], f"{label} - {p['party']}", p["mode"], p["amount"] if p["direction"] == "in" else 0,
                      p["amount"] if p["direction"] == "out" else 0))
    for e in query(f"SELECT id, exp_date d, category, description, mode, amount FROM expenses WHERE {cond} AND exp_date<=?", (to,)):
        items.append((e["d"], 100000000 + e["id"], f"Expense: {e['category']} {e['description'] or ''}".strip(), e["mode"], 0, e["amount"]))
    items.sort(key=lambda x: (x[0], x[1]))
    opening = sum(i[4] - i[5] for i in items if i[0] < frm)
    rows, bal = [], opening
    for d_, _, desc, mode, rin, rout in items:
        if d_ < frm:
            continue
        bal += rin - rout
        rows.append(dict(date=d_, particulars=desc, mode=mode, receipt=rin, payment=rout, balance=round(bal, 2)))
    return round(opening, 2), rows


@bp.route("/api/accounts/<book>")
@module_required("accounts")
def api_book(book):
    if book not in ("day", "cash", "bank"):
        return err("Unknown book", 404)
    today = date.today().isoformat()
    frm = request.args.get("from") or today[:8] + "01"
    to = request.args.get("to") or today
    opening, rows = book_rows(book, frm, to)
    return jsonify(ok=True, opening=opening, rows=rows, receipts=sum(r["receipt"] for r in rows),
                   payments=sum(r["payment"] for r in rows), closing=rows[-1]["balance"] if rows else opening)


# ======================= BRANCH SUMMARY =======================
@bp.route("/api/branches/summary")
@module_required("branch")
def branch_summary():
    rates = current_rates()
    out = []
    for b in query("SELECT * FROM branches WHERE is_active=1 ORDER BY id"):
        month0 = date.today().replace(day=1).isoformat()
        sales_m = scalar("SELECT SUM(total) FROM sales WHERE branch_id=? AND status='active' AND sale_date>=?", (b["id"], month0))
        sales_all = scalar("SELECT SUM(total) FROM sales WHERE branch_id=? AND status='active'", (b["id"],))
        n_inv = scalar("SELECT COUNT(*) FROM sales WHERE branch_id=? AND status='active' AND sale_date>=?", (b["id"], month0))
        stock_qty = stock_val = stock_wt = 0
        for i in query("SELECT i.*, c.name cat FROM items i JOIN categories c ON c.id=i.category_id WHERE i.branch_id=? AND i.is_active=1", (b["id"],)):
            stock_qty += i["stock_qty"]
            stock_wt += i["stock_qty"] * i["net_wt"]
            stock_val += i["stock_qty"] * (i["net_wt"] * metal_rate_for(i["cat"], i["purity"], rates) + (i["stone_charge"] or 0))
        out.append(dict(id=b["id"], name=b["name"], city=b["city"], month_sales=sales_m, invoices=n_inv, total_sales=sales_all,
                        stock_qty=stock_qty, stock_wt=stock_wt, stock_value=stock_val))
    return jsonify(ok=True, rows=out)
