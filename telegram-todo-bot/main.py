"""
ربات تلگرام مدیریت کارها (To-Do) با aiogram 3

قابلیت‌ها:
- افزودن کار با متن ساده یا با تاریخ سررسید (مثلاً: خرید نان | فردا)
- لیست کارهای باز با دکمه «انجام شد» و «حذف» زیر هر کار
- لیست کارهای انجام‌شده و پاک‌کردن همه‌ی آن‌ها
- جست‌وجو در کارها
- یادآوری خودکار کارهای سررسیدشده (هر دقیقه بررسی می‌شود)
- ذخیره‌سازی در SQLite (بدون نیاز به دیتابیس جدا)

اجرا:
    1. فایل config.json را از روی config.example.json بسازید و توکن ربات را بگذارید.
    2. pip install -r requirements.txt
    3. python main.py
"""

import asyncio
import json
import logging
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandObject
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "tasks.db"

CONFIG_PATH = BASE_DIR / "config.json"
if not CONFIG_PATH.exists():
    # برای تست import و بررسی کد، نمونه پیکربندی استفاده می‌شود؛
    # برای اجرای واقعی باید config.json با توکن واقعی ساخته شود.
    CONFIG_PATH = BASE_DIR / "config.example.json"

with open(CONFIG_PATH, encoding="utf-8") as f:
    CONFIG = json.load(f)

BOT_TOKEN: str = CONFIG["bot_token"]
ADMIN_IDS: set[int] = set(CONFIG.get("admin_ids", []))

# اعداد فارسی/عربی را به لاتین تبدیل می‌کند تا تاریخ‌ها قابل پارس باشند.
FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "0123456789" * 2)


def normalize_digits(text: str) -> str:
    return text.translate(FA_DIGITS)


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                due_at TEXT,
                done INTEGER NOT NULL DEFAULT 0,
                reminded INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def add_task(user_id: int, title: str, due_at: datetime | None) -> int:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "INSERT INTO tasks (user_id, title, due_at, created_at) VALUES (?, ?, ?, ?)",
            (
                user_id,
                title,
                due_at.isoformat() if due_at else None,
                datetime.now().isoformat(),
            ),
        )
        conn.commit()
        return cur.lastrowid


def list_tasks(user_id: int, done: bool = False) -> list[dict]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM tasks WHERE user_id = ? AND done = ? ORDER BY due_at IS NULL, due_at, id",
            (user_id, 1 if done else 0),
        ).fetchall()
    return [dict(r) for r in rows]


def set_done(task_id: int, user_id: int) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "UPDATE tasks SET done = 1 WHERE id = ? AND user_id = ?",
            (task_id, user_id),
        )
        conn.commit()
        return cur.rowcount > 0


def delete_task(task_id: int, user_id: int) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "DELETE FROM tasks WHERE id = ? AND user_id = ?", (task_id, user_id)
        )
        conn.commit()
        return cur.rowcount > 0


def clear_done(user_id: int) -> int:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "DELETE FROM tasks WHERE user_id = ? AND done = 1", (user_id,)
        )
        conn.commit()
        return cur.rowcount


