# ذخیره‌سازی هشدارهای قیمت در SQLite — هشدارها با ری‌استارت ربات از بین نمی‌روند

import sqlite3
from datetime import datetime, timezone


class AlertDB:
    """مدیریت هشدارهای قیمت در یک فایل SQLite محلی."""

    def __init__(self, path: str = "alerts.db") -> None:
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS alerts (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id      INTEGER NOT NULL,
                coin_id      TEXT    NOT NULL,
                coin_name    TEXT    NOT NULL,
                target_price REAL    NOT NULL,
                direction    TEXT    NOT NULL CHECK (direction IN ('above', 'below')),
                created_at   TEXT    NOT NULL
            )
            """
        )
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_alerts_user ON alerts (user_id)")
        self._conn.commit()

    def add_alert(self, user_id: int, coin_id: str, coin_name: str,
                  target_price: float, direction: str) -> int:
        """یک هشدار جدید ثبت می‌کند و شناسه آن را برمی‌گرداند."""
        cursor = self._conn.execute(
            "INSERT INTO alerts (user_id, coin_id, coin_name, target_price, direction, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                user_id,
                coin_id,
                coin_name,
                target_price,
                direction,
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            ),
        )
        self._conn.commit()
        return cursor.lastrowid

    def list_alerts(self, user_id: int) -> list[dict]:
        """هشدارهای فعال یک کاربر را برمی‌گرداند."""
        rows = self._conn.execute(
            "SELECT * FROM alerts WHERE user_id = ? ORDER BY id", (user_id,)
        ).fetchall()
        return [dict(row) for row in rows]

    def list_all_alerts(self) -> list[dict]:
        """همه هشدارهای فعال (همه کاربران) را برمی‌گرداند — برای بررسی دوره‌ای."""
        rows = self._conn.execute("SELECT * FROM alerts ORDER BY id").fetchall()
        return [dict(row) for row in rows]

    def remove_alert(self, user_id: int, alert_id: int) -> bool:
        """یک هشدار را حذف می‌کند؛ اگر هشدار متعلق به کاربر نباشد False برمی‌گرداند."""
        cursor = self._conn.execute(
            "DELETE FROM alerts WHERE id = ? AND user_id = ?", (alert_id, user_id)
        )
        self._conn.commit()
        return cursor.rowcount > 0

    def close(self) -> None:
        self._conn.close()
