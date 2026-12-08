#!/usr/bin/env python3
"""ابزار خط فرمان ثبت زمان کار روی پروژه‌ها.

زمان شروع و پایان کار روی هر پروژه را ثبت می‌کند و گزارش روزانه، هفتگی و
ماهانه می‌دهد. داده‌ها در SQLite ذخیره می‌شوند؛ به‌صورت پیش‌فرض در پوشه خانگی
کاربر (~/.time-tracker/time_tracker.db) تا پوشه پروژه تمیز بماند.

مثال‌ها:
    python tracker.py start "سایت فروشگاهی"
    python tracker.py stop
    python tracker.py status
    python tracker.py report --week
    python tracker.py report --project "سایت فروشگاهی" --month
    python tracker.py export --out report.csv
"""

import argparse
import csv
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

DEFAULT_DB = Path.home() / ".time-tracker" / "time_tracker.db"


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project TEXT NOT NULL,
            start TEXT NOT NULL,
            end TEXT,
            note TEXT
        )
        """
    )
    return conn


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value)


def fmt_duration(seconds: float) -> str:
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def cmd_start(conn: sqlite3.Connection, project: str, note: str | None) -> int:
    open_row = conn.execute(
        "SELECT id, project FROM sessions WHERE end IS NULL"
    ).fetchone()
    if open_row:
        print(f"خطا: یک نشست باز برای «{open_row[1]}» وجود دارد؛ اول stop بزنید.")
        return 1
    conn.execute(
        "INSERT INTO sessions (project, start, note) VALUES (?, ?, ?)",
        (project, datetime.now().isoformat(timespec="seconds"), note),
    )
    conn.commit()
    print(f"⏱ شروع ثبت زمان برای «{project}»")
    return 0


def cmd_stop(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT id, project, start FROM sessions WHERE end IS NULL"
    ).fetchone()
    if not row:
        print("هیچ نشست بازی وجود ندارد.")
        return 1
    end = datetime.now()
    duration = (end - parse_time(row[2])).total_seconds()
    conn.execute(
        "UPDATE sessions SET end = ? WHERE id = ?", (end.isoformat(timespec="seconds"), row[0])
    )
    conn.commit()
    print(f"✅ «{row[1]}» متوقف شد — مدت: {fmt_duration(duration)}")
    return 0


def cmd_status(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT project, start, note FROM sessions WHERE end IS NULL"
    ).fetchone()
    if not row:
        print("در حال حاضر روی چیزی کار نمی‌کنید.")
        return 0
    elapsed = (datetime.now() - parse_time(row[1])).total_seconds()
    print(f"▶ در حال کار روی «{row[0]}» — گذشته: {fmt_duration(elapsed)}")
    if row[2]:
        print(f"یادداشت: {row[2]}")
    return 0


def period_bounds(period: str) -> tuple[datetime, datetime]:
    now = datetime.now()
    if period == "today":
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "week":
        start = (now - timedelta(days=now.weekday())).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
    else:  # month
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return start, now


def cmd_report(conn: sqlite3.Connection, period: str, project: str | None) -> int:
    start, end = period_bounds(period)
    query = (
        "SELECT project, start, end FROM sessions"
        " WHERE start >= ? AND start <= ? AND end IS NOT NULL"
    )
    params: list = [start.isoformat(), end.isoformat()]
    if project:
        query += " AND project = ?"
        params.append(project)
    rows = conn.execute(query, params).fetchall()
    totals: dict[str, float] = {}
    for proj, s, e in rows:
        totals[proj] = totals.get(proj, 0.0) + (
            parse_time(e) - parse_time(s)
        ).total_seconds()
    if not totals:
        print("در این بازه هیچ نشست تکمیل‌شده‌ای ثبت نشده است.")
        return 0
    print(f"📊 گزارش {period} ({start.date()} تا {end.date()}):")
    grand = 0.0
    for proj, secs in sorted(totals.items(), key=lambda kv: -kv[1]):
        grand += secs
        print(f"  {proj}: {fmt_duration(secs)}")
    print(f"جمع کل: {fmt_duration(grand)}")
    return 0


def cmd_projects(conn: sqlite3.Connection) -> int:
    rows = conn.execute(
        "SELECT DISTINCT project FROM sessions ORDER BY project"
    ).fetchall()
    if not rows:
        print("هنوز پروژه‌ای ثبت نشده است.")
        return 0
    for (proj,) in rows:
        print(f"- {proj}")
    return 0


def cmd_export(conn: sqlite3.Connection, out_path: Path) -> int:
    rows = conn.execute(
        "SELECT project, start, end, note FROM sessions ORDER BY start"
    ).fetchall()
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["project", "start", "end", "duration_h", "note"])
        for proj, s, e, note in rows:
            hours = ""
            if e:
                hours = round(
                    (parse_time(e) - parse_time(s)).total_seconds() / 3600, 2
                )
            writer.writerow([proj, s, e or "", hours, note or ""])
    print(f"📄 خروجی CSV در {out_path} ذخیره شد ({len(rows)} نشست).")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="ثبت زمان کار روی پروژه‌ها (تایم‌ترکر خط فرمان)"
    )
    parser.add_argument("--db", type=Path, default=DEFAULT_DB,
                        help="مسیر فایل دیتابیس (پیش‌فرض: ~/.time-tracker/time_tracker.db)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_start = sub.add_parser("start", help="شروع ثبت زمان برای یک پروژه")
    p_start.add_argument("project", help="نام پروژه")
    p_start.add_argument("--note", help="یادداشت کوتاه")

    sub.add_parser("stop", help="توقف نشست جاری")
    sub.add_parser("status", help="نمایش نشست جاری")
    sub.add_parser("projects", help="فهرست پروژه‌ها")

    p_report = sub.add_parser("report", help="گزارش زمان")
    group = p_report.add_mutually_exclusive_group()
    group.add_argument("--today", action="store_const", const="today",
                       dest="period", help="فقط امروز (پیش‌فرض)")
    group.add_argument("--week", action="store_const", const="week",
                       dest="period", help="این هفته")
    group.add_argument("--month", action="store_const", const="month",
                       dest="period", help="این ماه")
    p_report.set_defaults(period="today")
    p_report.add_argument("--project", help="فقط یک پروژه خاص")

    p_export = sub.add_parser("export", help="خروجی CSV همه نشست‌ها")
    p_export.add_argument("--out", type=Path, default=Path("time-report.csv"))
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    conn = connect(args.db)
    try:
        if args.command == "start":
            return cmd_start(conn, args.project, args.note)
        if args.command == "stop":
            return cmd_stop(conn)
        if args.command == "status":
            return cmd_status(conn)
        if args.command == "report":
            return cmd_report(conn, args.period, args.project)
        if args.command == "projects":
            return cmd_projects(conn)
        if args.command == "export":
            return cmd_export(conn, args.out)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
