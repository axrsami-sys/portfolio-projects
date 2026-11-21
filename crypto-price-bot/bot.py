# ربات تلگرام قیمت لحظه‌ای ارز دیجیتال
# ساخته‌شده با aiogram 3 و API عمومی و رایگان CoinGecko (بدون نیاز به کلید)

import asyncio
import logging
import sqlite3
from datetime import datetime

from aiogram import Bot, Dispatcher, F, types
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.filters import Command, CommandObject
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from coingecko import CoinGeckoClient, CoinNotFoundError, CoinGeckoError
from config import load_config
from database import AlertDB

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("crypto-price-bot")

# ارزهای محبوب نمایش داده‌شده در دکمه‌ها: (شناسه CoinGecko، نام نمایشی، نماد)
POPULAR_COINS = [
    ("bitcoin", "بیت‌کوین", "BTC"),
    ("ethereum", "اتریوم", "ETH"),
    ("tether", "تتر", "USDT"),
    ("solana", "سولانا", "SOL"),
    ("binancecoin", "بایننس‌کوین", "BNB"),
    ("dogecoin", "دوج‌کوین", "DOGE"),
]

# نگاشت نام‌های رایج و نمادها به شناسه CoinGecko
ALIASES = {
    "btc": "bitcoin",
    "eth": "ethereum",
    "usdt": "tether",
    "sol": "solana",
    "bnb": "binancecoin",
    "doge": "dogecoin",
    "xrp": "ripple",
    "ada": "cardano",
    "trx": "tron",
    "avax": "avalanche-2",
    "link": "chainlink",
    "dot": "polkadot",
    "matic": "matic-network",
    "ltc": "litecoin",
    "bch": "bitcoin-cash",
    "ton": "the-open-network",
    "shib": "shiba-inu",
    "uni": "uniswap",
    "atom": "cosmos",
    "near": "near",
    "apt": "aptos",
    "arb": "arbitrum",
    "op": "optimism",
    "pepe": "pepe",
    "بیتکوین": "bitcoin",
    "بیت‌کوین": "bitcoin",
    "اتریوم": "ethereum",
    "تتر": "tether",
    "دوجکوین": "dogecoin",
    "دوج‌کوین": "dogecoin",
    "سولانا": "solana",
}

# فاصله بررسی هشدارها (ثانیه) — ۹۰ ثانیه تا در محدوده رایگان CoinGecko بمانیم
ALERT_CHECK_INTERVAL = 90


def format_price(price: float) -> str:
    """قیمت را با جداکننده هزارگان و تعداد رقم اعشار مناسب قالب‌بندی می‌کند."""
    if price >= 1000:
        return f"{price:,.2f}"
    if price >= 1:
        return f"{price:,.4f}"
    return f"{price:,.6f}"


def format_price_message(coin_id: str, data: dict) -> str:
    """پیام فارسی نمایش قیمت یک ارز را می‌سازد."""
    name = data.get("name") or coin_id
    symbol = (data.get("symbol") or "").upper()
    price = data["price_usd"]
    change = data.get("change_24h")

    lines = [f"💰 <b>{name}</b> ({symbol})" if symbol else f"💰 <b>{name}</b>"]
    lines.append(f"💵 قیمت فعلی: <b>${format_price(price)}</b>")

    if change is not None:
        emoji = "📈" if change >= 0 else "📉"
        lines.append(f"{emoji} تغییر ۲۴ ساعت گذشته: <b>{change:+.2f}%</b>")

    lines.append("")
    lines.append("🕐 منبع: CoinGecko — قیمت‌ها صرفاً اطلاع‌رسانی است.")
    return "\n".join(lines)


def popular_coins_keyboard() -> InlineKeyboardMarkup:
    """صفحه‌کلید شیشه‌ای ارزهای محبوب (دو دکمه در هر ردیف)."""
    buttons = [
        InlineKeyboardButton(text=f"{name} ({symbol})", callback_data=f"price:{coin_id}")
        for coin_id, name, symbol in POPULAR_COINS
    ]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def resolve_coin_id(query: str) -> str:
    """نام یا نماد واردشده توسط کاربر را به شناسه CoinGecko تبدیل می‌کند."""
    q = query.strip().lower()
    return ALIASES.get(q, q.replace(" ", "-"))


