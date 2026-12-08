"""ربات بازخورد مشتری تلگرام — جمع‌آوری امتیاز ستاره‌ای و نظر مشتریان.

اجرا:
    1. یک ربات از BotFather بسازید و توکن را در config.json بگذارید
       (از روی config.example.json کپی کنید).
    2. pip install -r requirements.txt
    3. python bot.py
"""

import asyncio
import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
DB_PATH = BASE_DIR / "feedback.db"  # در زمان اجرا ساخته می‌شود؛ در ریپو نیست

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(
            "فایل config.json پیدا نشد؛ از روی config.example.json کپی کنید."
        )
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                username TEXT,
                rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
                comment TEXT,
                name TEXT,
                created_at TEXT NOT NULL
            )
            """
        )


def save_feedback(user_id: int, username: str | None, rating: int,
                  comment: str | None, name: str | None) -> int:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "INSERT INTO feedback (user_id, username, rating, comment, name, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, username, rating, comment, name,
             datetime.now().isoformat(timespec="seconds")),
        )
        return cur.lastrowid


def get_stats() -> dict:
    with sqlite3.connect(DB_PATH) as conn:
        total, avg = conn.execute(
            "SELECT COUNT(*), COALESCE(AVG(rating), 0) FROM feedback"
        ).fetchone()
        dist = dict(
            conn.execute(
                "SELECT rating, COUNT(*) FROM feedback GROUP BY rating"
            ).fetchall()
        )
    return {"total": total, "average": round(avg, 2), "dist": dist}


def get_user_feedback(user_id: int, limit: int = 5) -> list[dict]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT rating, comment, created_at FROM feedback"
            " WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def stars_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text="⭐" * n, callback_data=f"rate:{n}")
        for n in range(1, 6)
    ]
    return InlineKeyboardMarkup(inline_keyboard=[[b] for b in buttons])


class FeedbackStates(StatesGroup):
    waiting_text = State()
    waiting_name = State()


dp = Dispatcher()


@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "سلام! 👋\n"
        "ممنون که وقت گذاشتید. لطفاً به تجربه‌تان از ما امتیاز بدهید:",
        reply_markup=stars_keyboard(),
    )


@dp.callback_query(F.data.startswith("rate:"))
async def on_rate(callback: CallbackQuery, state: FSMContext) -> None:
    rating = int(callback.data.split(":")[1])
    await state.update_data(rating=rating)
    await state.set_state(FeedbackStates.waiting_text)
    await callback.message.edit_text(
        f"امتیاز شما: {'⭐' * rating}\n\n"
        "حالا نظرتان را بنویسید (یا /skip را بفرستید تا رد شود):"
    )
    await callback.answer()


@dp.message(Command("skip"), FeedbackStates.waiting_text)
async def skip_text(message: Message, state: FSMContext) -> None:
    await state.update_data(comment=None)
    await state.set_state(FeedbackStates.waiting_name)
    await message.answer("نام شما چیست؟ (اختیاری — /skip برای رد شدن)")


@dp.message(FeedbackStates.waiting_text)
async def on_text(message: Message, state: FSMContext) -> None:
    await state.update_data(comment=message.text.strip() or None)
    await state.set_state(FeedbackStates.waiting_name)
    await message.answer("نام شما چیست؟ (اختیاری — /skip برای رد شدن)")


@dp.message(Command("skip"), FeedbackStates.waiting_name)
async def skip_name(message: Message, state: FSMContext) -> None:
    await state.update_data(name=None)
    await finish_feedback(message, state)


@dp.message(FeedbackStates.waiting_name)
async def on_name(message: Message, state: FSMContext) -> None:
    await state.update_data(name=message.text.strip() or None)
    await finish_feedback(message, state)


async def finish_feedback(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    save_feedback(
        user_id=message.from_user.id,
        username=message.from_user.username,
        rating=data["rating"],
        comment=data.get("comment"),
        name=data.get("name"),
    )
    await state.clear()
    await message.answer(
        "🙏 ممنون از بازخورد شما! نظرتان ثبت شد و به ما کمک می‌کند بهتر شویم."
    )
    # اعلان به مدیر
    config = load_config()
    admin_id = config.get("admin_id")
    if admin_id:
        text = (
            "📩 بازخورد جدید\n"
            f"امتیاز: {'⭐' * data['rating']}\n"
            f"نام: {data.get('name') or '—'}\n"
            f"کاربر: @{message.from_user.username or message.from_user.id}\n"
            f"نظر: {data.get('comment') or '—'}"
        )
        try:
            await message.bot.send_message(admin_id, text)
        except Exception as exc:  # noqa: BLE001
            logger.warning("ارسال به مدیر ناموفق بود: %s", exc)


@dp.message(Command("myfeedback"))
async def cmd_my_feedback(message: Message) -> None:
    items = get_user_feedback(message.from_user.id)
    if not items:
        await message.answer("شما هنوز بازخوردی ثبت نکرده‌اید. با /start شروع کنید.")
        return
    lines = ["📋 بازخوردهای شما:\n"]
    for item in items:
        lines.append(
            f"{'⭐' * item['rating']} — {item['created_at'][:10]}\n"
            f"{item['comment'] or 'بدون نظر'}"
        )
    await message.answer("\n\n".join(lines))


@dp.message(Command("stats"))
async def cmd_stats(message: Message) -> None:
    config = load_config()
    if message.from_user.id != config.get("admin_id"):
        await message.answer("این دستور فقط برای مدیر است.")
        return
    stats = get_stats()
    if stats["total"] == 0:
        await message.answer("هنوز بازخوردی ثبت نشده است.")
        return
    dist_lines = "\n".join(
        f"{'⭐' * n}: {stats['dist'].get(n, 0)} نفر" for n in range(5, 0, -1)
    )
    await message.answer(
        "📊 آمار بازخوردها\n"
        f"تعداد کل: {stats['total']}\n"
        f"میانگین امتیاز: {stats['average']} از ۵\n\n"
        f"{dist_lines}"
    )


async def main() -> None:
    config = load_config()
    init_db()
    bot = Bot(token=config["bot_token"])
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
