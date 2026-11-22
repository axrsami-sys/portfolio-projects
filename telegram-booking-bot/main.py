"""ربات رزرو نوبت تلگرام (aiogram 3) — آرایشگاه، کلینیک، مشاوره و هر کسب‌وکار نوبتی.

جریان کاربر: انتخاب خدمت → انتخاب روز (۷ روز آینده) → انتخاب ساعت خالی
→ وارد کردن نام و موبایل → تایید نهایی. مدیر با /admin رزروهای هر روز را می‌بیند.
اجرا: config.json را از روی config.example.json بسازید و توکن ربات را بگذارید.
"""
import asyncio
import logging
from datetime import date, datetime, time, timedelta

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

import database
import keyboards
from config import load_config, load_services

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

CFG = load_config()
SERVICES = load_services()
SERVICE_BY_ID = {s["id"]: s for s in SERVICES}
BUSINESS_NAME = CFG.get("business_name", "کسب‌وکار من")
ADMIN_ID = CFG.get("admin_id", 0)
SLOT_MINUTES = CFG.get("slot_minutes", 60)
BOOK_DAYS = CFG.get("book_days_ahead", 7)
WORK_START = CFG.get("working_hours", {}).get("start", "09:00")
WORK_END = CFG.get("working_hours", {}).get("end", "20:00")

router = Router()

PERSIAN_WEEKDAYS = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]
PERSIAN_MONTHS = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]


class BookingFlow(StatesGroup):
    """مراحل رزرو: خدمت و روز و ساعت انتخاب شده، بعد نام و موبایل."""
    waiting_name = State()
    waiting_phone = State()
    waiting_confirm = State()


def to_fa_digits(text: str) -> str:
    """تبدیل ارقام انگلیسی به فارسی برای نمایش."""
    return text.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def fa_date_label(d: date) -> str:
    """برچسب فارسی یک تاریخ میلادی، مثل «شنبه ۱ آذر» (بدون نیاز به کتابخانه خارجی)."""
    weekday = PERSIAN_WEEKDAYS[d.weekday()]
    month = PERSIAN_MONTHS[d.month - 1] if d.month <= 12 else ""
    return f"{weekday} {to_fa_digits(str(d.day))} {month}"


def next_days(n: int) -> list:
    """n روز آینده با برچسب فارسی."""
    today = date.today()
    return [
        {"value": (today + timedelta(days=i)).isoformat(),
         "label": ("امروز" if i == 0 else "فردا" if i == 1 else fa_date_label(today + timedelta(days=i)))}
        for i in range(n)
    ]


def day_slots(d: date) -> list:
    """ساعت‌های کاری یک روز با فاصله SLOT_MINUTES؛ ساعت‌های گذشته امروز حذف می‌شوند."""
    start_h, start_m = map(int, WORK_START.split(":"))
    end_h, end_m = map(int, WORK_END.split(":"))
    now = datetime.now()
    slots = []
    cur = datetime.combine(d, time(start_h, start_m))
    end = datetime.combine(d, time(end_h, end_m))
    while cur < end:
        if d != date.today() or cur > now + timedelta(minutes=30):
            slots.append(cur.strftime("%H:%M"))
        cur += timedelta(minutes=SLOT_MINUTES)
    return slots


@router.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(
        f"سلام 👋 به «{BUSINESS_NAME}» خوش آمدید!\n\n"
        "برای رزرو نوبت، از منوی زیر خدمت موردنظرتان را انتخاب کنید.\n"
        "رزروهای خودتان را هم با دستور /mybookings می‌بینید.",
        reply_markup=keyboards.services_keyboard(SERVICES),
    )


@router.message(Command("mybookings"))
async def cmd_my_bookings(message: Message):
    bookings = database.list_user_bookings(message.from_user.id)
    if not bookings:
        await message.answer("رزرو فعالی ندارید 🙂 برای رزرو جدید /start را بزنید.")
        return
    lines = ["📋 رزروهای شما:\n"]
    for b in bookings:
        lines.append(
            f"• {b['service_name']} — {to_fa_digits(b['date'])} ساعت {to_fa_digits(b['time'])}\n"
            f"  شماره رزرو: BK-{b['id']}"
        )
    await message.answer(
        "\n\n".join(lines),
        reply_markup=keyboards.my_bookings_keyboard(bookings),
    )


