# -*- coding: utf-8 -*-
"""لایهٔ پایگاه‌داده (SQLite) برای تیکت‌های پشتیبانی.

جدول tickets:
    id            شمارهٔ تیکت (کلید اصلی، خودکار)
    user_id       شناسهٔ عددی تلگرام کاربر
    user_name     نام نمایشی کاربر
    first_message متن اولین پیام تیکت (برای نمایش در لیست)
    status        وضعیت: open | answered | closed
    created_at    زمان ایجاد
    updated_at    زمان آخرین تغییر

جدول messages:
    id          کلید اصلی
    ticket_id   شمارهٔ تیکت مربوطه
    sender      فرستنده: user | admin
    msg_type    نوع پیام: text | photo | document | video | voice | sticker
    text        متن پیام (یا کپشن فایل)
    file_id     شناسهٔ فایل تلگرام (برای ارسال مجدد عکس/فایل)
    created_at  زمان ارسال
"""

import sqlite3
from datetime import datetime

# وضعیت‌های تیکت
STATUS_OPEN = "open"          # باز
STATUS_ANSWERED = "answered"  # پاسخ داده شده
STATUS_CLOSED = "closed"      # بسته

STATUS_LABELS_FA = {
    STATUS_OPEN: "🟢 باز",
    STATUS_ANSWERED: "🟡 پاسخ داده شده",
    STATUS_CLOSED: "⚪ بسته",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    user_name TEXT NOT NULL DEFAULT '',
    first_message TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id),
    sender TEXT NOT NULL,
    msg_type TEXT NOT NULL DEFAULT 'text',
    text TEXT NOT NULL DEFAULT '',
    file_id TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tickets_user ON tickets(user_id);
CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status);
CREATE INDEX IF NOT EXISTS idx_messages_ticket ON messages(ticket_id);
"""


def _now() -> str:
    """زمان فعلی به فرمت خوانا (UTC)."""
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M")


class Database:
    """یک پوشش ساده روی SQLite برای تیکت‌ها."""

    def __init__(self, path: str):
        self.path = path
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self):
        self.conn.close()

    # ---------- تیکت‌ها ----------

    def create_ticket(self, user_id: int, user_name: str, first_message: str) -> int:
        """یک تیکت جدید می‌سازد و شمارهٔ آن را برمی‌گرداند."""
        now = _now()
        cur = self.conn.execute(
            "INSERT INTO tickets (user_id, user_name, first_message, status,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, user_name, first_message, STATUS_OPEN, now, now),
        )
        self.conn.commit()
        return cur.lastrowid

    def get_ticket(self, ticket_id: int):
        """یک تیکت را با شماره‌اش برمی‌گرداند (یا None)."""
        cur = self.conn.execute(
            "SELECT * FROM tickets WHERE id = ?", (ticket_id,)
        )
        return cur.fetchone()

    def get_user_open_ticket(self, user_id: int):
        """آخرین تیکت باز یا پاسخ‌داده‌شدهٔ کاربر را برمی‌گرداند (یا None)."""
        cur = self.conn.execute(
            "SELECT * FROM tickets WHERE user_id = ? AND status IN (?, ?)"
            " ORDER BY id DESC LIMIT 1",
            (user_id, STATUS_OPEN, STATUS_ANSWERED),
        )
        return cur.fetchone()

    def get_user_tickets(self, user_id: int, limit: int = 10):
        """تیکت‌های یک کاربر، از جدید به قدیم."""
        cur = self.conn.execute(
            "SELECT * FROM tickets WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        )
        return cur.fetchall()

    def get_tickets_by_status(self, status: str, limit: int = 20):
        """تیکت‌ها با یک وضعیت مشخص، از جدید به قدیم."""
        cur = self.conn.execute(
            "SELECT * FROM tickets WHERE status = ? ORDER BY id DESC LIMIT ?",
            (status, limit),
        )
        return cur.fetchall()

    def get_open_tickets(self, limit: int = 20):
        """تیکت‌های باز و پاسخ‌داده‌شده (یعنی بسته‌نشده‌ها)."""
        cur = self.conn.execute(
            "SELECT * FROM tickets WHERE status IN (?, ?) ORDER BY id DESC LIMIT ?",
            (STATUS_OPEN, STATUS_ANSWERED, limit),
        )
        return cur.fetchall()

    def set_status(self, ticket_id: int, status: str) -> bool:
        """وضعیت تیکت را عوض می‌کند. True اگر تیکت وجود داشت."""
        cur = self.conn.execute(
            "UPDATE tickets SET status = ?, updated_at = ? WHERE id = ?",
            (status, _now(), ticket_id),
        )
        self.conn.commit()
        return cur.rowcount > 0

    def touch(self, ticket_id: int):
        """زمان آخرین تغییر تیکت را به‌روز می‌کند."""
        self.conn.execute(
            "UPDATE tickets SET updated_at = ? WHERE id = ?", (_now(), ticket_id)
        )
        self.conn.commit()

    def count_by_status(self) -> dict:
        """تعداد تیکت‌ها به تفکیک وضعیت."""
        cur = self.conn.execute(
            "SELECT status, COUNT(*) AS n FROM tickets GROUP BY status"
        )
        counts = {STATUS_OPEN: 0, STATUS_ANSWERED: 0, STATUS_CLOSED: 0}
        for row in cur.fetchall():
            counts[row["status"]] = row["n"]
        counts["total"] = sum(counts.values())
        return counts

    # ---------- پیام‌ها ----------

    def add_message(
        self,
        ticket_id: int,
        sender: str,
        msg_type: str = "text",
        text: str = "",
        file_id: str | None = None,
    ) -> int:
        """یک پیام به تاریخچهٔ تیکت اضافه می‌کند."""
        cur = self.conn.execute(
            "INSERT INTO messages (ticket_id, sender, msg_type, text, file_id,"
            " created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (ticket_id, sender, msg_type, text, file_id, _now()),
        )
        self.conn.commit()
        self.touch(ticket_id)
        return cur.lastrowid

    def get_messages(self, ticket_id: int):
        """همهٔ پیام‌های یک تیکت، به ترتیب زمان."""
        cur = self.conn.execute(
            "SELECT * FROM messages WHERE ticket_id = ? ORDER BY id ASC",
            (ticket_id,),
        )
        return cur.fetchall()
