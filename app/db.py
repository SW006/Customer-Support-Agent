"""SQLite store, loaded from the supplied CSVs (the CSVs themselves are never modified)."""
import csv, os, sqlite3
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
TODAY = date(2026, 11, 20)  # simulation date (policy section 1) - never the system clock


def db_path():
    return Path(os.environ.get("NOVACART_DB", ROOT / "novacart.db"))


def conn():
    c = sqlite3.connect(db_path())
    c.row_factory = sqlite3.Row
    return c


SCHEMA = """
CREATE TABLE customers(customer_id TEXT PRIMARY KEY, name TEXT, email TEXT, city TEXT, tier TEXT);
CREATE TABLE orders(order_id TEXT PRIMARY KEY, customer_id TEXT, item TEXT, order_date TEXT, status TEXT,
  amount_pkr INT, tracking_id TEXT, estimated_delivery_date TEXT, delivered_date TEXT);
CREATE TABLE tickets(ticket_id TEXT PRIMARY KEY, order_id TEXT, customer_id TEXT, category TEXT, priority TEXT,
  status TEXT, summary TEXT, assigned_to TEXT, created_date TEXT,
  notes TEXT DEFAULT '', escalated INT DEFAULT 0, decision TEXT, updated_date TEXT);
CREATE TABLE action_log(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT DEFAULT CURRENT_TIMESTAMP, session_id TEXT,
  tool TEXT, args TEXT, result TEXT, ok INT);
CREATE TABLE messages(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT DEFAULT CURRENT_TIMESTAMP, session_id TEXT,
  role TEXT, content TEXT);
"""
TCOLS = ["ticket_id", "order_id", "customer_id", "category", "priority", "status", "summary", "assigned_to", "created_date"]


def init_db(force=False):
    p = db_path()
    if force and p.exists():
        p.unlink()
    if p.exists():
        return
    c = conn()
    c.executescript(SCHEMA)
    for table, n in [("customers", 5), ("orders", 9)]:
        with (DATA / f"{table}.csv").open(encoding="utf-8", newline="") as f:
            rows = [[(v or "").strip() or None for v in r.values()] for r in csv.DictReader(f)]
        c.executemany(f"INSERT INTO {table} VALUES({','.join('?' * n)})", rows)
    with (DATA / "tickets.csv").open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            c.execute(f"INSERT INTO tickets({','.join(TCOLS)}) VALUES({','.join('?' * 9)})", [(r[k] or None) for k in TCOLS])
    c.commit()
    c.close()
