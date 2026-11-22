"""ذخیره‌سازی رزروها در SQLite — بدون نیاز به هیچ سرویس خارجی."""
import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "bookings.db")


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """ساخت جدول رزروها در اولین اجرا."""
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bookings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                user_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                service_id INTEGER NOT NULL,
                service_name TEXT NOT NULL,
                date TEXT NOT NULL,
                time TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'confirmed',
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )


def is_slot_free(date: str, time: str) -> bool:
    """بررسی خالی بودن یک ساعت در یک روز (فقط رزروهای تاییدشده)."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM bookings WHERE date = ? AND time = ? AND status = 'confirmed'",
            (date, time),
        ).fetchone()
    return row is None


def add_booking(user_id: int, user_name: str, phone: str, service_id: int,
                service_name: str, date: str, time: str) -> int:
    """ثبت رزرو جدید و برگرداندن شماره رزرو."""
    with _connect() as conn:
        cur = conn.execute(
            """INSERT INTO bookings
               (user_id, user_name, phone, service_id, service_name, date, time)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (user_id, user_name, phone, service_id, service_name, date, time),
        )
        return cur.lastrowid


def list_user_bookings(user_id: int) -> list:
    """رزروهای فعال یک کاربر، به ترتیب تاریخ."""
    with _connect() as conn:
        rows = conn.execute(
            """SELECT * FROM bookings
               WHERE user_id = ? AND status = 'confirmed'
               ORDER BY date, time""",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def list_day_bookings(date: str) -> list:
    """همه رزروهای تاییدشده یک روز (برای مدیر)."""
    with _connect() as conn:
        rows = conn.execute(
            """SELECT * FROM bookings
               WHERE date = ? AND status = 'confirmed'
               ORDER BY time""",
            (date,),
        ).fetchall()
    return [dict(r) for r in rows]


def cancel_booking(booking_id: int, user_id: int) -> bool:
    """لغو رزرو توسط صاحب آن؛ True یعنی لغو شد."""
    with _connect() as conn:
        cur = conn.execute(
            "UPDATE bookings SET status = 'cancelled' "
            "WHERE id = ? AND user_id = ? AND status = 'confirmed'",
            (booking_id, user_id),
        )
        return cur.rowcount > 0
