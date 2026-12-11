"""ربات آگهی املاک تلگرام — ثبت و جست‌وجوی آگهی خرید/فروش/اجاره/رهن ملک.

اجرا:
    1. یک ربات از BotFather بسازید و توکن را در config.json بگذارید
       (از روی config.example.json کپی کنید).
    2. pip install -r requirements.txt
    3. python bot.py
"""

import asyncio
import json
import logging
import re
import sqlite3
from datetime import datetime
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
DB_PATH = BASE_DIR / "estate.db"  # در زمان اجرا ساخته می‌شود؛ در ریپو نیست

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ارقام فارسی/عربی به انگلیسی
FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "0123456789" * 2)

DEAL_TYPES = {"فروش": "sale", "اجاره": "rent", "رهن": "mortgage"}
DEAL_TYPES_FA = {v: k for k, v in DEAL_TYPES.items()}

PROPERTY_TYPES = ["آپارتمان", "خانه ویلایی", "مغازه", "زمین", "دفتر کار", "باغ"]


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(
            "فایل config.json پیدا نشد؛ از روی config.example.json کپی کنید."
        )
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def to_number(text: str) -> int | None:
    """عدد نوشته‌شده با ارقام فارسی/انگلیسی و جداکننده هزارگان را به int تبدیل می‌کند."""
    cleaned = text.translate(FA_DIGITS).replace(",", "").replace("٬", "").strip()
    if not re.fullmatch(r"\d+", cleaned):
        return None
    return int(cleaned)


