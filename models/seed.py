"""Realistic demo data so every dashboard widget has something to show.
Runs only once, when database.db is created for the first time."""
import random
import sqlite3
from datetime import date, datetime, timedelta
from werkzeug.security import generate_password_hash
from utils.billing import calc_invoice, metal_rate_for

R = random.Random(2026)
CATEGORIES = [("Gold", "7113"), ("Silver", "7113"), ("Diamond", "7113"), ("Platinum", "7113")]
BRANCHES = [("Main Branch", "12, Commercial Street", "Bengaluru", "080-4000-1001"),
            ("Jayanagar Branch", "4th Block, Jayanagar", "Bengaluru", "080-4000-1002"),
            ("Indiranagar Branch", "100 Feet Road, Indiranagar", "Bengaluru", "080-4000-1003"),
            ("Whitefield Branch", "ITPL Main Road, Whitefield", "Bengaluru", "080-4000-1004")]
# name, category, purity, gross, net, stone_wt, stone_charge, making_type, making, wastage, stock, threshold
ITEMS = [
    ("22K Gold Necklace", "Gold", "22K", 45.200, 44.100, 1.100, 0, "%", 12, 2.0, 6, 3),
    ("22K Gold Bangles (Pair)", "Gold", "22K", 38.500, 38.000, 0.500, 0, "%", 10, 1.5, 9, 4),
    ("22K Gold Chain 20in", "Gold", "22K", 18.400, 18.400, 0, 0, "gm", 450, 1.0, 14, 5),
    ("18K Gold Chain", "Gold", "18K", 12.300, 12.300, 0, 0, "gm", 380, 1.0, 3, 5),
    ("22K Gold Ring", "Gold", "22K", 6.200, 5.900, 0.300, 1500, "%", 14, 1.5, 18, 6),
    ("22K Gold Jhumka Earrings", "Gold", "22K", 11.800, 11.200, 0.600, 2200, "%", 13, 2.0, 7, 3),
    ("22K Mangalsutra", "Gold", "22K", 22.600, 21.900, 0.700, 0, "%", 11, 2.0, 2, 4),
    ("22K Temple Necklace", "Gold", "22K", 62.000, 60.200, 1.800, 4500, "%", 14, 2.5, 4, 2),
    ("24K Gold Coin 10 gm", "Gold", "24K", 10.000, 10.000, 0, 0, "gm", 150, 0, 25, 8),
    ("22K Gold Kada (Men)", "Gold", "22K", 34.000, 33.500, 0.500, 0, "%", 9, 1.0, 5, 2),
    ("Diamond Ring", "Diamond", "18K", 4.500, 3.900, 0.600, 38000, "%", 18, 1.0, 5, 2),
    ("Diamond Solitaire Ring", "Diamond", "18K", 3.900, 3.300, 0.600, 95000, "%", 20, 0.5, 2, 2),
    ("Diamond Earrings", "Diamond", "18K", 5.100, 4.200, 0.900, 52000, "%", 18, 1.0, 6, 3),
    ("Diamond Pendant Set", "Diamond", "18K", 9.800, 8.600, 1.200, 74000, "%", 18, 1.0, 1, 2),
    ("Diamond Bracelet", "Diamond", "18K", 14.200, 12.800, 1.400, 88000, "%", 17, 1.0, 3, 2),
    ("Silver Anklets (Pair)", "Silver", "925", 80.000, 80.000, 0, 0, "gm", 12, 1.0, 20, 6),
    ("Silver Pooja Thali Set", "Silver", "999", 250.000, 250.000, 0, 0, "gm", 15, 0, 6, 3),
    ("Silver Coin 50 gm", "Silver", "999", 50.000, 50.000, 0, 0, "gm", 6, 0, 40, 10),
    ("Silver Chain 925", "Silver", "925", 28.000, 28.000, 0, 0, "gm", 14, 1.0, 12, 5),
    ("Silver Bowl & Spoon", "Silver", "925", 120.000, 120.000, 0, 0, "gm", 10, 0, 1, 3),
    ("Platinum Band", "Platinum", "PT950", 7.200, 7.200, 0, 0, "gm", 650, 0, 6, 2),
    ("Platinum Chain", "Platinum", "PT950", 16.500, 16.500, 0, 0, "gm", 700, 0, 2, 2),
    ("Platinum Couple Rings", "Platinum", "PT950", 12.000, 11.800, 0.200, 6000, "gm", 600, 0, 3, 2),
]
PREFIX = {"Gold": "GD", "Silver": "SL", "Diamond": "DM", "Platinum": "PT"}
NAMES = ("Ananya Sharma|Rohit Verma|Lakshmi Narayanan|Priya Menon|Arjun Reddy|Kavitha Rao|Suresh Babu|Meera Iyer|"
         "Vikram Singh|Deepa Nair|Harish Gowda|Sunita Patil|Manoj Kumar|Divya Krishnan|Rajesh Shetty|Pooja Desai|"
         "Anil Kapoor|Revathi Subramanian|Naveen Hegde|Shobha Rani|Ganesh Prabhu|Anitha Murthy|Kiran Joshi|"
         "Swati Bhat|Mohan Das|Padma Venkatesh|Sandeep Jain|Nisha Agarwal|Prakash Naik|Rekha Pillai|Farhan Sheikh|"
         "Tanvi Kulkarni|Gopal Rao|Sridevi Raman|Imran Khan|Jyothi Hebbar|Ashok Gupta|Bhavana Shenoy|Dinesh Pai|Chitra Devi").split("|")
