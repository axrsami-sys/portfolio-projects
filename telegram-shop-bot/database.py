"""ذخیره‌سازی سفارش‌ها در دیتابیس SQLite محلی."""
import json
import sqlite3
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "orders.db"

# وضعیت‌های ممکن سفارش
STATUS_PENDING = "pending"        # در انتظار بررسی
STATUS_SENT = "sent"              # ارسال شده
STATUS_DELIVERED = "delivered"    # تحویل داده شده

STATUS_LABELS = {
    STATUS_PENDING: "⏳ در انتظار بررسی",
    STATUS_SENT: "📦 ارسال شده",
    STATUS_DELIVERED: "✅ تحویل داده شده",
}


def init_db() -> None:
    """جدول سفارش‌ها را در صورت نبودن می‌سازد."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_number TEXT UNIQUE NOT NULL,
                user_id INTEGER NOT NULL,
                customer_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                address TEXT NOT NULL,
                items_json TEXT NOT NULL,
                total INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def _next_order_number(conn: sqlite3.Connection) -> str:
    """شماره سفارش جدید به شکل ORD-1001 و به ترتیب."""
    row = conn.execute("SELECT MAX(id) FROM orders").fetchone()
    next_id = (row[0] or 0) + 1
    return f"ORD-{1000 + next_id}"


def create_order(
    user_id: int,
    customer_name: str,
    phone: str,
    address: str,
    items: list[dict],
    total: int,
) -> str:
    """یک سفارش جدید ثبت می‌کند و شماره سفارش را برمی‌گرداند.

    هر آیتم در items باید شامل name ،price و quantity باشد.
    """
    with sqlite3.connect(DB_PATH) as conn:
        order_number = _next_order_number(conn)
        conn.execute(
            """
            INSERT INTO orders
                (order_number, user_id, customer_name, phone, address,
                 items_json, total, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_number,
                user_id,
                customer_name,
                phone,
                address,
                json.dumps(items, ensure_ascii=False),
                total,
                STATUS_PENDING,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        conn.commit()
    return order_number


def list_orders(limit: int = 20) -> list[dict]:
    """جدیدترین سفارش‌ها را برمی‌گرداند (به ترتیب نزولی زمان ثبت)."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM orders ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    orders = []
    for row in rows:
        order = dict(row)
        order["items"] = json.loads(order["items_json"])
        orders.append(order)
    return orders


def get_order(order_number: str) -> dict | None:
    """یک سفارش را با شماره سفارش پیدا می‌کند."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM orders WHERE order_number = ?", (order_number,)
        ).fetchone()
    if row is None:
        return None
    order = dict(row)
    order["items"] = json.loads(order["items_json"])
    return order


def update_order_status(order_number: str, status: str) -> bool:
    """وضعیت یک سفارش را تغییر می‌دهد. True یعنی سفارش پیدا و به‌روز شد."""
    if status not in STATUS_LABELS:
        raise ValueError(f"وضعیت نامعتبر: {status}")
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.execute(
            "UPDATE orders SET status = ? WHERE order_number = ?",
            (status, order_number),
        )
        conn.commit()
    return cursor.rowcount > 0