@router.message(Command("admin"))
async def cmd_admin(message: Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer("این بخش فقط برای مدیر است.")
        return
    today = date.today().isoformat()
    bookings = database.list_day_bookings(today)
    if not bookings:
        await message.answer(f"📅 امروز ({to_fa_digits(today)}) رزروی ثبت نشده است.")
        return
    lines = [f"📅 رزروهای امروز ({to_fa_digits(today)}):\n"]
    for b in bookings:
        lines.append(
            f"• ساعت {to_fa_digits(b['time'])} — {b['service_name']}\n"
            f"  👤 {b['user_name']} — {to_fa_digits(b['phone'])}"
        )
    await message.answer("\n\n".join(lines))


@router.callback_query(F.data.startswith("service:"))
async def cb_service(callback: CallbackQuery, state: FSMContext):
    service_id = int(callback.data.split(":")[1])
    service = SERVICE_BY_ID.get(service_id)
    if not service:
        await callback.answer("این خدمت پیدا نشد.", show_alert=True)
        return
    await state.update_data(service_id=service_id, service_name=service["name"])
    await callback.message.edit_text(
        f"خدمت انتخاب‌شده: {service['name']}\n"
        f"💰 قیمت: {to_fa_digits(f'{service['price']:,}')} تومان\n"
        f"⏱ مدت: {to_fa_digits(str(service['duration_min']))} دقیقه\n\n"
        "حالا روز موردنظرتان را انتخاب کنید:",
        reply_markup=keyboards.days_keyboard(next_days(BOOK_DAYS)),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("day:"))
async def cb_day(callback: CallbackQuery, state: FSMContext):
    chosen = callback.data.split(":", 1)[1]
    d = date.fromisoformat(chosen)
    free = [s for s in day_slots(d) if database.is_slot_free(chosen, s)]
    if not free:
        await callback.answer("متاسفانه این روز ساعت خالی ندارد.", show_alert=True)
        return
    await state.update_data(date=chosen)
    await callback.message.edit_text(
        f"روز انتخاب‌شده: {fa_date_label(d)}\n\nساعت موردنظرتان را انتخاب کنید:",
        reply_markup=keyboards.slots_keyboard(free, chosen),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("slot:"))
async def cb_slot(callback: CallbackQuery, state: FSMContext):
    _, chosen_date, chosen_time = callback.data.split(":")
    if not database.is_slot_free(chosen_date, chosen_time):
        await callback.answer("این ساعت همین الان پر شد؛ لطفاً ساعت دیگری انتخاب کنید.", show_alert=True)
        return
    await state.update_data(time=chosen_time)
    await callback.message.edit_text("نام و نام خانوادگی خودتان را بنویسید:")
    await state.set_state(BookingFlow.waiting_name)
    await callback.answer()


@router.message(BookingFlow.waiting_name)
async def got_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if len(name) < 2:
        await message.answer("نام را کامل بنویسید 🙂")
        return
    await state.update_data(user_name=name)
    await message.answer("شماره موبایل خودتان را بنویسید (مثل 09123456789):")
    await state.set_state(BookingFlow.waiting_phone)


@router.message(BookingFlow.waiting_phone)
async def got_phone(message: Message, state: FSMContext):
    phone = message.text.strip().replace(" ", "").replace("-", "")
    phone = phone.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
    if not (phone.isdigit() and len(phone) in (10, 11) and phone.startswith("09")):
        await message.answer("شماره موبایل معتبر نیست؛ مثل 09123456789 بنویسید.")
        return
    data = await state.get_data()
    service = SERVICE_BY_ID[data["service_id"]]
    d = date.fromisoformat(data["date"])
    await state.update_data(phone=phone)
    await message.answer(
        "📋 پیش‌نمایش رزرو:\n\n"
        f"🏢 {BUSINESS_NAME}\n"
        f"✂️ خدمت: {service['name']}\n"
        f"📅 روز: {fa_date_label(d)}\n"
        f"🕐 ساعت: {to_fa_digits(data['time'])}\n"
        f"👤 نام: {data['user_name']}\n"
        f"📱 موبایل: {to_fa_digits(phone)}\n"
        f"💰 قیمت: {to_fa_digits(f'{service['price']:,}')} تومان\n\n"
        "تایید می‌کنید؟",
        reply_markup=keyboards.confirm_keyboard(),
    )
    await state.set_state(BookingFlow.waiting_confirm)


@router.callback_query(F.data.startswith("confirm:"))
async def cb_confirm(callback: CallbackQuery, state: FSMContext):
    if callback.data == "confirm:no":
        await state.clear()
        await callback.message.edit_text("رزرو لغو شد. برای شروع دوباره /start را بزنید.")
        await callback.answer()
        return
    data = await state.get_data()
    if not database.is_slot_free(data["date"], data["time"]):
        await state.clear()
        await callback.message.edit_text("متاسفانه این ساعت همین الان پر شد؛ لطفاً دوباره تلاش کنید.")
        await callback.answer()
        return
    booking_id = database.add_booking(
        user_id=callback.from_user.id,
        user_name=data["user_name"],
        phone=data["phone"],
        service_id=data["service_id"],
        service_name=data["service_name"],
        date=data["date"],
        time=data["time"],
    )
    await state.clear()
    d = date.fromisoformat(data["date"])
    await callback.message.edit_text(
        "✅ رزرو شما ثبت شد!\n\n"
        f"🔖 شماره رزرو: BK-{booking_id}\n"
        f"✂️ {data['service_name']}\n"
        f"📅 {fa_date_label(d)} ساعت {to_fa_digits(data['time'])}\n\n"
        "منتظر شما هستیم 🌸 برای لغو، دستور /mybookings را بزنید."
    )
    if ADMIN_ID:
        try:
            await callback.bot.send_message(
                ADMIN_ID,
                f"🔔 رزرو جدید (BK-{booking_id}):\n"
                f"{data['service_name']} — {data['date']} ساعت {data['time']}\n"
                f"👤 {data['user_name']} — {data['phone']}",
            )
        except Exception as exc:  # مدیر شاید ربات را بلاک کرده باشد
            logger.warning("Could not notify admin: %s", exc)
    await callback.answer()


@router.callback_query(F.data.startswith("cancel:"))
async def cb_cancel(callback: CallbackQuery):
    booking_id = int(callback.data.split(":")[1])
    if database.cancel_booking(booking_id, callback.from_user.id):
        await callback.message.edit_text(f"رزرو BK-{booking_id} لغو شد. امیدواریم دوباره ببینیمتان 🌸")
        if ADMIN_ID:
            try:
                await callback.bot.send_message(ADMIN_ID, f"⚠️ رزرو BK-{booking_id} توسط مشتری لغو شد.")
            except Exception as exc:
                logger.warning("Could not notify admin: %s", exc)
    else:
        await callback.answer("این رزرو پیدا نشد یا قبلاً لغو شده است.", show_alert=True)
    await callback.answer()


@router.callback_query(F.data.startswith("back:"))
async def cb_back(callback: CallbackQuery):
    if callback.data == "back:services":
        await callback.message.edit_text(
            "خدمت موردنظرتان را انتخاب کنید:",
            reply_markup=keyboards.services_keyboard(SERVICES),
        )
    else:  # back:days
        await callback.message.edit_text(
            "روز موردنظرتان را انتخاب کنید:",
            reply_markup=keyboards.days_keyboard(next_days(BOOK_DAYS)),
        )
    await callback.answer()


async def main():
    if not CFG.get("bot_token"):
        raise SystemExit("توکن ربات را در config.json بگذارید (نمونه: config.example.json)")
    database.init_db()
    bot = Bot(token=CFG["bot_token"])
    dp = Dispatcher()
    dp.include_router(router)
    logger.info("Booking bot started for %s", BUSINESS_NAME)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
