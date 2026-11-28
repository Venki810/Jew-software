"""Settings, live rates, backup/restore, profile, global search and notifications."""
import os
import re
import shutil
import sqlite3
import tempfile
from datetime import datetime, date
from flask import Blueprint, jsonify, request, g, send_file, current_app
from werkzeug.security import check_password_hash, generate_password_hash
from models.db import query, execute, scalar, dicts, get_db, get_setting, set_setting, current_rates
from utils.auth import admin_required, module_required, template_digest

bp = Blueprint("admin", __name__)
SETTING_KEYS = ["shop_name", "shop_address", "shop_phone", "shop_email", "gstin", "state", "state_code",
                "invoice_prefix", "invoice_format", "gst_metal", "gst_making", "terms", "bank_details"]


def err(msg, code=400):
    return jsonify(ok=False, error=msg), code


# ---------------- settings ----------------
@bp.route("/api/settings", methods=["GET"])
def get_settings():
    if g.user is None:
        return err("Please sign in", 401)
    return jsonify(ok=True, settings={k: get_setting(k) for k in SETTING_KEYS})


@bp.route("/api/settings", methods=["POST"])
@admin_required
def save_settings():
    d = request.get_json(silent=True) or {}
    for k in ("gst_metal", "gst_making"):
        if k in d:
            try:
                v = float(d[k])
                assert 0 <= v <= 40
            except Exception:
                return err("GST rates must be between 0 and 40")
    if d.get("invoice_format") not in (None, "A4", "thermal"):
        return err("Invoice format must be A4 or thermal")
    for k in SETTING_KEYS:
        if k in d:
            set_setting(k, str(d[k]).strip())
    return jsonify(ok=True)


@bp.route("/api/rates/history")
@module_required("dashboard")
def rate_history():
    rows = query("""SELECT metal, rate, rate_date, created_at FROM metal_rates ORDER BY id DESC LIMIT 40""")
    return jsonify(ok=True, rows=dicts(rows))


@bp.route("/api/rates", methods=["POST"])
@admin_required
def save_rates():
    """Rates are editable from Settings and stored in the database (each change keeps history)."""
    d = request.get_json(silent=True) or {}
    cur = current_rates()
    changed = 0
    for key, metal in (("gold24", "Gold24"), ("gold22", "Gold22"), ("silver", "Silver"), ("platinum", "Platinum")):
        if d.get(key) in (None, ""):
            continue
        try:
            v = float(d[key])
            assert v > 0
        except Exception:
            return err(f"Invalid {metal} rate")
        if abs(v - cur[metal]) > 1e-9:
            execute("INSERT INTO metal_rates(metal,rate,rate_date,updated_by) VALUES(?,?,?,?)",
                    (metal, v, date.today().isoformat(), g.user["id"]))
            changed += 1
    return jsonify(ok=True, changed=changed)


# ---------------- profile (PIN / password / fingerprint) ----------------
@bp.route("/api/profile/pin", methods=["POST"])
def change_pin():
    if g.user is None:
        return err("Please sign in", 401)
    d = request.get_json(silent=True) or {}
    if not check_password_hash(g.user["password_hash"], d.get("password") or ""):
        return err("Current password is wrong", 403)
    if not re.fullmatch(r"\d{4,6}", str(d.get("pin") or "")):
        return err("PIN must be 4 to 6 digits")
    execute("UPDATE users SET pin_hash=? WHERE id=?", (generate_password_hash(str(d["pin"])), g.user["id"]))
    return jsonify(ok=True)


@bp.route("/api/profile/password", methods=["POST"])
def change_password():
    if g.user is None:
        return err("Please sign in", 401)
    d = request.get_json(silent=True) or {}
    if not check_password_hash(g.user["password_hash"], d.get("password") or ""):
        return err("Current password is wrong", 403)
    if len(d.get("new_password") or "") < 6:
        return err("New password must be at least 6 characters")
    execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(d["new_password"]), g.user["id"]))
    return jsonify(ok=True)


@bp.route("/api/profile/fingerprint", methods=["POST"])
def enroll_fingerprint():
    if g.user is None:
        return err("Please sign in", 401)
    d = request.get_json(silent=True) or {}
    if not check_password_hash(g.user["password_hash"], d.get("password") or ""):
        return err("Password is wrong", 403)
    tpl = d.get("template") or ""
    if len(tpl) < 4:
        return err("No fingerprint captured")
    if d.get("demo") and not current_app.config["FP_DEMO"]:
        return err("Demo thumb code is disabled", 403)
    digest = template_digest(tpl)
    other = query("SELECT 1 FROM users WHERE fingerprint_hash=? AND id<>?", (digest, g.user["id"]), one=True)
    if other:
        return err("That fingerprint is already enrolled for another user", 409)
    execute("UPDATE users SET fingerprint_hash=? WHERE id=?", (digest, g.user["id"]))
    return jsonify(ok=True)


