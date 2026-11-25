"""ربات یادآور تلگرام (aiogram 3) — ثبت یادآور با زمان، ارسال خودکار در موعد.

دستورها:
  /remind 10m متن یادآور        یادآور نسبی (s/m/h/d)
  /remind 18:30 متن یادآور      امروز ساعت ۱۸:۳۰ (اگر گذشته، فردا)
  /remind فردا 9:00 متن         فردا ساعت ۹ صبح
  /remind daily 8:00 متن        هر روز ساعت ۸ صبح (تکرار روزانه)
  /list                          لیست یادآورهای فعال + حذف با دکمه
  /cancel                        لغو مرحله فعلی

اجرا: config.json را از روی config.example.json بسازید و توکن ربات را بگذارید.
"""
import asyncio
import logging
import re
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import database
from config import load_config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

CFG = load_config()
TZ = ZoneInfo(CFG.get("timezone", "Asia/Tehran"))
CHECK_INTERVAL = CFG.get("check_interval_seconds", 20)

router = Router()

PERSIAN_WEEKDAYS = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]
PERSIAN_MONTHS = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]

FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
EN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")


def to_fa_digits(text: str) -> str:
    """تبدیل ارقام انگلیسی به فارسی برای نمایش."""
    return str(text).translate(FA_DIGITS)


def to_en_digits(text: str) -> str:
    """تبدیل ارقام فارسی به انگلیسی برای پردازش."""
    return str(text).translate(EN_DIGITS)


def fa_datetime_label(ts: int) -> str:
    """برچسب فارسی یک زمان، مثل «شنبه ۲ آذر، ساعت ۱۸:۳۰»."""
    dt = datetime.fromtimestamp(ts, tz=TZ)
    now = datetime.now(TZ)
    if dt.date() == now.date():
        day = "امروز"
    elif dt.date() == (now + timedelta(days=1)).date():
        day = "فردا"
    else:
        month = PERSIAN_MONTHS[dt.month - 1] if dt.month <= 12 else ""
        day = f"{PERSIAN_WEEKDAYS[dt.weekday()]} {dt.day} {month}"
    return f"{day}، ساعت {to_fa_digits(dt.strftime('%H:%M'))}"


def human_delay(seconds: int) -> str:
    """فاصله زمانی به زبان ساده: «۲ ساعت و ۱۵ دقیقه دیگر»."""
    seconds = max(0, int(seconds))
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    parts = []
    if days:
        parts.append(f"{to_fa_digits(days)} روز")
    if hours:
        parts.append(f"{to_fa_digits(hours)} ساعت")
    if minutes:
        parts.append(f"{to_fa_digits(minutes)} دقیقه")
    if seconds or not parts:
        parts.append(f"{to_fa_digits(seconds)} ثانیه")
    return " و ".join(parts) + " دیگر"


# ---------- پارس زمان ----------

RELATIVE_RE = re.compile(r"^(\d+)\s*([smhdSMHD])$")
CLOCK_RE = re.compile(r"^(\d{1,2}):(\d{2})$")


def parse_remind_args(args: str) -> tuple[int, str, str] | None:
    """پارس آرگومان‌های /remind.

    برمی‌گرداند: (زمان‌یونیکس، متن‌یادآور، نوع‌تکرار) یا None اگر نامعتبر باشد.
    نوع تکرار: "once" یا "daily".
    """
    args = to_en_digits(args.strip())
    if not args:
        return None
    now = datetime.now(TZ)

    # daily HH:MM متن  /  روزانه HH:MM متن
    m = re.match(r"^(?:daily|روزانه|هر روز)\s+(\d{1,2}):(\d{2})\s+(.+)$", args, re.IGNORECASE)
    if m:
        hour, minute, text = int(m.group(1)), int(m.group(2)), m.group(3).strip()
        if hour > 23 or minute > 59 or not text:
            return None
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        return int(target.timestamp()), text, "daily"

    # tomorrow HH:MM متن  /  فردا HH:MM متن
    m = re.match(r"^(?:tomorrow|فردا)\s+(\d{1,2}):(\d{2})\s+(.+)$", args, re.IGNORECASE)
    if m:
        hour, minute, text = int(m.group(1)), int(m.group(2)), m.group(3).strip()
        if hour > 23 or minute > 59 or not text:
            return None
        target = (now + timedelta(days=1)).replace(hour=hour, minute=minute, second=0, microsecond=0)
        return int(target.timestamp()), text, "once"

    # HH:MM متن — امروز، اگر گذشته باشد فردا
    m = re.match(r"^(\d{1,2}):(\d{2})\s+(.+)$", args)
    if m:
        hour, minute, text = int(m.group(1)), int(m.group(2)), m.group(3).strip()
        if hour > 23 or minute > 59 or not text:
            return None
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        return int(target.timestamp()), text, "once"

    # 10m / 2h / 30s / 1d متن — فاصله نسبی
    m = re.match(r"^(\d+)\s*([smhdSMHD])\s+(.+)$", args)
    if m:
        amount, unit, text = int(m.group(1)), m.group(2).lower(), m.group(3).strip()
        if amount <= 0 or not text:
            return None
        seconds = {"s": 1, "m": 60, "h": 3600, "d": 86400}[unit] * amount
        return int((now + timedelta(seconds=seconds)).timestamp()), text, "once"

    return None


