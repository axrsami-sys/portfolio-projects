"""ربات ثبت هزینه تلگرام — aiogram 3

کاربر مبلغ را می‌فرستد، دسته را انتخاب می‌کند و هزینه ثبت می‌شود.
گزارش روزانه، هفتگی و ماهانه + لیست و حذف هزینه‌ها.

اجرا:
    pip install -r requirements.txt
    python main.py
"""

import asyncio
import logging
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

import database
from config import load_token

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# دسته‌های هزینه — کلیدها در دیتابیس ذخیره می‌شوند
CATEGORIES = [
    ("🍔 خوراک", "خوراک"),
    ("🚗 حمل‌ونقل", "حمل‌ونقل"),
    ("🏠 خانه", "خانه"),
    ("👕 پوشاک", "پوشاک"),
    ("💊 سلامت", "سلامت"),
    ("🎮 تفریح", "تفریح"),
    ("📚 آموزش", "آموزش"),
    ("💡 قبوض", "قبوض"),
    ("🛒 خرید", "خرید"),
    ("📦 سایر", "سایر"),
]
CATEGORY_LABELS = {value: label for label, value in CATEGORIES}

# ارقام فارسی/عربی به لاتین
_FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def fa_num(n: int) -> str:
    """عدد را با جداکننده هزارگان و ارقام فارسی برمی‌گرداند."""
    return f"{n:,}".translate(_FA_DIGITS)


def parse_amount(text: str) -> int | None:
    """متن ورودی را به مبلغ (تومان) تبدیل می‌کند؛ نامعتبر = None."""
    cleaned = text.strip().translate(_FA_DIGITS).replace(",", "").replace("٬", "")
    cleaned = cleaned.replace(" ", "")
    if not cleaned.isdigit():
        return None
    amount = int(cleaned)
    return amount if 0 < amount <= 999_999_999 else None


class AddExpense(StatesGroup):
    waiting_amount = State()
    waiting_category = State()
    waiting_description = State()


def main_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="➕ ثبت هزینه"), KeyboardButton(text="📊 گزارش")],
            [KeyboardButton(text="📋 هزینه‌های اخیر"), KeyboardButton(text="❓ راهنما")],
        ],
        resize_keyboard=True,
    )


def category_keyboard() -> InlineKeyboardMarkup:
    rows = []
    for i in range(0, len(CATEGORIES), 2):
        row = [
            InlineKeyboardButton(text=label, callback_data=f"cat:{value}")
            for label, value in CATEGORIES[i:i + 2]
        ]
        rows.append(row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def cmd_start(message: types.Message) -> None:
    await message.answer(
        "👋 سلام! من ربات ثبت هزینه‌ام.\n\n"
        "هر هزینه‌ای که می‌کنی، مبلغش را بفرست تا ثبتش کنم؛ "
        "بعد دسته‌اش را انتخاب کن.\n\n"
        "مثال: <code>25000</code> یا <code>۲۵٬۰۰۰</code>\n\n"
        "دستورها:\n"
        "📊 /report — گزارش امروز، هفته و ماه\n"
        "📋 /list — ده هزینه آخر (با امکان حذف)",
        reply_markup=main_keyboard(),
        parse_mode="HTML",
    )


async def cmd_help(message: types.Message) -> None:
    await message.answer(
        "❓ راهنما\n\n"
        "• برای ثبت هزینه، فقط مبلغ را بفرست (مثلاً 45000).\n"
        "• بعد دسته را از دکمه‌ها انتخاب کن و اگر خواستی توضیح بنویس.\n"
        "• /report گزارش امروز، این هفته و این ماه را با تفکیک دسته نشان می‌دهد.\n"
        "• /list ده هزینه آخر را نشان می‌دهد و با دکمه 🗑 می‌توانی حذف کنی.\n"
        "• توضیح را می‌توانی خالی بگذاری (دکمه «بدون توضیح»).",
        reply_markup=main_keyboard(),
    )


async def start_add_expense(message: types.Message, state: FSMContext) -> None:
    await state.set_state(AddExpense.waiting_amount)
    await message.answer("💰 مبلغ هزینه را به تومان بفرست (مثلاً 45000):")


async def amount_received(message: types.Message, state: FSMContext) -> None:
    amount = parse_amount(message.text or "")
    if amount is None:
        await message.answer("⚠️ مبلغ معتبر نیست. فقط عدد بفرست، مثلاً 45000:")
        return
    await state.update_data(amount=amount)
    await state.set_state(AddExpense.waiting_category)
    await message.answer(
        f"مبلغ: {fa_num(amount)} تومان\nحالا دسته هزینه را انتخاب کن:",
        reply_markup=category_keyboard(),
    )


async def category_chosen(callback: types.CallbackQuery, state: FSMContext) -> None:
    category = callback.data.split(":", 1)[1]
    await state.update_data(category=category)
    await state.set_state(AddExpense.waiting_description)
    await callback.message.edit_text(
        f"دسته: {CATEGORY_LABELS.get(category, category)}\n"
        "اگر توضیحی دارد بنویس، یا «بدون توضیح» را بزن:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="بدون توضیح ⏭", callback_data="nodesc")
        ]]),
    )
    await callback.answer()


