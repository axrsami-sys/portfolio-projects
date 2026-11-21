"""ربات فروشگاهی تلگرام — فایل اصلی.

اجرا:
    python main.py

قبل از اجرا، فایل config.json را بر اساس config.example.json بسازید
و توکن ربات (از BotFather) و آیدی عددی مدیر را وارد کنید.
"""
import asyncio
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

import database
from config import ConfigError, load_config
from keyboards import (
    admin_menu_keyboard,
    admin_order_detail_keyboard,
    admin_orders_keyboard,
    cart_keyboard,
    categories_keyboard,
    checkout_confirm_keyboard,
    main_menu_keyboard,
    product_detail_keyboard,
    products_keyboard,
)
from products import format_price, get_categories, get_category, get_product, get_products

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

dp = Dispatcher()

# سبد خرید در حافظه؛ کلید: آیدی کاربر، مقدار: {شناسه محصول: تعداد}
carts: dict[int, dict[int, int]] = {}

# تنظیمات در تابع main بارگذاری می‌شود
CONFIG: dict = {}


class Checkout(StatesGroup):
    """مراحل ثبت سفارش: نام، شماره تماس، آدرس."""

    name = State()
    phone = State()
    address = State()
    confirm = State()


# ---------- ابزارهای کمکی ----------

def get_cart_items(user_id: int) -> list[dict]:
    """آیتم‌های سبد خرید یک کاربر را با جزئیات محصول برمی‌گرداند."""
    items = []
    for product_id, quantity in carts.get(user_id, {}).items():
        product = get_product(product_id)
        if product is None:
            continue
        items.append(
            {
                "product_id": product_id,
                "name": product["name"],
                "price": product["price"],
                "quantity": quantity,
                "subtotal": product["price"] * quantity,
            }
        )
    return items


def cart_total(user_id: int) -> int:
    """مبلغ کل سبد خرید."""
    return sum(item["subtotal"] for item in get_cart_items(user_id))


def cart_text(user_id: int) -> str:
    """متن نمایشی سبد خرید."""
    items = get_cart_items(user_id)
    if not items:
        return "🛒 سبد خرید شما خالی است.\n\nاز بخش «مشاهده محصولات» خرید کنید."
    lines = ["🛒 سبد خرید شما:\n"]
    for item in items:
        lines.append(
            f"• {item['name']} × {item['quantity']} — "
            f"{format_price(item['subtotal'])}"
        )
    lines.append(f"\n💰 مبلغ کل: {format_price(cart_total(user_id))}")
    return "\n".join(lines)


def order_summary_text(order: dict, currency: str = "تومان") -> str:
    """متن کامل یک سفارش برای نمایش به مشتری یا مدیر."""
    lines = [
        f"🧾 سفارش {order['order_number']}",
        f"👤 نام: {order['customer_name']}",
        f"📞 تلفن: {order['phone']}",
        f"📍 آدرس: {order['address']}",
        f"📊 وضعیت: {database.STATUS_LABELS[order['status']]}",
        "",
        "اقلام:",
    ]
    for item in order["items"]:
        lines.append(
            f"• {item['name']} × {item['quantity']} — "
            f"{format_price(item['price'] * item['quantity'], currency)}"
        )
    lines.append(f"\n💰 مبلغ کل: {format_price(order['total'], currency)}")
    return "\n".join(lines)


def is_admin(user_id: int) -> bool:
    """بررسی اینکه کاربر مدیر است یا نه."""
    return user_id in CONFIG.get("admin_ids", [])


# ---------- دستورات اصلی ----------

@dp.message(CommandStart())
async def cmd_start(message: Message) -> None:
    """پیام خوش‌آمد و منوی اصلی."""
    shop_name = CONFIG.get("shop_name", "فروشگاه نمونه")
    await message.answer(
        f"👋 سلام! به {shop_name} خوش آمدید.\n\n"
        "می‌توانید محصولات را ببینید، به سبد خرید اضافه کنید "
        "و سفارش خود را ثبت کنید.",
        reply_markup=main_menu_keyboard(),
    )


@dp.message(Command("help"))
async def cmd_help(message: Message) -> None:
    """راهنمای ربات."""
    await message.answer(
        "ℹ️ راهنمای ربات فروشگاهی\n\n"
        "/start — شروع و منوی اصلی\n"
        "/shop — مشاهده دسته‌بندی محصولات\n"
        "/cart — مشاهده سبد خرید\n"
        "/cancel — لغو مرحله فعلی (مثلاً ثبت سفارش)\n"
        "/admin — پنل مدیریت (فقط مدیر فروشگاه)\n\n"
        "برای خرید: یک دسته‌بندی را انتخاب کنید، محصول را ببینید، "
        "به سبد اضافه کنید و در پایان سفارش را ثبت کنید."
    )