def due_tasks() -> list[dict]:
    """کارهای باز که سررسیدشان رسیده و هنوز یادآوری نشده‌اند."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM tasks WHERE done = 0 AND reminded = 0 "
            "AND due_at IS NOT NULL AND due_at <= ?",
            (datetime.now().isoformat(),),
        ).fetchall()
    return [dict(r) for r in rows]


def mark_reminded(task_id: int) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("UPDATE tasks SET reminded = 1 WHERE id = ?", (task_id,))
        conn.commit()


def parse_due(text: str) -> tuple[str, datetime | None]:
    """متن «عنوان | فردا ۱۸:۰۰» را به (عنوان، زمان سررسید) تبدیل می‌کند.

    قالب‌های پشتیبانی‌شده برای بخش دوم:
    - «امروز ۱۸:۰۰» / «فردا ۹:۳۰» / «۱۸:۰۰» (امروز)
    - «۱۴۰۵/۰۹/۰۷ ۱۸:۰۰» یا «1405-09-07 18:00» (تاریخ شمسی؛ سال را به میلادی
      تبدیل نمی‌کند — فقط برای نمایش ذخیره می‌شود، پس تاریخ میلادی بدهید
      یا از «امروز/فردا» استفاده کنید.)
    """
    if "|" not in text:
        return text.strip(), None
    title, _, due_raw = text.partition("|")
    due_raw = normalize_digits(due_raw.strip())
    now = datetime.now()
    m = re.match(r"^(امروز|فردا)?\s*(\d{1,2}):(\d{2})$", due_raw)
    if m:
        day_word, hh, mm = m.group(1), int(m.group(2)), int(m.group(3))
        base = now + timedelta(days=1) if day_word == "فردا" else now
        return title.strip(), base.replace(hour=hh, minute=mm, second=0, microsecond=0)
    m = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:\s+(\d{1,2}):(\d{2}))?$", due_raw)
    if m:
        year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
        hh = int(m.group(4) or 9)
        mm = int(m.group(5) or 0)
        try:
            return title.strip(), datetime(year, month, day, hh, mm)
        except ValueError:
            return title.strip(), None
    return title.strip(), None


def task_keyboard(task_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ انجام شد", callback_data=f"done:{task_id}"),
                InlineKeyboardButton(text="🗑 حذف", callback_data=f"del:{task_id}"),
            ]
        ]
    )


def format_task(task: dict, index: int) -> str:
    due = ""
    if task["due_at"]:
        due_dt = datetime.fromisoformat(task["due_at"])
        due = f" ⏰ {due_dt.strftime('%Y-%m-%d %H:%M')}"
    return f"{index}. {task['title']}{due}"


dp = Dispatcher()


@dp.message(Command("start"))
async def cmd_start(message: Message) -> None:
    await message.answer(
        "👋 سلام! من ربات مدیریت کارهای توام.\n\n"
        "📌 برای افزودن کار، فقط متن کار را بفرست؛ مثلاً:\n"
        "<code>خرید نان</code>\n"
        "یا با سررسید:\n"
        "<code>تماس با آقای رضایی | فردا ۱۰:۰۰</code>\n\n"
        "دستورها:\n"
        "/list — لیست کارهای باز\n"
        "/done_list — کارهای انجام‌شده\n"
        "/clear_done — پاک‌کردن کارهای انجام‌شده\n"
        "/search &lt;کلمه&gt; — جست‌وجو در کارها"
    )


@dp.message(Command("list"))
async def cmd_list(message: Message) -> None:
    tasks = list_tasks(message.from_user.id)
    if not tasks:
        await message.answer("🎉 هیچ کار بازی نداری! یک کار جدید بفرست.")
        return
    for i, task in enumerate(tasks, 1):
        await message.answer(
            format_task(task, i), reply_markup=task_keyboard(task["id"])
        )


@dp.message(Command("done_list"))
async def cmd_done_list(message: Message) -> None:
    tasks = list_tasks(message.from_user.id, done=True)
    if not tasks:
        await message.answer("هنوز کاری را کامل نکرده‌ای.")
        return
    text = "✅ کارهای انجام‌شده:\n\n" + "\n".join(
        format_task(t, i) for i, t in enumerate(tasks, 1)
    )
    await message.answer(text)


@dp.message(Command("clear_done"))
async def cmd_clear_done(message: Message) -> None:
    count = clear_done(message.from_user.id)
    await message.answer(f"🧹 {count} کار انجام‌شده پاک شد.")


@dp.message(Command("search"))
async def cmd_search(message: Message, command: CommandObject) -> None:
    query = (command.args or "").strip()
    if not query:
        await message.answer("مثال: <code>/search نان</code>")
        return
    tasks = [t for t in list_tasks(message.from_user.id) if query in t["title"]]
    tasks += [t for t in list_tasks(message.from_user.id, done=True) if query in t["title"]]
    if not tasks:
        await message.answer(f"چیزی با «{query}» پیدا نشد.")
        return
    text = f"🔍 نتایج «{query}»:\n\n" + "\n".join(
        format_task(t, i) for i, t in enumerate(tasks, 1)
    )
    await message.answer(text)


@dp.message(F.text)
async def add_task_handler(message: Message) -> None:
    title, due_at = parse_due(message.text)
    if not title:
        await message.answer("متن کار خالی است؛ یک کار بنویس.")
        return
    task_id = add_task(message.from_user.id, title, due_at)
    due_text = (
        f"\n⏰ سررسید: {due_at.strftime('%Y-%m-%d %H:%M')}" if due_at else ""
    )
    await message.answer(
        f"✅ کار ثبت شد:\n{title}{due_text}",
        reply_markup=task_keyboard(task_id),
    )


@dp.callback_query(F.data.startswith("done:"))
async def cb_done(callback: CallbackQuery) -> None:
    task_id = int(callback.data.split(":", 1)[1])
    if set_done(task_id, callback.from_user.id):
        await callback.message.edit_text(
            callback.message.text + "\n\n✅ انجام شد"
        )
        await callback.answer("آفرین! انجام شد ✅")
    else:
        await callback.answer("این کار پیدا نشد.", show_alert=True)


@dp.callback_query(F.data.startswith("del:"))
async def cb_delete(callback: CallbackQuery) -> None:
    task_id = int(callback.data.split(":", 1)[1])
    if delete_task(task_id, callback.from_user.id):
        await callback.message.edit_text("🗑 کار حذف شد.")
        await callback.answer("حذف شد.")
    else:
        await callback.answer("این کار پیدا نشد.", show_alert=True)


async def reminder_loop(bot: Bot) -> None:
    """هر ۶۰ ثانیه کارهای سررسیدشده را یادآوری می‌کند."""
    while True:
        await asyncio.sleep(60)
        for task in due_tasks():
            try:
                await bot.send_message(
                    task["user_id"],
                    f"⏰ یادآوری: «{task['title']}» سررسید شد!",
                )
                mark_reminded(task["id"])
            except Exception as exc:  # کاربر ربات را بلاک کرده باشد
                logger.warning("reminder failed for %s: %s", task["user_id"], exc)
                mark_reminded(task["id"])


async def main() -> None:
    init_db()
    bot = Bot(token=BOT_TOKEN)
    asyncio.create_task(reminder_loop(bot))
    logger.info("Todo bot started.")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