class RemindFlow(StatesGroup):
    """مرحله ثبت یادآور: اول متن، بعد زمان."""
    waiting_text = State()
    waiting_time = State()


def delete_keyboard(reminder_id: int) -> InlineKeyboardMarkup:
    """دکمه حذف برای یک یادآور."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗑 حذف این یادآور", callback_data=f"del:{reminder_id}")]
    ])


def list_keyboard(reminders: list[dict]) -> InlineKeyboardMarkup:
    """دکمه‌های حذف برای لیست یادآورها."""
    rows = [
        [InlineKeyboardButton(
            text=f"🗑 {r['text'][:25]} — {fa_datetime_label(r['remind_at'])}",
            callback_data=f"del:{r['id']}",
        )]
        for r in reminders
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ---------- هندلرها ----------

@router.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(
        "👋 سلام! من ربات یادآورم.\n\n"
        "مثال‌ها:\n"
        "• `/remind 30m آب به گل‌ها بده`\n"
        "• `/remind 18:30 جلسه با مشتری`\n"
        "• `/remind فردا 9:00 تماس با بانک`\n"
        "• `/remind daily 8:00 ورزش صبحگاهی`\n\n"
        "دستورها: /remind ثبت یادآور، /list لیست یادآورها، /cancel لغو"
    )


@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "📖 راهنما\n\n"
        "ثبت یادآور:\n"
        "`/remind 10m متن` — ده دقیقه دیگر\n"
        "`/remind 2h متن` — دو ساعت دیگر\n"
        "`/remind 1d متن` — یک روز دیگر\n"
        "`/remind 18:30 متن` — امروز ساعت ۱۸:۳۰\n"
        "`/remind فردا 9:00 متن` — فردا ساعت ۹\n"
        "`/remind daily 8:00 متن` — هر روز ساعت ۸\n\n"
        "مشاهده و حذف: /list"
    )


@router.message(Command("remind"))
async def cmd_remind(message: Message, state: FSMContext):
    args = message.text.partition(" ")[2]
    parsed = parse_remind_args(args)
    if parsed is None:
        await state.set_state(RemindFlow.waiting_text)
        await message.answer(
            "📝 متن یادآور را بفرستید:\n(مثال: «تماس با مشتری»)"
        )
        return
    remind_at, text, repeat = parsed
    await _save_and_confirm(message, remind_at, text, repeat)


async def _save_and_confirm(message: Message, remind_at: int, text: str, repeat: str):
    reminder_id = database.add_reminder(
        user_id=message.from_user.id,
        text=text,
        remind_at=remind_at,
        repeat=repeat,
    )
    repeat_note = " (تکرار روزانه 🔁)" if repeat == "daily" else ""
    await message.answer(
        f"✅ یادآور ثبت شد{repeat_note}\n\n"
        f"📝 {text}\n"
        f"⏰ {fa_datetime_label(remind_at)} — {human_delay(remind_at - int(time.time()))}",
        reply_markup=delete_keyboard(reminder_id),
    )


@router.message(RemindFlow.waiting_text)
async def flow_text(message: Message, state: FSMContext):
    text = (message.text or "").strip()
    if not text:
        await message.answer("متن یادآور خالی است؛ لطفاً یک متن بفرستید.")
        return
    await state.update_data(text=text)
    await state.set_state(RemindFlow.waiting_time)
    await message.answer(
        "⏰ حالا زمانش را بفرستید:\n"
        "• `30m` یعنی ۳۰ دقیقه دیگر\n"
        "• `18:30` یعنی امروز ساعت ۱۸:۳۰\n"
        "• `فردا 9:00` یعنی فردا ساعت ۹\n"
        "• `daily 8:00` یعنی هر روز ساعت ۸"
    )


@router.message(RemindFlow.waiting_time)
async def flow_time(message: Message, state: FSMContext):
    data = await state.get_data()
    text = data.get("text", "")
    raw = (message.text or "").strip()
    # فقط زمان را پارس می‌کنیم؛ متن را از مرحله قبل می‌گیریم
    parsed = parse_remind_args(f"{raw} {text}")
    if parsed is None:
        await message.answer(
            "❌ زمان را نفهمیدم. یکی از این شکل‌ها را بفرستید:\n"
            "`30m` ، `2h` ، `18:30` ، `فردا 9:00` ، `daily 8:00`"
        )
        return
    remind_at, _, repeat = parsed
    await state.clear()
    await _save_and_confirm(message, remind_at, text, repeat)


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("لغو شد. 👍")


@router.message(Command("list"))
async def cmd_list(message: Message):
    reminders = database.list_reminders(message.from_user.id)
    if not reminders:
        await message.answer("📭 یادآور فعالی ندارید.\nبا /remind یکی بسازید.")
        return
    lines = ["📋 یادآورهای فعال شما:\n"]
    for r in reminders:
        repeat = " 🔁 روزانه" if r["repeat"] == "daily" else ""
        lines.append(f"• {r['text']}\n  ⏰ {fa_datetime_label(r['remind_at'])}{repeat}")
    await message.answer(
        "\n".join(lines) + "\n\nبرای حذف، روی یک مورد بزنید:",
        reply_markup=list_keyboard(reminders),
    )


@router.callback_query(F.data.startswith("del:"))
async def cb_delete(callback: CallbackQuery):
    reminder_id = int(callback.data.split(":", 1)[1])
    removed = database.delete_reminder(reminder_id, callback.from_user.id)
    await callback.answer("حذف شد." if removed else "این یادآور دیگر وجود ندارد.")
    if callback.message:
        reminders = database.list_reminders(callback.from_user.id)
        if not reminders:
            await callback.message.edit_text("📭 یادآور فعالی ندارید.")
        else:
            lines = ["📋 یادآورهای فعال شما:\n"]
            for r in reminders:
                repeat = " 🔁 روزانه" if r["repeat"] == "daily" else ""
                lines.append(f"• {r['text']}\n  ⏰ {fa_datetime_label(r['remind_at'])}{repeat}")
            await callback.message.edit_text(
                "\n".join(lines) + "\n\nبرای حذف، روی یک مورد بزنید:",
                reply_markup=list_keyboard(reminders),
            )


# ---------- حلقه ارسال یادآورها ----------

async def reminder_loop(bot: Bot):
    """هر چند ثانیه یادآورهای سررسیده را می‌فرستد؛ روزانه‌ها را ۲۴ ساعت جلو می‌برد."""
    while True:
        try:
            due = database.get_due_reminders()
            for r in due:
                try:
                    await bot.send_message(
                        r["user_id"],
                        f"⏰ یادآوری!\n\n📝 {r['text']}",
                    )
                except Exception as exc:  # کاربر ربات را بلاک کرده یا خطای شبکه
                    logger.warning("send reminder %s failed: %s", r["id"], exc)
                if r["repeat"] == "daily":
                    database.reschedule_reminder(r["id"], r["remind_at"] + 86400)
                else:
                    database.mark_sent(r["id"])
        except Exception as exc:
            logger.exception("reminder loop error: %s", exc)
        await asyncio.sleep(CHECK_INTERVAL)


async def main():
    database.init_db()
    bot = Bot(token=CFG["bot_token"])
    dp = Dispatcher()
    dp.include_router(router)
    asyncio.create_task(reminder_loop(bot))
    logger.info("یادآور تلگرام شروع به کار کرد.")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
