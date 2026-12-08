"""ربات مدیریت موجودی انبار تلگرام — aiogram 3 + SQLite

قابلیت‌ها:
- افزودن کالا (نام، دسته، تعداد، حداقل موجودی، قیمت)
- مشاهده لیست موجودی و جست‌وجو
- افزایش/کاهش تعداد کالا
- هشدار کالاهای رو به اتمام (تعداد کمتر از حداقل)
- حذف کالا
"""
import asyncio
import json
import logging
import sqlite3
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "inventory.db"


def load_config() -> dict:
    config_path = BASE_DIR / "config.json"
    if not config_path.exists():
        raise FileNotFoundError(
            "فایل config.json پیدا نشد؛ ابتدا آن را از روی config.example.json بسازید."
        )
    return json.loads(config_path.read_text(encoding="utf-8"))


def fa_number(value) -> str:
    """نمایش عدد با ارقام فارسی و جداکننده هزارگان."""
    return f"{value:,}".replace(",", "٬")


# ---------- پایگاه داده ----------

def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'عمومی',
            quantity INTEGER NOT NULL DEFAULT 0,
            min_qty INTEGER NOT NULL DEFAULT 0,
            price INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    conn.commit()
    return conn


def add_item(name: str, category: str, quantity: int, min_qty: int, price: int) -> int:
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO items (name, category, quantity, min_qty, price)"
        " VALUES (?, ?, ?, ?, ?)",
        (name, category, quantity, min_qty, price),
    )
    conn.commit()
    item_id = cur.lastrowid
    conn.close()
    return item_id


def list_items():
    conn = get_db()
    rows = conn.execute("SELECT * FROM items ORDER BY category, name").fetchall()
    conn.close()
    return rows


def search_items(query: str):
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM items WHERE name LIKE ? OR category LIKE ?"
        " ORDER BY name",
        (f"%{query}%", f"%{query}%"),
    ).fetchall()
    conn.close()
    return rows


def low_stock_items():
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM items WHERE quantity <= min_qty ORDER BY quantity"
    ).fetchall()
    conn.close()
    return rows


def change_quantity(item_id: int, delta: int) -> bool:
    conn = get_db()
    cur = conn.execute(
        "UPDATE items SET quantity = MAX(0, quantity + ?) WHERE id = ?",
        (delta, item_id),
    )
    conn.commit()
    changed = cur.rowcount > 0
    conn.close()
    return changed


def delete_item(item_id: int) -> bool:
    conn = get_db()
    cur = conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
    conn.commit()
    changed = cur.rowcount > 0
    conn.close()
    return changed


def format_item(row) -> str:
    status = "⚠️ رو به اتمام" if row["quantity"] <= row["min_qty"] else "✅ موجود"
    return (
        f"🆔 {row['id']} | {row['name']}\n"
        f"دسته: {row['category']} | تعداد: {fa_number(row['quantity'])}"
        f" | حداقل: {fa_number(row['min_qty'])}\n"
        f"قیمت واحد: {fa_number(row['price'])} تومان | {status}"
    )


# ---------- وضعیت‌های گفت‌وگو ----------

class AddItem(StatesGroup):
    name = State()
    category = State()
    quantity = State()
    min_qty = State()
    price = State()


class SearchItem(StatesGroup):
    query = State()


class ChangeStock(StatesGroup):
    item_id = State()
    delta = State()


class DeleteItem(StatesGroup):
    item_id = State()


MAIN_KEYBOARD = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="➕ افزودن کالا"), KeyboardButton(text="📦 لیست موجودی")],
        [KeyboardButton(text="🔍 جست‌وجو"), KeyboardButton(text="⚠️ کمبود موجودی")],
        [KeyboardButton(text="🔄 تغییر موجودی"), KeyboardButton(text="🗑 حذف کالا")],
    ],
    resize_keyboard=True,
)


def is_admin(message: Message, admin_id: int) -> bool:
    return admin_id == 0 or message.from_user.id == admin_id