@dp.message(Command("shop"))
async def cmd_shop(message: Message) -> None:
    """نمایش دسته‌بندی‌ها."""
    await message.answer("🛍 یک دسته‌بندی را انتخاب کنید:", reply_markup=categories_keyboard())


@dp.message(Command("cart"))
async def cmd_cart(message: Message) -> None:
    """نمایش سبد خرید."""
    items = get_cart_items(message.from_user.id)
    if not items:
        await message.answer(cart_text(message.from_user.id), reply_markup=main_menu_keyboard())
    else:
        await message.answer(cart_text(message.from_user.id), reply_markup=cart_keyboard(items))


@dp.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    """لغو مرحله فعلی (مثلاً ثبت سفارش)."""
    current_state = await state.get_state()
    if current_state is None:
        await message.answer("در حال حاضر مرحله‌ای برای لغو وجود ندارد.")
        return
    await state.clear()
    await message.answer("❌ عملیات لغو شد.", reply_markup=main_menu_keyboard())


# ---------- ناوبری فروشگاه ----------

@dp.callback_query(F.data == "menu")
async def cb_menu(callback: CallbackQuery) -> None:
    await callback.message.edit_text(
        "🏠 منوی اصلی\n\nیک گزینه را انتخاب کنید:",
        reply_markup=main_menu_keyboard(),
    )
    await callback.answer()


@dp.callback_query(F.data == "categories")
async def cb_categories(callback: CallbackQuery) -> None:
    await callback.message.edit_text(
        "🛍 یک دسته‌بندی را انتخاب کنید:",
        reply_markup=categories_keyboard(),
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("category:"))
async def cb_category(callback: CallbackQuery) -> None:
    category_id = callback.data.split(":", 1)[1]
    category = get_category(category_id)
    if category is None:
        await callback.answer("دسته‌بندی پیدا نشد.", show_alert=True)
        return
    await callback.message.edit_text(
        f"{category['name']}\n\nیک محصول را انتخاب کنید:",
        reply_markup=products_keyboard(category_id),
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("product:"))
async def cb_product(callback: CallbackQuery) -> None:
    product_id = int(callback.data.split(":", 1)[1])
    product = get_product(product_id)
    if product is None:
        await callback.answer("محصول پیدا نشد.", show_alert=True)
        return
    await callback.message.edit_text(
        f"📦 {product['name']}\n\n"
        f"{product['description']}\n\n"
        f"💰 قیمت: {format_price(product['price'])}\n"
        f"📦 موجودی: {product['stock']} عدد",
        reply_markup=product_detail_keyboard(product_id, product["category"]),
    )
    await callback.answer()


@dp.callback_query(F.data == "noop")
async def cb_noop(callback: CallbackQuery) -> None:
    """دکمه‌های فقط‌نمایشی (مثلاً نام کالا در سبد)."""
    await callback.answer()


# ---------- سبد خرید ----------

@dp.callback_query(F.data.startswith("cart:add:"))
async def cb_cart_add(callback: CallbackQuery) -> None:
    product_id = int(callback.data.split(":", 2)[2])
    product = get_product(product_id)
    if product is None:
        await callback.answer("محصول پیدا نشد.", show_alert=True)
        return
    user_id = callback.from_user.id
    user_cart = carts.setdefault(user_id, {})
    new_quantity = user_cart.get(product_id, 0) + 1
    if new_quantity > product["stock"]:
        await callback.answer(
            f"موجودی «{product['name']}» فقط {product['stock']} عدد است.",
            show_alert=True,
        )
        return
    user_cart[product_id] = new_quantity
    await callback.answer(f"«{product['name']}» به سبد خرید اضافه شد ✅")


@dp.callback_query(F.data == "cart:view")
async def cb_cart_view(callback: CallbackQuery) -> None:
    user_id = callback.from_user.id
    items = get_cart_items(user_id)
    markup = cart_keyboard(items) if items else main_menu_keyboard()
    await callback.message.edit_text(cart_text(user_id), reply_markup=markup)
    await callback.answer()


@dp.callback_query(F.data.startswith("cart:inc:"))
async def cb_cart_inc(callback: CallbackQuery) -> None:
    product_id = int(callback.data.split(":", 2)[2])
    product = get_product(product_id)
    user_id = callback.from_user.id
    user_cart = carts.get(user_id, {})
    if product is None or product_id not in user_cart:
        await callback.answer("این کالا در سبد نیست.", show_alert=True)
        return
    if user_cart[product_id] + 1 > product["stock"]:
        await callback.answer(
            f"موجودی «{product['name']}» فقط {product['stock']} عدد است.",
            show_alert=True,
        )
        return
    user_cart[product_id] += 1
    items = get_cart_items(user_id)
    await callback.message.edit_text(cart_text(user_id), reply_markup=cart_keyboard(items))
    await callback.answer()


