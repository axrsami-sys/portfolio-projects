"""ربات عادت‌ساز تلگرام — پیگیری عادت‌های روزانه با زنجیره (streak) و آمار.

اجرا:
    1. config.json را از روی config.example.json بسازید و توکن ربات را بگذارید.
    2. pip install -r requirements.txt
    3. python bot.py
"""

import asyncio
import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

import aiosqlite
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "habits.db"
CONFIG_PATH = BASE_DIR / "config.json"

router = Router()


class AddHabit(StatesGroup):
    waiting_name = State()
    waiting_target = State()


# ---------- پایگاه داده ----------

async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """CREATE TABLE IF NOT EXISTS habits (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   user_id INTEGER NOT NULL,
                   name TEXT NOT NULL,
                   target INTEGER NOT NULL DEFAULT 1,
                   created_at TEXT NOT NULL
               )"""
        )
        await db.execute(
            """CREATE TABLE IF NOT EXISTS checkins (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   habit_id INTEGER NOT NULL,
                   user_id INTEGER NOT NULL,
                   check_date TEXT NOT NULL,
                   count INTEGER NOT NULL DEFAULT 1,
                   UNIQUE (habit_id, check_date)
               )"""
        )
        await db.commit()


async def get_habits(user_id: int) -> list[sqlite3.Row]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = sqlite3.Row
        async with db.execute(
            "SELECT * FROM habits WHERE user_id = ? ORDER BY id", (user_id,)
        ) as cur:
            return await cur.fetchall()


async def get_checkin_count(habit_id: int, check_date: str) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT count FROM checkins WHERE habit_id = ? AND check_date = ?",
            (habit_id, check_date),
        ) as cur:
            row = await cur.fetchone()
            return row[0] if row else 0


def calc_streak(dates: list[str]) -> int:
    """تعداد روزهای پیاپی انجام عادت تا امروز (یا دیروز اگر امروز هنوز انجام نشده)."""
    done = set(dates)
    today = date.today()
    cursor = today if today.isoformat() in done else today - timedelta(days=1)
    streak = 0
    while cursor.isoformat() in done:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


# ---------- کیبوردها ----------

