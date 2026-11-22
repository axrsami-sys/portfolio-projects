"""کیبوردهای اینلاین ربات رزرو نوبت."""
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def services_keyboard(services: list) -> InlineKeyboardMarkup:
    """لیست خدمات؛ هر دکمه قیمت را هم نشان می‌دهد."""
    kb = InlineKeyboardBuilder()
    for s in services:
        price = f"{s['price']:,}"
        kb.add(InlineKeyboardButton(
            text=f"{s['name']} — {price} تومان ({s['duration_min']} دقیقه)",
            callback_data=f"service:{s['id']}",
        ))
    kb.adjust(1)
    return kb.as_markup()


def days_keyboard(dates: list) -> InlineKeyboardMarkup:
    """روزهای قابل رزرو (۷ روز آینده)."""
    kb = InlineKeyboardBuilder()
    for d in dates:
        kb.add(InlineKeyboardButton(
            text=d["label"],
            callback_data=f"day:{d['value']}",
        ))
    kb.adjust(2)
    kb.row(InlineKeyboardButton(text="◀️ بازگشت", callback_data="back:services"))
    return kb.as_markup()


def slots_keyboard(slots: list, date: str) -> InlineKeyboardMarkup:
    """ساعت‌های خالی یک روز."""
    kb = InlineKeyboardBuilder()
    for slot in slots:
        kb.add(InlineKeyboardButton(text=slot, callback_data=f"slot:{date}:{slot}"))
    kb.adjust(3)
    kb.row(InlineKeyboardButton(text="◀️ بازگشت", callback_data="back:days"))
    return kb.as_markup()


def confirm_keyboard() -> InlineKeyboardMarkup:
    """تایید یا انصراف از رزرو."""
    kb = InlineKeyboardBuilder()
    kb.add(InlineKeyboardButton(text="✅ تایید نهایی", callback_data="confirm:yes"))
    kb.add(InlineKeyboardButton(text="❌ انصراف", callback_data="confirm:no"))
    kb.adjust(1)
    return kb.as_markup()


def my_bookings_keyboard(bookings: list) -> InlineKeyboardMarkup:
    """رزروهای من؛ هر دکمه لغو همان رزرو است."""
    kb = InlineKeyboardBuilder()
    for b in bookings:
        kb.add(InlineKeyboardButton(
            text=f"❌ لغو: {b['service_name']} — {b['date']} ساعت {b['time']}",
            callback_data=f"cancel:{b['id']}",
        ))
    kb.adjust(1)
    return kb.as_markup()
