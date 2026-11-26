"""ربات سفارش غذا تلگرام (aiogram 3) — منوی دسته‌بندی‌شده، سبد خرید،
ثبت سفارش با نام/موبایل/آدرس و اطلاع‌رسانی به مدیر.

دستورها:
  /start        نمایش منو و دسته‌ها
  /cart         دیدن سبد خرید و تسویه
  /orders       سفارش‌های قبلی من
  /cancel       لغو مرحله فعلی

اجرا: config.json را از روی config.example.json بسازید و توکن ربات را بگذارید.
منو در menu.json قابل ویرایش است؛ قیمت‌ها به تومان هستند.
"""
import asyncio
import json
import logging
import sqlite3
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

import database
from config import load_config
from keyboards import (
    cart_keyboard,
    categories_keyboard,
    checkout_keyboard,
    items_keyboard,
    main_keyboard,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

CFG = load_config()
BASE_DIR = Path(__file__).resolve().parent
MENU = json.loads((BASE_DIR / "menu.json").read_text(encoding="utf-8"))
ADMIN_ID = CFG.get("admin_id")
DELIVERY_FEE = int(CFG.get("delivery_fee_toman", 0))
FREE_DELIVERY_FROM = int(CFG.get("free_delivery_from_toman", 0))

router = Router()

FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def fa(n) -> str:
    """نمایش عدد با ارقام فارسی و جداکننده هزارگان."""
    return f"{int(n):,}".translate(FA_DIGITS)


def find_item(item_id: str):
    for cat in MENU["categories"]:
        for item in cat["items"]:
            if item["id"] == item_id:
                return cat, item
    return None, None


def cart_total(cart: dict) -> int:
    total = 0
    for item_id, qty in cart.items():
        _, item = find_item(item_id)
        if item:
            total += item["price"] * qty
    return total


def cart_text(cart: dict) -> str:
    if not cart:
        return "🛒 سبد خرید شما خالی است.\nاز منو غذا انتخاب کنید."
    lines = ["🛒 <b>سبد خرید شما:</b>\n"]
    for item_id, qty in cart.items():
        _, item = find_item(item_id)
        if item:
            lines.append(f"• {item['name']} × {fa(qty)} — {fa(item['price'] * qty)} تومان")
    subtotal = cart_total(cart)
    fee = 0 if (FREE_DELIVERY_FROM and subtotal >= FREE_DELIVERY_FROM) else DELIVERY_FEE
    lines.append(f"\nجمع اقلام: {fa(subtotal)} تومان")
    lines.append(f"هزینه ارسال: {fa(fee)} تومان" if fee else "هزینه ارسال: رایگان 🎉")
    lines.append(f"<b>مبلغ نهایی: {fa(subtotal + fee)} تومان</b>")
    return "\n".join(lines)


class Checkout(StatesGroup):
    name = State()
    phone = State()
    address = State()
    note = State()


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        f"👋 به <b>{MENU['shop_name']}</b> خوش آمدید!\n\n"
        "از دسته‌های زیر غذا انتخاب کنید، به سبد اضافه کنید و سفارش ثبت کنید.",
        reply_markup=main_keyboard(),
    )
    await message.answer("📋 دسته‌بندی منو:", reply_markup=categories_keyboard(MENU))


@router.message(Command("cart"))
async def cmd_cart(message: Message, state: FSMContext):
    data = await state.get_data()
    cart = data.get("cart", {})
    await message.answer(cart_text(cart), reply_markup=cart_keyboard(bool(cart)))


@router.message(Command("orders"))
async def cmd_orders(message: Message):
    orders = database.list_user_orders(message.from_user.id)
    if not orders:
        await message.answer("هنوز سفارشی ثبت نکرده‌اید.")
        return
    lines = ["📦 <b>سفارش‌های شما:</b>\n"]
    for oid, total, status, created in orders:
        lines.append(f"#{fa(oid)} — {fa(total)} تومان — {status} — {created}")
    await message.answer("\n".join(lines))


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("لغو شد. برای شروع دوباره /start را بزنید.")


@router.message(F.text == "📋 منو")
async def btn_menu(message: Message):
    await message.answer("📋 دسته‌بندی منو:", reply_markup=categories_keyboard(MENU))


@router.message(F.text == "🛒 سبد خرید")
async def btn_cart(message: Message, state: FSMContext):
    data = await state.get_data()
    cart = data.get("cart", {})
    await message.answer(cart_text(cart), reply_markup=cart_keyboard(bool(cart)))


@router.message(F.text == "📦 سفارش‌های من")
async def btn_orders(message: Message):
    await cmd_orders(message)


@router.callback_query(F.data.startswith("cat:"))
async def show_category(callback: CallbackQuery):
    cat_id = callback.data.split(":", 1)[1]
    cat = next((c for c in MENU["categories"] if c["id"] == cat_id), None)
    if not cat:
        await callback.answer("دسته پیدا نشد.")
        return
    await callback.message.edit_text(
        f"🍽 <b>{cat['name']}</b>\nروی غذا بزنید تا به سبد اضافه شود:",
        reply_markup=items_keyboard(cat),
    )
    await callback.answer()


@router.callback_query(F.data == "back:categories")
async def back_to_categories(callback: CallbackQuery):
    await callback.message.edit_text(
        "📋 دسته‌بندی منو:", reply_markup=categories_keyboard(MENU)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("add:"))
