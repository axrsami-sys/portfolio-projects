"""ذخیره‌سازی یادآورها در SQLite — بدون نیاز به هیچ سرویس خارجی."""
import json
import os
import sqlite3

DB_PATH = os.environ.get("REMINDER_DB", "reminders.db")


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """ساخت جدول یادآورها اگر وجود نداشته باشد."""
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                text TEXT NOT NULL,
                remind_at INTEGER NOT NULL,
                repeat TEXT NOT NULL DEFAULT 'once',
                sent INTEGER NOT NULL DEFAULT 0,
                created_at INTEGER NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_due ON reminders (remind_at, sent)")


def add_reminder(user_id: int, text: str, remind_at: int, repeat: str = "once") -> int:
    """ثبت یک یادآور جدید؛ شناسه آن را برمی‌گرداند."""
    import time

    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO reminders (user_id, text, remind_at, repeat, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (user_id, text, remind_at, repeat, int(time.time())),
        )
        return cur.lastrowid


def list_reminders(user_id: int) -> list[dict]:
    """یادآورهای فعال (ارسال‌نشده) یک کاربر، به ترتیب زمان."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, user_id, text, remind_at, repeat FROM reminders"
            " WHERE user_id = ? AND sent = 0 ORDER BY remind_at",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def delete_reminder(reminder_id: int, user_id: int) -> bool:
    """حذف یک یادآور؛ فقط اگر متعلق به همان کاربر باشد."""
    with _connect() as conn:
        cur = conn.execute(
            "DELETE FROM reminders WHERE id = ? AND user_id = ?",
            (reminder_id, user_id),
        )
    return cur.rowcount > 0


def get_due_reminders() -> list[dict]:
    """یادآورهایی که زمانشان رسیده و هنوز ارسال نشده‌اند."""
    import time

    now = int(time.time())
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, user_id, text, remind_at, repeat FROM reminders"
            " WHERE remind_at <= ? AND sent = 0 ORDER BY remind_at",
            (now,),
        ).fetchall()
    return [dict(r) for r in rows]


def mark_sent(reminder_id: int) -> None:
    """علامت‌گذاری یادآور یک‌باره به‌عنوان ارسال‌شده."""
    with _connect() as conn:
        conn.execute("UPDATE reminders SET sent = 1 WHERE id = ?", (reminder_id,))


def reschedule_reminder(reminder_id: int, new_time: int) -> None:
    """جلو بردن یادآور روزانه به موعد بعدی."""
    with _connect() as conn:
        conn.execute(
            "UPDATE reminders SET remind_at = ? WHERE id = ?",
            (new_time, reminder_id),
        )


def export_reminders(user_id: int) -> str:
    """خروجی JSON از یادآورهای فعال یک کاربر (برای پشتیبان‌گیری)."""
    return json.dumps(list_reminders(user_id), ensure_ascii=False, indent=2)
