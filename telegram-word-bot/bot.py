"""ربات یادگیری لغت انگلیسی (aiogram 3)

دستورها:
/start        شروع و راهنما
/word         لغت امروز (بر اساس تاریخ روز، برای همه یکسان)
/quiz         آزمون چهارگزینه‌ای از لغت‌های یادگرفته‌شده
/learned      فهرست لغت‌هایی که یاد گرفته‌اید
/stats        آمار یادگیری و آزمون شما
/subscribe    دریافت لغت روز هر روز ساعت مشخص (پیش‌فرض ۸ صبح)
/unsubscribe  لغو اشتراک لغت روزانه

لغت‌ها در فایل words.json نگهداری می‌شوند؛ مدیر می‌تواند لغت اضافه کند.
پیشرفت هر کاربر (لغت‌های دیده‌شده و امتیاز آزمون) در SQLite ذخیره می‌شود.
"""

import asyncio
import json
import logging
import os
import random
import sqlite3
from datetime import date, datetime

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "words_bot.db")
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
WORDS_PATH = os.path.join(BASE_DIR, "words.json")


def load_config() -> dict:
    defaults = {
        "bot_token": "توکن ربات را اینجا بگذارید",
        "admin_id": 0,
        "daily_hour": 8,
    }
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as f:
            defaults.update(json.load(f))
    return defaults


def load_words() -> list:
    with open(WORDS_PATH, encoding="utf-8") as f:
        return json.load(f)


CONFIG = load_config()
WORDS = load_words()

FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
EN_DIGITS = "0123456789"


