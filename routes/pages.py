"""HTML pages (server-rendered shells; data comes from the JSON APIs via fetch())."""
from datetime import date
from flask import Blueprint, render_template, g, request, redirect, url_for, abort, current_app
from models.db import query, scalar, get_setting
from utils.auth import module_required, can, PERMS, READ_ONLY
from routes.crud import CRUD, option_lists

bp = Blueprint("pages", __name__)

# (label, icon, module, href | children[(label, href)])
NAV = [
    ("Dashboard", "speedometer2", "dashboard", "/dashboard"),
    ("Sales", "receipt-cutoff", "sales", [("New Invoice", "/sales/new"), ("All Invoices", "/sales"), ("Pending Balances", "/sales?due=1")]),
    ("Purchase", "cart-plus", "purchase", [("New Purchase", "/purchase?new=1"), ("Purchase Bills", "/purchase")]),
    ("Inventory", "box-seam", "inventory", [("Stock Items", "/inventory"), ("Low Stock", "/inventory?low=1"), ("Stock Movements", "/stock-movements")]),
    ("Customers", "people", "customers", "/customers"),
    ("Suppliers", "truck", "suppliers", "/suppliers"),
    ("Jewellery", "gem", "inventory", [("Gold", "/inventory?category=Gold"), ("Diamond", "/inventory?category=Diamond"),
                                       ("Silver", "/inventory?category=Silver"), ("Platinum", "/inventory?category=Platinum")]),
    ("Accounts", "journal-richtext", "accounts", [("Day Book", "/accounts/daybook"), ("Cash Book", "/accounts/cashbook"),
                                                  ("Bank Book", "/accounts/bankbook"), ("Expenses", "/expenses")]),
    ("GST Reports", "percent", "gst", [("GSTR-1", "/gst/gstr1"), ("GSTR-3B", "/gst/gstr3b"), ("HSN Summary", "/gst/hsn")]),
    ("Branch", "shop", "branch", "/branches"),
    ("Employees", "person-badge", "employees", "/employees"),
    ("Reports", "bar-chart-line", "reports", [("Sales", "/reports/sales"), ("Profit", "/reports/profit"), ("Stock", "/reports/stock"),
                                              ("Collection", "/reports/collection"), ("Outstanding", "/reports/outstanding")]),
    ("Settings", "gear", "settings", "/settings"),
    ("Backup", "cloud-arrow-up", "backup", "/backup"),
]


@bp.app_context_processor
def inject():
    if g.get("user") is None:
        return {}
    role = g.user["role"]
    nav = []
    for label, icon, module, target in NAV:
        ok = role == "Admin" if module in ("settings", "backup", "employees") else can(role, module)
        if ok:
            nav.append(dict(label=label, icon=icon, target=target, key=label.lower().replace(" ", "")))
    return dict(nav=nav, me=g.user, today=date.today().isoformat(), shop_name=get_setting("shop_name", "JBSM"), fp_demo=current_app.config["FP_DEMO"])


def page(template, module, **ctx):
    return render_template(template, **ctx)


@bp.route("/dashboard")
@module_required("dashboard")
def dashboard():
    return render_template("dashboard.html", active="dashboard")


# ---------- sales ----------
@bp.route("/sales")
@module_required("sales")
def sales_list():
    return render_template("sales.html", active="sales")


@bp.route("/sales/new")
@module_required("sales")
def sales_new():
    if (g.user["role"], "sales") in READ_ONLY:
        abort(403)
    customers = query("SELECT id,name,phone FROM customers WHERE is_active=1 ORDER BY (id=1) DESC, name")
    return render_template("invoice_new.html", active="sales", customers=customers, branches=query("SELECT id,name FROM branches WHERE is_active=1"),
                           categories=query("SELECT id,name FROM categories"), gm=get_setting("gst_metal", "3"), gk=get_setting("gst_making", "5"))