# ---------- هندلرها ----------

async def cmd_start(message: Message, admin_id: int):
    if not is_admin(message, admin_id):
        await message.answer("⛔ این ربات فقط برای مدیر فروشگاه فعال است.")
        return
    await message.answer(
        "👋 سلام! ربات مدیریت موجودی انبار\n\n"
        "از دکمه‌های زیر استفاده کنید:\n"
        "➕ افزودن کالا — ثبت کالای جدید\n"
        "📦 لیست موجودی — دیدن همه کالاها\n"
        "🔍 جست‌وجو — پیدا کردن کالا با نام یا دسته\n"
        "⚠️ کمبود موجودی — کالاهای رو به اتمام\n"
        "🔄 تغییر موجودی — افزایش یا کاهش تعداد\n"
        "🗑 حذف کالا — حذف کامل یک کالا",
        reply_markup=MAIN_KEYBOARD,
    )


async def start_add(message: Message, state: FSMContext):
    await state.set_state(AddItem.name)
    await message.answer("نام کالا را بفرستید:")


async def add_name(message: Message, state: FSMContext):
    await state.update_data(name=message.text.strip())
    await state.set_state(AddItem.category)
    await message.answer("دسته کالا را بفرستید (مثلاً: خوراکی، لوازم خانه):")


async def add_category(message: Message, state: FSMContext):
    await state.update_data(category=message.text.strip())
    await state.set_state(AddItem.quantity)
    await message.answer("تعداد موجودی فعلی را به عدد بفرستید:")


def _parse_int(text: str):
    text = text.strip().replace("٬", "").replace(",", "")
    persian_digits = "۰۱۲۳۴۵۶۷۸۹"
    for fa, en in zip(persian_digits, "0123456789"):
        text = text.replace(fa, en)
    return int(text)


async def add_quantity(message: Message, state: FSMContext):
    try:
        quantity = _parse_int(message.text)
        if quantity < 0:
            raise ValueError
    except ValueError:
        await message.answer("عدد معتبر بفرستید:")
        return
    await state.update_data(quantity=quantity)
    await state.set_state(AddItem.min_qty)
    await message.answer("حداقل موجودی (برای هشدار کمبود) را به عدد بفرستید:")


async def add_min_qty(message: Message, state: FSMContext):
    try:
        min_qty = _parse_int(message.text)
        if min_qty < 0:
            raise ValueError
    except ValueError:
        await message.answer("عدد معتبر بفرستید:")
        return
    await state.update_data(min_qty=min_qty)
    await state.set_state(AddItem.price)
    await message.answer("قیمت واحد (تومان) را به عدد بفرستید (۰ یعنی بدون قیمت):")


async def add_price(message: Message, state: FSMContext):
    try:
        price = _parse_int(message.text)
        if price < 0:
            raise ValueError
    except ValueError:
        await message.answer("عدد معتبر بفرستید:")
        return
    data = await state.get_data()
    item_id = add_item(data["name"], data["category"], data["quantity"],
                       data["min_qty"], price)
    await state.clear()
    await message.answer(
        f"✅ کالا ثبت شد.\n🆔 شناسه: {item_id}\n"
        f"نام: {data['name']} | تعداد: {fa_number(data['quantity'])}",
        reply_markup=MAIN_KEYBOARD,
    )


async def show_list(message: Message):
    rows = list_items()
    if not rows:
        await message.answer("📦 انبار خالی است؛ اول کالا اضافه کنید.")
        return
    text = "📦 لیست موجودی:\n\n" + "\n\n".join(format_item(r) for r in rows)
    await message.answer(text)


async def start_search(message: Message, state: FSMContext):
    await state.set_state(SearchItem.query)
    await message.answer("نام یا دسته کالا را بفرستید:")


