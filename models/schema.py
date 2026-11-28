"""SQLite schema for JBSM. Open database.db in "DB Browser for SQLite" to browse it."""

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS roles (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, description TEXT);
CREATE TABLE IF NOT EXISTS branches (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE,
    address TEXT, city TEXT, phone TEXT, is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL UNIQUE COLLATE NOCASE,   -- the login id
    full_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    pin_hash TEXT,                                 -- 4-6 digit quick-login PIN (hashed)
    fingerprint_hash TEXT,                         -- digest of enrolled thumb template
    dob TEXT, phone TEXT, email TEXT,
    role_id INTEGER NOT NULL REFERENCES roles(id),
    branch_id INTEGER REFERENCES branches(id),
    is_active INTEGER NOT NULL DEFAULT 1,          -- 0 = waiting for admin approval
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    last_login TEXT);
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, phone TEXT, email TEXT, address TEXT, city TEXT,
    gstin TEXT, pan TEXT, dob TEXT, created_at TEXT NOT NULL DEFAULT (date('now','localtime')),
    is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, contact_person TEXT, phone TEXT, email TEXT,
    address TEXT, city TEXT, gstin TEXT, is_active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, hsn TEXT NOT NULL DEFAULT '7113');
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT, tag_no TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    purity TEXT, huid TEXT, barcode TEXT,
    gross_wt REAL NOT NULL DEFAULT 0, net_wt REAL NOT NULL DEFAULT 0, stone_wt REAL NOT NULL DEFAULT 0,
    stone_charge REAL NOT NULL DEFAULT 0,
    making_type TEXT NOT NULL DEFAULT '%', making_value REAL NOT NULL DEFAULT 0, wastage_pct REAL NOT NULL DEFAULT 0,
    stock_qty INTEGER NOT NULL DEFAULT 0, low_stock_threshold INTEGER NOT NULL DEFAULT 2,
    branch_id INTEGER REFERENCES branches(id), is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (date('now','localtime')));
CREATE TABLE IF NOT EXISTS stock_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER NOT NULL REFERENCES items(id),
    movement_type TEXT NOT NULL CHECK (movement_type IN ('in','out')),
    qty INTEGER NOT NULL, net_wt REAL NOT NULL DEFAULT 0,
    ref_type TEXT, ref_id INTEGER,
    move_date TEXT NOT NULL DEFAULT (date('now','localtime')), note TEXT,
    branch_id INTEGER REFERENCES branches(id));
CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY AUTOINCREMENT, invoice_no TEXT NOT NULL UNIQUE,
    sale_date TEXT NOT NULL, sale_time TEXT,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    branch_id INTEGER NOT NULL REFERENCES branches(id),
    user_id INTEGER REFERENCES users(id),
    subtotal REAL NOT NULL DEFAULT 0, discount REAL NOT NULL DEFAULT 0, taxable REAL NOT NULL DEFAULT 0,
    gst_metal REAL NOT NULL DEFAULT 0, gst_making REAL NOT NULL DEFAULT 0,
    old_gold_wt REAL NOT NULL DEFAULT 0, old_gold_purity TEXT, old_gold_value REAL NOT NULL DEFAULT 0,
    round_off REAL NOT NULL DEFAULT 0, total REAL NOT NULL DEFAULT 0,
    paid REAL NOT NULL DEFAULT 0, balance REAL NOT NULL DEFAULT 0,   -- balance = customer outstanding
    cost REAL NOT NULL DEFAULT 0, profit REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active', notes TEXT);
