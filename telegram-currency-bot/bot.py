"""ربات قیمت ارز و طلا (aiogram 3)

دستورها:
/start        شروع و راهنما
/price        قیمت لحظه‌ای ارزها (دلار، یورو، درهم، لیر، پوند، یوان)
/gold         قیمت طلا و سکه (از منبع قابل تنظیم در config.json)
/subscribe    اشتراک در پیام صبحگاهی قیمت‌ها (ساعت ۹)
/unsubscribe  لغو اشتراک
/rates         نرخ برابری ارزها نسبت به تومان (نرخ پایه قابل ویرایش)

نرخ‌ها از API رایگان و بدون کلید exchangerate-api گرفته می‌شود.
قیمت طلا و سکه از آدرس JSON قابل تنظیم (price_source_url) خوانده می‌شود؛
اگر منبع در دسترس نباشد، ربات پیام خطای مودبانه می‌دهد و کرش نمی‌کند.
"""

import asyncio
import json
import logging
import os
import sqlite3
from datetime import datetime

import aiohttp
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "subscribers.db")
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

# ارزهای اصلی نسبت به دلار؛ نرخ تومانِ هر دلار در config قابل تنظیم است.
CURRENCIES = {
    "USD": ("دلار آمریکا", "🇺🇸"),
    "EUR": ("یورو", "🇪🇺"),
    "AED": ("درهم امارات", "🇦🇪"),
    "TRY": ("لیر ترکیه", "🇹🇷"),
    "GBP": ("پوند انگلیس", "🇬🇧"),
    "CNY": ("یوان چین", "🇨🇳"),
}

API_URL = "https://api.exchangerate-api.com/v4/latest/USD"


def load_config() -> dict:
    defaults = {
        "bot_token": "توکن ربات را اینجا بگذارید",
        "admin_id": 0,
        "usd_to_toman": 0,  # اگر 0 باشد، ربات فقط نرخ برابری دلاری نشان می‌دهد
        "price_source_url": "",  # آدرس JSON قیمت طلا/سکه؛ خالی = غیرفعال
        "daily_hour": 9,
    }
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as f:
            defaults.update(json.load(f))
    return defaults


CONFIG = load_config()


def init_db() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS subscribers "
        "(chat_id INTEGER PRIMARY KEY, subscribed_at TEXT)"
    )
    conn.commit()
    conn.close()


def is_subscribed(chat_id: int) -> bool:
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute(
        "SELECT 1 FROM subscribers WHERE chat_id = ?", (chat_id,)
    ).fetchone()
    conn.close()
    return row is not None


def set_subscription(chat_id: int, subscribe: bool) -> None:
    conn = sqlite3.connect(DB_PATH)
    if subscribe:
        conn.execute(
            "INSERT OR IGNORE INTO subscribers VALUES (?, ?)",
            (chat_id, datetime.now().isoformat(timespec="seconds")),
        )
    else:
        conn.execute("DELETE FROM subscribers WHERE chat_id = ?", (chat_id,))
    conn.commit()
    conn.close()


def list_subscribers() -> list[int]:
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT chat_id FROM subscribers").fetchall()
    conn.close()
    return [r[0] for r in rows]


def fa_num(n: float) -> str:
    """عدد را با جداکننده هزارگان و ارقام فارسی برمی‌گرداند."""
    s = f"{n:,.0f}"
    return s.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


async def fetch_usd_rates() -> dict:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as s:
        async with s.get(API_URL) as r:
            r.raise_for_status()
            return await r.json()


