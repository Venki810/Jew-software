"""Generic JSON CRUD for the master-data pages (customers, suppliers, items, branches, employees, expenses).
One config dict drives both the API and the generic crud.html page."""
import re
import sqlite3
from datetime import date
from flask import Blueprint, jsonify, request, g
from werkzeug.security import generate_password_hash
from models.db import query, execute, scalar, dicts, get_db
from utils.auth import module_required

bp = Blueprint("crud", __name__, url_prefix="/api/crud")

F = lambda name, label, type="text", **kw: dict(name=name, label=label, type=type, **kw)

CRUD = {
    "customers": dict(
        table="customers", module="customers", title="Customers", icon="people", soft=True,
        list_sql="""SELECT c.*, COALESCE((SELECT SUM(balance) FROM sales WHERE customer_id=c.id AND status='active'),0)
                    - COALESCE((SELECT SUM(amount) FROM payments WHERE ref_type='receipt' AND party_id=c.id),0) AS outstanding
                    FROM customers c WHERE c.is_active=1 AND c.id<>1""",
        search=["c.name", "c.phone", "c.city", "c.email"], order="c.name",
        columns=[("name", "Name"), ("phone", "Phone"), ("city", "City"), ("gstin", "GSTIN"), ("outstanding", "Outstanding", "inr")],
        fields=[F("name", "Full name", required=True), F("phone", "Phone"), F("email", "Email", "email"), F("city", "City"),
                F("address", "Address"), F("gstin", "GSTIN"), F("pan", "PAN"), F("dob", "Date of birth", "date")],
        row_link="/customers/{id}"),
    "suppliers": dict(
        table="suppliers", module="suppliers", title="Suppliers", icon="truck", soft=True,
        list_sql="""SELECT s.*, COALESCE((SELECT SUM(balance) FROM purchases WHERE supplier_id=s.id),0)
                    - COALESCE((SELECT SUM(amount) FROM payments WHERE ref_type='supplier_payment' AND party_id=s.id),0) AS payable
                    FROM suppliers s WHERE s.is_active=1""",
        search=["s.name", "s.phone", "s.city", "s.contact_person"], order="s.name",
        columns=[("name", "Supplier"), ("contact_person", "Contact"), ("phone", "Phone"), ("city", "City"), ("gstin", "GSTIN"), ("payable", "Payable", "inr")],
        fields=[F("name", "Supplier name", required=True), F("contact_person", "Contact person"), F("phone", "Phone"),
                F("email", "Email", "email"), F("city", "City"), F("address", "Address"), F("gstin", "GSTIN")],
        row_link="/suppliers/{id}"),
    "items": dict(
        table="items", module="inventory", title="Inventory / Jewellery Items", icon="gem", soft=True,
        list_sql="""SELECT i.*, c.name AS category, b.name AS branch, i.net_wt*i.stock_qty AS total_net,
                    CASE WHEN i.stock_qty<=MAX(1,i.low_stock_threshold/2) AND i.stock_qty<=i.low_stock_threshold THEN 'Critical'
                         WHEN i.stock_qty<=i.low_stock_threshold THEN 'Low' ELSE 'OK' END AS stock_status
                    FROM items i JOIN categories c ON c.id=i.category_id LEFT JOIN branches b ON b.id=i.branch_id
                    WHERE i.is_active=1""",
        search=["i.name", "i.tag_no", "i.huid", "i.barcode"], order="i.name",
        filters={"category": "c.name", "low": None},
        columns=[("tag_no", "Tag"), ("name", "Item"), ("category", "Category"), ("purity", "Purity"), ("huid", "HUID"),
                 ("gross_wt", "Gross wt", "wt"), ("net_wt", "Net wt", "wt"), ("stock_qty", "Qty"), ("stock_status", "Stock", "badge"), ("branch", "Branch")],
        fields=[F("name", "Item name", required=True), F("category_id", "Category", "select", options="categories", required=True),
                F("purity", "Purity (22K / 18K / 925 / PT950)"), F("tag_no", "Tag no (blank = auto)"), F("huid", "HUID"),
                F("gross_wt", "Gross wt (g)", "number", step="0.001"), F("net_wt", "Net wt (g)", "number", step="0.001"),
                F("stone_wt", "Stone wt (g)", "number", step="0.001"), F("stone_charge", "Stone charge ₹", "number", step="0.01"),
                F("making_type", "Making type", "select", options=[["%", "% of metal value"], ["gm", "₹ per gram"]]),
                F("making_value", "Making charge", "number", step="0.01"), F("wastage_pct", "Wastage %", "number", step="0.01"),
                F("stock_qty", "Stock qty", "number", step="1"), F("low_stock_threshold", "Low-stock alert at qty", "number", step="1"),
                F("branch_id", "Branch", "select", options="branches")],
        extra=["tag", "stock"]),
    "branches": dict(
        table="branches", module="branch", title="Branches", icon="shop", soft=True,
        list_sql="SELECT * FROM branches WHERE is_active=1", search=["name", "city"], order="name",
        columns=[("name", "Branch"), ("city", "City"), ("address", "Address"), ("phone", "Phone")],
        fields=[F("name", "Branch name", required=True), F("address", "Address"), F("city", "City"), F("phone", "Phone")]),
    "expenses": dict(
        table="expenses", module="accounts", title="Expenses", icon="receipt", soft=False,
        list_sql="SELECT e.*, b.name AS branch FROM expenses e LEFT JOIN branches b ON b.id=e.branch_id WHERE 1=1",
        search=["e.category", "e.description"], order="e.exp_date DESC, e.id DESC",
        columns=[("exp_date", "Date"), ("category", "Category"), ("description", "Description"), ("mode", "Mode"), ("amount", "Amount", "inr"), ("branch", "Branch")],
        fields=[F("exp_date", "Date", "date", required=True, default="today"), F("category", "Category", required=True),
                F("description", "Description"), F("amount", "Amount ₹", "number", required=True, step="0.01"),
                F("mode", "Paid via", "select", options=[["Cash", "Cash"], ["UPI/QR", "UPI/QR"], ["Card", "Card"], ["Bank Transfer", "Bank Transfer"]]),
                F("branch_id", "Branch", "select", options="branches")]),
    "employees": dict(
        table="users", module="employees", title="Employees", icon="person-badge", soft=False,
        list_sql="""SELECT u.id,u.user_id,u.full_name,u.phone,u.email,u.role_id,u.branch_id,u.is_active,u.last_login,
                    r.name AS role, b.name AS branch, CASE WHEN u.fingerprint_hash IS NULL THEN 'No' ELSE 'Yes' END AS fingerprint
                    FROM users u JOIN roles r ON r.id=u.role_id LEFT JOIN branches b ON b.id=u.branch_id WHERE 1=1""",
        search=["u.full_name", "u.user_id", "u.phone"], order="u.full_name",
        columns=[("user_id", "User ID"), ("full_name", "Name"), ("role", "Role"), ("branch", "Branch"), ("phone", "Phone"),
                 ("fingerprint", "Fingerprint"), ("is_active", "Status", "active"), ("last_login", "Last login")],
        fields=[F("full_name", "Full name", required=True), F("user_id", "User ID (login)", required=True),
                F("role_id", "Role", "select", options="roles", required=True), F("branch_id", "Branch", "select", options="branches"),
                F("phone", "Phone"), F("email", "Email", "email"),
                F("password", "Password (leave blank to keep)", "password"), F("pin", "PIN 4-6 digits (leave blank to keep)", "password"),
                F("is_active", "Active", "select", options=[["1", "Active"], ["0", "Disabled / pending approval"]])],
        extra=["clear_fp"]),
}


