"""ربات حضور و غیاب تلگرام — aiogram 3 + SQLite

مدیر کلاس/تیم یک جلسه حضور برای امروز می‌سازد و اعضا با یک دکمه
حضورشان را ثبت می‌کنند؛ گزارش حاضر/غایب و آمار ماهانه هم دارد.
"""

import asyncio
import json
import logging
import sqlite3
from datetime import date

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

logging.basicConfig(level=logging.INFO)

with open("config.json", encoding="utf-8") as f:
    CONFIG = json.load(f)

TOKEN = CONFIG["bot_token"]
DB_PATH = CONFIG.get("db_path", "attendance.db")

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def to_en_digits(text: str) -> str:
    """ارقام فارسی/عربی را به انگلیسی تبدیل می‌کند."""
    return text.translate(FA_DIGITS).translate(AR_DIGITS)


def today_str() -> str:
    return date.today().isoformat()


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS members (
                user_id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                joined_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_date TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS attendance (
                session_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                marked_at TEXT NOT NULL,
                PRIMARY KEY (session_id, user_id)
            );
            """
        )


def get_member(user_id: int):
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM members WHERE user_id = ?", (user_id,)
        ).fetchone()


def register_member(user_id: int, name: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO members (user_id, name, joined_at)"
            " VALUES (?, ?, ?)",
            (user_id, name, today_str()),
        )


def get_today_session():
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM sessions WHERE session_date = ?", (today_str(),)
        ).fetchone()


def create_session(title: str):
    with connect() as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO sessions (session_date, title, created_at)"
            " VALUES (?, ?, ?)",
            (today_str(), title, today_str()),
        )
        if cur.rowcount == 0:
            return None
        return conn.execute(
            "SELECT * FROM sessions WHERE session_date = ?", (today_str(),)
        ).fetchone()


def mark_present(user_id: int) -> str:
    """حضور کاربر در جلسه امروز را ثبت می‌کند. نتیجه: ok / no-session / already."""
    session = get_today_session()
    if session is None:
        return "no-session"
    with connect() as conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO attendance (session_id, user_id, marked_at)"
            " VALUES (?, ?, ?)",
            (session["id"], user_id, today_str()),
        )
        return "ok" if cur.rowcount else "already"


def today_report():
    session = get_today_session()
    if session is None:
        return None, [], []
    with connect() as conn:
        members = conn.execute("SELECT * FROM members ORDER BY name").fetchall()
        present_ids = {
            row["user_id"]
            for row in conn.execute(
                "SELECT user_id FROM attendance WHERE session_id = ?",
                (session["id"],),
            )
        }
    present = [m for m in members if m["user_id"] in present_ids]
    absent = [m for m in members if m["user_id"] not in present_ids]
    return session, present, absent


def present_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ حاضر هستم", callback_data="present")]
        ]
    )


HELP_TEXT = (
    "📋 *ربات حضور و غیاب*\n\n"
    "مدیر جلسه امروز را می‌سازد و اعضا با دکمه «حاضر هستم» حضورشان را ثبت می‌کنند.\n\n"
    "دستورها:\n"
    "• /new [عنوان] — ساخت جلسه امروز (مثلاً: /new کلاس ریاضی)\n"
    "• /join [نام] — ثبت‌نام در لیست اعضا\n"
    "• /present — ثبت حضور در جلسه امروز\n"
    "• /report — گزارش حاضرها و غایب‌های امروز\n"
    "• /members — لیست اعضا\n"
    "• /stats — آمار حضور هر عضو در ۳۰ روز گذشته"
)

bot = Bot(token=TOKEN)
dp = Dispatcher()


@dp.message(Command("start"))
async def cmd_start(message: Message):
    await message.answer(HELP_TEXT, parse_mode="Markdown")


@dp.message(Command("new"))
async def cmd_new(message: Message):
    title = message.text.replace("/new", "", 1).strip() or "جلسه امروز"
    session = create_session(title)
    if session is None:
        await message.answer(
            "⚠️ جلسه امروز قبلاً ساخته شده است. برای ثبت حضور از /present استفاده کنید."
        )
        return
    await message.answer(
        f"📋 جلسه «{title}» برای امروز ({today_str()}) ساخته شد.\n"
        "اعضا با دکمه زیر حضورشان را ثبت کنند:",
        reply_markup=present_keyboard(),
    )


@dp.message(Command("join"))
async def cmd_join(message: Message):
    name = message.text.replace("/join", "", 1).strip()
    if not name:
        name = message.from_user.full_name
    register_member(message.from_user.id, name)
    await message.answer(f"✅ «{name}» در لیست اعضا ثبت شد.")


@dp.message(Command("present"))
async def cmd_present(message: Message):
    if get_member(message.from_user.id) is None:
        register_member(message.from_user.id, message.from_user.full_name)
    result = mark_present(message.from_user.id)
    if result == "no-session":
        await message.answer(
            "⚠️ هنوز جلسه‌ای برای امروز ساخته نشده است. مدیر باید اول /new را بزند."
        )
    elif result == "already":
        await message.answer("✅ حضور شما قبلاً ثبت شده است.")
    else:
        await message.answer("✅ حضور شما ثبت شد. موفق باشید! 🌟")


@dp.callback_query(F.data == "present")
async def cb_present(callback: CallbackQuery):
    if get_member(callback.from_user.id) is None:
        register_member(callback.from_user.id, callback.from_user.full_name)
    result = mark_present(callback.from_user.id)
    if result == "no-session":
        await callback.answer("هنوز جلسه‌ای ساخته نشده است.", show_alert=True)
    elif result == "already":
        await callback.answer("حضور شما قبلاً ثبت شده است.")
    else:
        await callback.answer("✅ حضور شما ثبت شد!")


@dp.message(Command("report"))
async def cmd_report(message: Message):
    session, present, absent = today_report()
    if session is None:
        await message.answer("⚠️ هنوز جلسه‌ای برای امروز ساخته نشده است.")
        return
    lines = [
        f"📋 گزارش جلسه «{session['title']}» — {session['session_date']}",
        "",
        f"✅ حاضرها ({len(present)} نفر):",
    ]
    lines += [f"  • {m['name']}" for m in present] or ["  — کسی حاضر نشده است"]
    lines += ["", f"❌ غایب‌ها ({len(absent)} نفر):"]
    lines += [f"  • {m['name']}" for m in absent] or ["  — همه حاضرند! 🎉"]
    await message.answer("\n".join(lines))


@dp.message(Command("members"))
async def cmd_members(message: Message):
    with connect() as conn:
        members = conn.execute("SELECT * FROM members ORDER BY name").fetchall()
    if not members:
        await message.answer("هنوز عضوی ثبت نشده است. با /join ثبت‌نام کنید.")
        return
    lines = [f"👥 اعضا ({len(members)} نفر):"]
    lines += [f"  {i}. {m['name']}" for i, m in enumerate(members, 1)]
    await message.answer("\n".join(lines))


@dp.message(Command("stats"))
async def cmd_stats(message: Message):
    with connect() as conn:
        members = conn.execute("SELECT * FROM members ORDER BY name").fetchall()
        total = conn.execute(
            "SELECT COUNT(*) AS c FROM sessions"
            " WHERE session_date >= date('now', '-30 days')"
        ).fetchone()["c"]
        rows = conn.execute(
            "SELECT m.name AS name, COUNT(a.user_id) AS attended"
            " FROM members m LEFT JOIN attendance a ON a.user_id = m.user_id"
            " LEFT JOIN sessions s ON s.id = a.session_id"
            " AND s.session_date >= date('now', '-30 days')"
            " GROUP BY m.user_id ORDER BY attended DESC"
        ).fetchall()
    if total == 0:
        await message.answer("در ۳۰ روز گذشته جلسه‌ای برگزار نشده است.")
        return
    lines = [f"📊 آمار حضور ۳۰ روز گذشته (از {total} جلسه):"]
    for row in rows:
        pct = round(row["attended"] * 100 / total) if total else 0
        lines.append(f"  • {row['name']}: {row['attended']} جلسه — {pct}٪")
    await message.answer("\n".join(lines))


async def main():
    init_db()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