def build_price_text(rates: dict) -> str:
    usd_toman = CONFIG.get("usd_to_toman") or 0
    lines = ["💱 *قیمت ارزها*\n"]
    for code, (name, flag) in CURRENCIES.items():
        rate = rates.get(code)
        if rate is None:
            continue
        if code == "USD":
            line = f"{flag} {name}: "
            line += f"{fa_num(usd_toman)} تومان" if usd_toman else "۱ دلار"
        else:
            per_usd = rate  # واحد ارز خارجی در برابر ۱ دلار
            line = f"{flag} {name}: {per_usd:,.2f} در برابر ۱ دلار"
            if usd_toman:
                line += f" ≈ {fa_num(usd_toman / per_usd)} تومان"
        lines.append(line)
    if usd_toman:
        lines.append(f"\nنرخ پایه دلار: {fa_num(usd_toman)} تومان")
        lines.append("برای تغییر نرخ پایه، `usd_to_toman` را در config.json ویرایش کنید.")
    else:
        lines.append("\nبرای نمایش قیمت تومانی، `usd_to_toman` را در config.json بگذارید.")
    lines.append(f"\n🕐 {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    return "\n".join(lines)


async def fetch_gold_text() -> str:
    url = (CONFIG.get("price_source_url") or "").strip()
    if not url:
        return (
            "🪙 قیمت طلا و سکه هنوز تنظیم نشده است.\n"
            "آدرس منبع JSON را در `price_source_url` در config.json بگذارید."
        )
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as s:
            async with s.get(url) as r:
                r.raise_for_status()
                data = await r.json()
    except Exception as e:  # noqa: BLE001 - منبع خارجی ممکن است هر خطایی بدهد
        logger.warning("gold source failed: %s", e)
        return "⚠️ در حال حاضر نتوانستم قیمت طلا را بگیرم؛ چند دقیقه دیگر دوباره امتحان کنید."
    lines = ["🪙 *قیمت طلا و سکه*\n"]
    for key in ("geram18", "sekkeh", "nim", "rob", "gram_gold", "ounce"):
        if key in data:
            label = {
                "geram18": "طلای ۱۸ عیار (گرم)",
                "sekkeh": "سکه تمام",
                "nim": "نیم‌سکه",
                "rob": "ربع‌سکه",
                "gram_gold": "طلای گرمی",
                "ounce": "اونس جهانی",
            }[key]
            value = data[key]
            if isinstance(value, (int, float)):
                lines.append(f"{label}: {fa_num(value)} تومان")
            else:
                lines.append(f"{label}: {value}")
    if len(lines) == 1:
        lines.append("منبع قیمت ساختار مورد انتظار را نداشت.")
    return "\n".join(lines)


bot = Bot(token=CONFIG["bot_token"])
dp = Dispatcher()


@dp.message(Command("start"))
async def cmd_start(message: types.Message) -> None:
    await message.answer(
        "سلام! 👋 ربات قیمت ارز و طلا\n\n"
        "/price — قیمت ارزها\n"
        "/gold — قیمت طلا و سکه\n"
        "/rates — نرخ برابری ارزها\n"
        "/subscribe — پیام صبحگاهی قیمت‌ها (ساعت ۹)\n"
        "/unsubscribe — لغو اشتراک"
    )


@dp.message(Command("price"))
async def cmd_price(message: types.Message) -> None:
    try:
        data = await fetch_usd_rates()
    except Exception as e:  # noqa: BLE001
        logger.warning("rates fetch failed: %s", e)
        await message.answer("⚠️ الان به اینترنت/سرویس نرخ دسترسی ندارم؛ چند دقیقه دیگر امتحان کنید.")
        return
    await message.answer(build_price_text(data.get("rates", {})), parse_mode="Markdown")


@dp.message(Command("rates"))
async def cmd_rates(message: types.Message) -> None:
    await cmd_price(message)


@dp.message(Command("gold"))
async def cmd_gold(message: types.Message) -> None:
    await message.answer(await fetch_gold_text(), parse_mode="Markdown")


@dp.message(Command("subscribe"))
async def cmd_subscribe(message: types.Message) -> None:
    set_subscription(message.chat.id, True)
    await message.answer(
        f"✅ مشترک شدید! هر روز ساعت {fa_num(CONFIG.get('daily_hour', 9))} "
        "قیمت‌ها برایتان ارسال می‌شود."
    )


@dp.message(Command("unsubscribe"))
async def cmd_unsubscribe(message: types.Message) -> None:
    set_subscription(message.chat.id, False)
    await message.answer("❌ اشتراک لغو شد.")


async def daily_sender() -> None:
    """هر روز ساعت تعیین‌شده قیمت‌ها را برای مشترکین می‌فرستد."""
    while True:
        now = datetime.now()
        if now.hour == CONFIG.get("daily_hour", 9) and now.minute == 0:
            try:
                data = await fetch_usd_rates()
                text = build_price_text(data.get("rates", {}))
            except Exception as e:  # noqa: BLE001
                logger.warning("daily rates failed: %s", e)
                text = None
            if text:
                for chat_id in list_subscribers():
                    try:
                        await bot.send_message(chat_id, text, parse_mode="Markdown")
                    except Exception as e:  # noqa: BLE001
                        logger.warning("send to %s failed: %s", chat_id, e)
            await asyncio.sleep(61)
        else:
            await asyncio.sleep(20)


async def main() -> None:
    init_db()
    asyncio.create_task(daily_sender())
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
