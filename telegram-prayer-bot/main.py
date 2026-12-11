"""ربات اوقات شرعی تلگرام — aiogram 3 + Aladhan API (رایگان، بدون کلید).

دستورها:
  /start       شروع و انتخاب شهر
  /times       اوقات شرعی امروز
  /tomorrow    اوقات شرعی فردا
  /next        نماز بعدی و زمان باقی‌مانده
  /city        تغییر شهر
  /subscribe   دریافت پیام صبحگاهی اوقات شرعی هر روز ساعت ۵ صبح
  /unsubscribe لغو پیام صبحگاهی
  /help        راهنما
"""

import asyncio
import logging
from datetime import datetime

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

import config
import database
import prayer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

router = Router()
conn = database.connect(config.DATABASE_PATH)


class CityForm(StatesGroup):
    waiting_for_city = State()


def city_keyboard():
    """کیبورد شیشه‌ای شهرها — ۲ ستون."""
    names = list(prayer.CITIES.keys())
    rows = []
    for i in range(0, len(names), 2):
        row = [
            InlineKeyboardButton(text=name, callback_data=f"city:{name}")
            for name in names[i : i + 2]
        ]
        rows.append(row)
    rows.append(
        [InlineKeyboardButton(text="✍️ شهر دیگر…", callback_data="city:other")]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_user_city(user_id):
    user = database.get_user(conn, user_id)
    return user[0] if user else "تهران"


async def send_today_times(message, city_fa):
    city_en, country = prayer.CITIES.get(city_fa, ("Tehran", "Iran"))
    timings = await prayer.fetch_timings(city_en, country, config.METHOD)
    if timings is None:
        await message.answer(
            "⚠️ در حال حاضر به سرویس اوقات شرعی دسترسی نیست. چند دقیقه دیگر دوباره تلاش کنید."
        )
        return
    now = prayer.tehran_now(config.TIMEZONE)
    text = prayer.format_timings_message(city_fa, timings, now.date(), config.TIMEZONE)
    await message.answer(text, parse_mode="HTML")


@router.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(
        "🕌 <b>سلام! ربات اوقات شرعی</b>\n\n"
        "اوقات شرعی شهرهای ایران را نشان می‌دهم و هر روز صبح ساعت ۵، "
        "اوقات امروز را برایتان می‌فرستم.\n\n"
        "اول شهرتان را انتخاب کنید:",
        parse_mode="HTML",
        reply_markup=city_keyboard(),
    )


@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "🕌 <b>راهنمای ربات اوقات شرعی</b>\n\n"
        "/times — اوقات شرعی امروز\n"
        "/tomorrow — اوقات شرعی فردا\n"
        "/next — نماز بعدی و زمان باقی‌مانده\n"
        "/city — تغییر شهر\n"
        "/subscribe — پیام صبحگاهی هر روز ساعت ۵\n"
        "/unsubscribe — لغو پیام صبحگاهی\n\n"
        "می‌توانید نام شهر را هم مستقیم بنویسید؛ اگر شهر در فهرست نباشد، "
        "با همان نام از سرویس اوقات شرعی پرسیده می‌شود."
    )


@router.message(Command("times"))
async def cmd_times(message: Message):
    await send_today_times(message, get_user_city(message.from_user.id))


@router.message(Command("tomorrow"))
async def cmd_tomorrow(message: Message):
    city_fa = get_user_city(message.from_user.id)
    city_en, country = prayer.CITIES.get(city_fa, ("Tehran", "Iran"))
    day = prayer.tomorrow_date(config.TIMEZONE)
    timings = await prayer.fetch_timings(city_en, country, config.METHOD, day=day)
    if timings is None:
        await message.answer("⚠️ در حال حاضر به سرویس اوقات شرعی دسترسی نیست.")
        return
    text = prayer.format_timings_message(city_fa, timings, day, config.TIMEZONE)
    await message.answer(text, parse_mode="HTML")


@router.message(Command("next"))
async def cmd_next(message: Message):
    city_fa = get_user_city(message.from_user.id)
    city_en, country = prayer.CITIES.get(city_fa, ("Tehran", "Iran"))
    timings = await prayer.fetch_timings(city_en, country, config.METHOD)
    if timings is None:
        await message.answer("⚠️ در حال حاضر به سرویس اوقات شرعی دسترسی نیست.")
        return
    now = prayer.tehran_now(config.TIMEZONE)
    await message.answer(
        prayer.format_next_message(city_fa, timings, now), parse_mode="HTML"
    )


