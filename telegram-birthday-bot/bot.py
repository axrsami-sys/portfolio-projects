"""ربات یادآور تولد تلگرام — ثبت تولد دوستان و خانواده و یادآوری خودکار روز تولد.

اجرا:
    1. config.json را از روی config.example.json بسازید و توکن ربات را بگذارید.
    2. pip install -r requirements.txt
    3. python bot.py
"""

import asyncio
import json
import re
from datetime import date, datetime, timedelta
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
DB_PATH = BASE_DIR / "birthdays.db"
CONFIG_PATH = BASE_DIR / "config.json"

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def to_latin_digits(text: str) -> str:
    return text.translate(FA_DIGITS).translate(AR_DIGITS)


def parse_birth_date(text: str) -> tuple[int, int] | None:
    """پذیرش تاریخ به شکل‌های 1400/05/12 ، 12-05 ، 2000-05-12 و 12/05.

    فقط ماه و روز ذخیره می‌شود؛ سال (اگر داده شد) نادیده گرفته می‌شود.
    """
    text = to_latin_digits(text.strip())
    m = re.fullmatch(r"(\d{4})[/-](\d{1,2})[/-](\d{1,2})", text)
    if m:
        _, month, day = (int(x) for x in m.groups())
    else:
        m = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})", text)
        if not m:
            return None
        month, day = (int(x) for x in m.groups())
    if not 1 <= month <= 12:
        return None
    days_in_month = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    if not 1 <= day <= days_in_month[month - 1]:
        return None
    return month, day


def days_until(month: int, day: int, today: date | None = None) -> int:
    """فاصله تا تولد بعدی (به روز). امروز = ۰."""
    today = today or date.today()
    try:
        nxt = date(today.year, month, day)
    except ValueError:  # ۲۹ فوریه در سال غیرکبیسه -> ۱ مارس
        nxt = date(today.year, 3, 1)
    if nxt < today:
        try:
            nxt = date(today.year + 1, month, day)
        except ValueError:
            nxt = date(today.year + 1, 3, 1)
    return (nxt - today).days


def load_config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """CREATE TABLE IF NOT EXISTS birthdays (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                month INTEGER NOT NULL,
                day INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )"""
        )
        await db.execute(
            "CREATE INDEX IF NOT EXISTS idx_birthdays_user ON birthdays(user_id)"
        )
        await db.commit()


class AddBirthday(StatesGroup):
    name = State()
    birth_date = State()


router = Router()


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(
        "🎂 سلام! من ربات یادآور تولدم.\n\n"
        "تولد دوستان و خانواده‌ات را ثبت کن تا روز تولدشان یادت بماند.\n\n"
        "دستورها:\n"
        "/add — ثبت تولد جدید\n"
        "/list — همه تولدها\n"
        "/upcoming — تولدهای ۳۰ روز آینده\n"
        "/delete — حذف یک تولد"
    )


@router.message(Command("add"))
async def cmd_add(message: Message, state: FSMContext) -> None:
    await state.set_state(AddBirthday.name)
    await message.answer("نام شخص را بفرستید (مثلاً: سارا):")


@router.message(AddBirthday.name)
async def add_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()
    if not name or len(name) > 60:
        await message.answer("نام معتبر نیست؛ دوباره بفرستید:")
        return
    await state.update_data(name=name)
    await state.set_state(AddBirthday.birth_date)
    await message.answer(
        "تاریخ تولد را بفرستید.\n"
        "می‌توانید روز و ماه را بفرستید (مثلاً ۱۲/۰۵) یا تاریخ کامل (مثلاً ۱۳۷۹/۰۵/۱۲)."
    )


@router.message(AddBirthday.birth_date)
async def add_date(message: Message, state: FSMContext) -> None:
    parsed = parse_birth_date(message.text or "")
    if parsed is None:
        await message.answer(
            "تاریخ را نفهمیدم. مثال: ۱۲/۰۵ یا ۱۳۷۹/۰۵/۱۲\nدوباره بفرستید:"
        )
        return
    month, day = parsed
    data = await state.get_data()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO birthdays (user_id, name, month, day) VALUES (?, ?, ?, ?)",
            (message.from_user.id, data["name"], month, day),
        )
        await db.commit()
    await state.clear()
    await message.answer(
        f"✅ ثبت شد: {data['name']} — {day:02d}/{month:02d}\n"
        f"روز تولدش {days_until(month, day)} روز دیگر است."
    )


