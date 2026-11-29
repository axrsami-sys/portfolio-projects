"""ذخیره نتایج کوییز در SQLite و جدول رتبه‌بندی."""
import os
import sqlite3

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results.db")


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            username TEXT DEFAULT '',
            quiz_id TEXT NOT NULL,
            score INTEGER NOT NULL,
            total INTEGER NOT NULL,
            finished_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_results_quiz ON results (quiz_id, score DESC)")
    conn.commit()
    return conn


def save_result(user_id: int, username: str, quiz_id: str, score: int, total: int) -> None:
    """نتیجه یک آزمون کامل را ذخیره می‌کند."""
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO results (user_id, username, quiz_id, score, total) VALUES (?, ?, ?, ?, ?)",
            (user_id, username or "", quiz_id, score, total),
        )
        conn.commit()
    finally:
        conn.close()


def leaderboard(quiz_id: str, limit: int = 10) -> list[tuple[str, int, int]]:
    """بهترین نتیجه هر کاربر در یک کوییز؛ مرتب بر اساس امتیاز."""
    conn = _connect()
    try:
        rows = conn.execute(
            """
            SELECT username, MAX(score) AS best, total
            FROM results WHERE quiz_id = ?
            GROUP BY user_id ORDER BY best DESC, MAX(finished_at) ASC LIMIT ?
            """,
            (quiz_id, limit),
        ).fetchall()
        return [(name or "کاربر", score, total) for name, score, total in rows]
    finally:
        conn.close()


def user_best(user_id: int, quiz_id: str) -> tuple[int, int] | None:
    """بهترین نتیجه خود کاربر در یک کوییز؛ None اگر هنوز شرکت نکرده."""
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT MAX(score), total FROM results WHERE user_id = ? AND quiz_id = ?",
            (user_id, quiz_id),
        ).fetchone()
        if row and row[0] is not None:
            return row[0], row[1]
        return None
    finally:
        conn.close()