@router.message(Command("city"))
async def cmd_city(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("🏙 شهرتان را انتخاب کنید:", reply_markup=city_keyboard())


@router.message(Command("subscribe"))
async def cmd_subscribe(message: Message):
    database.set_subscribed(conn, message.from_user.id, True)
    await message.answer(
        "✅ پیام صبحگاهی فعال شد — هر روز ساعت ۵ صبح، اوقات شرعی امروز را می‌فرستم."
    )


@router.message(Command("unsubscribe"))
async def cmd_unsubscribe(message: Message):
    database.set_subscribed(conn, message.from_user.id, False)
    await message.answer("🔕 پیام صبحگاهی لغو شد.")


@router.callback_query(F.data.startswith("city:"))
async def city_chosen(callback: CallbackQuery, state: FSMContext):
    city = callback.data.split(":", 1)[1]
    if city == "other":
        await state.set_state(CityForm.waiting_for_city)
        await callback.message.answer(
            "✍️ نام شهر را به انگلیسی بنویسید (مثلاً Mashhad):"
        )
        await callback.answer()
        return
    database.set_city(conn, callback.from_user.id, city)
    await callback.message.answer(f"✅ شهر شما «{city}» ثبت شد.")
    await callback.answer()
    await send_today_times(callback.message, city)


@router.message(CityForm.waiting_for_city)
async def city_typed(message: Message, state: FSMContext):
    city_en = message.text.strip()
    if not city_en or len(city_en) > 60:
        await message.answer("نام شهر معتبر نیست؛ دوباره بنویسید.")
        return
    # اعتبارسنجی با یک درخواست واقعی به API
    timings = await prayer.fetch_timings(city_en, "Iran", config.METHOD)
    if timings is None:
        await message.answer(
            "⚠️ این شهر پیدا نشد یا سرویس در دسترس نیست؛ نام انگلیسی شهر را بررسی کنید."
        )
        return
    # شهرهای سفارشی را هم در حافظه نگه می‌داریم تا دفعات بعد کار کند
    prayer.CITIES[city_en] = (city_en, "Iran")
    database.set_city(conn, message.from_user.id, city_en)
    await state.clear()
    await message.answer(f"✅ شهر «{city_en}» ثبت شد.")
    await send_today_times(message, city_en)


@router.message(F.text & ~F.text.startswith("/"))
async def plain_city(message: Message):
    """اگر کاربر نام یک شهر از فهرست را تایپ کرد، همان شهر را ثبت کن."""
    text = message.text.strip()
    if text in prayer.CITIES:
        database.set_city(conn, message.from_user.id, text)
        await message.answer(f"✅ شهر شما «{text}» ثبت شد.")
        await send_today_times(message, text)
    else:
        await message.answer(
            "نام شهر را از فهرست انتخاب کنید یا دستور /city را بفرستید.\n"
            "راهنما: /help"
        )


async def morning_sender(bot: Bot):
    """هر دقیقه بررسی می‌کند؛ ساعت ۵ صبح، اوقات امروز را به مشترکین می‌فرستد."""
    last_sent_date = None
    while True:
        try:
            now = prayer.tehran_now(config.TIMEZONE)
            if (
                now.hour == config.MORNING_HOUR
                and now.minute == config.MORNING_MINUTE
                and now.date() != last_sent_date
            ):
                last_sent_date = now.date()
                for user_id, city_fa in database.list_subscribers(conn):
                    city_en, country = prayer.CITIES.get(city_fa, ("Tehran", "Iran"))
                    timings = await prayer.fetch_timings(
                        city_en, country, config.METHOD
                    )
                    if timings is None:
                        continue
                    text = prayer.format_timings_message(
                        city_fa, timings, now.date(), config.TIMEZONE
                    )
                    try:
                        await bot.send_message(user_id, text, parse_mode="HTML")
                    except Exception as exc:  # کاربر ربات را بلاک کرده باشد
                        logger.warning("ارسال به %s ناموفق بود: %s", user_id, exc)
                logger.info("پیام صبحگاهی %s ارسال شد.", now.date())
        except Exception as exc:  # حلقه پس‌زمینه هرگز نباید بمیرد
            logger.exception("خطا در حلقه پیام صبحگاهی: %s", exc)
        await asyncio.sleep(60)


async def main():
    bot = Bot(token=config.BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)
    asyncio.create_task(morning_sender(bot))
    logger.info("ربات اوقات شرعی شروع به کار کرد.")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
