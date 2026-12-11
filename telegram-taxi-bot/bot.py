"""
ربات درخواست تاکسی / سفر تلگرام (aiogram 3)
------------------------------------------------
کاربر سفر ثبت می‌کند: مبدا، مقصد، تاریخ و ساعت، تعداد مسافر و توضیح.
کرایه تخمینی بر اساس نوع سفر (درون‌شهری / بین‌شهری) و نرخ‌های قابل تنظیم
در config.json محاسبه می‌شود و درخواست برای مدیر/راننده ارسال می‌شود.
سفرها در SQLite ذخیره می‌شوند؛ کاربر می‌تواند سفرهایش را ببیند و لغو کند.
"""

import asyncio
import json
import logging
import sqlite3
from datetime import datetime

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# پیکربندی
# ---------------------------------------------------------------------------

with open("config.json", encoding="utf-8") as f:
    CONFIG = json.load(f)

BOT_TOKEN = CONFIG["bot_token"]
ADMIN_ID = int(CONFIG["admin_id"])
DB_PATH = CONFIG.get("db_path", "taxi.db")

# نرخ کرایه (تومان) — قابل ویرایش در config.json
FARE = CONFIG.get(
    "fare",
    {
        "city_base": 80000,       # کرایه پایه درون‌شهری
        "city_per_km": 12000,     # هر کیلومتر اضافه درون‌شهری
        "intercity_base": 150000, # کرایه پایه بین‌شهری
        "intercity_per_km": 18000,
        "passenger_extra": 10000, # اضافه به ازای هر مسافر بیشتر از یک نفر
    },
)

# ---------------------------------------------------------------------------
# ابزارهای فارسی
# ---------------------------------------------------------------------------

FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
EN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "0123456789" * 2)


def fa(num) -> str:
    """تبدیل ارقام عدد به فارسی با جداکننده هزارگان."""
    if isinstance(num, (int, float)):
        return f"{num:,}".replace(",", "٬").translate(FA_DIGITS)
    return str(num).translate(FA_DIGITS)


def to_en(text: str) -> str:
    """تبدیل ارقام فارسی/عربی به انگلیسی."""
    return text.translate(EN_DIGITS).strip()


# ---------------------------------------------------------------------------
# پایگاه داده
# ---------------------------------------------------------------------------