async def do_search(message: Message, state: FSMContext):
    rows = search_items(message.text.strip())
    await state.clear()
    if not rows:
        await message.answer("🔍 چیزی پیدا نشد.")
        return
    text = "🔍 نتایج جست‌وجو:\n\n" + "\n\n".join(format_item(r) for r in rows)
    await message.answer(text)


async def show_low_stock(message: Message):
    rows = low_stock_items()
    if not rows:
        await message.answer("✅ هیچ کالایی رو به اتمام نیست.")
        return
    text = "⚠️ کالاهای رو به اتمام:\n\n" + "\n\n".join(format_item(r) for r in rows)
    await message.answer(text)


async def start_change(message: Message, state: FSMContext):
    await state.set_state(ChangeStock.item_id)
    await message.answer("شناسه کالا (🆔) را بفرستید:")


async def change_item_id(message: Message, state: FSMContext):
    try:
        item_id = _parse_int(message.text)
    except ValueError:
        await message.answer("شناسه باید عدد باشد:")
        return
    await state.update_data(item_id=item_id)
    await state.set_state(ChangeStock.delta)
    await message.answer(
        "مقدار تغییر را بفرستید؛ عدد مثبت برای افزایش و منفی برای کاهش"
        " (مثلاً ۵ یا ۳-):"
    )


async def change_delta(message: Message, state: FSMContext):
    try:
        delta = _parse_int(message.text)
    except ValueError:
        await message.answer("عدد معتبر بفرستید:")
        return
    data = await state.get_data()
    await state.clear()
    if change_quantity(data["item_id"], delta):
        await message.answer(
            f"✅ موجودی کالا {data['item_id']} به اندازه {fa_number(delta)} تغییر کرد."
        )
    else:
        await message.answer("❌ کالایی با این شناسه پیدا نشد.")


async def start_delete(message: Message, state: FSMContext):
    await state.set_state(DeleteItem.item_id)
    await message.answer("شناسه کالایی که می‌خواهید حذف شود را بفرستید:")


async def do_delete(message: Message, state: FSMContext):
    try:
        item_id = _parse_int(message.text)
    except ValueError:
        await message.answer("شناسه باید عدد باشد:")
        return
    await state.clear()
    if delete_item(item_id):
        await message.answer(f"🗑 کالا {item_id} حذف شد.")
    else:
        await message.answer("❌ کالایی با این شناسه پیدا نشد.")


async def cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("❌ لغو شد.", reply_markup=MAIN_KEYBOARD)


def build_dispatcher(admin_id: int) -> Dispatcher:
    dp = Dispatcher()

    async def _start(message: Message):
        await cmd_start(message, admin_id)

    dp.message.register(_start, CommandStart())
    dp.message.register(cancel, Command("cancel"))
    dp.message.register(start_add, F.text == "➕ افزودن کالا")
    dp.message.register(show_list, F.text == "📦 لیست موجودی")
    dp.message.register(start_search, F.text == "🔍 جست‌وجو")
    dp.message.register(show_low_stock, F.text == "⚠️ کمبود موجودی")
    dp.message.register(start_change, F.text == "🔄 تغییر موجودی")
    dp.message.register(start_delete, F.text == "🗑 حذف کالا")
    dp.message.register(add_name, AddItem.name)
    dp.message.register(add_category, AddItem.category)
    dp.message.register(add_quantity, AddItem.quantity)
    dp.message.register(add_min_qty, AddItem.min_qty)
    dp.message.register(add_price, AddItem.price)
    dp.message.register(do_search, SearchItem.query)
    dp.message.register(change_item_id, ChangeStock.item_id)
    dp.message.register(change_delta, ChangeStock.delta)
    dp.message.register(do_delete, DeleteItem.item_id)
    return dp


async def main():
    config = load_config()
    get_db()  # ساخت جدول در اولین اجرا
    bot = Bot(token=config["bot_token"])
    dp = build_dispatcher(int(config.get("admin_id", 0)))
    logger.info("ربات موجودی انبار شروع به کار کرد.")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
