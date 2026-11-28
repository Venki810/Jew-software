"""Live dashboard JSON endpoints - every number is computed from the database on each call."""
import calendar
from datetime import date, datetime, timedelta
from flask import Blueprint, jsonify, request, g
from models.db import query, scalar, dicts, current_rates
from utils.auth import module_required
from utils.billing import metal_rate_for

bp = Blueprint("dash", __name__, url_prefix="/api/dashboard")


def anchor():
    """The dashboard date (navbar date picker); defaults to today."""
    try:
        return datetime.strptime(request.args.get("date", ""), "%Y-%m-%d").date()
    except ValueError:
        return date.today()


def iso(d):
    return d.isoformat()


def sales_sum(col, a, b):
    return scalar(f"SELECT SUM({col}) FROM sales WHERE status='active' AND sale_date BETWEEN ? AND ?", (iso(a), iso(b)))


def pct(cur, prev):
    if not prev:
        return 100.0 if cur else 0.0
    return round((cur - prev) / abs(prev) * 100, 1)


def outstanding_at(d):
    billed = scalar("SELECT SUM(balance) FROM sales WHERE status='active' AND sale_date<=?", (iso(d),))
    recv = scalar("SELECT SUM(amount) FROM payments WHERE ref_type='receipt' AND pay_date<=?", (iso(d),))
    return billed - recv


def stock_rows():
    rates = current_rates()
    rows = query("""SELECT i.*, c.name AS category FROM items i JOIN categories c ON c.id=i.category_id
                    WHERE i.is_active=1""")
    out = []
    for r in rows:
        unit = r["net_wt"] * metal_rate_for(r["category"], r["purity"], rates) + (r["stone_charge"] or 0)
        out.append((r, unit * r["stock_qty"]))
    return out


def stock_value():
    return sum(v for _, v in stock_rows())


@bp.before_request
@module_required("dashboard")
def _guard():
    pass


def move_value(a, b):
    """Net value (in - out) of stock_movements between two dates, at today's metal rates."""
    rates, tot = current_rates(), 0.0
    for r in query("""SELECT m.movement_type t, m.net_wt w, m.qty q, i.purity, i.stone_charge sc, c.name cat
                      FROM stock_movements m JOIN items i ON i.id=m.item_id JOIN categories c ON c.id=i.category_id
                      WHERE m.move_date BETWEEN ? AND ?""", (iso(a), iso(b))):
        v = r["w"] * metal_rate_for(r["cat"], r["purity"], rates) + (r["sc"] or 0) * r["q"]
        tot += v if r["t"] == "in" else -v
    return tot


@bp.route("/kpis")
def kpis():
    d = anchor()
    y = d - timedelta(days=1)
    m0 = d.replace(day=1)
    pm_last = m0 - timedelta(days=1)
    pm0 = pm_last.replace(day=1)
    pm_end = min(pm0 + timedelta(days=d.day - 1), pm_last)

    today_sales, y_sales = sales_sum("total", d, d), sales_sum("total", y, y)
    month_sales, pm_sales = sales_sum("total", m0, d), sales_sum("total", pm0, pm_end)
    today_profit, y_profit = sales_sum("profit", d, d), sales_sum("profit", y, y)

    # stock: value change over the last 30 days = net stock movements (in - out) valued at today's rates
    a30 = d - timedelta(days=29)
    sv = stock_value()
    mv30 = move_value(a30, d)
    stock_change = round(mv30 / (sv - mv30) * 100, 1) if sv - mv30 > 0 else 0

    cust_total = scalar("SELECT COUNT(*) FROM customers WHERE is_active=1 AND id<>1 AND created_at<=?", (iso(d),))
    cust_30 = scalar("SELECT COUNT(*) FROM customers WHERE is_active=1 AND id<>1 AND created_at BETWEEN ? AND ?", (iso(a30), iso(d)))
    cust_change = round(cust_30 / (cust_total - cust_30) * 100, 1) if cust_total > cust_30 else 0

    out_now, out_30 = outstanding_at(d), outstanding_at(d - timedelta(days=30))

    days = [d - timedelta(days=k) for k in range(6, -1, -1)]
    sp_sales = [sales_sum("total", x, x) for x in days]
    sp_month = [sales_sum("total", x.replace(day=1), x) for x in days]
    sp_profit = [sales_sum("profit", x, x) for x in days]
    sp_stock, running = [], sv
    for x in reversed(days):   # walk backwards from today's stock value using the day's stock movements
        sp_stock.append(running)
        running -= move_value(x, x)
    sp_stock.reverse()
    sp_cust = [scalar("SELECT COUNT(*) FROM customers WHERE is_active=1 AND id<>1 AND created_at<=?", (iso(x),)) for x in days]
    sp_out = [outstanding_at(x) for x in days]

    def card(key, label, value, change, spark, fmt="inr", sub="vs yesterday"):
        return dict(key=key, label=label, value=value, change=change, spark=spark, fmt=fmt, sub=sub)

    return jsonify(date=iso(d), cards=[
        card("today_sales", "Today's Sales", today_sales, pct(today_sales, y_sales), sp_sales),
        card("month_sales", "This Month Sales", month_sales, pct(month_sales, pm_sales), sp_month, sub="vs last month"),
        card("today_profit", "Today's Profit", today_profit, pct(today_profit, y_profit), sp_profit),
        card("stock_value", "Total Stock Value", sv, stock_change, sp_stock, sub="vs last month"),
        card("customers", "Total Customers", cust_total, cust_change, sp_cust, fmt="num", sub="vs last month"),
        card("outstanding", "Customer Outstanding", out_now, pct(out_now, out_30), sp_out, sub="vs last month"),
    ])