def option_lists():
    return {"categories": [[r["id"], r["name"]] for r in query("SELECT id,name FROM categories ORDER BY id")],
            "branches": [[r["id"], r["name"]] for r in query("SELECT id,name FROM branches WHERE is_active=1 ORDER BY id")],
            "roles": [[r["id"], r["name"]] for r in query("SELECT id,name FROM roles ORDER BY id")]}


def get_cfg(name):
    cfg = CRUD.get(name)
    if not cfg:
        return None
    return cfg


def guard(name):
    cfg = get_cfg(name)
    if not cfg:
        return None, (jsonify(ok=False, error="Unknown resource"), 404)
    from utils.auth import can
    if g.user is None:
        return None, (jsonify(ok=False, error="Please sign in"), 401)
    role = g.user["role"]
    if not can(role, cfg["module"]):
        return None, (jsonify(ok=False, error="Your role cannot access this section"), 403)
    from utils.auth import READ_ONLY
    if request.method != "GET" and (role, cfg["module"]) in READ_ONLY:
        return None, (jsonify(ok=False, error="View-only access for your role"), 403)
    return cfg, None


@bp.route("/<name>", methods=["GET"])
def list_rows(name):
    cfg, err = guard(name)
    if err:
        return err
    sql, args = cfg["list_sql"], []
    q = (request.args.get("q") or "").strip()
    if q:
        sql += " AND (" + " OR ".join(f"{c} LIKE ?" for c in cfg["search"]) + ")"
        args += [f"%{q}%"] * len(cfg["search"])
    cat = request.args.get("category")
    if cat and cfg.get("filters", {}).get("category"):
        sql += f" AND {cfg['filters']['category']}=?"
        args.append(cat)
    if request.args.get("low") == "1" and name == "items":
        sql += " AND i.stock_qty<=i.low_stock_threshold"
    if name in ("expenses",):
        if request.args.get("from"):
            sql += " AND e.exp_date>=?"; args.append(request.args["from"])
        if request.args.get("to"):
            sql += " AND e.exp_date<=?"; args.append(request.args["to"])
    sql += f" ORDER BY {cfg['order']} LIMIT 1000"
    return jsonify(ok=True, rows=dicts(query(sql, args)))