# ---------- purchase ----------
@bp.route("/purchase")
@module_required("purchase")
def purchase():
    return render_template("purchase.html", active="purchase", suppliers=query("SELECT id,name FROM suppliers WHERE is_active=1 ORDER BY name"),
                           categories=query("SELECT id,name FROM categories"),
                           items=[dict(r) for r in query("SELECT id,name,tag_no,category_id,purity FROM items WHERE is_active=1 ORDER BY name")])


# ---------- generic CRUD pages ----------
def crud_page(name, active, **extra):
    cfg = CRUD[name]
    public = {k: v for k, v in cfg.items() if k != "list_sql"}
    can_edit = (g.user["role"], cfg["module"]) not in READ_ONLY
    return render_template("crud.html", name=name, cfg=public, options=option_lists(), can_edit=can_edit, active=active,
                           perms={r: sorted(p) for r, p in PERMS.items()}, **extra)


@bp.route("/inventory")
@module_required("inventory")
def inventory():
    return crud_page("items", "inventory")


@bp.route("/customers")
@module_required("customers")
def customers():
    return crud_page("customers", "customers")


@bp.route("/suppliers")
@module_required("suppliers")
def suppliers():
    return crud_page("suppliers", "suppliers")


@bp.route("/branches")
@module_required("branch")
def branches():
    return crud_page("branches", "branch")


@bp.route("/expenses")
@module_required("accounts")
def expenses():
    return crud_page("expenses", "accounts")


@bp.route("/employees")
@module_required("employees")
def employees():
    return crud_page("employees", "employees")


@bp.route("/stock-movements")
@module_required("inventory")
def stock_movements_page():
    return render_template("stock_movements.html", active="inventory")


# ---------- party ledgers ----------
@bp.route("/customers/<int:pid>")
@module_required("customers")
def customer_detail(pid):
    if not query("SELECT 1 FROM customers WHERE id=?", (pid,), one=True):
        abort(404)
    return render_template("party.html", kind="customer", pid=pid, active="customers")


@bp.route("/suppliers/<int:pid>")
@module_required("suppliers")
def supplier_detail(pid):
    if not query("SELECT 1 FROM suppliers WHERE id=?", (pid,), one=True):
        abort(404)
    return render_template("party.html", kind="supplier", pid=pid, active="suppliers")


# ---------- reports (generic viewer) ----------
REPORT_PAGES = {"sales": ("reports", "Sales Report"), "profit": ("reports", "Profit Report"), "stock": ("reports", "Stock Report"),
                "collection": ("reports", "Collection Report"), "outstanding": ("reports", "Outstanding Report"),
                "gstr1": ("gst", "GSTR-1"), "gstr3b": ("gst", "GSTR-3B"), "hsn": ("gst", "HSN Summary"),
                "daybook": ("accounts", "Day Book"), "cashbook": ("accounts", "Cash Book"), "bankbook": ("accounts", "Bank Book")}


def report_page(name, active):
    mod, title = REPORT_PAGES[name]
    if g.user is None:
        return redirect(url_for("auth.login_page"))
    if not can(g.user["role"], mod):
        abort(403)
    return render_template("report.html", name=name, title=title, active=active)


@bp.route("/reports/<name>")
def reports(name):
    if name not in ("sales", "profit", "stock", "collection", "outstanding"):
        abort(404)
    return report_page(name, "reports")


@bp.route("/gst/<name>")
def gst(name):
    if name not in ("gstr1", "gstr3b", "hsn"):
        abort(404)
    return report_page(name, "gstreports")


@bp.route("/accounts/<name>")
def accounts(name):
    if name not in ("daybook", "cashbook", "bankbook"):
        abort(404)
    return report_page(name, "accounts")


@bp.route("/settings")
@module_required("settings")
def settings_page():
    from utils.auth import admin_required
    if g.user["role"] != "Admin":
        abort(403)
    return render_template("settings.html", active="settings")


@bp.route("/backup")
def backup_page():
    if g.user is None:
        return redirect(url_for("auth.login_page"))
    if g.user["role"] != "Admin":
        abort(403)
    return render_template("backup.html", active="backup")