@dp.callback_query(F.data.startswith("cart:dec:"))
async def cb_cart_dec(callback: CallbackQuery) -> None:
    product_id = int(callback.data.split(":", 2)[2])
    user_id = callback.from_user.id
    user_cart = carts.get(user_id, {})
    if product_id not in user_cart:
        await callback.answer("این کالا در سبد نیست.", show_alert=True)
        return
    user_cart[product_id] -= 1
    if user_cart[product_id] <= 0:
        del user_cart[product_id]
    items = get_cart_items(user_id)
    markup = cart_keyboard(items) if items else main_menu_keyboard()
    await callback.message.edit_text(cart_text(user_id), reply_markup=markup)
    await callback.answer()


@dp.callback_query(F.data.startswith("cart:remove:"))
async def cb_cart_remove(callback: CallbackQuery) -> None:
    product_id = int(callback.data.split(":", 2)[2])
    user_id = callback.from_user.id
    user_cart = carts.get(user_id, {})
    if product_id in user_cart:
        del user_cart[product_id]
    items = get_cart_items(user_id)
    markup = cart_keyboard(items) if items else main_menu_keyboard()
    await callback.message.edit_text(cart_text(user_id), reply_markup=markup)
    await callback.answer("کالا از سبد حذف شد 🗑")


@dp.callback_query(F.data == "cart:clear")
async def cb_cart_clear(callback: CallbackQuery) -> None:
    carts.pop(callback.from_user.id, None)
    await callback.message.edit_text(
        "🛒 سبد خرید شما خالی شد.", reply_markup=main_menu_keyboard()
    )
    await callback.answer()


# ---------- ثبت سفارش ----------

@dp.callback_query(F.data == "checkout:start")
async def cb_checkout_start(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id
    if not get_cart_items(user_id):
        await callback.answer("سبد خرید شما خالی است.", show_alert=True)
        return
    await state.set_state(Checkout.name)
    await callback.message.edit_text(
        "📝 ثبت سفارش\n\n"
        "لطفاً نام و نام خانوادگی خود را ارسال کنید:\n"
        "(برای لغو، دستور /cancel را بفرستید)"
    )
    await callback.answer()


@dp.message(Checkout.name)
async def checkout_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()
    if len(name) < 2:
        await message.answer("نام واردشده خیلی کوتاه است. لطفاً نام کامل خود را بنویسید:")
        return
    await state.update_data(name=name)
    await state.set_state(Checkout.phone)
    await message.answer("📞 حالا شماره موبایل خود را ارسال کنید:")


@dp.message(Checkout.phone)
async def checkout_phone(message: Message, state: FSMContext) -> None:
    phone = (message.text or "").strip()
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) < 10:
        await message.answer("شماره موبایل معتبر نیست. لطفاً دوباره با اعداد وارد کنید:")
        return
    await state.update_data(phone=phone)
    await state.set_state(Checkout.address)
    await message.answer("📍 و در پایان، آدرس کامل پستی خود را ارسال کنید:")


@dp.message(Checkout.address)
async def checkout_address(message: Message, state: FSMContext) -> None:
    address = (message.text or "").strip()
    if len(address) < 10:
        await message.answer("آدرس واردشده خیلی کوتاه است. لطفاً آدرس کامل را بنویسید:")
        return
    await state.update_data(address=address)
    await state.set_state(Checkout.confirm)

    user_id = message.from_user.id
    data = await state.get_data()
    items = get_cart_items(user_id)
    lines = [
        "🧾 پیش‌نمایش سفارش شما\n",
        f"👤 نام: {data['name']}",
        f"📞 تلفن: {data['phone']}",
        f"📍 آدرس: {data['address']}",
        "",
        "اقلام:",
    ]
    for item in items:
        lines.append(
            f"• {item['name']} × {item['quantity']} — {format_price(item['subtotal'])}"
        )
    lines.append(f"\n💰 مبلغ کل: {format_price(cart_total(user_id))}")
    lines.append("\nآیا سفارش را تایید می‌کنید؟")
    await message.answer("\n".join(lines), reply_markup=checkout_confirm_keyboard())


