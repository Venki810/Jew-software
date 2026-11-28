"""Login (password / PIN / fingerprint), sign-up, logout."""
import re
from datetime import timedelta
from flask import Blueprint, request, session, jsonify, render_template, redirect, url_for, g, current_app
from werkzeug.security import check_password_hash, generate_password_hash
from models.db import query, execute, get_db, current_rates
from utils import auth as A

bp = Blueprint("auth", __name__)


def _start_session(user, remember):
    session.clear()
    session["uid"] = user["id"]
    session.permanent = bool(remember)
    execute("UPDATE users SET last_login=datetime('now','localtime') WHERE id=?", (user["id"],))
    get_db().commit()
    A.csrf_token()


def _fail(msg, code=401):
    return jsonify(ok=False, error=msg), code


@bp.route("/")
def index():
    return redirect(url_for("pages.dashboard") if g.user else url_for("auth.login_page"))


@bp.route("/login")
def login_page():
    if g.user:
        return redirect(url_for("pages.dashboard"))
    first_run = query("SELECT COUNT(*) c FROM users", one=True)["c"] == 0
    return render_template("login.html", fp_demo=current_app.config["FP_DEMO"], first_run=first_run)


@bp.route("/auth/login", methods=["POST"])
def do_login():
    d = request.get_json(silent=True) or {}
    uid = (d.get("user_id") or "").strip()
    key = f"{request.remote_addr}|{uid.lower()}"
    wait = A.locked(key)
    if wait:
        return _fail(f"Too many attempts. Try again in {wait} seconds.", 429)
    u = query("SELECT * FROM users WHERE user_id=?", (uid,), one=True)
    if not u or not check_password_hash(u["password_hash"], d.get("password") or ""):
        A.register_fail(key)
        return _fail("Invalid User ID or password")
    if not u["is_active"]:
        return _fail("Your account is waiting for admin approval", 403)
    A.clear_fails(key)
    _start_session(u, d.get("remember"))
    return jsonify(ok=True, redirect=url_for("pages.dashboard"))


@bp.route("/auth/pin", methods=["POST"])
def do_pin():
    d = request.get_json(silent=True) or {}
    uid = (d.get("user_id") or "").strip()
    pin = str(d.get("pin") or "")
    key = f"{request.remote_addr}|{uid.lower()}"
    wait = A.locked(key)
    if wait:
        return _fail(f"Too many attempts. Try again in {wait} seconds.", 429)
    u = query("SELECT * FROM users WHERE user_id=?", (uid,), one=True)
    if not u or not u["pin_hash"] or not re.fullmatch(r"\d{4,6}", pin) or not check_password_hash(u["pin_hash"], pin):
        A.register_fail(key)
        return _fail("Invalid User ID or PIN")
    if not u["is_active"]:
        return _fail("Your account is waiting for admin approval", 403)
    A.clear_fails(key)
    _start_session(u, d.get("remember"))
    return jsonify(ok=True, redirect=url_for("pages.dashboard"))


@bp.route("/auth/fingerprint", methods=["POST"])
def do_fingerprint():
    d = request.get_json(silent=True) or {}
    key = f"{request.remote_addr}|fp"
    wait = A.locked(key)
    if wait:
        return _fail(f"Too many attempts. Try again in {wait} seconds.", 429)
    tpl = d.get("template") or ""
    if d.get("demo") and not current_app.config["FP_DEMO"]:
        return _fail("Demo thumb code is disabled", 403)
    row = A.identify_by_fingerprint(tpl) if len(tpl) >= 4 else None
    if not row:
        A.register_fail(key)
        return _fail("Fingerprint not recognised")
    A.clear_fails(key)
    u = query("SELECT * FROM users WHERE id=?", (row["id"],), one=True)
    _start_session(u, d.get("remember"))
    return jsonify(ok=True, redirect=url_for("pages.dashboard"))


@bp.route("/auth/signup", methods=["POST"])
def signup():
    d = request.get_json(silent=True) or {}
    name = (d.get("full_name") or "").strip()
    uid = (d.get("user_id") or "").strip()
    pw = d.get("password") or ""
    pin = str(d.get("pin") or "")
    method = d.get("verify_method")
    if len(name) < 2:
        return _fail("Enter your full name", 400)
    if not re.fullmatch(r"[A-Za-z0-9_.]{3,20}", uid):
        return _fail("User ID: 3-20 letters, digits, dot or underscore", 400)
    if len(pw) < 6:
        return _fail("Password must be at least 6 characters", 400)
    if not re.fullmatch(r"\d{4,6}", pin):
        return _fail("PIN must be 4 to 6 digits", 400)
    if query("SELECT 1 FROM users WHERE user_id=?", (uid,), one=True):
        return _fail("That User ID is already taken", 409)

    total_users = query("SELECT COUNT(*) c FROM users", one=True)["c"]
    roles = {r["name"]: r["id"] for r in query("SELECT * FROM roles")}
    dob = None
    if total_users == 0:                       # very first account becomes the Admin
        role, active, msg = "Admin", 1, "Admin account created"
    elif method == "admin":
        ok = any(check_password_hash(a["password_hash"], d.get("admin_password") or "")
                 for a in query("SELECT u.password_hash FROM users u JOIN roles r ON r.id=u.role_id "
                                "WHERE r.name='Admin' AND u.is_active=1"))
        if not ok:
            return _fail("Admin password is incorrect", 403)
        role, active, msg = "Salesperson", 1, "Account created - you can sign in now"
    elif method == "dob":
        dob = (d.get("dob") or "").strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", dob):
            return _fail("Enter your date of birth", 400)
        role, active, msg = "Salesperson", 0, "Account created - an Admin must approve it before you can sign in"
    else:
        return _fail("Choose Admin Password or Date of Birth", 400)

    execute("""INSERT INTO users(user_id,full_name,password_hash,pin_hash,dob,phone,role_id,branch_id,is_active)
               VALUES(?,?,?,?,?,?,?,?,?)""",
            (uid, name, generate_password_hash(pw), generate_password_hash(pin), dob or d.get("dob"),
             d.get("phone"), roles[role], 1, active))
    get_db().commit()
    return jsonify(ok=True, message=msg, active=bool(active))


@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login_page"))


@bp.route("/api/rates")
def public_rates():
    """Public (used by the login-page ticker): latest rate + change vs previous entry."""
    out = []
    labels = {"Gold24": ("Gold 24K", "per gm"), "Gold22": ("Gold 22K", "per gm"),
              "Silver": ("Silver", "per 1 Kg"), "Platinum": ("Platinum", "per gm")}
    for m, (label, unit) in labels.items():
        rows = query("SELECT rate, created_at FROM metal_rates WHERE metal=? ORDER BY id DESC LIMIT 2", (m,))
        if not rows:
            continue
        cur = rows[0]["rate"]
        prev = rows[1]["rate"] if len(rows) > 1 else cur
        out.append({"metal": m, "label": label, "unit": unit, "rate": cur, "prev": prev,
                    "change_pct": round((cur - prev) / prev * 100, 2) if prev else 0,
                    "updated": rows[0]["created_at"]})
    return jsonify(out)
