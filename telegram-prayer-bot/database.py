"""ذخیره شهر و اشتراک پیام صبحگاهی هر کاربر در SQLite."""

import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id    INTEGER PRIMARY KEY,
    city       TEXT    NOT NULL DEFAULT 'تهران',
    subscribed INTEGER NOT NULL DEFAULT 0
);
"""


def connect(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute(SCHEMA)
    conn.commit()
    return conn


def get_user(conn, user_id):
    """برمی‌گرداند: (city, subscribed) یا None اگر کاربر جدید باشد."""
    row = conn.execute(
        "SELECT city, subscribed FROM users WHERE user_id = ?", (user_id,)
    ).fetchone()
    if row is None:
        return None
    return row[0], bool(row[1])


def set_city(conn, user_id, city):
    conn.execute(
        "INSERT INTO users (user_id, city) VALUES (?, ?) "
        "ON CONFLICT(user_id) DO UPDATE SET city = excluded.city",
        (user_id, city),
    )
    conn.commit()


def set_subscribed(conn, user_id, subscribed):
    conn.execute(
        "INSERT INTO users (user_id, subscribed) VALUES (?, ?) "
        "ON CONFLICT(user_id) DO UPDATE SET subscribed = excluded.subscribed",
        (user_id, 1 if subscribed else 0),
    )
    conn.commit()


def list_subscribers(conn):
    """لیست (user_id, city) کاربرانی که پیام صبحگاهی فعال دارند."""
    return conn.execute(
        "SELECT user_id, city FROM users WHERE subscribed = 1"
    ).fetchall()
