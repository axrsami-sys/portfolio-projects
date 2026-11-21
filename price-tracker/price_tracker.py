#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ابزار ردیابی قیمت کالا (Price Tracker)
=====================================
یک ابزار خط فرمان (CLI) که قیمت یک کالا را از صفحهٔ فروشگاه آنلاین
دنبال می‌کند، هر بررسی را با زمان در دیتابیس SQLite ذخیره می‌کند و
وقتی قیمت به حد هدف رسید یا پایین‌تر آمد، هشدار می‌دهد.

دستورها:
    python price_tracker.py check     # یک بررسی تکی
    python price_tracker.py watch     # بررسی دوره‌ای با فاصلهٔ تنظیم‌شده
    python price_tracker.py history   # نمایش سوابق قیمت

پیکربندی از فایل JSON خوانده می‌شود (پیش‌فرض: config.json).
نمونهٔ کامل پیکربندی را در config.example.json ببینید.
"""

import argparse
import json
import re
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

import requests
from bs4 import BeautifulSoup

# مرورگر واقعی — خیلی از سایت‌ها درخواست بدون User-Agent را رد می‌کنند.
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)

# نگاشت ارقام فارسی و عربی به ارقام لاتین
PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"
DIGIT_MAP = str.maketrans(
    PERSIAN_DIGITS + ARABIC_DIGITS, "0123456789" * 2
)


def load_config(path: str) -> dict:
    """خواندن فایل پیکربندی JSON و بررسی فیلدهای الزامی."""
    config_path = Path(path)
    if not config_path.exists():
        print(f"❌ فایل پیکربندی پیدا نشد: {path}")
        print("   از روی config.example.json یک فایل config.json بسازید.")
        sys.exit(1)
    with config_path.open(encoding="utf-8") as f:
        config = json.load(f)

    required = ["product_name", "url", "price_selector", "target_price"]
    missing = [key for key in required if key not in config]
    if missing:
        print(f"❌ فیلدهای الزامی در پیکربندی نیست: {', '.join(missing)}")
        sys.exit(1)

    config.setdefault("check_interval_seconds", 3600)
    config.setdefault("history_db", "price_history.db")
    config.setdefault("alerts_log", "alerts.log")
    return config


def normalize_number(text: str) -> str:
    """تبدیل ارقام فارسی/عربی به لاتین و حذف جداکننده‌های هزارگان."""
    text = text.translate(DIGIT_MAP)
    # جداکننده‌های هزارگان: ویرگول لاتین، ویرگول فارسی (٬) و فاصله
    text = text.replace(",", "").replace("٬", "").replace(" ", "")
    # ممیز فارسی/عربی به نقطه
    text = text.replace("٫", ".")
    return text


def parse_price(text: str) -> float:
    """
    استخراج عدد قیمت از متن خام.
    مثال‌ها:
        "£51.77"            -> 51.77
        "۱٬۲۵۰٬۰۰۰ تومان"   -> 1250000.0
        "12,499.99"         -> 12499.99
        "۲۵۰۰۰۰"            -> 250000.0
    """
    cleaned = normalize_number(text)
    match = re.search(r"\d+(?:\.\d+)?", cleaned)
    if not match:
        raise ValueError(f"عددی در متن قیمت پیدا نشد: {text!r}")
    return float(match.group(0))


def fetch_price(url: str, selector: str, timeout: int = 20) -> tuple[float, str]:
    """دریافت صفحه و استخراج قیمت با سلکتور CSS داده‌شده."""
    headers = {"User-Agent": USER_AGENT}
    response = requests.get(url, headers=headers, timeout=timeout)
    response.raise_for_status()
    # بعضی سایت‌ها charset نمی‌فرستند و requests پیش‌فرض ISO-8859-1 می‌گیرد؛
    # در این حالت رمزگذاری واقعی صفحه را حدس می‌زنیم تا £ و حروف فارسی درست خوانده شوند.
    if not response.encoding or response.encoding.lower() == "iso-8859-1":
        response.encoding = response.apparent_encoding

    soup = BeautifulSoup(response.text, "html.parser")
    element = soup.select_one(selector)
    if element is None:
        raise ValueError(
            f"عنصری با سلکتور «{selector}» در صفحه پیدا نشد. "
            "سلکتور را بررسی کنید."
        )
    raw_text = element.get_text(strip=True)
    return parse_price(raw_text), raw_text


def init_db(db_path: str) -> sqlite3.Connection:
    """ساخت دیتابیس و جدول سوابق در صورت نبودن."""
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS price_checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            checked_at TEXT NOT NULL,
            product_name TEXT NOT NULL,
            url TEXT NOT NULL,
            price REAL NOT NULL,
            raw_text TEXT
        )
        """
    )
    conn.commit()
    return conn


def log_check(conn: sqlite3.Connection, config: dict, price: float,
              raw_text: str) -> str:
    """ثبت یک بررسی در دیتابیس و برگرداندن زمان ثبت."""
    checked_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        "INSERT INTO price_checks (checked_at, product_name, url, price, raw_text)"
        " VALUES (?, ?, ?, ?, ?)",
        (checked_at, config["product_name"], config["url"], price, raw_text),
    )
    conn.commit()
    return checked_at