def fa_num(n) -> str:
    """تبدیل عدد به ارقام فارسی."""
    return str(n).translate(str.maketrans(EN_DIGITS, FA_DIGITS))


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS users (
                   user_id INTEGER PRIMARY KEY,
                   subscribed INTEGER NOT NULL DEFAULT 0,
                   quiz_correct INTEGER NOT NULL DEFAULT 0,
                   quiz_total INTEGER NOT NULL DEFAULT 0
               )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS seen_words (
                   user_id INTEGER NOT NULL,
                   word_index INTEGER NOT NULL,
                   seen_at TEXT NOT NULL,
                   PRIMARY KEY (user_id, word_index)
               )"""
        )


def get_user(user_id: int) -> dict:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT subscribed, quiz_correct, quiz_total FROM users WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            conn.execute("INSERT INTO users (user_id) VALUES (?)", (user_id,))
            return {"subscribed": 0, "quiz_correct": 0, "quiz_total": 0}
        return {"subscribed": row[0], "quiz_correct": row[1], "quiz_total": row[2]}


def set_subscribed(user_id: int, value: bool) -> None:
    get_user(user_id)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "UPDATE users SET subscribed = ? WHERE user_id = ?", (1 if value else 0, user_id)
        )


def mark_seen(user_id: int, word_index: int) -> None:
    get_user(user_id)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO seen_words VALUES (?, ?, ?)",
            (user_id, word_index, datetime.now().isoformat(timespec="seconds")),
        )


def count_seen(user_id: int) -> int:
    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM seen_words WHERE user_id = ?", (user_id,)
        ).fetchone()
        return row[0] if row else 0


def seen_indices(user_id: int) -> list:
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            "SELECT word_index FROM seen_words WHERE user_id = ? ORDER BY seen_at DESC",
            (user_id,),
        ).fetchall()
        return [r[0] for r in rows]


def record_quiz(user_id: int, correct: bool) -> None:
    get_user(user_id)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "UPDATE users SET quiz_total = quiz_total + 1, "
            "quiz_correct = quiz_correct + ? WHERE user_id = ?",
            (1 if correct else 0, user_id),
        )


def word_of_day() -> tuple:
    """لغت روز بر اساس تاریخ؛ همه کاربران در یک روز یک لغت می‌بینند."""
    today = date.today()
    index = (today.toordinal()) % len(WORDS)
    return index, WORDS[index]


def format_word(index: int, word: dict) -> str:
    return (
        f"📖 <b>{word['word']}</b> <i>({word['pos']})</i>\n"
        f"🇮🇷 معنی: <b>{word['fa']}</b>\n\n"
        f"💬 مثال:\n<i>{word['example_en']}</i>\n"
        f"«{word['example_fa']}»\n\n"
        f"لغت شماره {fa_num(index + 1)} از {fa_num(len(WORDS))}"
    )


class QuizState(StatesGroup):
    waiting_answer = State()


bot = Bot(token=CONFIG["bot_token"])
dp = Dispatcher()


@dp.message(Command("start"))
async def cmd_start(message: types.Message) -> None:
    get_user(message.from_user.id)
    await message.answer(
        "سلام! 👋 ربات یادگیری لغت انگلیسی\n\n"
        "هر روز یک لغت جدید با معنی فارسی و مثال یاد بگیرید:\n"
        "/word — لغت امروز\n"
        "/quiz — آزمون چهارگزینه‌ای\n"
        "/learned — لغت‌هایی که دیده‌اید\n"
        "/stats — آمار شما\n"
        "/subscribe — دریافت لغت روز هر صبح\n"
        "/unsubscribe — لغو اشتراک"
    )


@dp.message(Command("word"))
async def cmd_word(message: types.Message) -> None:
    index, word = word_of_day()
    mark_seen(message.from_user.id, index)
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🧠 آزمون این لغت", callback_data=f"quizword:{index}")]
        ]
    )
    await message.answer(format_word(index, word), reply_markup=keyboard)


@dp.message(Command("quiz"))
async def cmd_quiz(message: types.Message, state: FSMContext) -> None:
    await send_quiz(message, state)


async def send_quiz(message: types.Message, state: FSMContext, word_index: int | None = None) -> None:
    user_id = message.from_user.id if message.from_user else message.chat.id
    if word_index is None:
        seen = seen_indices(user_id)
        pool = seen if seen else list(range(len(WORDS)))
        word_index = random.choice(pool)
    word = WORDS[word_index]
    options = [word["fa"]]
    others = [w["fa"] for i, w in enumerate(WORDS) if i != word_index]
    options += random.sample(others, 3)
    random.shuffle(options)
    correct_pos = options.index(word["fa"])
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=opt, callback_data=f"answer:{correct_pos}:{i}")]
            for i, opt in enumerate(options)
        ]
    )
    await state.set_state(QuizState.waiting_answer)
    await state.update_data(word_index=word_index, correct_pos=correct_pos)
    await message.answer(
        f"🧠 معنی لغت <b>{word['word']}</b> چیست؟",
        reply_markup=keyboard,
    )


@dp.callback_query(F.data.startswith("quizword:"))
async def cb_quiz_word(callback: types.CallbackQuery, state: FSMContext) -> None:
    index = int(callback.data.split(":")[1])
    await send_quiz(callback.message, state, word_index=index)
    await callback.answer()


@dp.callback_query(QuizState.waiting_answer, F.data.startswith("answer:"))
async def cb_answer(callback: types.CallbackQuery, state: FSMContext) -> None:
    _, correct_pos, chosen = callback.data.split(":")
    data = await state.get_data()
    word = WORDS[data["word_index"]]
    is_correct = int(chosen) == int(correct_pos)
    record_quiz(callback.from_user.id, is_correct)
    await state.clear()
    if is_correct:
        text = f"✅ درست است! «{word['word']}» یعنی «{word['fa']}»."
    else:
        text = (
            f"❌ اشتباه شد. «{word['word']}» یعنی «{word['fa']}».\n"
            f"مثال: <i>{word['example_en']}</i>"
        )
    await callback.message.edit_text(text)
    await callback.answer()


@dp.message(Command("learned"))
async def cmd_learned(message: types.Message) -> None:
    indices = seen_indices(message.from_user.id)
    if not indices:
        await message.answer("هنوز لغتی ندیده‌اید؛ اول /word را بزنید.")
        return
    lines = [f"📚 لغت‌های دیده‌شده ({fa_num(len(indices))} لغت):"]
    for i in indices[:30]:
        w = WORDS[i]
        lines.append(f"• {w['word']} — {w['fa']}")
    if len(indices) > 30:
        lines.append(f"… و {fa_num(len(indices) - 30)} لغت دیگر")
    await message.answer("\n".join(lines))


@dp.message(Command("stats"))
async def cmd_stats(message: types.Message) -> None:
    user = get_user(message.from_user.id)
    seen = count_seen(message.from_user.id)
    total = user["quiz_total"]
    correct = user["quiz_correct"]
    pct = round(correct / total * 100) if total else 0
    await message.answer(
        "📊 آمار شما:\n\n"
        f"• لغت‌های دیده‌شده: {fa_num(seen)} از {fa_num(len(WORDS))}\n"
        f"• آزمون‌ها: {fa_num(total)} سؤال، {fa_num(correct)} درست ({fa_num(pct)}٪)\n"
        f"• اشتراک لغت روزانه: {'فعال ✅' if user['subscribed'] else 'غیرفعال ❌'}"
    )


@dp.message(Command("subscribe"))
async def cmd_subscribe(message: types.Message) -> None:
    set_subscribed(message.from_user.id, True)
    await message.answer(
        f"✅ اشتراک فعال شد؛ هر روز ساعت {fa_num(CONFIG['daily_hour'])} لغت روز را می‌گیرید."
    )


@dp.message(Command("unsubscribe"))
async def cmd_unsubscribe(message: types.Message) -> None:
    set_subscribed(message.from_user.id, False)
    await message.answer("❌ اشتراک لغت روزانه لغو شد.")


async def daily_sender() -> None:
    """هر دقیقه ساعت را چک می‌کند و در ساعت تنظیم‌شده لغت روز را می‌فرستد."""
    sent_today = None
    while True:
        now = datetime.now()
        if now.hour == CONFIG["daily_hour"] and now.minute == 0 and sent_today != now.date():
            index, word = word_of_day()
            with sqlite3.connect(DB_PATH) as conn:
                rows = conn.execute(
                    "SELECT user_id FROM users WHERE subscribed = 1"
                ).fetchall()
            for (user_id,) in rows:
                try:
                    await bot.send_message(user_id, f"🌅 لغت روز:\n\n{format_word(index, word)}")
                    mark_seen(user_id, index)
                except Exception as exc:  # کاربر ربات را بلاک کرده یا حذف شده
                    logger.warning("ارسال به %s ناموفق: %s", user_id, exc)
            sent_today = now.date()
        await asyncio.sleep(50)


async def main() -> None:
    init_db()
    asyncio.create_task(daily_sender())
    logger.info("ربات لغت با %d لغت آماده است.", len(WORDS))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
