"""ساخت کیبوردهای اینلاین ربات فروشگاهی."""
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from products import format_price, get_categories, get_products


def main_menu_keyboard() -> InlineKeyboardMarkup:
    """منوی اصلی: مشاهده محصولات و سبد خرید."""
    builder = InlineKeyboardBuilder()
    builder.button(text="🛍 مشاهده محصولات", callback_data="categories")
    builder.button(text="🛒 سبد خرید", callback_data="cart:view")
    builder.adjust(1)
    return builder.as_markup()


def categories_keyboard() -> InlineKeyboardMarkup:
    """لیست دسته‌بندی‌ها."""
    builder = InlineKeyboardBuilder()
    for category in get_categories():
        builder.button(
            text=category["name"],
            callback_data=f"category:{category['id']}",
        )
    builder.button(text="🏠 منوی اصلی", callback_data="menu")
    builder.adjust(1)
    return builder.as_markup()


def products_keyboard(category_id: str) -> InlineKeyboardMarkup:
    """محصولات یک دسته‌بندی."""
    builder = InlineKeyboardBuilder()
    for product in get_products(category_id):
        builder.button(
            text=f"{product['name']} — {format_price(product['price'])}",
            callback_data=f"product:{product['id']}",
        )
    builder.button(text="⬅️ دسته‌بندی‌ها", callback_data="categories")
    builder.button(text="🛒 سبد خرید", callback_data="cart:view")
    builder.adjust(1)
    return builder.as_markup()


def product_detail_keyboard(product_id: int, category_id: str) -> InlineKeyboardMarkup:
    """صفحه یک محصول: افزودن به سبد و بازگشت."""
    builder = InlineKeyboardBuilder()
    builder.button(text="➕ افزودن به سبد خرید", callback_data=f"cart:add:{product_id}")
    builder.button(text="⬅️ بازگشت به محصولات", callback_data=f"category:{category_id}")
    builder.button(text="🛒 سبد خرید", callback_data="cart:view")
    builder.adjust(1)
    return builder.as_markup()


def cart_keyboard(items: list[dict]) -> InlineKeyboardMarkup:
    """سبد خرید: تغییر تعداد، حذف، تسویه و پاک‌سازی سبد."""
    builder = InlineKeyboardBuilder()
    for item in items:
        product_id = item["product_id"]
        builder.row(
            InlineKeyboardButton(
                text="➖",
                callback_data=f"cart:dec:{product_id}",
            ),
            InlineKeyboardButton(
                text=f"{item['name']} × {item['quantity']}",
                callback_data="noop",
            ),
            InlineKeyboardButton(
                text="➕",
                callback_data=f"cart:inc:{product_id}",
            ),
        )
        builder.row(
            InlineKeyboardButton(
                text=f"🗑 حذف {item['name']}",
                callback_data=f"cart:remove:{product_id}",
            )
        )
    builder.row(
        InlineKeyboardButton(text="✅ ثبت سفارش", callback_data="checkout:start"),
        InlineKeyboardButton(text="🧹 خالی کردن سبد", callback_data="cart:clear"),
    )
    builder.row(InlineKeyboardButton(text="🛍 ادامه خرید", callback_data="categories"))
    return builder.as_markup()


def checkout_confirm_keyboard() -> InlineKeyboardMarkup:
    """تایید نهایی سفارش یا لغو."""
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ تایید و ثبت سفارش", callback_data="checkout:confirm")
    builder.button(text="❌ لغو سفارش", callback_data="checkout:cancel")
    builder.adjust(1)
    return builder.as_markup()


def admin_menu_keyboard() -> InlineKeyboardMarkup:
    """پنل مدیریت."""
    builder = InlineKeyboardBuilder()
    builder.button(text="📋 مشاهده سفارش‌ها", callback_data="admin:orders")
    builder.button(text="📦 لیست محصولات", callback_data="admin:products")
    builder.adjust(1)
    return builder.as_markup()


def admin_orders_keyboard(order_numbers: list[str]) -> InlineKeyboardMarkup:
    """لیست سفارش‌ها برای مدیر؛ هر سفارش دکمه جزئیات دارد."""
    builder = InlineKeyboardBuilder()
    for order_number in order_numbers:
        builder.button(text=f"🧾 {order_number}", callback_data=f"admin:order:{order_number}")
    builder.button(text="⬅️ پنل مدیریت", callback_data="admin:menu")
    builder.adjust(1)
    return builder.as_markup()


def admin_order_detail_keyboard(order_number: str, status: str) -> InlineKeyboardMarkup:
    """جزئیات یک سفارش: تغییر وضعیت به ارسال‌شده یا تحویل‌شده."""
    builder = InlineKeyboardBuilder()
    if status != "sent":
        builder.button(
            text="📦 علامت‌گذاری به‌عنوان ارسال شده",
            callback_data=f"admin:set_status:{order_number}:sent",
        )
    if status != "delivered":
        builder.button(
            text="✅ علامت‌گذاری به‌عنوان تحویل داده شده",
            callback_data=f"admin:set_status:{order_number}:delivered",
        )
    builder.button(text="⬅️ لیست سفارش‌ها", callback_data="admin:orders")
    builder.adjust(1)
    return builder.as_markup()