def _coerce(field, val):
    t = field["type"]
    if val in (None, ""):
        return None
    if t == "number":
        try:
            return float(val) if field.get("step") != "1" else int(float(val))
        except ValueError:
            raise ValueError(f"{field['label']} must be a number")
    if field["name"] in ("category_id", "branch_id", "role_id", "is_active"):
        return int(val)
    return str(val).strip()


def _auto_tag(category_id):
    cat = scalar("SELECT name FROM categories WHERE id=?", (category_id,), "") or "Gold"
    prefix = {"Gold": "GD", "Silver": "SL", "Diamond": "DM", "Platinum": "PT"}.get(cat, "IT")
    n = scalar("SELECT COUNT(*) FROM items WHERE tag_no LIKE ?", (prefix + "-%",)) + 1
    while query("SELECT 1 FROM items WHERE tag_no=?", (f"{prefix}-{n:03d}",), one=True):
        n += 1
    return f"{prefix}-{n:03d}"


def _clean(cfg, data, creating):
    vals = {}
    for f in cfg["fields"]:
        if f["name"] in ("password", "pin"):
            continue
        if f["name"] in data or creating:
            v = _coerce(f, data.get(f["name"]))
            if v is None and f.get("required"):
                raise ValueError(f"{f['label']} is required")
            if v is None and f["type"] == "number":
                v = 0
            if v is None and f.get("default") == "today":
                v = date.today().isoformat()
            if f["name"] in data or v is not None:
                vals[f["name"]] = v
    return vals


@bp.route("/<name>", methods=["POST"])
def create_row(name):
    cfg, err = guard(name)
    if err:
        return err
    data = request.get_json(silent=True) or {}
    try:
        vals = _clean(cfg, data, True)
        if name == "employees":
            pw, pin = str(data.get("password") or ""), str(data.get("pin") or "")
            if len(pw) < 6:
                raise ValueError("Password must be at least 6 characters")
            if pin and not re.fullmatch(r"\d{4,6}", pin):
                raise ValueError("PIN must be 4 to 6 digits")
            vals["password_hash"] = generate_password_hash(pw)
            vals["pin_hash"] = generate_password_hash(pin) if pin else None
            vals.setdefault("is_active", 1)
        if name == "items":
            if not vals.get("tag_no"):
                vals["tag_no"] = _auto_tag(vals["category_id"])
            if not vals.get("barcode"):
                vals["barcode"] = vals["tag_no"]
        cols = ",".join(vals)
        rid = execute(f"INSERT INTO {cfg['table']}({cols}) VALUES({','.join('?' * len(vals))})", list(vals.values()))
        if name == "items" and (vals.get("stock_qty") or 0) > 0:
            execute("INSERT INTO stock_movements(item_id,movement_type,qty,net_wt,ref_type,note,branch_id) VALUES(?,?,?,?,?,?,?)",
                    (rid, "in", vals["stock_qty"], vals["stock_qty"] * (vals.get("net_wt") or 0), "opening", "Opening stock", vals.get("branch_id")))
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 400
    except sqlite3.IntegrityError as e:
        return jsonify(ok=False, error="Duplicate or invalid value: " + str(e)), 409
    return jsonify(ok=True, id=rid)


