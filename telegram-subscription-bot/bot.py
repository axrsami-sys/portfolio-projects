"""ربات مدیریت اشتراک تلگرام (aiogram 3).

ربات مدیریت اشتراک پولی کانال/گروه: نمایش پلن‌های اشتراک، ثبت درخواست
با ارسال رسید پرداخت، تایید یا رد توسط مدیر، فعال‌سازی اشتراک با
تاریخ انقضا، یادآوری خودکار سه روز قبل از انقضا و اطلاع انقضا.
همه داده‌ها در SQLite ذخیره می‌شود؛ بدون نیاز به دیتابیس خارجی.

نحوه اجرا:
    1. فایل config.json را از روی config.example.json بسازید و توکن ربات
       (از BotFather) و شناسه عددی مدیر را در آن بگذارید.
    2. pip install -r requirements.txt
    3. python bot.py
"""

import asyncio
import json
import sqlite3
from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

CONFIG_PATH = "config.json"
DB_PATH = "subscriptions.db"
REMIND_DAYS_BEFORE = 3

with open(CONFIG_PATH, encoding="utf-8") as f:
    CONFIG = json.load(f)

BOT_TOKEN = CONFIG["bot_token"]
ADMIN_ID = int(CONFIG["admin_id"])
PLANS = CONFIG["plans"]  # [{"id": "1m", "title": "یک ماهه", "days": 30, "price": 100000}]
CARD_NUMBER = CONFIG.get("card_number", "")
CARD_OWNER = CONFIG.get("card_owner", "")

router = Router()


def fa_num(n: int) -> str:
    """تبدیل ارقام لاتین به فارسی."""
    return str(n).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def fa_money(n: int) -> str:
    """قیمت با جداکننده هزارگان و ارقام فارسی."""
    return fa_num(f"{n:,}".replace(",", "٬"))


# ---------------------------------------------------------------- دیتابیس
def init_db() -> None:
    with sqlite3.connect(DB_PATH) as con:
        con.execute(
            """CREATE TABLE IF NOT EXISTS subscriptions (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                plan_id TEXT,
                plan_title TEXT,
                start_date TEXT,
                end_date TEXT,
                status TEXT DEFAULT 'pending',
                receipt_file_id TEXT,
                reminded INTEGER DEFAULT 0
            )"""
        )
        con.execute(
            """CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                plan_id TEXT,
                plan_title TEXT,
                price INTEGER,
                receipt_file_id TEXT,
                receipt_text TEXT,
                status TEXT DEFAULT 'pending',
                created_at TEXT
            )"""
        )
        con.commit()


def get_subscription(user_id: int):
    with sqlite3.connect(DB_PATH) as con:
        return con.execute(
            "SELECT plan_title, start_date, end_date, status FROM subscriptions"
            " WHERE user_id = ?",
            (user_id,),
        ).fetchone()


def upsert_subscription(user_id, username, full_name, plan, start, end, receipt):
    with sqlite3.connect(DB_PATH) as con:
        con.execute(
            """INSERT INTO subscriptions
               (user_id, username, full_name, plan_id, plan_title,
                start_date, end_date, status, receipt_file_id, reminded)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?, 0)
               ON CONFLICT(user_id) DO UPDATE SET
                 plan_id=excluded.plan_id, plan_title=excluded.plan_title,
                 start_date=excluded.start_date, end_date=excluded.end_date,
                 status='active', receipt_file_id=excluded.receipt_file_id,
                 reminded=0""",
            (user_id, username, full_name, plan["id"], plan["title"],
             start.isoformat(), end.isoformat(), receipt),
        )
        con.commit()


