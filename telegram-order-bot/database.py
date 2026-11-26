"""ذخیره سفارش‌ها در SQLite (فایل orders.db کنار کد ساخته می‌شود)."""
import json
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "orders.db"


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    with _connect() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                username TEXT DEFAULT '',
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                address TEXT NOT NULL,
                note TEXT DEFAULT '',
                items_json TEXT NOT NULL,
                total INTEGER NOT NULL,
                status TEXT DEFAULT 'جدید',
                created_at TEXT DEFAULT (datetime('now', 'localtime'))
            )"""
        )


def create_order(*, user_id, username, name, phone, address, note, items, total) -> int:
    with _connect() as conn:
        cur = conn.execute(
            """INSERT INTO orders
               (user_id, username, name, phone, address, note, items_json, total)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (user_id, username, name, phone, address, note,
             json.dumps(items, ensure_ascii=False), total),
        )
        return cur.lastrowid


def list_user_orders(user_id: int, limit: int = 10):
    with _connect() as conn:
        return conn.execute(
            "SELECT id, total, status, created_at FROM orders "
            "WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()


def get_order(order_id: int):
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM orders WHERE id = ?", (order_id,)
        ).fetchone()
    if not row:
        return None
    cols = ["id", "user_id", "username", "name", "phone", "address",
            "note", "items_json", "total", "status", "created_at"]
    order = dict(zip(cols, row))
    order["items"] = json.loads(order["items_json"])
    return order
