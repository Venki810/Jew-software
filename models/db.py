"""Tiny SQLite helper layer (plain sqlite3 so the file opens in DB Browser for SQLite)."""
import sqlite3
from flask import g, current_app
from .schema import SCHEMA


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rows = cur.fetchall()
    cur.close()
    return (rows[0] if rows else None) if one else rows


def scalar(sql, args=(), default=0):
    row = query(sql, args, one=True)
    return row[0] if row and row[0] is not None else default


def execute(sql, args=()):
    return get_db().execute(sql, args).lastrowid


def dicts(rows):
    return [dict(r) for r in rows]


def get_setting(key, default=""):
    row = query("SELECT value FROM settings WHERE key=?", (key,), one=True)
    return row["value"] if row else default


def set_setting(key, value):
    execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)))


def current_rates():
    """Latest rate per metal -> {'Gold24':..,'Gold22':..,'Silver':..,'Platinum':..}"""
    return {m: scalar("SELECT rate FROM metal_rates WHERE metal=? ORDER BY id DESC LIMIT 1", (m,), 0)
            for m in ("Gold24", "Gold22", "Silver", "Platinum")}


def init_app(app):
    """Create tables; seed demo data only on an empty database."""
    app.teardown_appcontext(close_db)
    con = sqlite3.connect(app.config["DATABASE"])
    con.executescript(SCHEMA)
    empty = con.execute("SELECT COUNT(*) FROM roles").fetchone()[0] == 0
    con.commit()
    con.close()
    if empty:
        from .seed import seed
        seed(app.config["DATABASE"])
