#!/usr/bin/env python3
"""دفترچه مخاطبین خط فرمان — ذخیره، جست‌وجو و خروجی گرفتن از مخاطبین.

فقط کتابخانه استاندارد پایتون + SQLite؛ بدون وابستگی خارجی.

مثال‌ها:
    python contacts.py add --name "علی رضایی" --phone 09123456789 --city تهران
    python contacts.py list
    python contacts.py search علی
    python contacts.py export --out contacts.csv
    python contacts.py delete 3
"""

import argparse
import csv
import re
import sqlite3
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "contacts.db"

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def to_latin_digits(text: str) -> str:
    return text.translate(FA_DIGITS).translate(AR_DIGITS)


def normalize_phone(phone: str) -> str:
    """تبدیل موبایل به شکل استاندارد 09xxxxxxxxx؛ نامعتبر = ValueError."""
    digits = re.sub(r"[\s\-()]", "", to_latin_digits(phone.strip()))
    if digits.startswith("+98"):
        digits = "0" + digits[3:]
    if digits.startswith("98") and len(digits) == 12:
        digits = "0" + digits[2:]
    if not re.fullmatch(r"09\d{9}", digits):
        raise ValueError(
            "شماره موبایل نامعتبر است؛ شکل درست: 09123456789 "
            "(یا +989123456789)"
        )
    return digits


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS contacts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            email TEXT DEFAULT '',
            city TEXT DEFAULT '',
            note TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        )"""
    )
    conn.commit()
    return conn


def cmd_add(args: argparse.Namespace) -> int:
    try:
        phone = normalize_phone(args.phone)
    except ValueError as exc:
        print(f"خطا: {exc}", file=sys.stderr)
        return 1
    if args.email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", args.email):
        print("خطا: ایمیل نامعتبر است.", file=sys.stderr)
        return 1
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO contacts (name, phone, email, city, note) "
            "VALUES (?, ?, ?, ?, ?)",
            (args.name.strip(), phone, args.email or "", args.city or "", args.note or ""),
        )
        conn.commit()
    print(f"✅ مخاطب ثبت شد (شناسه {cur.lastrowid}): {args.name} — {phone}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, name, phone, email, city, note FROM contacts ORDER BY name"
        ).fetchall()
    if not rows:
        print("دفترچه خالی است. با add مخاطب اضافه کنید.")
        return 0
    limit = args.limit
    print(f"{'شناسه':<6} {'نام':<20} {'موبایل':<14} {'شهر':<12} ایمیل")
    print("-" * 80)
    for row in rows[:limit] if limit else rows:
        print(f"{row[0]:<6} {row[1]:<20} {row[2]:<14} {row[4]:<12} {row[3]}")
    print(f"\nمجموع: {len(rows)} مخاطب")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    query = f"%{args.query}%"
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, name, phone, email, city, note FROM contacts "
            "WHERE name LIKE ? OR phone LIKE ? OR city LIKE ? OR note LIKE ? "
            "ORDER BY name",
            (query, query, query, query),
        ).fetchall()
    if not rows:
        print(f"چیزی برای «{args.query}» پیدا نشد.")
        return 0
    for row in rows:
        extra = f" | {row[4]}" if row[4] else ""
        note = f" | {row[5]}" if row[5] else ""
        print(f"[{row[0]}] {row[1]} — {row[2]}{extra} | {row[3]}{note}")
    print(f"\n{len(rows)} نتیجه")
    return 0


def cmd_delete(args: argparse.Namespace) -> int:
    with connect() as conn:
        cur = conn.execute("DELETE FROM contacts WHERE id = ?", (args.id,))
        conn.commit()
    if cur.rowcount == 0:
        print(f"مخاطبی با شناسه {args.id} پیدا نشد.", file=sys.stderr)
        return 1
    print(f"✅ مخاطب {args.id} حذف شد.")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, name, phone, email, city, note FROM contacts ORDER BY name"
        ).fetchall()
    out = Path(args.out)
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["شناسه", "نام", "موبایل", "ایمیل", "شهر", "یادداشت"])
        writer.writerows(rows)
    print(f"✅ {len(rows)} مخاطب در {out} ذخیره شد.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="دفترچه مخاطبین خط فرمان (SQLite)"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_add = sub.add_parser("add", help="افزودن مخاطب جدید")
    p_add.add_argument("--name", required=True, help="نام و نام خانوادگی")
    p_add.add_argument("--phone", required=True, help="موبایل (09123456789)")
    p_add.add_argument("--email", default="", help="ایمیل")
    p_add.add_argument("--city", default="", help="شهر")
    p_add.add_argument("--note", default="", help="یادداشت")
    p_add.set_defaults(func=cmd_add)

    p_list = sub.add_parser("list", help="نمایش همه مخاطبین")
    p_list.add_argument("--limit", type=int, default=0, help="حداکثر تعداد نمایش")
    p_list.set_defaults(func=cmd_list)

    p_search = sub.add_parser("search", help="جست‌وجو در مخاطبین")
    p_search.add_argument("query", help="عبارت جست‌وجو (نام، موبایل، شهر یا یادداشت)")
    p_search.set_defaults(func=cmd_search)

    p_delete = sub.add_parser("delete", help="حذف مخاطب با شناسه")
    p_delete.add_argument("id", type=int, help="شناسه مخاطب")
    p_delete.set_defaults(func=cmd_delete)

    p_export = sub.add_parser("export", help="خروجی CSV از مخاطبین")
    p_export.add_argument("--out", default="contacts.csv", help="مسیر فایل خروجی")
    p_export.set_defaults(func=cmd_export)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