def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS trips (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL,
                full_name   TEXT NOT NULL,
                phone       TEXT NOT NULL,
                origin      TEXT NOT NULL,
                destination TEXT NOT NULL,
                trip_date   TEXT NOT NULL,
                trip_time   TEXT NOT NULL,
                passengers  INTEGER NOT NULL DEFAULT 1,
                trip_type   TEXT NOT NULL DEFAULT 'city',
                distance_km REAL NOT NULL DEFAULT 0,
                fare        INTEGER NOT NULL DEFAULT 0,
                note        TEXT DEFAULT '',
                status      TEXT NOT NULL DEFAULT 'pending',
                created_at  TEXT NOT NULL
            )
            """
        )


def save_trip(data: dict) -> int:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            """
            INSERT INTO trips (user_id, full_name, phone, origin, destination,
                               trip_date, trip_time, passengers, trip_type,
                               distance_km, fare, note, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
            """,
            (
                data["user_id"],
                data["full_name"],
                data["phone"],
                data["origin"],
                data["destination"],
                data["trip_date"],
                data["trip_time"],
                data["passengers"],
                data["trip_type"],
                data["distance_km"],
                data["fare"],
                data.get("note", ""),
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        return cur.lastrowid


def get_user_trips(user_id: int, limit: int = 10):
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        return conn.execute(
            "SELECT * FROM trips WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()


def cancel_trip(trip_id: int, user_id: int) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "UPDATE trips SET status = 'cancelled' WHERE id = ? AND user_id = ?"
            " AND status = 'pending'",
            (trip_id, user_id),
        )
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# محاسبه کرایه
# ---------------------------------------------------------------------------

def estimate_fare(trip_type: str, distance_km: float, passengers: int) -> int:
    if trip_type == "intercity":
        base = FARE["intercity_base"]
        per_km = FARE["intercity_per_km"]
    else:
        base = FARE["city_base"]
        per_km = FARE["city_per_km"]
    fare = base + per_km * max(0.0, distance_km)
    fare += FARE["passenger_extra"] * max(0, passengers - 1)
    return int(round(fare / 1000) * 1000)  # رند به هزار تومان


# ---------------------------------------------------------------------------
# وضعیت‌های گفت‌وگو (FSM)
# ---------------------------------------------------------------------------

class TripForm(StatesGroup):
    full_name = State()
    phone = State()
    trip_type = State()
    origin = State()
    destination = State()
    distance = State()
    trip_date = State()
    trip_time = State()
    passengers = State()
    note = State()
    confirm = State()


# ---------------------------------------------------------------------------
# کیبوردها
# ---------------------------------------------------------------------------

MAIN_KB = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🚕 ثبت سفر جدید")],
        [KeyboardButton(text="📋 سفرهای من"), KeyboardButton(text="💰 نرخ کرایه")],
        [KeyboardButton(text="ℹ️ راهنما")],
    ],
    resize_keyboard=True,
)


def trip_type_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🏙️ درون‌شهری", callback_data="type:city")
    builder.button(text="🛣️ بین‌شهری", callback_data="type:intercity")
    builder.adjust(2)
    return builder.as_markup()


def confirm_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ تایید و ارسال", callback_data="confirm:yes")
    builder.button(text="❌ لغو", callback_data="confirm:no")
    builder.adjust(2)
    return builder.as_markup()


def my_trips_kb(trips) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for trip in trips:
        if trip["status"] == "pending":
            builder.button(
                text=f"❌ لغو سفر #{trip['id']} — {trip['origin']} ← {trip['destination']}",
                callback_data=f"cancel:{trip['id']}",
            )
    builder.adjust(1)
    return builder.as_markup()


# ---------------------------------------------------------------------------
# هندلرها
# ---------------------------------------------------------------------------

dp = Dispatcher()


@dp.message(CommandStart())
async def cmd_start(message: types.Message) -> None:
    await message.answer(
        "🚕 سلام! به ربات درخواست تاکسی خوش آمدید.\n\n"
        "با دکمه «ثبت سفر جدید» سفرتان را ثبت کنید؛\n"
        "کرایه تخمینی را همان‌جا می‌بینید و درخواست شما\n"
        "فوراً برای راننده/مدیر ارسال می‌شود.",
        reply_markup=MAIN_KB,
    )


@dp.message(Command("help"))
@dp.message(F.text == "ℹ️ راهنما")
async def cmd_help(message: types.Message) -> None:
    await message.answer(
        "ℹ️ راهنما\n\n"
        "🚕 ثبت سفر جدید — مبدا، مقصد، تاریخ و ساعت را وارد کنید.\n"
        "📋 سفرهای من — لیست سفرهای ثبت‌شده و لغو سفرهای در انتظار.\n"
        "💰 نرخ کرایه — نرخ پایه و هر کیلومتر را ببینید.\n\n"
        "کرایه نهایی را راننده تایید می‌کند؛ مبلغ نمایش‌داده‌شده تخمینی است."
    )


@dp.message(F.text == "💰 نرخ کرایه")
async def show_fare(message: types.Message) -> None:
    await message.answer(
        "💰 نرخ کرایه (تومان)\n\n"
        f"🏙️ درون‌شهری: پایه {fa(FARE['city_base'])} + هر کیلومتر {fa(FARE['city_per_km'])}\n"
        f"🛣️ بین‌شهری: پایه {fa(FARE['intercity_base'])} + هر کیلومتر {fa(FARE['intercity_per_km'])}\n"
        f"👥 هر مسافر اضافه: {fa(FARE['passenger_extra'])}\n\n"
        "نرخ‌ها را مدیر در فایل config.json تغییر می‌دهد."
    )


@dp.message(F.text == "🚕 ثبت سفر جدید")
async def trip_start(message: types.Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(TripForm.full_name)
    await message.answer("👤 نام و نام خانوادگی خود را بنویسید:")


@dp.message(TripForm.full_name)
async def trip_name(message: types.Message, state: FSMContext) -> None:
    name = message.text.strip()
    if len(name) < 3:
        await message.answer("نام را کامل بنویسید (حداقل ۳ حرف).")
        return
    await state.update_data(full_name=name)
    await state.set_state(TripForm.phone)
    await message.answer("📱 شماره موبایل خود را بنویسید (مثل 09123456789):")


@dp.message(TripForm.phone)
async def trip_phone(message: types.Message, state: FSMContext) -> None:
    phone = to_en(message.text)
    if not (phone.isdigit() and len(phone) in (10, 11) and phone.startswith("09")):
        await message.answer("شماره موبایل معتبر نیست. مثل 09123456789 بنویسید:")
        return
    await state.update_data(phone=phone)
    await state.set_state(TripForm.trip_type)
    await message.answer("نوع سفر را انتخاب کنید:", reply_markup=trip_type_kb())


@dp.callback_query(F.data.startswith("type:"), TripForm.trip_type)
async def trip_type(callback: types.CallbackQuery, state: FSMContext) -> None:
    trip_type = callback.data.split(":", 1)[1]
    await state.update_data(trip_type=trip_type)
    await state.set_state(TripForm.origin)
    await callback.message.edit_text("📍 مبدا سفر کجاست؟ (مثلاً: میدان آزادی)")
    await callback.answer()


@dp.message(TripForm.origin)
async def trip_origin(message: types.Message, state: FSMContext) -> None:
    if len(message.text.strip()) < 2:
        await message.answer("مبدا را کامل‌تر بنویسید:")
        return
    await state.update_data(origin=message.text.strip())
    await state.set_state(TripForm.destination)
    await message.answer("🎯 مقصد سفر کجاست؟")


@dp.message(TripForm.destination)
async def trip_destination(message: types.Message, state: FSMContext) -> None:
    if len(message.text.strip()) < 2:
        await message.answer("مقصد را کامل‌تر بنویسید:")
        return
    await state.update_data(destination=message.text.strip())
    await state.set_state(TripForm.distance)
    await message.answer(
        "📏 مسافت تقریبی سفر چند کیلومتر است؟\n"
        "عدد بنویسید؛ اگر نمی‌دانید ۰ بنویسید تا راننده برآورد کند."
    )


@dp.message(TripForm.distance)
async def trip_distance(message: types.Message, state: FSMContext) -> None:
    try:
        distance = float(to_en(message.text).replace(",", "."))
        if distance < 0 or distance > 2000:
            raise ValueError
    except ValueError:
        await message.answer("مسافت را فقط با عدد بنویسید (مثلاً ۱۲ یا ۰):")
        return
    await state.update_data(distance_km=distance)
    await state.set_state(TripForm.trip_date)
    await message.answer("📅 تاریخ سفر را بنویسید (مثلاً امروز، فردا یا ۱۴۰۴/۰۹/۲۲):")


@dp.message(TripForm.trip_date)
async def trip_date(message: types.Message, state: FSMContext) -> None:
    if len(message.text.strip()) < 3:
        await message.answer("تاریخ را بنویسید (مثلاً امروز یا ۱۴۰۴/۰۹/۲۲):")
        return
    await state.update_data(trip_date=message.text.strip())
    await state.set_state(TripForm.trip_time)
    await message.answer("🕐 ساعت سفر را بنویسید (مثلاً ۱۴:۳۰):")


@dp.message(TripForm.trip_time)
async def trip_time(message: types.Message, state: FSMContext) -> None:
    time_text = to_en(message.text)
    parts = time_text.replace(" ", "").split(":")
    valid = (
        len(parts) == 2
        and parts[0].isdigit()
        and parts[1].isdigit()
        and 0 <= int(parts[0]) <= 23
        and 0 <= int(parts[1]) <= 59
    )
    if not valid:
        await message.answer("ساعت را به شکل ۱۴:۳۰ بنویسید:")
        return
    await state.update_data(trip_time=f"{int(parts[0]):02d}:{int(parts[1]):02d}")
    await state.set_state(TripForm.passengers)
    await message.answer("👥 تعداد مسافر چند نفر است؟ (عدد بنویسید)")


@dp.message(TripForm.passengers)
async def trip_passengers(message: types.Message, state: FSMContext) -> None:
    try:
        count = int(to_en(message.text))
        if not 1 <= count <= 10:
            raise ValueError
    except ValueError:
        await message.answer("تعداد مسافر را با عدد بین ۱ تا ۱۰ بنویسید:")
        return
    await state.update_data(passengers=count)
    await state.set_state(TripForm.note)
    await message.answer(
        "📝 توضیح اضافه‌ای دارید؟ (مثلاً چمدان زیاد، صندلی کودک...)\n"
        "اگر ندارید «-» بفرستید."
    )


@dp.message(TripForm.note)
async def trip_note(message: types.Message, state: FSMContext) -> None:
    note = "" if message.text.strip() == "-" else message.text.strip()
    data = await state.update_data(note=note)
    data = await state.get_data()
    fare = estimate_fare(data["trip_type"], data["distance_km"], data["passengers"])
    await state.update_data(fare=fare)
    type_label = "درون‌شهری 🏙️" if data["trip_type"] == "city" else "بین‌شهری 🛣️"
    summary = (
        "🧾 پیش‌فاکتور سفر\n\n"
        f"👤 {data['full_name']} — {fa(data['phone'])}\n"
        f"نوع سفر: {type_label}\n"
        f"📍 مبدا: {data['origin']}\n"
        f"🎯 مقصد: {data['destination']}\n"
        f"📏 مسافت تقریبی: {fa(data['distance_km'])} کیلومتر\n"
        f"📅 {data['trip_date']} — 🕐 {fa(data['trip_time'])}\n"
        f"👥 مسافر: {fa(data['passengers'])} نفر\n"
        f"📝 توضیح: {note or '—'}\n\n"
        f"💰 کرایه تخمینی: {fa(fare)} تومان\n"
        "کرایه نهایی را راننده تایید می‌کند."
    )
    await state.set_state(TripForm.confirm)
    await message.answer(summary, reply_markup=confirm_kb())


@dp.callback_query(F.data == "confirm:yes", TripForm.confirm)
async def trip_confirm(callback: types.CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    data["user_id"] = callback.from_user.id
    trip_id = save_trip(data)
    type_label = "درون‌شهری" if data["trip_type"] == "city" else "بین‌شهری"
    admin_text = (
        f"🚕 سفر جدید #{trip_id} ({type_label})\n\n"
        f"👤 {data['full_name']} — {data['phone']}\n"
        f"📍 {data['origin']} ← 🎯 {data['destination']}\n"
        f"📅 {data['trip_date']} — 🕐 {data['trip_time']}\n"
        f"👥 {data['passengers']} نفر — 📏 {data['distance_km']} کیلومتر\n"
        f"💰 کرایه تخمینی: {data['fare']:,} تومان\n"
        f"📝 {data.get('note') or '—'}"
    )
    try:
        await callback.bot.send_message(ADMIN_ID, admin_text)
    except Exception as exc:  # مدیر در دسترس نیست؛ سفر باز هم ثبت می‌شود
        logger.warning("ارسال به مدیر ناموفق بود: %s", exc)
    await callback.message.edit_text(
        f"✅ سفر شما ثبت شد! شماره پیگیری: #{trip_id}\n"
        "راننده به‌زودی با شما تماس می‌گیرد."
    )
    await state.clear()
    await callback.answer()


@dp.callback_query(F.data == "confirm:no", TripForm.confirm)
async def trip_cancel_form(callback: types.CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text("❌ ثبت سفر لغو شد.")
    await callback.answer()


@dp.message(F.text == "📋 سفرهای من")
async def my_trips(message: types.Message) -> None:
    trips = get_user_trips(message.from_user.id)
    if not trips:
        await message.answer("هنوز سفری ثبت نکرده‌اید. 🚕")
        return
    status_label = {"pending": "⏳ در انتظار", "cancelled": "❌ لغوشده"}
    lines = ["📋 سفرهای شما:\n"]
    for trip in trips:
        lines.append(
            f"#{trip['id']} — {trip['origin']} ← {trip['destination']}\n"
            f"📅 {trip['trip_date']} 🕐 {trip['trip_time']} — "
            f"{status_label.get(trip['status'], trip['status'])}\n"
            f"💰 {fa(trip['fare'])} تومان\n"
        )
    kb = my_trips_kb(trips)
    await message.answer("\n".join(lines), reply_markup=kb if kb.inline_keyboard else None)


@dp.callback_query(F.data.startswith("cancel:"))
async def trip_cancel(callback: types.CallbackQuery) -> None:
    trip_id = int(callback.data.split(":", 1)[1])
    if cancel_trip(trip_id, callback.from_user.id):
        await callback.message.edit_text(f"❌ سفر #{trip_id} لغو شد.")
    else:
        await callback.answer("این سفر قابل لغو نیست.", show_alert=True)
    await callback.answer()


# ---------------------------------------------------------------------------
# اجرا
# ---------------------------------------------------------------------------

async def main() -> None:
    init_db()
    bot = Bot(token=BOT_TOKEN)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