SUPPLIERS = [("Bullion Traders Pvt Ltd", "Ramesh Shah", "Mumbai"), ("Shree Gold Refinery", "Mahesh Jain", "Chennai"),
             ("Diamond Palace Exports", "Hitesh Mehta", "Surat"), ("Silver Craft India", "Anand Soni", "Jaipur"),
             ("Platinum Guild Suppliers", "Vivek Rao", "Bengaluru"), ("Karigar Gold Works", "Basavaraj H", "Hubballi")]
MODES = ["Cash", "UPI/QR", "Card", "Bank Transfer"]
MODE_W = [0.38, 0.32, 0.18, 0.12]


def seed(db_path):
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    c = con.cursor()
    c.execute("PRAGMA foreign_keys = ON")
    today = date.today()
    now = datetime.now()

    for r in ("Admin", "Manager", "Salesperson", "Accountant"):
        c.execute("INSERT INTO roles(name,description) VALUES(?,?)", (r, f"{r} role"))
    role = {r["name"]: r["id"] for r in c.execute("SELECT * FROM roles")}
    for b in BRANCHES:
        c.execute("INSERT INTO branches(name,address,city,phone) VALUES(?,?,?,?)", b)
    for n, h in CATEGORIES:
        c.execute("INSERT INTO categories(name,hsn) VALUES(?,?)", (n, h))
    cat = {r["name"]: r["id"] for r in c.execute("SELECT * FROM categories")}

    users = [("admin", "Venkatesh K", "admin123", "1234", "Admin", 1, "1998-05-14"),
             ("manager", "Sunil Manager", "manager123", "2468", "Manager", 1, "1990-03-09"),
             ("sales", "Asha Salesperson", "sales123", "1357", "Salesperson", 1, "1996-11-21"),
             ("sales2", "Ravi Salesperson", "sales123", "9753", "Salesperson", 2, "1994-07-02"),
             ("accountant", "Meena Accountant", "acc123", "8642", "Accountant", 1, "1992-01-30")]
    for uid, nm, pw, pin, rl, br, dob in users:
        c.execute("INSERT INTO users(user_id,full_name,password_hash,pin_hash,dob,role_id,branch_id) VALUES(?,?,?,?,?,?,?)",
                  (uid, nm, generate_password_hash(pw), generate_password_hash(pin), dob, role[rl], br))
    sales_users = [r["id"] for r in c.execute(
        "SELECT u.id FROM users u JOIN roles r ON r.id=u.role_id WHERE r.name IN ('Salesperson','Manager')")]

    c.execute("INSERT INTO customers(name,phone,city,created_at) VALUES('Walk-in Customer','','', date('now','-400 day'))")
    for n in NAMES:
        created = today - timedelta(days=R.randint(1, 390))
        c.execute("INSERT INTO customers(name,phone,email,city,address,created_at) VALUES(?,?,?,?,?,?)",
                  (n, f"9{R.randint(100000000, 999999999)}", n.split()[0].lower() + "@example.com",
                   R.choice(["Bengaluru", "Mysuru", "Mangaluru", "Hubballi", "Tumakuru"]),
                   f"{R.randint(1, 99)}, {R.choice(['MG Road', 'KR Puram', 'Basavanagudi', 'HSR Layout', 'Malleshwaram'])}",
                   created.isoformat()))
    for n, p, city in SUPPLIERS:
        c.execute("INSERT INTO suppliers(name,contact_person,phone,city,gstin) VALUES(?,?,?,?,?)",
                  (n, p, f"9{R.randint(100000000, 999999999)}", city, f"29{R.randint(10000, 99999)}ABCDE1Z{R.randint(1, 9)}"))

    settings = {"shop_name": "Golden Heritage Jewellers", "shop_address": "12, Commercial Street, Bengaluru - 560001",
                "shop_phone": "080-4000-1001", "shop_email": "billing@goldenheritage.example",
                "gstin": "29ABCDE1234F1Z5", "state": "Karnataka", "state_code": "29",
                "invoice_prefix": "INV-", "invoice_format": "A4", "gst_metal": "3", "gst_making": "5",
                "terms": "Goods once sold will not be taken back. Subject to Bengaluru jurisdiction. "
                         "Old gold exchange accepted after purity test.",
                "bank_details": "A/C: 1234567890 | IFSC: HDFC0000123 | HDFC Bank, Commercial Street"}
    for k, v in settings.items():
        c.execute("INSERT INTO settings(key,value) VALUES(?,?)", (k, v))

    # 400-day random-walk rate history ending at the (editable) sample rates
    target = {"Gold24": 12450.0, "Gold22": 11410.0, "Silver": 175000.0, "Platinum": 3420.0}
    vol = {"Gold24": 0.008, "Silver": 0.012, "Platinum": 0.009}
    hist = {m: [target[m]] for m in ("Gold24", "Silver", "Platinum")}
    for _ in range(400):
        for m in hist:
            hist[m].append(hist[m][-1] / (1 + vol[m] * R.gauss(0.0004, 1)))
    rates_by_date = {}
    for i in range(400, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        g24 = round(hist["Gold24"][i])
        row = dict(target) if i == 0 else {"Gold24": g24, "Gold22": round(g24 * 22 / 24 * 0.9995),
                                           "Silver": round(hist["Silver"][i] / 100) * 100,
                                           "Platinum": round(hist["Platinum"][i])}
        rates_by_date[d] = row
        for m, v in row.items():
            c.execute("INSERT INTO metal_rates(metal,rate,rate_date,created_at,updated_by) VALUES(?,?,?,?,1)",
                      (m, v, d, d + " 09:00:00"))

    counters, item_rows = {}, []
    for (n, cn, pur, g, nt, sw, sc, mt, mv, wp, stock, th) in ITEMS:
        counters[cn] = counters.get(cn, 0) + 1
        tag = f"{PREFIX[cn]}-{counters[cn]:03d}"
        huid = "".join(R.choice("ABCDEFGHJKLMNPQRSTUVWXYZ") for _ in range(2)) + str(R.randint(1000, 9999)) if cn in ("Gold", "Diamond") else ""
        br = R.choice([1, 1, 1, 2, 3, 4])
        iid = c.execute("""INSERT INTO items(tag_no,name,category_id,purity,huid,barcode,gross_wt,net_wt,stone_wt,stone_charge,
                           making_type,making_value,wastage_pct,stock_qty,low_stock_threshold,branch_id)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (tag, n, cat[cn], pur, huid, tag, g, nt, sw, sc, mt, mv, wp, stock, th, br)).lastrowid
        item_rows.append(dict(id=iid, name=n, cat=cn, cat_id=cat[cn], purity=pur, gross=g, net=nt, stone_wt=sw,
                              stone=sc, mt=mt, mv=mv, wp=wp, tag=tag))
        c.execute("INSERT INTO stock_movements(item_id,movement_type,qty,net_wt,ref_type,move_date,note,branch_id) VALUES(?,?,?,?,?,?,?,?)",
                  (iid, "in", stock, nt * stock, "opening", (today - timedelta(days=400)).isoformat(), "Opening stock", br))

    weights = []
    for it in item_rows:
        w = {"Gold": 5, "Silver": 2, "Diamond": 2, "Platinum": 0.8}[it["cat"]]
        if any(k in it["name"] for k in ("Chain", "Coin", "Bangles")):
            w *= 1.8
        weights.append(w)

    customers = [r["id"] for r in c.execute("SELECT id FROM customers WHERE id>1")]
    seq, receipts = 0, []
    for back in range(365, -1, -1):
        d = today - timedelta(days=back)
        festive = d.month in (10, 11) or (d.month == 4 and d.day >= 20) or (d.month == 1 and d.day < 16)
        n_sales = (R.randint(4, 9) if festive else R.randint(2, 6)) + (1 if d.weekday() >= 5 else 0)
        if back == 0:
            n_sales = 7
        rates = rates_by_date[d.isoformat()]
        for _ in range(n_sales):
            seq += 1
            walk = R.random() < 0.2
            cust = 1 if walk else R.choice(customers)
            branch = R.choices([1, 2, 3, 4], [0.5, 0.2, 0.18, 0.12])[0]
            lines = []
            for it in R.choices(item_rows, weights, k=R.choice([1, 1, 2, 2, 3])):
                lines.append(dict(item=it, net_wt=it["net"], rate=round(metal_rate_for(it["cat"], it["purity"], rates), 2),
                                  making_type=it["mt"], making_value=it["mv"], wastage_pct=it["wp"], stone_charge=it["stone"]))
            disc = round(sum(l["net_wt"] * l["rate"] for l in lines) * R.choice([0, 0, 0, 0.005, 0.01]), 0)
            og_wt = og_val = 0.0
            if R.random() < 0.1:
                og_wt = round(R.uniform(5, 25), 3)
                og_val = round(og_wt * rates["Gold24"] * 22 / 24, 2)
            calc = calc_invoice(lines, disc, og_val)
            cost = 0.0
            for l, cl in zip(lines, calc["lines"]):
                l["cost"] = round(cl["metal_value"] * 0.955 + cl["stone_charge"] * 0.9 + cl["making_amount"] * 0.25, 2)
                cost += l["cost"]
            total = calc["total"]
            paid = total if (walk or R.random() < 0.78) else round(total * R.choice([0.3, 0.5, 0.6, 0.75]), -2)
            balance = total - paid
            hh = R.randint(10, max(10, min(19, now.hour))) if back == 0 else R.randint(10, 20)
            tm = f"{hh:02d}:{R.randint(0, 59):02d}"
            sid = c.execute("""INSERT INTO sales(invoice_no,sale_date,sale_time,customer_id,branch_id,user_id,subtotal,discount,taxable,
                gst_metal,gst_making,old_gold_wt,old_gold_purity,old_gold_value,round_off,total,paid,balance,cost,profit)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (f"INV-{seq:05d}", d.isoformat(), tm, cust, branch, R.choice(sales_users), calc["subtotal"],
                             calc["discount"], calc["taxable"], calc["gst_metal"], calc["gst_making"], og_wt,
                             "22K" if og_wt else None, og_val, calc["round_off"], total, paid, balance, round(cost, 2),
                             round(calc["taxable"] - cost, 2))).lastrowid
            for l, cl in zip(lines, calc["lines"]):
                it = l["item"]
                c.execute("""INSERT INTO sale_items(sale_id,item_id,tag_no,description,category_id,purity,hsn,qty,gross_wt,net_wt,stone_wt,
                    rate,making_type,making_value,wastage_pct,stone_charge,metal_value,making_amount,wastage_amount,line_total,cost)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (sid, it["id"], it["tag"], it["name"], it["cat_id"], it["purity"], "7113", 1, it["gross"], it["net"],
                           it["stone_wt"], l["rate"], l["making_type"], l["making_value"], l["wastage_pct"], l["stone_charge"],
                           cl["metal_value"], cl["making_amount"], cl["wastage_amount"], cl["line_total"], l["cost"]))
            if paid > 0:
                chosen = list(dict.fromkeys(R.choices(MODES, MODE_W, k=R.choice([1, 1, 2, 3]) if paid > 20000 else 1)))
                remaining = paid
                for j, m in enumerate(chosen):
                    amt = remaining if j == len(chosen) - 1 else min(round(paid * R.uniform(0.25, 0.6), -2), remaining)
                    remaining -= amt
                    if amt > 0:
                        c.execute("INSERT INTO payments(pay_date,ref_type,ref_id,party_type,party_id,mode,amount,direction,branch_id,created_at) "
                                  "VALUES(?,?,?,?,?,?,?,?,?,?)", (d.isoformat(), "sale", sid, "customer", cust, m, amt, "in", branch, f"{d} {tm}:00"))
            if balance > 0 and not walk and R.random() < 0.55:
                rd = d + timedelta(days=R.randint(5, 60))
                if rd <= today:
                    receipts.append((rd.isoformat(), sid, cust, R.choices(MODES, MODE_W)[0],
                                     balance if R.random() < 0.6 else round(balance * 0.5, -2), branch))
    for rd, sid, cust, m, amt, br in receipts:
        if amt > 0:
            c.execute("INSERT INTO payments(pay_date,ref_type,ref_id,party_type,party_id,mode,amount,direction,branch_id) VALUES(?,?,?,?,?,?,?,?,?)",
                      (rd, "receipt", sid, "customer", cust, m, amt, "in", br))

    supp = [r["id"] for r in c.execute("SELECT id FROM suppliers")]
    pn = 0
    for back in range(364, -1, -4):
        d = today - timedelta(days=back)
        pn += 1
        s = R.choice(supp)
        rates = rates_by_date[d.isoformat()]
        kind = R.choice(["Gold", "Gold", "Silver", "Diamond", "Platinum"])
        if kind == "Gold":
            wtg, rate, pur = round(R.uniform(80, 400), 3), rates["Gold24"] * 0.985, "24K"
        elif kind == "Silver":
            wtg, rate, pur = round(R.uniform(2000, 9000), 3), rates["Silver"] / 1000 * 0.98, "999"
        elif kind == "Platinum":
            wtg, rate, pur = round(R.uniform(40, 120), 3), rates["Platinum"] * 0.985, "PT950"
        else:
            wtg, rate, pur = round(R.uniform(30, 90), 3), rates["Gold24"] * 0.75 + 4500, "18K"
        sub = round(wtg * rate + R.randint(2000, 9000), 2)
        gst = round(sub * 0.03, 2)
        total = round(sub + gst)
        paid = total if R.random() < 0.75 else round(total * R.choice([0.4, 0.6, 0.8]), -3)
        pid = c.execute("INSERT INTO purchases(bill_no,purchase_date,supplier_id,branch_id,subtotal,gst_amount,total,paid,balance) VALUES(?,?,?,?,?,?,?,?,?)",
                        (f"PB-{pn:04d}", d.isoformat(), s, 1, sub, gst, total, paid, total - paid)).lastrowid
        c.execute("INSERT INTO purchase_items(purchase_id,description,category_id,purity,qty,gross_wt,net_wt,rate,charges,amount) VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (pid, f"{kind} {pur} bullion/ornaments", cat[kind], pur, 1, wtg, wtg, round(rate, 2), round(sub - wtg * rate, 2), sub))
        if paid:
            c.execute("INSERT INTO payments(pay_date,ref_type,ref_id,party_type,party_id,mode,amount,direction,branch_id) VALUES(?,?,?,?,?,?,?,?,?)",
                      (d.isoformat(), "purchase", pid, "supplier", s, R.choice(["Bank Transfer", "Bank Transfer", "Cash"]), paid, "out", 1))
        if total - paid > 0 and R.random() < 0.5:
            pd_ = d + timedelta(days=R.randint(7, 40))
            if pd_ <= today:
                c.execute("INSERT INTO payments(pay_date,ref_type,ref_id,party_type,party_id,mode,amount,direction,branch_id) VALUES(?,?,?,?,?,?,?,?,?)",
                          (pd_.isoformat(), "supplier_payment", pid, "supplier", s, "Bank Transfer", total - paid, "out", 1))

    for back in range(365, -1, -1):
        d = today - timedelta(days=back)
        if d.day == 1:
            for cn, amt in (("Rent", 85000), ("Salaries", 190000), ("Electricity", R.randint(14000, 22000))):
                c.execute("INSERT INTO expenses(exp_date,category,description,amount,mode,branch_id) VALUES(?,?,?,?,?,1)",
                          (d.isoformat(), cn, f"{cn} - {d.strftime('%b %Y')}", amt, "Bank Transfer"))
        if R.random() < 0.18:
            cn = R.choice(["Advertising", "Tea & Snacks", "Packing Material", "Maintenance", "Insurance", "Courier"])
            c.execute("INSERT INTO expenses(exp_date,category,description,amount,mode,branch_id) VALUES(?,?,?,?,?,?)",
                      (d.isoformat(), cn, cn, R.randint(300, 9000), R.choice(["Cash", "UPI/QR"]), R.choice([1, 2, 3, 4])))
    con.commit()
    con.close()
