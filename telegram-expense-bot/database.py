"""لایه دیتابیس ربات ثبت هزینه — SQLite (فقط استاندارد پایتون)."""

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = Path(__file__).with_name("expenses.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS expenses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    amount      INTEGER NOT NULL,
    category    TEXT    NOT NULL,
    description TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_expenses_user_time
    ON expenses (user_id, created_at);
"""


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(SCHEMA)


def add_expense(user_id: int, amount: int, category: str,
                description: str = "") -> int:
    """یک هزینه ثبت می‌کند و شناسه آن را برمی‌گرداند."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO expenses (user_id, amount, category, description, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (user_id, amount, category, description, now),
        )
        return cur.lastrowid


def _sum_since(user_id: int, since: str) -> int:
    with _connect() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM expenses"
            " WHERE user_id = ? AND created_at >= ?",
            (user_id, since),
        ).fetchone()
    return int(row[0])


def total_today(user_id: int) -> int:
    today = datetime.now().strftime("%Y-%m-%d 00:00:00")
    return _sum_since(user_id, today)


def total_week(user_id: int) -> int:
    monday = (datetime.now() - timedelta(days=datetime.now().weekday()))
    return _sum_since(user_id, monday.strftime("%Y-%m-%d 00:00:00"))


def total_month(user_id: int) -> int:
    first = datetime.now().strftime("%Y-%m-01 00:00:00")
    return _sum_since(user_id, first)


def by_category_month(user_id: int) -> list[tuple[str, int]]:
    """جمع هزینه‌های ماه جاری به تفکیک دسته."""
    first = datetime.now().strftime("%Y-%m-01 00:00:00")
    with _connect() as conn:
        rows = conn.execute(
            "SELECT category, SUM(amount) FROM expenses"
            " WHERE user_id = ? AND created_at >= ?"
            " GROUP BY category ORDER BY SUM(amount) DESC",
            (user_id, first),
        ).fetchall()
    return [(cat, int(total)) for cat, total in rows]


def recent(user_id: int, limit: int = 10) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, amount, category, description, created_at FROM expenses"
            " WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [
        {
            "id": r[0],
            "amount": r[1],
            "category": r[2],
            "description": r[3],
            "created_at": r[4],
        }
        for r in rows
    ]


def delete_expense(user_id: int, expense_id: int) -> bool:
    with _connect() as conn:
        cur = conn.execute(
            "DELETE FROM expenses WHERE id = ? AND user_id = ?",
            (expense_id, user_id),
        )
        return cur.rowcount > 0