CREATE TABLE IF NOT EXISTS sale_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sale_id INTEGER NOT NULL REFERENCES sales(id) ON DELETE CASCADE,
    item_id INTEGER REFERENCES items(id), tag_no TEXT, description TEXT NOT NULL,
    category_id INTEGER REFERENCES categories(id), purity TEXT, hsn TEXT,
    qty INTEGER NOT NULL DEFAULT 1,
    gross_wt REAL NOT NULL DEFAULT 0, net_wt REAL NOT NULL DEFAULT 0, stone_wt REAL NOT NULL DEFAULT 0,
    rate REAL NOT NULL DEFAULT 0,
    making_type TEXT NOT NULL DEFAULT '%', making_value REAL NOT NULL DEFAULT 0,
    wastage_pct REAL NOT NULL DEFAULT 0, stone_charge REAL NOT NULL DEFAULT 0,
    metal_value REAL NOT NULL DEFAULT 0, making_amount REAL NOT NULL DEFAULT 0, wastage_amount REAL NOT NULL DEFAULT 0,
    line_total REAL NOT NULL DEFAULT 0, cost REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS purchases (
    id INTEGER PRIMARY KEY AUTOINCREMENT, bill_no TEXT NOT NULL, purchase_date TEXT NOT NULL,
    supplier_id INTEGER NOT NULL REFERENCES suppliers(id), branch_id INTEGER REFERENCES branches(id),
    subtotal REAL NOT NULL DEFAULT 0, gst_amount REAL NOT NULL DEFAULT 0, total REAL NOT NULL DEFAULT 0,
    paid REAL NOT NULL DEFAULT 0, balance REAL NOT NULL DEFAULT 0, notes TEXT);
CREATE TABLE IF NOT EXISTS purchase_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT, purchase_id INTEGER NOT NULL REFERENCES purchases(id) ON DELETE CASCADE,
    item_id INTEGER REFERENCES items(id), description TEXT NOT NULL,
    category_id INTEGER REFERENCES categories(id), purity TEXT, qty INTEGER NOT NULL DEFAULT 1,
    gross_wt REAL NOT NULL DEFAULT 0, net_wt REAL NOT NULL DEFAULT 0,
    rate REAL NOT NULL DEFAULT 0, charges REAL NOT NULL DEFAULT 0, amount REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT, pay_date TEXT NOT NULL,
    ref_type TEXT NOT NULL,            -- sale / receipt / purchase / supplier_payment
    ref_id INTEGER, party_type TEXT, party_id INTEGER,
    mode TEXT NOT NULL CHECK (mode IN ('Cash','UPI/QR','Card','Bank Transfer')),
    amount REAL NOT NULL, direction TEXT NOT NULL CHECK (direction IN ('in','out')),
    branch_id INTEGER REFERENCES branches(id), note TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')));
CREATE TABLE IF NOT EXISTS metal_rates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    metal TEXT NOT NULL CHECK (metal IN ('Gold24','Gold22','Silver','Platinum')),
    rate REAL NOT NULL,                -- Gold/Platinum per gm, Silver per kg
    rate_date TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_by INTEGER REFERENCES users(id));
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT, exp_date TEXT NOT NULL, category TEXT NOT NULL, description TEXT,
    amount REAL NOT NULL,
    mode TEXT NOT NULL DEFAULT 'Cash' CHECK (mode IN ('Cash','UPI/QR','Card','Bank Transfer')),
    branch_id INTEGER REFERENCES branches(id));
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);

CREATE INDEX IF NOT EXISTS ix_sales_date ON sales(sale_date);
CREATE INDEX IF NOT EXISTS ix_sales_customer ON sales(customer_id);
CREATE INDEX IF NOT EXISTS ix_sales_branch ON sales(branch_id);
CREATE INDEX IF NOT EXISTS ix_saleitems_sale ON sale_items(sale_id);
CREATE INDEX IF NOT EXISTS ix_saleitems_item ON sale_items(item_id);
CREATE INDEX IF NOT EXISTS ix_purch_date ON purchases(purchase_date);
CREATE INDEX IF NOT EXISTS ix_purch_supplier ON purchases(supplier_id);
CREATE INDEX IF NOT EXISTS ix_purchitems_p ON purchase_items(purchase_id);
CREATE INDEX IF NOT EXISTS ix_pay_date ON payments(pay_date);
CREATE INDEX IF NOT EXISTS ix_pay_party ON payments(party_type, party_id);
CREATE INDEX IF NOT EXISTS ix_items_cat ON items(category_id);
CREATE INDEX IF NOT EXISTS ix_items_name ON items(name);
CREATE INDEX IF NOT EXISTS ix_stockmv_item ON stock_movements(item_id);
CREATE INDEX IF NOT EXISTS ix_rates_metal ON metal_rates(metal, id);
CREATE INDEX IF NOT EXISTS ix_exp_date ON expenses(exp_date);
CREATE INDEX IF NOT EXISTS ix_users_role ON users(role_id);
"""