def add_request(user_id, plan, receipt_file_id, receipt_text):
    with sqlite3.connect(DB_PATH) as con:
        cur = con.execute(
            """INSERT INTO requests
               (user_id, plan_id, plan_title, price, receipt_file_id,
                receipt_text, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (user_id, plan["id"], plan["title"], plan["price"],
             receipt_file_id, receipt_text, datetime.now().isoformat()),
        )
        con.commit()
        return cur.lastrowid


def get_request(request_id: int):
    with sqlite3.connect(DB_PATH) as con:
        return con.execute(
            "SELECT user_id, plan_id, plan_title, price, receipt_file_id,"
            " receipt_text, status FROM requests WHERE id = ?",
            (request_id,),
        ).fetchone()


def set_request_status(request_id: int, status: str) -> None:
    with sqlite3.connect(DB_PATH) as con:
        con.execute(
            "UPDATE requests SET status = ? WHERE id = ?",
            (status, request_id),
        )
        con.commit()


def pending_requests():
    with sqlite3.connect(DB_PATH) as con:
        return con.execute(
            "SELECT id, user_id, plan_title, price, created_at FROM requests"
            " WHERE status = 'pending' ORDER BY created_at"
        ).fetchall()


def expiring_soon(days: int):
    """اشتراک‌های فعالی که تا `days` روز دیگر منقضی می‌شوند و هنوز یادآوری نشده‌اند."""
    limit = (datetime.now() + timedelta(days=days)).date().isoformat()
    with sqlite3.connect(DB_PATH) as con:
        return con.execute(
            "SELECT user_id, plan_title, end_date FROM subscriptions"
            " WHERE status = 'active' AND reminded = 0 AND end_date <= ?",
            (limit,),
        ).fetchall()


def expired_subscriptions():
    today = datetime.now().date().isoformat()
    with sqlite3.connect(DB_PATH) as con:
        return con.execute(
            "SELECT user_id, plan_title, end_date FROM subscriptions"
            " WHERE status = 'active' AND end_date < ?",
            (today,),
        ).fetchall()


def mark_reminded(user_id: int) -> None:
    with sqlite3.connect(DB_PATH) as con:
        con.execute(
            "UPDATE subscriptions SET reminded = 1 WHERE user_id = ?",
            (user_id,),
        )
        con.commit()


def mark_expired(user_id: int) -> None:
    with sqlite3.connect(DB_PATH) as con:
        con.execute(
            "UPDATE subscriptions SET status = 'expired' WHERE user_id = ?",
            (user_id,),
        )
        con.commit()


def active_count() -> int:
    today = datetime.now().date().isoformat()
    with sqlite3.connect(DB_PATH) as con:
        return con.execute(
            "SELECT COUNT(*) FROM subscriptions"
            " WHERE status = 'active' AND end_date >= ?",
            (today,),
        ).fetchone()[0]


# ---------------------------------------------------------------- کیبوردها
def plans_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(
            text=f"{p['title']} — {fa_money(p['price'])} تومان",
            callback_data=f"plan:{p['id']}",
        )]
        for p in PLANS
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_request_keyboard(request_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="✅ تایید", callback_data=f"approve:{request_id}"),
        InlineKeyboardButton(
            text="❌ رد", callback_data=f"reject:{request_id}"),
    ]])


def main_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="💳 خرید اشتراک", callback_data="buy")],
        [InlineKeyboardButton(text="📋 وضعیت اشتراک من", callback_data="mysub")],
    ])


# ---------------------------------------------------------------- وضعیت‌ها
class BuyState(StatesGroup):
    waiting_receipt = State()


# ---------------------------------------------------------------- دستورها
@router.message(Command("start"))
async def cmd_start(message: Message):
    await message.answer(
        "👋 سلام! به ربات مدیریت اشتراک خوش آمدید.\n\n"
        "از اینجا می‌توانید اشتراک کانال/گروه را بخرید و وضعیت آن را ببینید.",
        reply_markup=main_keyboard(),
    )


@router.message(Command("mysub"))
async def cmd_mysub(message: Message):
    await show_subscription(message)


@router.callback_query(F.data == "mysub")
async def cb_mysub(callback: CallbackQuery):
    await show_subscription(callback.message)
    await callback.answer()


async def show_subscription(message: Message) -> None:
    sub = get_subscription(message.chat.id)
    if not sub or sub[3] != "active":
        await message.answer(
            "شما در حال حاضر اشتراک فعالی ندارید.\n"
            "برای خرید، روی «💳 خرید اشتراک» بزنید.",
            reply_markup=main_keyboard(),
        )
        return
    plan_title, start, end, _status = sub
    end_date = datetime.fromisoformat(end).date()
    days_left = (end_date - datetime.now().date()).days
    await message.answer(
        f"📋 اشتراک شما:\n\n"
        f"پلن: {plan_title}\n"
        f"شروع: {fa_num(start[:10])}\n"
        f"پایان: {fa_num(end[:10])}\n"
        f"روزهای باقی‌مانده: {fa_num(days_left)} روز"
    )


@router.message(Command("admin"))
async def cmd_admin(message: Message):
    if message.from_user.id != ADMIN_ID:
        await message.answer("⛔️ این دستور فقط برای مدیر است.")
        return
    pending = pending_requests()
    text = f"📊 پنل مدیر\n\nاشتراک فعال: {fa_num(active_count())}\nدرخواست در انتظار: {fa_num(len(pending))}\n"
    if pending:
        text += "\nدرخواست‌های در انتظار:\n"
        for req_id, user_id, title, price, created in pending:
            text += (
                f"\n#{fa_num(req_id)} — {title} ({fa_money(price)} تومان)\n"
                f"کاربر: {fa_num(user_id)} — {created[:16]}\n"
            )
    await message.answer(text)


# ---------------------------------------------------------------- خرید
@router.callback_query(F.data == "buy")
async def cb_buy(callback: CallbackQuery):
    await callback.message.answer(
        "💳 یکی از پلن‌ها را انتخاب کنید:",
        reply_markup=plans_keyboard(),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("plan:"))
async def cb_plan(callback: CallbackQuery, state: FSMContext):
    plan_id = callback.data.split(":", 1)[1]
    plan = next((p for p in PLANS if p["id"] == plan_id), None)
    if plan is None:
        await callback.answer("پلن پیدا نشد.")
        return
    await state.set_data({"plan": plan})
    await state.set_state(BuyState.waiting_receipt)
    card_line = ""
    if CARD_NUMBER:
        card_line = (
            f"\n\n💳 کارت: {fa_num(CARD_NUMBER)}"
            + (f" ({CARD_OWNER})" if CARD_OWNER else "")
        )
    await callback.message.answer(
        f"پلن انتخاب‌شده: {plan['title']} — {fa_money(plan['price'])} تومان"
        f"{card_line}\n\n"
        "پس از واریز، رسید پرداخت را همین‌جا بفرستید "
        "(عکس رسید یا شماره پیگیری)."
    )
    await callback.answer()


@router.message(BuyState.waiting_receipt, F.photo)
async def receipt_photo(message: Message, state: FSMContext):
    data = await state.get_data()
    plan = data["plan"]
    file_id = message.photo[-1].file_id
    request_id = add_request(message.from_user.id, plan, file_id, "")
    await notify_admin(message.bot, request_id, message.from_user, plan, file_id)
    await message.answer(
        "✅ رسید شما ثبت شد و برای مدیر ارسال شد.\n"
        "پس از تایید، اشتراک شما فعال می‌شود."
    )
    await state.clear()


@router.message(BuyState.waiting_receipt, F.text)
async def receipt_text(message: Message, state: FSMContext):
    data = await state.get_data()
    plan = data["plan"]
    request_id = add_request(message.from_user.id, plan, "", message.text)
    await notify_admin(message.bot, request_id, message.from_user, plan, "")
    await message.answer(
        "✅ رسید شما ثبت شد و برای مدیر ارسال شد.\n"
        "پس از تایید، اشتراک شما فعال می‌شود."
    )
    await state.clear()


async def notify_admin(bot: Bot, request_id, user, plan, file_id):
    text = (
        f"🔔 درخواست اشتراک جدید #{fa_num(request_id)}\n\n"
        f"کاربر: {user.full_name} (@{user.username or '—'})\n"
        f"شناسه: {fa_num(user.id)}\n"
        f"پلن: {plan['title']} — {fa_money(plan['price'])} تومان"
    )
    if file_id:
        await bot.send_photo(
            ADMIN_ID, file_id, caption=text,
            reply_markup=admin_request_keyboard(request_id),
        )
    else:
        await bot.send_message(
            ADMIN_ID, text, reply_markup=admin_request_keyboard(request_id),
        )


# ---------------------------------------------------------------- تایید/رد مدیر
async def _mark_admin_message(callback: CallbackQuery, suffix: str) -> None:
    """افزودن نتیجه بررسی به پیام مدیر (متن یا کپشن عکس)."""
    message = callback.message
    if message.photo:
        caption = message.caption or ""
        await message.edit_caption(caption=caption + "\n\n" + suffix)
    else:
        text = message.text or ""
        await message.edit_text(text + "\n\n" + suffix)


@router.callback_query(F.data.startswith("approve:"))
async def cb_approve(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("فقط مدیر می‌تواند تایید کند.")
        return
    request_id = int(callback.data.split(":", 1)[1])
    req = get_request(request_id)
    if not req or req[6] != "pending":
        await callback.answer("این درخواست قبلاً بررسی شده است.")
        return
    user_id, plan_id, plan_title, price, receipt, _text, _status = req
    plan = next((p for p in PLANS if p["id"] == plan_id), None)
    if plan is None:
        plan = {"id": plan_id, "title": plan_title, "days": 30, "price": price}
    start = datetime.now()
    end = start + timedelta(days=int(plan["days"]))
    with sqlite3.connect(DB_PATH) as con:
        user = con.execute(
            "SELECT username FROM subscriptions WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    # نام کاربری و نام کامل را از تلگرام می‌گیریم اگر در دیتابیس نباشد
    username = user[0] if user else ""
    try:
        chat = await callback.bot.get_chat(user_id)
        username = chat.username or username
        full_name = chat.full_name
    except Exception:
        full_name = ""
    upsert_subscription(user_id, username, full_name, plan, start, end, receipt)
    set_request_status(request_id, "approved")
    await _mark_admin_message(callback, "✅ تایید شد.")
    await callback.bot.send_message(
        user_id,
        f"🎉 اشتراک شما فعال شد!\n\n"
        f"پلن: {plan['title']}\n"
        f"تاریخ پایان: {fa_num(end.date().isoformat())}\n\n"
        "از همراهی شما سپاسگزاریم. 🙏",
    )
    await callback.answer("اشتراک فعال شد.")


@router.callback_query(F.data.startswith("reject:"))
async def cb_reject(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("فقط مدیر می‌تواند رد کند.")
        return
    request_id = int(callback.data.split(":", 1)[1])
    req = get_request(request_id)
    if not req or req[6] != "pending":
        await callback.answer("این درخواست قبلاً بررسی شده است.")
        return
    set_request_status(request_id, "rejected")
    await _mark_admin_message(callback, "❌ رد شد.")
    await callback.bot.send_message(
        req[0],
        "❌ متاسفانه درخواست اشتراک شما تایید نشد.\n"
        "برای بررسی بیشتر با مدیر در تماس باشید.",
    )
    await callback.answer("درخواست رد شد.")


# ---------------------------------------------------------------- یادآوری خودکار
async def reminder_loop(bot: Bot) -> None:
    """هر ساعت: یادآوری انقضای نزدیک و اطلاع انقضای گذشته."""
    while True:
        try:
            for user_id, title, end in expiring_soon(REMIND_DAYS_BEFORE):
                end_date = datetime.fromisoformat(end).date()
                days_left = (end_date - datetime.now().date()).days
                await bot.send_message(
                    user_id,
                    f"⏰ یادآوری: اشتراک «{title}» شما "
                    f"{fa_num(days_left)} روز دیگر تمام می‌شود.\n"
                    "برای تمدید، از دکمه «💳 خرید اشتراک» استفاده کنید.",
                )
                mark_reminded(user_id)
            for user_id, title, _end in expired_subscriptions():
                await bot.send_message(
                    user_id,
                    f"⚠️ اشتراک «{title}» شما به پایان رسید.\n"
                    "برای ادامه دسترسی، اشتراک خود را تمدید کنید.",
                )
                mark_expired(user_id)
        except Exception as exc:  # noqa: BLE001 - حلقه نباید بمیرد
            print("reminder error:", exc)
        await asyncio.sleep(3600)


async def main() -> None:
    init_db()
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)
    asyncio.create_task(reminder_loop(bot))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