def today_keyboard(habits, today_counts: dict[int, int]) -> InlineKeyboardMarkup:
    buttons = []
    for habit in habits:
        done = today_counts.get(habit["id"], 0)
        mark = "✅" if done >= habit["target"] else "⬜"
        buttons.append(
            [
                InlineKeyboardButton(
                    text=f"{mark} {habit['name']} ({done}/{habit['target']})",
                    callback_data=f"done:{habit['id']}",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=buttons)


# ---------- هندلرها ----------

@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(
        "👋 سلام! من ربات عادت‌ساز هستم.\n\n"
        "عادت‌های روزانه‌ات را ثبت کن و هر روز با یک ضربه تیک بزن؛ "
        "زنجیره‌ات (چند روز پیاپی) را هم نگه می‌دارم تا انگیزه‌ات نگیرد.\n\n"
        "دستورها:\n"
        "/add — افزودن عادت جدید\n"
        "/today — عادت‌های امروز و تیک زدن\n"
        "/stats — آمار و زنجیره عادت‌ها\n"
        "/list — فهرست عادت‌ها و حذف\n"
        "/help — راهنما"
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "📖 راهنما\n\n"
        "۱. با /add یک عادت بساز؛ مثلاً «ورزش» با هدف روزانه ۱ بار.\n"
        "۲. هر روز با /today روی عادت ضربه بزن تا تیک بخورد.\n"
        "۳. با /stats زنجیره روزهای پیاپی و تعداد کل انجام‌ها را ببین.\n\n"
        "💡 اگر هدفت بیش از ۱ بار در روز است (مثلاً ۸ لیوان آب)، "
        "هنگام ساخت عادت هدف را همان عدد بگذار و هر بار یک ضربه بزن."
    )


@router.message(Command("add"))
async def cmd_add(message: Message, state: FSMContext) -> None:
    await state.set_state(AddHabit.waiting_name)
    await message.answer("📝 نام عادت جدید چیست؟\nمثلاً: ورزش، مطالعه، آب خوردن")


@router.message(AddHabit.waiting_name)
async def add_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()
    if not name:
        await message.answer("نام عادت خالی است؛ دوباره بنویس.")
        return
    if len(name) > 60:
        await message.answer("نام عادت خیلی طولانی است؛ کوتاه‌تر بنویس.")
        return
    await state.update_data(name=name)
    await state.set_state(AddHabit.waiting_target)
    await message.answer(
        "🎯 این عادت را در روز چند بار می‌خواهی انجام دهی؟\n"
        "یک عدد بفرست (پیش‌فرض: ۱). برای همان ۱ بار، فقط عدد ۱ را بفرست."
    )


@router.message(AddHabit.waiting_target)
async def add_target(message: Message, state: FSMContext) -> None:
    text = (message.text or "").strip()
    fa_digits = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
    try:
        target = int(text.translate(fa_digits))
    except ValueError:
        await message.answer("عدد معتبر بفرست؛ مثلاً ۱ یا 3.")
        return
    if not 1 <= target <= 50:
        await message.answer("هدف باید بین ۱ تا ۵۰ باشد.")
        return
    data = await state.get_data()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO habits (user_id, name, target, created_at) VALUES (?, ?, ?, ?)",
            (message.from_user.id, data["name"], target, date.today().isoformat()),
        )
        await db.commit()
    await state.clear()
    await message.answer(
        f"✅ عادت «{data['name']}» با هدف روزانه {target} بار ساخته شد.\n"
        "با /today می‌توانی همین امروز تیک بزنی."
    )


@router.message(Command("today"))
async def cmd_today(message: Message) -> None:
    habits = await get_habits(message.from_user.id)
    if not habits:
        await message.answer("هنوز عادتی نساخته‌ای. با /add شروع کن 🌱")
        return
    today = date.today().isoformat()
    counts = {h["id"]: await get_checkin_count(h["id"], today) for h in habits}
    await message.answer(
        f"📅 عادت‌های امروز ({date.today().strftime('%Y-%m-%d')}):\n"
        "روی هر عادت ضربه بزن تا یک بار ثبت شود.",
        reply_markup=today_keyboard(habits, counts),
    )


@router.callback_query(F.data.startswith("done:"))
async def cb_done(callback: CallbackQuery) -> None:
    habit_id = int(callback.data.split(":", 1)[1])
    user_id = callback.from_user.id
    today = date.today().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = sqlite3.Row
        async with db.execute(
            "SELECT * FROM habits WHERE id = ? AND user_id = ?", (habit_id, user_id)
        ) as cur:
            habit = await cur.fetchone()
        if habit is None:
            await callback.answer("این عادت پیدا نشد.", show_alert=True)
            return
        await db.execute(
            """INSERT INTO checkins (habit_id, user_id, check_date, count)
               VALUES (?, ?, ?, 1)
               ON CONFLICT(habit_id, check_date)
               DO UPDATE SET count = count + 1""",
            (habit_id, user_id, today),
        )
        await db.commit()
    count = await get_checkin_count(habit_id, today)
    habits = await get_habits(user_id)
    counts = {h["id"]: await get_checkin_count(h["id"], today) for h in habits}
    await callback.message.edit_reply_markup(reply_markup=today_keyboard(habits, counts))
    if count >= habit["target"]:
        await callback.answer(f"🎉 «{habit['name']}» برای امروز کامل شد!")
    else:
        await callback.answer(f"ثبت شد: {count} از {habit['target']}")


@router.message(Command("stats"))
async def cmd_stats(message: Message) -> None:
    habits = await get_habits(message.from_user.id)
    if not habits:
        await message.answer("هنوز عادتی نساخته‌ای. با /add شروع کن 🌱")
        return
    lines = ["📊 آمار عادت‌ها:\n"]
    week_ago = (date.today() - timedelta(days=6)).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        for habit in habits:
            async with db.execute(
                "SELECT check_date FROM checkins WHERE habit_id = ? ORDER BY check_date",
                (habit["id"],),
            ) as cur:
                dates = [row[0] async for row in cur]
            async with db.execute(
                "SELECT COUNT(*) FROM checkins WHERE habit_id = ? AND check_date >= ?",
                (habit["id"], week_ago),
            ) as cur:
                week_count = (await cur.fetchone())[0]
            streak = calc_streak(dates)
            lines.append(
                f"• {habit['name']}\n"
                f"  🔥 زنجیره: {streak} روز | 📈 کل روزها: {len(dates)} | "
                f"هفته اخیر: {week_count} روز"
            )
    await message.answer("\n".join(lines))


@router.message(Command("list"))
async def cmd_list(message: Message) -> None:
    habits = await get_habits(message.from_user.id)
    if not habits:
        await message.answer("هنوز عادتی نساخته‌ای. با /add شروع کن 🌱")
        return
    buttons = [
        [
            InlineKeyboardButton(
                text=f"🗑 {habit['name']}", callback_data=f"del:{habit['id']}"
            )
        ]
        for habit in habits
    ]
    await message.answer(
        "🗂 عادت‌های تو:\nبرای حذف هر عادت روی آن ضربه بزن.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
    )


@router.callback_query(F.data.startswith("del:"))
async def cb_delete(callback: CallbackQuery) -> None:
    habit_id = int(callback.data.split(":", 1)[1])
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "DELETE FROM checkins WHERE habit_id = ? AND user_id = ?",
            (habit_id, callback.from_user.id),
        )
        await db.execute(
            "DELETE FROM habits WHERE id = ? AND user_id = ?",
            (habit_id, callback.from_user.id),
        )
        await db.commit()
    await callback.message.edit_text("🗑 عادت حذف شد.")
    await callback.answer("حذف شد")


# ---------- اجرا ----------

def load_config() -> dict:
    if not CONFIG_PATH.exists():
        raise SystemExit(
            "فایل config.json پیدا نشد؛ اول آن را از روی config.example.json بسازید."
        )
    with CONFIG_PATH.open(encoding="utf-8") as f:
        config = json.load(f)
    if not config.get("BOT_TOKEN") or config["BOT_TOKEN"] == "PUT_YOUR_BOT_TOKEN_HERE":
        raise SystemExit("توکن ربات در config.json تنظیم نشده است.")
    return config


async def main() -> None:
    config = load_config()
    await init_db()
    bot = Bot(token=config["BOT_TOKEN"])
    dp = Dispatcher()
    dp.include_router(router)
    print("ربات عادت‌ساز شروع به کار کرد...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