@dp.callback_query(F.data == "checkout:confirm", Checkout.confirm)
async def cb_checkout_confirm(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id
    items = get_cart_items(user_id)
    if not items:
        await state.clear()
        await callback.message.edit_text(
            "سبد خرید خالی است و سفارشی ثبت نشد.", reply_markup=main_menu_keyboard()
        )
        await callback.answer()
        return
    data = await state.get_data()
    order_items = [
        {"name": item["name"], "price": item["price"], "quantity": item["quantity"]}
        for item in items
    ]
    order_number = database.create_order(
        user_id=user_id,
        customer_name=data["name"],
        phone=data["phone"],
        address=data["address"],
        items=order_items,
        total=cart_total(user_id),
    )
    carts.pop(user_id, None)
    await state.clear()
    order = database.get_order(order_number)
    await callback.message.edit_text(
        "✅ سفارش شما با موفقیت ثبت شد!\n\n" + order_summary_text(order),
        reply_markup=main_menu_keyboard(),
    )
    # اطلاع‌رسانی به مدیر فروشگاه
    bot = callback.bot
    for admin_id in CONFIG.get("admin_ids", []):
        try:
            await bot.send_message(
                admin_id,
                "🛎 سفارش جدید ثبت شد!\n\n" + order_summary_text(order),
            )
        except Exception as exc:  # مدیر ممکن است ربات را بلاک کرده باشد
            logger.warning("ارسال پیام به مدیر %s ناموفق بود: %s", admin_id, exc)
    await callback.answer("سفارش ثبت شد ✅")


@dp.callback_query(F.data == "checkout:cancel")
async def cb_checkout_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.edit_text(
        "❌ ثبت سفارش لغو شد. سبد خرید شما حفظ شده است.",
        reply_markup=main_menu_keyboard(),
    )
    await callback.answer()


# ---------- پنل مدیریت ----------

@dp.message(Command("admin"))
async def cmd_admin(message: Message) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("⛔️ شما دسترسی مدیریت ندارید.")
        return
    await message.answer(
        "🛠 پنل مدیریت فروشگاه\n\nیک گزینه را انتخاب کنید:",
        reply_markup=admin_menu_keyboard(),
    )


@dp.callback_query(F.data == "admin:menu")
async def cb_admin_menu(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️ دسترسی ندارید.", show_alert=True)
        return
    await callback.message.edit_text(
        "🛠 پنل مدیریت فروشگاه\n\nیک گزینه را انتخاب کنید:",
        reply_markup=admin_menu_keyboard(),
    )
    await callback.answer()


@dp.callback_query(F.data == "admin:orders")
async def cb_admin_orders(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️ دسترسی ندارید.", show_alert=True)
        return
    orders = database.list_orders(limit=20)
    if not orders:
        await callback.message.edit_text(
            "📋 هنوز سفارشی ثبت نشده است.", reply_markup=admin_menu_keyboard()
        )
        await callback.answer()
        return
    lines = ["📋 سفارش‌های اخیر (روی هر سفارش بزنید تا جزئیات را ببینید):\n"]
    for order in orders:
        lines.append(
            f"• {order['order_number']} — {order['customer_name']} — "
            f"{format_price(order['total'])} — "
            f"{database.STATUS_LABELS[order['status']]}"
        )
    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=admin_orders_keyboard([o["order_number"] for o in orders]),
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("admin:order:"))
async def cb_admin_order(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️ دسترسی ندارید.", show_alert=True)
        return
    order_number = callback.data.split(":", 2)[2]
    order = database.get_order(order_number)
    if order is None:
        await callback.answer("سفارش پیدا نشد.", show_alert=True)
        return
    await callback.message.edit_text(
        order_summary_text(order),
        reply_markup=admin_order_detail_keyboard(order_number, order["status"]),
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("admin:set_status:"))
async def cb_admin_set_status(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️ دسترسی ندارید.", show_alert=True)
        return
    _, _, order_number, new_status = callback.data.split(":", 3)
    updated = database.update_order_status(order_number, new_status)
    if not updated:
        await callback.answer("سفارش پیدا نشد.", show_alert=True)
        return
    order = database.get_order(order_number)
    await callback.message.edit_text(
        order_summary_text(order),
        reply_markup=admin_order_detail_keyboard(order_number, order["status"]),
    )
    await callback.answer(
        f"وضعیت به «{database.STATUS_LABELS[new_status]}» تغییر کرد ✅"
    )


@dp.callback_query(F.data == "admin:products")
async def cb_admin_products(callback: CallbackQuery) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔️ دسترسی ندارید.", show_alert=True)
        return
    lines = ["📦 لیست محصولات فروشگاه:\n"]
    for category in get_categories():
        lines.append(f"\n{category['name']}")
        for product in get_products(category["id"]):
            lines.append(
                f"• #{product['id']} {product['name']} — "
                f"{format_price(product['price'])} — موجودی: {product['stock']}"
            )
    await callback.message.edit_text("\n".join(lines), reply_markup=admin_menu_keyboard())
    await callback.answer()


# ---------- نقطه شروع ----------

async def main() -> None:
    """بارگذاری تنظیمات، آماده‌سازی دیتابیس و شروع ربات."""
    global CONFIG
    try:
        CONFIG = load_config()
    except ConfigError as exc:
        logger.error(str(exc))
        return

    database.init_db()
    bot = Bot(token=CONFIG["bot_token"])
    logger.info("ربات %s شروع به کار کرد.", CONFIG.get("shop_name"))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