@bp.route("/sales-overview")
def sales_overview():
    d = anchor()
    rng = request.args.get("range", "week")
    labels, sales, profit = [], [], []
    if rng == "year":
        for mth in range(1, 13):
            a = date(d.year, mth, 1)
            b = date(d.year, mth, calendar.monthrange(d.year, mth)[1])
            labels.append(a.strftime("%b"))
            sales.append(sales_sum("total", a, b))
            profit.append(sales_sum("profit", a, b))
    else:
        n = 7 if rng == "week" else d.day
        start = d - timedelta(days=n - 1) if rng == "week" else d.replace(day=1)
        for k in range(n):
            x = start + timedelta(days=k)
            labels.append(x.strftime("%a %d") if rng == "week" else str(x.day))
            sales.append(sales_sum("total", x, x))
            profit.append(sales_sum("profit", x, x))
    return jsonify(labels=labels, sales=sales, profit=profit)


@bp.route("/category-sales")
def category_sales():
    d = anchor()
    a = d - timedelta(days=29)
    rows = query("""SELECT c.name, SUM(si.line_total) AS amount FROM sale_items si
                    JOIN sales s ON s.id=si.sale_id JOIN categories c ON c.id=si.category_id
                    WHERE s.status='active' AND s.sale_date BETWEEN ? AND ? GROUP BY c.name""", (iso(a), iso(d)))
    by = {r["name"]: r["amount"] for r in rows}
    items = [{"name": n, "amount": by.get(n, 0)} for n in ("Gold", "Diamond", "Silver", "Platinum")]
    total = sum(i["amount"] for i in items)
    for i in items:
        i["pct"] = round(i["amount"] / total * 100, 1) if total else 0
    return jsonify(items=items, total=total, period="Last 30 days")


@bp.route("/collection")
def collection():
    d = anchor()
    m0 = d.replace(day=1)
    rows = query("""SELECT mode, SUM(amount) amt FROM payments WHERE direction='in' AND pay_date BETWEEN ? AND ?
                    GROUP BY mode""", (iso(m0), iso(d)))
    by = {r["mode"]: r["amt"] for r in rows}
    total = sum(by.values())
    modes = [{"mode": m, "amount": by.get(m, 0), "pct": round(by.get(m, 0) / total * 100, 1) if total else 0}
             for m in ("Cash", "UPI/QR", "Card", "Bank Transfer")]
    return jsonify(modes=modes, total=total, period="This month")


@bp.route("/top-items")
def top_items():
    d = anchor()
    a = d - timedelta(days=29)
    rows = query("""SELECT si.description AS name, SUM(si.net_wt*si.qty) AS net_wt, SUM(si.line_total) AS amount,
                           MIN(si.item_id) AS item_id
                    FROM sale_items si JOIN sales s ON s.id=si.sale_id
                    WHERE s.status='active' AND s.sale_date BETWEEN ? AND ?
                    GROUP BY si.description ORDER BY amount DESC LIMIT 5""", (iso(a), iso(d)))
    return jsonify(items=dicts(rows), period="Last 30 days")