async def description_received(message: types.Message, state: FSMContext) -> None:
    data = await state.get_data()
    expense_id = database.add_expense(
        user_id=message.from_user.id,
        amount=data["amount"],
        category=data["category"],
        description=(message.text or "").strip()[:200],
    )
    await state.clear()
    await message.answer(
        "✅ ثبت شد!\n"
        f"💰 {fa_num(data['amount'])} تومان — "
        f"{CATEGORY_LABELS.get(data['category'], data['category'])}\n"
        f"📊 هزینه امروز: {fa_num(database.total_today(message.from_user.id))} تومان",
        reply_markup=main_keyboard(),
    )


async def no_description(callback: types.CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    database.add_expense(
        user_id=callback.from_user.id,
        amount=data["amount"],
        category=data["category"],
        description="",
    )
    await state.clear()
    await callback.message.edit_text(
        "✅ ثبت شد!\n"
        f"💰 {fa_num(data['amount'])} تومان — "
        f"{CATEGORY_LABELS.get(data['category'], data['category'])}\n"
        f"📊 هزینه امروز: {fa_num(database.total_today(callback.from_user.id))} تومان",
    )
    await callback.answer()


async def cmd_report(message: types.Message) -> None:
    user_id = message.from_user.id
    today = database.total_today(user_id)
    week = database.total_week(user_id)
    month = database.total_month(user_id)
    by_cat = database.by_category_month(user_id)

    lines = [
        "📊 <b>گزارش هزینه‌ها</b>\n",
        f"🗓 امروز: <b>{fa_num(today)}</b> تومان",
        f"📅 این هفته: <b>{fa_num(week)}</b> تومان",
        f"🗓 این ماه: <b>{fa_num(month)}</b> تومان",
    ]
    if by_cat:
        lines.append("\n<b>تفکیک ماه جاری:</b>")
        for cat, total in by_cat:
            share = (total / month * 100) if month else 0
            lines.append(
                f"• {CATEGORY_LABELS.get(cat, cat)}: {fa_num(total)} تومان ({share:.0f}٪)"
            )
    else:
        lines.append("\nهنوز هزینه‌ای در این ماه ثبت نشده است.")
    await message.answer("\n".join(lines), parse_mode="HTML")


async def cmd_list(message: types.Message) -> None:
    user_id = message.from_user.id
    items = database.recent(user_id)
    if not items:
        await message.answer("هنوز هزینه‌ای ثبت نکرده‌ای. مبلغ را بفرست تا ثبت کنم 🙂")
        return
    lines = ["📋 <b>ده هزینه آخر:</b>\n"]
    buttons = []
    for it in items:
        dt = datetime.strptime(it["created_at"], "%Y-%m-%d %H:%M:%S")
        label = CATEGORY_LABELS.get(it["category"], it["category"])
        desc = f" — {it['description']}" if it["description"] else ""
        lines.append(
            f"• {fa_num(it['amount'])} تومان | {label}{desc} | "
            f"{dt.strftime('%m/%d %H:%M')}"
        )
        buttons.append([InlineKeyboardButton(
            text=f"🗑 حذف {fa_num(it['amount'])} تومان ({label})",
            callback_data=f"del:{it['id']}",
        )])
    await message.answer(
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
    )


async def delete_chosen(callback: types.CallbackQuery) -> None:
    expense_id = int(callback.data.split(":", 1)[1])
    ok = database.delete_expense(callback.from_user.id, expense_id)
    await callback.answer("🗑 حذف شد." if ok else "پیدا نشد.")
    if ok:
        await callback.message.edit_text(
            "🗑 هزینه حذف شد.\nبرای دیدن لیست جدید /list را بزن."
        )


async def main() -> None:
    database.init_db()
    bot = Bot(token=load_token())
    dp = Dispatcher()

    dp.message.register(cmd_start, CommandStart())
    dp.message.register(cmd_help, Command("help"))
    dp.message.register(cmd_help, F.text == "❓ راهنما")
    dp.message.register(cmd_report, Command("report"))
    dp.message.register(cmd_report, F.text == "📊 گزارش")
    dp.message.register(cmd_list, Command("list"))
    dp.message.register(cmd_list, F.text == "📋 هزینه‌های اخیر")
    dp.message.register(start_add_expense, F.text == "➕ ثبت هزینه")
    dp.message.register(amount_received, AddExpense.waiting_amount)
    dp.message.register(description_received, AddExpense.waiting_description)
    dp.callback_query.register(category_chosen, F.data.startswith("cat:"))
    dp.callback_query.register(no_description, F.data == "nodesc")
    dp.callback_query.register(delete_chosen, F.data.startswith("del:"))

    logger.info("ربات ثبت هزینه شروع به کار کرد.")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