def send_telegram_alert(config: dict, message: str) -> bool:
    """
    ارسال هشدار با ربات تلگرام (اختیاری).
    فقط وقتی bot_token و chat_id در پیکربندی باشند اجرا می‌شود.
    """
    telegram = config.get("telegram") or {}
    token = telegram.get("bot_token")
    chat_id = telegram.get("chat_id")
    if not token or not chat_id:
        return False  # تلگرام تنظیم نشده؛ مشکلی نیست
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data={"chat_id": chat_id, "text": message},
            timeout=15,
        )
        response.raise_for_status()
        print("📩 هشدار تلگرام ارسال شد.")
        return True
    except requests.RequestException as exc:
        print(f"⚠️ ارسال هشدار تلگرام ناموفق بود: {exc}")
        return False


def raise_alert(config: dict, price: float, checked_at: str) -> None:
    """هشدار افت قیمت: چاپ در کنسول + ثبت در فایل + تلگرام (اختیاری)."""
    message = (
        f"🔔 هشدار افت قیمت!\n"
        f"کالا: {config['product_name']}\n"
        f"قیمت فعلی: {price:,.2f}\n"
        f"قیمت هدف: {config['target_price']:,.2f}\n"
        f"زمان: {checked_at}\n"
        f"لینک: {config['url']}"
    )
    print("\n" + "=" * 50)
    print(message)
    print("=" * 50 + "\n")

    alerts_path = Path(config["alerts_log"])
    with alerts_path.open("a", encoding="utf-8") as f:
        f.write(message + "\n" + "-" * 40 + "\n")

    send_telegram_alert(config, message)


def do_check(config: dict) -> bool:
    """
    یک بررسی کامل: دریافت قیمت، ثبت در دیتابیس و هشدار در صورت نیاز.
    True برمی‌گرداند اگر قیمت به هدف رسیده باشد.
    """
    price, raw_text = fetch_price(config["url"], config["price_selector"])
    conn = init_db(config["history_db"])
    try:
        checked_at = log_check(conn, config, price, raw_text)
    finally:
        conn.close()

    print(f"🕐 {checked_at} | {config['product_name']}")
    print(f"💰 قیمت فعلی: {price:,.2f}  (متن خام: «{raw_text}»)")
    print(f"🎯 قیمت هدف: {config['target_price']:,.2f}")

    if price <= float(config["target_price"]):
        raise_alert(config, price, checked_at)
        return True

    print("ℹ️ قیمت هنوز به هدف نرسیده است.")
    return False


def cmd_check(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    try:
        do_check(config)
    except requests.RequestException as exc:
        print(f"❌ خطا در دریافت صفحه: {exc}")
        return 1
    except ValueError as exc:
        print(f"❌ خطا در استخراج قیمت: {exc}")
        return 1
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    interval = int(config["check_interval_seconds"])
    if interval < 60:
        print("⚠️ فاصلهٔ بررسی کمتر از ۶۰ ثانیه است؛ برای احترام به سرور، "
              "فاصلهٔ کمتر از یک دقیقه توصیه نمی‌شود.")
    print(f"👀 ردیابی «{config['product_name']}» شروع شد؛ "
          f"هر {interval} ثانیه یک بار بررسی می‌شود.")
    print("   برای توقف، Ctrl+C را بزنید.\n")
    try:
        while True:
            try:
                do_check(config)
            except requests.RequestException as exc:
                print(f"❌ خطا در دریافت صفحه: {exc}")
            except ValueError as exc:
                print(f"❌ خطا در استخراج قیمت: {exc}")
            print(f"⏳ بررسی بعدی تا {interval} ثانیه دیگر...\n")
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n👋 ردیابی متوقف شد.")
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    db_path = Path(config["history_db"])
    if not db_path.exists():
        print("📭 هنوز هیچ بررسی‌ای ثبت نشده است. اول دستور check را اجرا کنید.")
        return 0
    conn = init_db(config["history_db"])
    rows = conn.execute(
        "SELECT checked_at, product_name, price FROM price_checks "
        "ORDER BY checked_at DESC LIMIT ?",
        (args.limit,),
    ).fetchall()
    conn.close()

    if not rows:
        print("📭 هنوز هیچ بررسی‌ای ثبت نشده است.")
        return 0

    print(f"📊 سوابق قیمت «{config['product_name']}» "
          f"({len(rows)} مورد آخر):\n")
    print(f"{'زمان':<20} {'قیمت':>15}")
    print("-" * 37)
    for checked_at, _name, price in rows:
        print(f"{checked_at:<20} {price:>15,.2f}")

    prices = [row[2] for row in rows]
    print("-" * 37)
    print(f"کمترین قیمت ثبت‌شده: {min(prices):,.2f}")
    print(f"بیشترین قیمت ثبت‌شده: {max(prices):,.2f}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="ابزار ردیابی قیمت کالا — قیمت را دنبال می‌کند و "
                    "در صورت افت قیمت هشدار می‌دهد."
    )
    parser.add_argument(
        "--config", "-c", default="config.json",
        help="مسیر فایل پیکربندی JSON (پیش‌فرض: config.json)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("check", help="یک بررسی تکی قیمت")
    sub.add_parser("watch", help="بررسی دوره‌ای با فاصلهٔ تنظیم‌شده در پیکربندی")

    history_parser = sub.add_parser("history", help="نمایش سوابق قیمت ثبت‌شده")
    history_parser.add_argument(
        "--limit", "-n", type=int, default=20,
        help="تعداد رکوردهای نمایشی (پیش‌فرض: 20)",
    )

    args = parser.parse_args()
    if args.command == "check":
        return cmd_check(args)
    if args.command == "watch":
        return cmd_watch(args)
    if args.command == "history":
        return cmd_history(args)
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