@bp.route("/<name>/<int:rid>", methods=["PUT"])
def update_row(name, rid):
    cfg, err = guard(name)
    if err:
        return err
    data = request.get_json(silent=True) or {}
    try:
        vals = _clean(cfg, data, False)
        if name == "employees":
            if data.get("password"):
                if len(str(data["password"])) < 6:
                    raise ValueError("Password must be at least 6 characters")
                vals["password_hash"] = generate_password_hash(str(data["password"]))
            if data.get("pin"):
                if not re.fullmatch(r"\d{4,6}", str(data["pin"])):
                    raise ValueError("PIN must be 4 to 6 digits")
                vals["pin_hash"] = generate_password_hash(str(data["pin"]))
            if rid == g.user["id"] and str(vals.get("is_active", 1)) == "0":
                raise ValueError("You cannot disable your own account")
        if name == "items" and "tag_no" in vals and not vals["tag_no"]:
            vals.pop("tag_no")
        if not vals:
            raise ValueError("Nothing to update")
        sets = ",".join(f"{k}=?" for k in vals)
        execute(f"UPDATE {cfg['table']} SET {sets} WHERE id=?", list(vals.values()) + [rid])
    except ValueError as e:
        return jsonify(ok=False, error=str(e)), 400
    except sqlite3.IntegrityError as e:
        return jsonify(ok=False, error="Duplicate or invalid value: " + str(e)), 409
    return jsonify(ok=True)


@bp.route("/<name>/<int:rid>", methods=["DELETE"])
def delete_row(name, rid):
    cfg, err = guard(name)
    if err:
        return err
    if name == "employees":
        if rid == g.user["id"]:
            return jsonify(ok=False, error="You cannot delete your own account"), 400
    if name == "customers" and rid == 1:
        return jsonify(ok=False, error="The walk-in customer is built in"), 400
    try:
        execute(f"DELETE FROM {cfg['table']} WHERE id=?", (rid,))
        return jsonify(ok=True)
    except sqlite3.IntegrityError:
        get_db().rollback()
        if cfg.get("soft"):
            execute(f"UPDATE {cfg['table']} SET is_active=0 WHERE id=?", (rid,))
            return jsonify(ok=True, message="Record is used in bills, so it was archived instead of deleted")
        if name == "employees":
            execute("UPDATE users SET is_active=0 WHERE id=?", (rid,))
            return jsonify(ok=True, message="Employee has bills on record, so the account was disabled instead")
        return jsonify(ok=False, error="Record is in use and cannot be deleted"), 409


# ---- extra inventory / employee actions ----
@bp.route("/items/<int:rid>/stock", methods=["POST"])
@module_required("inventory")
def adjust_stock(rid):
    d = request.get_json(silent=True) or {}
    typ = d.get("type")
    try:
        qty = int(d.get("qty"))
    except (TypeError, ValueError):
        return jsonify(ok=False, error="Enter a whole-number quantity"), 400
    it = query("SELECT * FROM items WHERE id=?", (rid,), one=True)
    if not it or qty <= 0 or typ not in ("in", "out"):
        return jsonify(ok=False, error="Invalid stock entry"), 400
    if typ == "out" and qty > it["stock_qty"]:
        return jsonify(ok=False, error=f"Only {it['stock_qty']} in stock"), 400
    delta = qty if typ == "in" else -qty
    execute("UPDATE items SET stock_qty=stock_qty+? WHERE id=?", (delta, rid))
    execute("INSERT INTO stock_movements(item_id,movement_type,qty,net_wt,ref_type,note,branch_id) VALUES(?,?,?,?,?,?,?)",
            (rid, typ, qty, qty * it["net_wt"], "adjustment", d.get("note") or "Manual stock entry", it["branch_id"]))
    return jsonify(ok=True, stock_qty=it["stock_qty"] + delta)


@bp.route("/employees/<int:rid>/clear-fingerprint", methods=["POST"])
@module_required("employees")
def clear_fp(rid):
    execute("UPDATE users SET fingerprint_hash=NULL WHERE id=?", (rid,))
    return jsonify(ok=True)


@bp.route("/stock-movements")
@module_required("inventory")
def stock_movements():
    rows = query("""SELECT m.move_date, i.tag_no, i.name, m.movement_type, m.qty, m.net_wt, m.ref_type, m.note, b.name AS branch
                    FROM stock_movements m JOIN items i ON i.id=m.item_id LEFT JOIN branches b ON b.id=m.branch_id
                    ORDER BY m.id DESC LIMIT 300""")
    return jsonify(ok=True, rows=dicts(rows))