@bp.route("/stock-summary")
def stock_summary():
    rows = stock_rows()
    vals = {}
    for r, v in rows:
        vals[r["category"]] = vals.get(r["category"], 0) + v
    return jsonify(total_items=sum(r["stock_qty"] for r, _ in rows),
                   total_net_wt=sum(r["stock_qty"] * r["net_wt"] for r, _ in rows),
                   gold=vals.get("Gold", 0), silver=vals.get("Silver", 0), diamond=vals.get("Diamond", 0),
                   platinum=vals.get("Platinum", 0), total_value=sum(vals.values()))


def low_stock_rows():
    rows = query("""SELECT id, name, purity, net_wt, stock_qty, low_stock_threshold FROM items
                    WHERE is_active=1 AND stock_qty <= low_stock_threshold ORDER BY stock_qty*1.0/low_stock_threshold, name""")
    out = []
    for r in rows:
        crit = r["stock_qty"] <= max(1, r["low_stock_threshold"] // 2)
        out.append(dict(id=r["id"], name=r["name"], purity=r["purity"], qty=r["stock_qty"],
                        net_wt=r["net_wt"] * r["stock_qty"], status="Critical" if crit else "Low"))
    return out


@bp.route("/low-stock")
def low_stock():
    rows = low_stock_rows()
    return jsonify(count=len(rows), items=rows[:6])


@bp.route("/profit-trend")
def profit_trend():
    d = anchor()
    try:
        yr = int(request.args.get("year", d.year))
    except ValueError:
        yr = d.year
    rows = query("""SELECT CAST(substr(sale_date,6,2) AS INTEGER) m, SUM(profit) p FROM sales
                    WHERE status='active' AND substr(sale_date,1,4)=? GROUP BY m""", (str(yr),))
    by = {r["m"]: r["p"] for r in rows}
    years = [int(r["y"]) for r in query("SELECT DISTINCT substr(sale_date,1,4) y FROM sales ORDER BY y DESC")]
    return jsonify(year=yr, years=years, labels=[calendar.month_abbr[i] for i in range(1, 13)],
                   values=[round(by.get(i, 0), 2) for i in range(1, 13)])


@bp.route("/recent")
def recent():
    rows = []
    for r in query("""SELECT s.id, s.invoice_no, c.name party, s.total amt, s.sale_date||' '||COALESCE(s.sale_time,'00:00') ts
                      FROM sales s JOIN customers c ON c.id=s.customer_id WHERE s.status='active'
                      ORDER BY s.sale_date DESC, s.sale_time DESC LIMIT 8"""):
        rows.append(dict(type="sale", ref=r["invoice_no"], party=r["party"], amount=r["amt"], ts=r["ts"], url=f"/invoice/{r['id']}"))
    for r in query("""SELECT p.id, p.bill_no, s.name party, p.total amt, p.purchase_date||' 00:00' ts FROM purchases p
                      JOIN suppliers s ON s.id=p.supplier_id ORDER BY p.purchase_date DESC, p.id DESC LIMIT 8"""):
        rows.append(dict(type="purchase", ref=r["bill_no"], party=r["party"], amount=r["amt"], ts=r["ts"], url="/purchase"))
    for r in query("""SELECT p.id, c.name party, p.amount amt, p.pay_date||' '||substr(p.created_at,12,5) ts FROM payments p
                      JOIN customers c ON c.id=p.party_id WHERE p.ref_type='receipt'
                      ORDER BY p.pay_date DESC, p.id DESC LIMIT 8"""):
        rows.append(dict(type="receipt", ref=f"RCT-{r['id']:05d}", party=r["party"], amount=r["amt"], ts=r["ts"], url=f"/receipt/{r['id']}"))
    rows.sort(key=lambda x: x["ts"], reverse=True)
    return jsonify(items=rows[:8])


@bp.route("/branch-sales")
def branch_sales():
    d = anchor()
    m0 = d.replace(day=1)
    rows = query("""SELECT b.name, COALESCE(SUM(s.total),0) amt FROM branches b
                    LEFT JOIN sales s ON s.branch_id=b.id AND s.status='active' AND s.sale_date BETWEEN ? AND ?
                    WHERE b.is_active=1 GROUP BY b.id ORDER BY amt DESC""", (iso(m0), iso(d)))
    return jsonify(items=dicts(rows), period="This month")
