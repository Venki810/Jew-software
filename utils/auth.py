"""Session auth helpers: role-based access, CSRF, login lock-out, fingerprint matching."""
import hashlib
import secrets
import time
from functools import wraps
from flask import session, redirect, url_for, request, jsonify, g, current_app
from models.db import query

# module -> which roles can open it.  Admin can do everything.
PERMS = {
    "Admin": {"*"},
    "Manager": {"dashboard", "sales", "purchase", "inventory", "customers", "suppliers", "accounts", "gst", "branch", "reports"},
    "Salesperson": {"dashboard", "sales", "inventory", "customers"},
    "Accountant": {"dashboard", "accounts", "gst", "reports", "purchase", "suppliers", "sales"},
}
# view-only combinations (GET allowed, changes refused)
READ_ONLY = {("Salesperson", "inventory"), ("Accountant", "sales")}


def can(role, module):
    p = PERMS.get(role, set())
    return "*" in p or module in p


def load_user():
    uid = session.get("uid")
    g.user = None
    if uid:
        g.user = query("""SELECT u.*, r.name AS role, b.name AS branch FROM users u
                          JOIN roles r ON r.id=u.role_id LEFT JOIN branches b ON b.id=u.branch_id
                          WHERE u.id=? AND u.is_active=1""", (uid,), one=True)
        if g.user is None:
            session.clear()


def _deny(status, msg):
    if request.path.startswith("/api/") or request.is_json:
        return jsonify(ok=False, error=msg), status
    if status == 401:
        return redirect(url_for("auth.login_page"))
    return msg, status


def module_required(module):
    """Decorator: user must be logged in and their role must be allowed to use `module`."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if g.get("user") is None:
                return _deny(401, "Please sign in")
            role = g.user["role"]
            if not can(role, module):
                return _deny(403, "Your role cannot access this section")
            if request.method not in ("GET", "HEAD") and (role, module) in READ_ONLY:
                return _deny(403, "View-only access for your role")
            return fn(*a, **kw)
        return wrapper
    return deco


def admin_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if g.get("user") is None:
            return _deny(401, "Please sign in")
        if g.user["role"] != "Admin":
            return _deny(403, "Admin only")
        return fn(*a, **kw)
    return wrapper


# ---------------- CSRF ----------------
def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


def check_csrf():
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token")
        if not sent or sent != session.get("csrf"):
            return jsonify(ok=False, error="Session expired - refresh the page"), 400


# ---------------- login lock-out (in memory) ----------------
_fails = {}


def locked(key):
    f = _fails.get(key)
    if f and f[0] >= current_app.config["MAX_FAILED_LOGINS"]:
        remaining = f[1] + current_app.config["LOCKOUT_SECONDS"] - time.time()
        if remaining > 0:
            return int(remaining)
        _fails.pop(key, None)
    return 0


def register_fail(key):
    n, _ = _fails.get(key, (0, 0))
    _fails[key] = (n + 1, time.time())


def clear_fails(key):
    _fails.pop(key, None)


# ---------------- fingerprint ----------------
def template_digest(template: str) -> str:
    return hashlib.sha256((template or "").encode()).hexdigest()


def identify_by_fingerprint(template: str):
    """Return the active user whose enrolled template matches, else None.

    PRODUCTION NOTE: a real USB scanner (Mantra/Morpho/etc.) produces a slightly different
    template on every scan, so byte-equality is NOT enough. Replace the body of this function
    with a call to your vendor's matching SDK (compare `template` against each stored
    template with the SDK's match score and a threshold). The rest of the app stays the same.
    """
    digest = template_digest(template)
    return query("SELECT id FROM users WHERE fingerprint_hash=? AND is_active=1", (digest,), one=True)