async def add_to_cart(callback: CallbackQuery, state: FSMContext):
    item_id = callback.data.split(":", 1)[1]
    _, item = find_item(item_id)
    if not item:
        await callback.answer("غذا پیدا نشد.")
        return
    data = await state.get_data()
    cart = dict(data.get("cart", {}))
    cart[item_id] = cart.get(item_id, 0) + 1
    await state.update_data(cart=cart)
    await callback.answer(f"✅ {item['name']} به سبد اضافه شد ({fa(cart[item_id])} عدد)")


@router.callback_query(F.data.startswith("dec:"))
async def dec_from_cart(callback: CallbackQuery, state: FSMContext):
    item_id = callback.data.split(":", 1)[1]
    data = await state.get_data()
    cart = dict(data.get("cart", {}))
    if item_id in cart:
        cart[item_id] -= 1
        if cart[item_id] <= 0:
            del cart[item_id]
    await state.update_data(cart=cart)
    await callback.message.edit_text(cart_text(cart), reply_markup=cart_keyboard(bool(cart)))
    await callback.answer()


@router.callback_query(F.data == "show:cart")
async def show_cart(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    cart = data.get("cart", {})
    await callback.message.edit_text(cart_text(cart), reply_markup=cart_keyboard(bool(cart)))
    await callback.answer()


@router.callback_query(F.data == "clear:cart")
async def clear_cart(callback: CallbackQuery, state: FSMContext):
    await state.update_data(cart={})
    await callback.message.edit_text("🛒 سبد خرید خالی شد.", reply_markup=cart_keyboard(False))
    await callback.answer()


@router.callback_query(F.data == "checkout:start")
async def checkout_start(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if not data.get("cart"):
        await callback.answer("سبد خرید خالی است.")
        return
    await state.set_state(Checkout.name)
    await callback.message.answer("🧾 برای ثبت سفارش، <b>نام و نام خانوادگی</b> خود را بفرستید:")
    await callback.answer()


@router.message(Checkout.name)
async def checkout_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text.strip())
    await state.set_state(Checkout.phone)
    await message.answer("📱 شماره موبایل خود را بفرستید:")


@router.message(Checkout.phone)
async def checkout_phone(message: Message, state: FSMContext):
    phone = message.text.strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
    if not phone.replace("+", "").replace(" ", "").isdigit() or len(phone) < 10:
        await message.answer("شماره موبایل معتبر نیست؛ دوباره بفرستید:")
        return
    await state.update_data(phone=phone)
    await state.set_state(Checkout.address)
    await message.answer("📍 آدرس تحویل را بفرستید (یا «حضوری» بنویسید):")


@router.message(Checkout.address)
async def checkout_address(message: Message, state: FSMContext):
    await state.update_data(address=message.text.strip())
    await state.set_state(Checkout.note)
    await message.answer(
        "📝 توضیح اضافه‌ای دارید؟ (مثلاً بدون پیاز)\nاگر نه، «-» بفرستید:",
        reply_markup=checkout_keyboard(),
    )


@router.message(Checkout.note)
async def checkout_finish(message: Message, state: FSMContext):
    data = await state.get_data()
    cart = data.get("cart", {})
    if not cart:
        await state.clear()
        await message.answer("سبد خرید خالی است؛ سفارش ثبت نشد.")
        return
    note = "" if message.text.strip() == "-" else message.text.strip()
    subtotal = cart_total(cart)
    fee = 0 if (FREE_DELIVERY_FROM and subtotal >= FREE_DELIVERY_FROM) else DELIVERY_FEE
    total = subtotal + fee
    items = [
        {"id": i, "name": find_item(i)[1]["name"], "qty": q, "price": find_item(i)[1]["price"]}
        for i, q in cart.items()
        if find_item(i)[1]
    ]
    order_id = database.create_order(
        user_id=message.from_user.id,
        username=message.from_user.username or "",
        name=data["name"],
        phone=data["phone"],
        address=data["address"],
        note=note,
        items=items,
        total=total,
    )
    await state.clear()
    await message.answer(
        f"✅ سفارش شما ثبت شد!\n\n"
        f"شماره سفارش: <b>#{fa(order_id)}</b>\n"
        f"مبلغ نهایی: <b>{fa(total)} تومان</b>\n"
        "به‌زودی برای تأیید با شما تماس می‌گیریم. 🙏",
        reply_markup=main_keyboard(),
    )
    if ADMIN_ID:
        lines = [
            f"🆕 <b>سفارش جدید #{fa(order_id)}</b>",
            f"👤 {data['name']} — {data['phone']}",
            f"📍 {data['address']}",
        ]
        if note:
            lines.append(f"📝 {note}")
        lines.append("")
        for it in items:
            lines.append(f"• {it['name']} × {fa(it['qty'])} — {fa(it['price'] * it['qty'])} تومان")
        lines.append(f"\n<b>جمع: {fa(total)} تومان</b>")
        try:
            await message.bot.send_message(ADMIN_ID, "\n".join(lines))
        except Exception as exc:  # noqa: BLE001 - admin may have blocked the bot
            logger.warning("Could not notify admin: %s", exc)


async def main():
    database.init_db()
    bot = Bot(token=CFG["bot_token"])
    dp = Dispatcher()
    dp.include_router(router)
    logger.info("Bot started: %s", MENU["shop_name"])
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