def parse_target_price(text: str) -> float | None:
    """قیمت هدف را از متن می‌خواند؛ اعداد فارسی و کاما هم پشتیبانی می‌شوند."""
    fa_digits = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
    cleaned = text.strip().translate(fa_digits).replace(",", "").replace("٬", "")
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return value if value > 0 else None


async def main() -> None:
    config = load_config()
    # پروکسی اختیاری (مثلاً برای دسترسی به تلگرام از ایران):
    # اگر در config.json مقدار proxy تنظیم شده باشد استفاده می‌شود؛
    # برای پروکسی، نصب aiohttp-socks هم لازم است (requirements.txt را ببینید).
    proxy = config.get("proxy")
    session = AiohttpSession(proxy=proxy) if proxy else None
    bot = Bot(token=config["bot_token"], session=session)
    dp = Dispatcher()
    api = CoinGeckoClient()
    db = AlertDB(config.get("database_path", "alerts.db"))

    # ---------------- دستورها ----------------

    @dp.message(Command("start"))
    async def cmd_start(message: types.Message) -> None:
        await message.answer(
            "👋 سلام! به <b>ربات قیمت ارز دیجیتال</b> خوش آمدی.\n\n"
            "با این ربات می‌تونی قیمت لحظه‌ای هزاران ارز دیجیتال رو ببینی "
            "و برای قیمت دلخواهت هشدار بذاری تا وقتی قیمت بهش رسید، خبرت کنم. 🔔\n\n"
            "📌 دستورها:\n"
            "• <code>/price bitcoin</code> — قیمت یک ارز\n"
            "• <code>/alert bitcoin 100000</code> — هشدار قیمت\n"
            "• <code>/alerts</code> — هشدارهای فعال من\n"
            "• <code>/removealert 3</code> — حذف هشدار با شناسه ۳\n"
            "• <code>/help</code> — راهنما\n\n"
            "یا یکی از ارزهای محبوب زیر رو انتخاب کن 👇",
            reply_markup=popular_coins_keyboard(),
        )

    @dp.message(Command("help"))
    async def cmd_help(message: types.Message) -> None:
        await message.answer(
            "📖 <b>راهنمای ربات قیمت ارز دیجیتال</b>\n\n"
            "🔍 <b>مشاهده قیمت</b>\n"
            "<code>/price bitcoin</code>\n"
            "<code>/price eth</code>\n"
            "می‌تونی به‌جای نام کامل، نماد ارز رو هم بنویسی (مثل btc، eth، sol).\n\n"
            "🔔 <b>هشدار قیمت</b>\n"
            "<code>/alert bitcoin 100000</code>\n"
            "وقتی قیمت بیت‌کوین به ۱۰۰٬۰۰۰ دلار برسه، بهت پیام می‌دم.\n"
            "اگه قیمت هدف بالاتر از قیمت فعلی باشه، موقع بالا رفتن خبرت می‌کنم؛ "
            "اگه پایین‌تر باشه، موقع پایین اومدن.\n\n"
            "📋 <b>هشدارهای فعال</b>\n"
            "<code>/alerts</code>\n\n"
            "❌ <b>حذف هشدار</b>\n"
            "<code>/removealert 3</code>\n\n"
            "💡 قیمت‌ها از CoinGecko گرفته می‌شه و هر چند دقیقه به‌روز می‌شه. "
            "این قیمت‌ها صرفاً اطلاع‌رسانی است و توصیه سرمایه‌گذاری نیست.",
        )

    @dp.message(Command("price"))
    async def cmd_price(message: types.Message, command: CommandObject) -> None:
        if not command.args:
            await message.answer(
                "🪙 یه ارز انتخاب کن یا این‌طوری بنویس:\n<code>/price bitcoin</code>",
                reply_markup=popular_coins_keyboard(),
            )
            return

        coin_id = resolve_coin_id(command.args.split()[0])
        await send_price(message, coin_id, api)

    @dp.callback_query(F.data.startswith("price:"))
    async def cb_price(callback: types.CallbackQuery) -> None:
        coin_id = callback.data.split(":", 1)[1]
        await callback.answer("در حال دریافت قیمت…")
        try:
            data = await api.get_price(coin_id)
        except CoinNotFoundError:
            await callback.message.edit_text(
                "😕 این ارز پیدا نشد. نام یا نماد ارز رو بررسی کن و دوباره تلاش کن."
            )
            return
        except CoinGeckoError:
            await callback.message.edit_text(
                "⚠️ الان به سرویس قیمت دسترسی ندارم. چند لحظه دیگه دوباره امتحان کن."
            )
            return
        await callback.message.edit_text(
            format_price_message(coin_id, data),
            reply_markup=popular_coins_keyboard(),
        )

    @dp.message(Command("alert"))
    async def cmd_alert(message: types.Message, command: CommandObject) -> None:
        args = (command.args or "").split()
        if len(args) < 2:
            await message.answer(
                "✏️ برای تنظیم هشدار این‌طوری بنویس:\n"
                "<code>/alert bitcoin 100000</code>\n\n"
                "یعنی وقتی قیمت بیت‌کوین به ۱۰۰٬۰۰۰ دلار رسید، خبرت می‌کنم."
            )
            return

        coin_id = resolve_coin_id(args[0])
        target = parse_target_price(args[1])
        if target is None:
            await message.answer(
                "😕 قیمت هدف درست نیست. یه عدد مثبت بنویس، مثلاً:\n"
                "<code>/alert bitcoin 100000</code>"
            )
            return

        try:
            data = await api.get_price(coin_id)
        except CoinNotFoundError:
            await message.answer(
                "😕 این ارز پیدا نشد. نام یا نماد ارز رو بررسی کن و دوباره تلاش کن."
            )
            return
        except CoinGeckoError:
            await message.answer(
                "⚠️ الان به سرویس قیمت دسترسی ندارم. چند لحظه دیگه دوباره امتحان کن."
            )
            return

        current = data["price_usd"]
        direction = "above" if target >= current else "below"
        alert_id = db.add_alert(
            user_id=message.from_user.id,
            coin_id=coin_id,
            coin_name=data.get("name") or coin_id,
            target_price=target,
            direction=direction,
        )
        verb = "بالا رفت و رسید به" if direction == "above" else "پایین اومد و رسید به"
        await message.answer(
            f"✅ هشدار ثبت شد! (شناسه: <b>{alert_id}</b>)\n\n"
            f"🪙 ارز: <b>{data.get('name') or coin_id}</b>\n"
            f"💵 قیمت فعلی: ${format_price(current)}\n"
            f"🎯 قیمت هدف: ${format_price(target)}\n\n"
            f"وقتی قیمت {verb} ${format_price(target)}، بهت پیام می‌دم. 🔔\n\n"
            f"برای حذف: <code>/removealert {alert_id}</code>"
        )

    @dp.message(Command("alerts"))
    async def cmd_alerts(message: types.Message) -> None:
        alerts = db.list_alerts(message.from_user.id)
        if not alerts:
            await message.answer(
                "📭 هشدار فعالی نداری.\n\n"
                "با دستور زیر یه هشدار بساز:\n<code>/alert bitcoin 100000</code>"
            )
            return

        lines = ["🔔 <b>هشدارهای فعال تو:</b>\n"]
        for alert in alerts:
            arrow = "⬆️" if alert["direction"] == "above" else "⬇️"
            created = alert["created_at"][:10]
            lines.append(
                f"{arrow} <b>#{alert['id']}</b> — {alert['coin_name']}\n"
                f"    🎯 هدف: ${format_price(alert['target_price'])} "
                f"({'بالا رفتن' if alert['direction'] == 'above' else 'پایین اومدن'}) — {created}"
            )
        lines.append("\nبرای حذف یک هشدار:\n<code>/removealert شناسه</code>")
        await message.answer("\n".join(lines))

    @dp.message(Command("removealert"))
    async def cmd_remove_alert(message: types.Message, command: CommandObject) -> None:
        arg = (command.args or "").strip()
        if not arg.isdigit():
            await message.answer(
                "✏️ شناسه هشدار رو این‌طوری بنویس:\n<code>/removealert 3</code>\n\n"
                "شناسه‌ها رو با دستور /alerts می‌تونی ببینی."
            )
            return
        if db.remove_alert(message.from_user.id, int(arg)):
            await message.answer(f"🗑️ هشدار شماره {arg} حذف شد.")
        else:
            await message.answer(
                "😕 هشداری با این شناسه پیدا نشد. با /alerts لیست هشدارها رو ببین."
            )

    @dp.message()
    async def fallback(message: types.Message) -> None:
        await message.answer(
            "🤔 متوجه نشدم! برای دیدن قیمت یه ارز بنویس:\n"
            "<code>/price bitcoin</code>\n\n"
            "یا از دکمه‌های زیر استفاده کن 👇",
            reply_markup=popular_coins_keyboard(),
        )

    # ---------------- بررسی دوره‌ای هشدارها ----------------

    async def alert_watcher() -> None:
        """هر ۹۰ ثانیه قیمت ارزهای دارای هشدار را یک‌جا می‌گیرد و عبور از هدف را خبر می‌دهد."""
        while True:
            await asyncio.sleep(ALERT_CHECK_INTERVAL)
            try:
                await check_alerts(bot, api, db)
            except Exception:
                logger.exception("خطا در بررسی هشدارها")

    async def check_alerts(bot: Bot, api: CoinGeckoClient, db: AlertDB) -> None:
        alerts = db.list_all_alerts()
        if not alerts:
            return

        coin_ids = sorted({a["coin_id"] for a in alerts})
        try:
            prices = await api.get_prices(coin_ids)
        except CoinGeckoError as exc:
            logger.warning("دریافت قیمت برای بررسی هشدارها ناموفق بود: %s", exc)
            return

        for alert in alerts:
            data = prices.get(alert["coin_id"])
            if data is None:
                continue
            price = data["price_usd"]
            target = alert["target_price"]
            triggered = (
                price >= target if alert["direction"] == "above" else price <= target
            )
            if not triggered:
                continue

            db.remove_alert(alert["user_id"], alert["id"])
            arrow = "📈" if alert["direction"] == "above" else "📉"
            verb = "رسید به بالای" if alert["direction"] == "above" else "رسید به پایین"
            try:
                await bot.send_message(
                    alert["user_id"],
                    f"🔔 <b>هشدار قیمت!</b> {arrow}\n\n"
                    f"🪙 {alert['coin_name']}\n"
                    f"💵 قیمت فعلی: <b>${format_price(price)}</b>\n"
                    f"🎯 قیمت هدف تو: ${format_price(target)}\n\n"
                    f"قیمت {verb} هدفت رسید. ✅\n"
                    f"این هشدار حذف شد؛ برای هشدار جدید: <code>/alert {alert['coin_id']} قیمت</code>",
                )
            except Exception:
                logger.exception(
                    "ارسال پیام هشدار به کاربر %s ناموفق بود", alert["user_id"]
                )

    # ---------------- راه‌اندازی ----------------

    asyncio.create_task(alert_watcher())
    logger.info("ربات شروع به کار کرد؛ در حال گوش دادن به پیام‌ها…")
    try:
        await dp.start_polling(bot)
    finally:
        await api.close()
        db.close()


async def send_price(message: types.Message, coin_id: str, api: CoinGeckoClient) -> None:
    """قیمت یک ارز را می‌گیرد و به‌صورت پیام فارسی ارسال می‌کند."""
    try:
        data = await api.get_price(coin_id)
    except CoinNotFoundError:
        await message.answer(
            "😕 این ارز پیدا نشد. نام یا نماد ارز رو بررسی کن و دوباره تلاش کن.\n"
            "مثلاً: <code>/price bitcoin</code> یا <code>/price btc</code>"
        )
        return
    except CoinGeckoError:
        await message.answer(
            "⚠️ الان به سرویس قیمت دسترسی ندارم. چند لحظه دیگه دوباره امتحان کن."
        )
        return
    await message.answer(
        format_price_message(coin_id, data),
        reply_markup=popular_coins_keyboard(),
    )


if __name__ == "__main__":
    asyncio.run(main())