# ---------------- global search & notifications ----------------
@bp.route("/api/search")
def search():
    if g.user is None:
        return err("Please sign in", 401)
    from utils.auth import can
    q = (request.args.get("q") or "").strip()
    if len(q) < 2:
        return jsonify(ok=True, results=[])
    like, res, role = f"%{q}%", [], g.user["role"]
    if can(role, "customers"):
        for r in query("SELECT id,name,phone FROM customers WHERE is_active=1 AND id<>1 AND (name LIKE ? OR phone LIKE ?) LIMIT 4", (like, like)):
            res.append(dict(kind="Customer", label=r["name"], sub=r["phone"], url=f"/customers/{r['id']}", icon="person"))
    if can(role, "inventory"):
        for r in query("SELECT id,name,tag_no FROM items WHERE is_active=1 AND (name LIKE ? OR tag_no LIKE ? OR huid LIKE ?) LIMIT 4", (like,) * 3):
            res.append(dict(kind="Item", label=r["name"], sub=r["tag_no"], url=f"/inventory?q={r['tag_no']}", icon="gem"))
    if can(role, "sales"):
        for r in query("SELECT s.id, s.invoice_no, c.name FROM sales s JOIN customers c ON c.id=s.customer_id WHERE s.invoice_no LIKE ? LIMIT 4", (like,)):
            res.append(dict(kind="Invoice", label=r["invoice_no"], sub=r["name"], url=f"/invoice/{r['id']}", icon="receipt"))
    return jsonify(ok=True, results=res)


@bp.route("/api/notifications")
def notifications():
    if g.user is None:
        return err("Please sign in", 401)
    from utils.auth import can
    items = []
    role = g.user["role"]
    if can(role, "inventory"):
        crit = query("SELECT name, stock_qty FROM items WHERE is_active=1 AND stock_qty<=MAX(1,low_stock_threshold/2) AND stock_qty<=low_stock_threshold")
        low = scalar("SELECT COUNT(*) FROM items WHERE is_active=1 AND stock_qty<=low_stock_threshold")
        if low:
            items.append(dict(icon="exclamation-triangle", color="danger", text=f"{low} items low on stock ({len(crit)} critical)", url="/inventory?low=1"))
    if role == "Admin":
        pend = scalar("SELECT COUNT(*) FROM users WHERE is_active=0")
        if pend:
            items.append(dict(icon="person-plus", color="primary", text=f"{pend} new account(s) waiting for approval", url="/employees"))
    if can(role, "customers"):
        due = scalar("SELECT COUNT(*) FROM sales WHERE status='active' AND balance>0 AND sale_date<=date('now','-30 day','localtime')")
        if due:
            items.append(dict(icon="hourglass-split", color="warning", text=f"{due} invoices with balance older than 30 days", url="/sales?due=1"))
    return jsonify(ok=True, count=len(items), items=items)


# ---------------- backup / restore ----------------
def backup_dir():
    os.makedirs(current_app.config["BACKUP_DIR"], exist_ok=True)
    return current_app.config["BACKUP_DIR"]


def make_backup(prefix="jbsm_backup"):
    """Consistent copy of the live DB using SQLite's online backup API."""
    name = f"{prefix}_{datetime.now():%Y%m%d_%H%M%S}.db"
    dst_path = os.path.join(backup_dir(), name)
    src = sqlite3.connect(current_app.config["DATABASE"])
    dst = sqlite3.connect(dst_path)
    with dst:
        src.backup(dst)
    src.close(); dst.close()
    return name


@bp.route("/api/backup/list")
@admin_required
def backup_list():
    files = []
    for f in sorted(os.listdir(backup_dir()), reverse=True):
        if f.endswith(".db"):
            st = os.stat(os.path.join(backup_dir(), f))
            files.append(dict(name=f, size=st.st_size, created=datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")))
    return jsonify(ok=True, files=files)


@bp.route("/api/backup/create", methods=["POST"])
@admin_required
def backup_create():
    return jsonify(ok=True, name=make_backup())


@bp.route("/backup/download/<name>")
@admin_required
def backup_download(name):
    if not re.fullmatch(r"[\w.\-]+\.db", name) or not os.path.exists(os.path.join(backup_dir(), name)):
        return err("Backup not found", 404)
    return send_file(os.path.join(backup_dir(), name), as_attachment=True, download_name=name)


def _restore_from(path):
    # validate: must be a SQLite DB with our core tables
    try:
        con = sqlite3.connect(path)
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        ok = {"users", "sales", "items", "settings"} <= tables and con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        con.close()
    except sqlite3.DatabaseError:
        ok = False
    if not ok:
        return False
    make_backup("before_restore")                    # safety copy of what we're replacing
    src = sqlite3.connect(path)
    dst = sqlite3.connect(current_app.config["DATABASE"])
    with dst:
        src.backup(dst)
    src.close(); dst.close()
    return True


@bp.route("/api/backup/restore", methods=["POST"])
@admin_required
def backup_restore():
    get_db().commit()
    if request.files.get("file"):
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
        request.files["file"].save(tmp.name)
        tmp.close()
        try:
            ok = _restore_from(tmp.name)
        finally:
            os.unlink(tmp.name)
    else:
        name = (request.get_json(silent=True) or {}).get("name", "")
        if not re.fullmatch(r"[\w.\-]+\.db", name) or not os.path.exists(os.path.join(backup_dir(), name)):
            return err("Backup not found", 404)
        ok = _restore_from(os.path.join(backup_dir(), name))
    if not ok:
        return err("That file is not a valid JBSM database backup")
    return jsonify(ok=True, message="Database restored. Please sign in again.")