@router.message(Command("list"))
async def cmd_list(message: Message) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rows = await db.execute_fetchall(
            "SELECT id, name, month, day FROM birthdays WHERE user_id = ? "
            "ORDER BY month, day",
            (message.from_user.id,),
        )
    if not rows:
        await message.answer("هنوز تولدی ثبت نکرده‌اید. با /add اضافه کنید.")
        return
    today = date.today()
    lines = ["🎂 تولدهای ثبت‌شده:\n"]
    for row in rows:
        left = days_until(row["month"], row["day"], today)
        when = "امروز! 🎉" if left == 0 else f"{left} روز دیگر"
        lines.append(f"• {row['name']} — {row['day']:02d}/{row['month']:02d} ({when})")
    await message.answer("\n".join(lines))


@router.message(Command("upcoming"))
async def cmd_upcoming(message: Message) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rows = await db.execute_fetchall(
            "SELECT name, month, day FROM birthdays WHERE user_id = ?",
            (message.from_user.id,),
        )
    today = date.today()
    soon = []
    for row in rows:
        left = days_until(row["month"], row["day"], today)
        if left <= 30:
            soon.append((left, row["name"], row["month"], row["day"]))
    if not soon:
        await message.answer("در ۳۰ روز آینده تولدی ندارید. 🎂")
        return
    soon.sort()
    lines = ["🎉 تولدهای ۳۰ روز آینده:\n"]
    for left, name, month, day in soon:
        when = "امروز! 🎉" if left == 0 else f"{left} روز دیگر"
        lines.append(f"• {name} — {day:02d}/{month:02d} ({when})")
    await message.answer("\n".join(lines))


@router.message(Command("delete"))
async def cmd_delete(message: Message) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        rows = await db.execute_fetchall(
            "SELECT id, name, month, day FROM birthdays WHERE user_id = ? "
            "ORDER BY month, day",
            (message.from_user.id,),
        )
    if not rows:
        await message.answer("چیزی برای حذف نیست.")
        return
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"🗑 {row['name']} ({row['day']:02d}/{row['month']:02d})",
                    callback_data=f"del:{row['id']}",
                )
            ]
            for row in rows
        ]
    )
    await message.answer("کدام تولد حذف شود؟", reply_markup=keyboard)


@router.callback_query(F.data.startswith("del:"))
async def cb_delete(callback: CallbackQuery) -> None:
    birthday_id = int(callback.data.split(":", 1)[1])
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "DELETE FROM birthdays WHERE id = ? AND user_id = ?",
            (birthday_id, callback.from_user.id),
        )
        await db.commit()
        deleted = cursor.rowcount > 0
    await callback.answer("حذف شد." if deleted else "پیدا نشد.")
    await callback.message.edit_text("✅ تولد حذف شد." if deleted else "این تولد پیدا نشد.")


async def birthday_watcher(bot: Bot) -> None:
    """هر دقیقه بررسی می‌کند؛ ساعت ۹ صبح تولدهای امروز را یادآوری می‌کند."""
    last_sent: date | None = None
    while True:
        now = datetime.now()
        today = now.date()
        if now.hour == 9 and now.minute == 0 and last_sent != today:
            last_sent = today
            async with aiosqlite.connect(DB_PATH) as db:
                db.row_factory = aiosqlite.Row
                rows = await db.execute_fetchall(
                    "SELECT user_id, name FROM birthdays WHERE month = ? AND day = ?",
                    (today.month, today.day),
                )
            for row in rows:
                try:
                    await bot.send_message(
                        row["user_id"],
                        f"🎉🎂 امروز تولد {row['name']} است!\nیادت نرود تبریک بگویی 🎈",
                    )
                except Exception:
                    continue
        await asyncio.sleep(60)


async def main() -> None:
    config = load_config()
    await init_db()
    bot = Bot(token=config["BOT_TOKEN"])
    dp = Dispatcher()
    dp.include_router(router)
    asyncio.create_task(birthday_watcher(bot))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
