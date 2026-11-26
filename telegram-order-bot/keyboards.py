"""دکمه‌های ربات سفارش غذا."""
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def fa(n) -> str:
    return f"{int(n):,}".translate(FA_DIGITS)


def main_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📋 منو"), KeyboardButton(text="🛒 سبد خرید")],
            [KeyboardButton(text="📦 سفارش‌های من")],
        ],
        resize_keyboard=True,
    )


def categories_keyboard(menu: dict) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=cat["name"], callback_data=f"cat:{cat['id']}")]
        for cat in menu["categories"]
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def items_keyboard(category: dict) -> InlineKeyboardMarkup:
    rows = []
    for item in category["items"]:
        rows.append([
            InlineKeyboardButton(
                text=f"{item['name']} — {fa(item['price'])} تومان",
                callback_data=f"add:{item['id']}",
            )
        ])
    rows.append([InlineKeyboardButton(text="🛒 دیدن سبد خرید", callback_data="show:cart")])
    rows.append([InlineKeyboardButton(text="⬅️ بازگشت به دسته‌ها", callback_data="back:categories")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def cart_keyboard(has_items: bool) -> InlineKeyboardMarkup:
    rows = []
    if has_items:
        rows.append([
            InlineKeyboardButton(text="✅ ثبت سفارش", callback_data="checkout:start"),
            InlineKeyboardButton(text="🗑 خالی کردن سبد", callback_data="clear:cart"),
        ])
    rows.append([InlineKeyboardButton(text="📋 ادامه خرید", callback_data="back:categories")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def checkout_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="-")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