def format_price(amount: int) -> str:
    return f"{amount:,}".replace(",", "٬")


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                username TEXT,
                deal_type TEXT NOT NULL,
                property_type TEXT NOT NULL,
                city TEXT NOT NULL,
                area INTEGER NOT NULL,
                rooms INTEGER NOT NULL,
                price INTEGER NOT NULL,
                description TEXT,
                photo_id TEXT,
                created_at TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1
            )
            """
        )


def add_listing(data: dict) -> int:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "INSERT INTO listings (user_id, username, deal_type, property_type,"
            " city, area, rooms, price, description, photo_id, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                data["user_id"],
                data.get("username"),
                data["deal_type"],
                data["property_type"],
                data["city"],
                data["area"],
                data["rooms"],
                data["price"],
                data.get("description"),
                data.get("photo_id"),
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        return cur.lastrowid


def search_listings(deal_type: str | None = None, city: str | None = None,
                    max_price: int | None = None, limit: int = 10) -> list[dict]:
    query = "SELECT * FROM listings WHERE active = 1"
    params: list = []
    if deal_type:
        query += " AND deal_type = ?"
        params.append(deal_type)
    if city:
        query += " AND city LIKE ?"
        params.append(f"%{city}%")
    if max_price:
        query += " AND price <= ?"
        params.append(max_price)
    query += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def get_user_listings(user_id: int) -> list[dict]:
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM listings WHERE user_id = ? AND active = 1"
            " ORDER BY id DESC",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def deactivate_listing(listing_id: int, user_id: int) -> bool:
    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            "UPDATE listings SET active = 0 WHERE id = ? AND user_id = ?",
            (listing_id, user_id),
        )
        return cur.rowcount > 0


def listing_text(item: dict) -> str:
    deal = DEAL_TYPES_FA.get(item["deal_type"], item["deal_type"])
    lines = [
        f"🏠 {deal} — {item['property_type']}",
        f"📍 شهر: {item['city']}",
        f"📐 متراژ: {item['area']} متر | 🛏 اتاق: {item['rooms']}",
        f"💰 قیمت: {format_price(item['price'])} تومان",
    ]
    if item.get("description"):
        lines.append(f"📝 {item['description']}")
    lines.append(f"👤 آگهی‌دهنده: @{item['username'] or item['user_id']}")
    lines.append(f"🆔 کد آگهی: {item['id']}")
    return "\n".join(lines)


def deal_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=name, callback_data=f"deal:{code}")
        for name, code in DEAL_TYPES.items()
    ]
    return InlineKeyboardMarkup(inline_keyboard=[[b] for b in buttons])


def property_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=name, callback_data=f"ptype:{name}")]
        for name in PROPERTY_TYPES
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


class ListingStates(StatesGroup):
    waiting_deal = State()
    waiting_property = State()
    waiting_city = State()
    waiting_area = State()
    waiting_rooms = State()
    waiting_price = State()
    waiting_description = State()
    waiting_photo = State()


class SearchStates(StatesGroup):
    waiting_city = State()
    waiting_max_price = State()


dp = Dispatcher()


@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "سلام! به ربات آگهی املاک خوش آمدید 🏠\n\n"
        "دستورها:\n"
        "• /new — ثبت آگهی جدید\n"
        "• /search — جست‌وجوی آگهی\n"
        "• /mylist — آگهی‌های من\n"
        "• /cancel — لغو ثبت آگهی"
    )


@dp.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("ثبت آگهی لغو شد.")


@dp.message(Command("new"))
async def cmd_new(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(ListingStates.waiting_deal)
    await message.answer("نوع معامله را انتخاب کنید:", reply_markup=deal_keyboard())


@dp.callback_query(ListingStates.waiting_deal, F.data.startswith("deal:"))
async def on_deal(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(deal_type=callback.data.split(":")[1])
    await state.set_state(ListingStates.waiting_property)
    await callback.message.edit_text(
        "نوع ملک را انتخاب کنید:", reply_markup=property_keyboard()
    )
    await callback.answer()


@dp.callback_query(ListingStates.waiting_property, F.data.startswith("ptype:"))
async def on_property(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(property_type=callback.data.split(":", 1)[1])
    await state.set_state(ListingStates.waiting_city)
    await callback.message.edit_text("شهر ملک کجاست؟ (مثلاً: تهران، زاهدان، مشهد)")
    await callback.answer()


@dp.message(ListingStates.waiting_city)
async def on_city(message: Message, state: FSMContext) -> None:
    city = message.text.strip()
    if len(city) < 2:
        await message.answer("نام شهر را درست بنویسید.")
        return
    await state.update_data(city=city)
    await state.set_state(ListingStates.waiting_area)
    await message.answer("متراژ ملک چند متر است؟ (فقط عدد، مثلاً: ۸۵)")


@dp.message(ListingStates.waiting_area)
async def on_area(message: Message, state: FSMContext) -> None:
    area = to_number(message.text)
    if area is None or area <= 0 or area > 100000:
        await message.answer("متراژ را فقط با عدد بنویسید (مثلاً: ۸۵).")
        return
    await state.update_data(area=area)
    await state.set_state(ListingStates.waiting_rooms)
    await message.answer("چند اتاق دارد؟ (فقط عدد؛ برای زمین و مغازه ۰ بنویسید)")


@dp.message(ListingStates.waiting_rooms)
async def on_rooms(message: Message, state: FSMContext) -> None:
    rooms = to_number(message.text)
    if rooms is None or rooms < 0 or rooms > 50:
        await message.answer("تعداد اتاق را فقط با عدد بنویسید (مثلاً: ۲).")
        return
    await state.update_data(rooms=rooms)
    await state.set_state(ListingStates.waiting_price)
    await message.answer(
        "قیمت را به تومان بنویسید (فقط عدد، مثلاً: ۲۵۰۰۰۰۰۰۰۰ برای فروش"
        " یا ۱۵۰۰۰۰۰۰ برای اجاره ماهانه)."
    )


@dp.message(ListingStates.waiting_price)
async def on_price(message: Message, state: FSMContext) -> None:
    price = to_number(message.text)
    if price is None or price <= 0:
        await message.answer("قیمت را فقط با عدد بنویسید.")
        return
    await state.update_data(price=price)
    await state.set_state(ListingStates.waiting_description)
    await message.answer(
        "توضیح بیشتری درباره ملک بنویسید (مثلاً: طبقه دوم، نورگیر، پارکینگ دارد)"
        " — یا /skip را بفرستید."
    )


@dp.message(Command("skip"), ListingStates.waiting_description)
async def skip_description(message: Message, state: FSMContext) -> None:
    await state.update_data(description=None)
    await state.set_state(ListingStates.waiting_photo)
    await message.answer(
        "عکس ملک را بفرستید — یا /skip را بفرستید تا بدون عکس ثبت شود."
    )


@dp.message(ListingStates.waiting_description)
async def on_description(message: Message, state: FSMContext) -> None:
    await state.update_data(description=message.text.strip() or None)
    await state.set_state(ListingStates.waiting_photo)
    await message.answer(
        "عکس ملک را بفرستید — یا /skip را بفرستید تا بدون عکس ثبت شود."
    )


@dp.message(Command("skip"), ListingStates.waiting_photo)
async def skip_photo(message: Message, state: FSMContext) -> None:
    await state.update_data(photo_id=None)
    await finish_listing(message, state)


@dp.message(ListingStates.waiting_photo, F.photo)
async def on_photo(message: Message, state: FSMContext) -> None:
    await state.update_data(photo_id=message.photo[-1].file_id)
    await finish_listing(message, state)


@dp.message(ListingStates.waiting_photo)
async def on_photo_invalid(message: Message, state: FSMContext) -> None:
    await message.answer("لطفاً یک عکس بفرستید یا /skip را بفرستید.")


async def finish_listing(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    data["user_id"] = message.from_user.id
    data["username"] = message.from_user.username
    listing_id = add_listing(data)
    await state.clear()
    text = "✅ آگهی شما ثبت شد!\n\n" + listing_text({**data, "id": listing_id})
    if data.get("photo_id"):
        await message.answer_photo(data["photo_id"], caption=text)
    else:
        await message.answer(text)
    # اعلان به مدیر
    config = load_config()
    admin_id = config.get("admin_id")
    if admin_id:
        try:
            await message.bot.send_message(
                admin_id, "📩 آگهی جدید ثبت شد:\n\n" + text
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("ارسال به مدیر ناموفق بود: %s", exc)


@dp.message(Command("search"))
async def cmd_search(message: Message, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(SearchStates.waiting_city)
    await message.answer(
        "جست‌وجوی آگهی 🔍\n\n"
        "نام شهر را بنویسید (یا /all را بفرستید تا همه شهرها جست‌وجو شود):"
    )


@dp.message(Command("all"), SearchStates.waiting_city)
async def search_all_cities(message: Message, state: FSMContext) -> None:
    await state.update_data(city=None)
    await state.set_state(SearchStates.waiting_max_price)
    await message.answer(
        "حداکثر بودجه شما چقدر است؟ (فقط عدد به تومان؛"
        " یا /skip را بفرستید تا بدون سقف قیمت جست‌وجو شود)"
    )


@dp.message(SearchStates.waiting_city)
async def on_search_city(message: Message, state: FSMContext) -> None:
    await state.update_data(city=message.text.strip())
    await state.set_state(SearchStates.waiting_max_price)
    await message.answer(
        "حداکثر بودجه شما چقدر است؟ (فقط عدد به تومان؛"
        " یا /skip را بفرستید تا بدون سقف قیمت جست‌وجو شود)"
    )


@dp.message(Command("skip"), SearchStates.waiting_max_price)
async def skip_max_price(message: Message, state: FSMContext) -> None:
    await state.update_data(max_price=None)
    await show_search_results(message, state)


@dp.message(SearchStates.waiting_max_price)
async def on_max_price(message: Message, state: FSMContext) -> None:
    max_price = to_number(message.text)
    if max_price is None or max_price <= 0:
        await message.answer("بودجه را فقط با عدد بنویسید یا /skip را بفرستید.")
        return
    await state.update_data(max_price=max_price)
    await show_search_results(message, state)


async def show_search_results(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    results = search_listings(
        city=data.get("city"), max_price=data.get("max_price")
    )
    if not results:
        await message.answer("آگهی‌ای با این شرایط پیدا نشد. 😔")
        return
    await message.answer(f"🔍 {len(results)} آگهی پیدا شد (۱۰ تای آخر):")
    for item in results:
        if item.get("photo_id"):
            await message.answer_photo(item["photo_id"], caption=listing_text(item))
        else:
            await message.answer(listing_text(item))


@dp.message(Command("mylist"))
async def cmd_my_list(message: Message, state: FSMContext) -> None:
    await state.clear()
    items = get_user_listings(message.from_user.id)
    if not items:
        await message.answer("شما هنوز آگهی‌ای ثبت نکرده‌اید. با /new شروع کنید.")
        return
    await message.answer(f"📋 آگهی‌های شما ({len(items)} مورد):")
    for item in items:
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🗑 حذف آگهی",
                        callback_data=f"del:{item['id']}",
                    )
                ]
            ]
        )
        await message.answer(listing_text(item), reply_markup=keyboard)


@dp.callback_query(F.data.startswith("del:"))
async def on_delete(callback: CallbackQuery) -> None:
    listing_id = int(callback.data.split(":")[1])
    if deactivate_listing(listing_id, callback.from_user.id):
        await callback.message.edit_text("🗑 آگهی حذف شد.")
    else:
        await callback.answer("این آگهی متعلق به شما نیست.", show_alert=True)
    await callback.answer()


async def main() -> None:
    config = load_config()
    init_db()
    bot = Bot(token=config["bot_token"])
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
