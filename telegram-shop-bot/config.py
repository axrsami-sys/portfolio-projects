"""بارگذاری تنظیمات ربات از فایل config.json."""
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"


class ConfigError(Exception):
    """خطای مربوط به فایل تنظیمات."""


def load_config() -> dict:
    """فایل config.json را می‌خواند و تنظیمات را برمی‌گرداند.

    اگر فایل وجود نداشته باشد یا توکن خالی باشد، خطای واضح می‌دهد.
    """
    if not CONFIG_PATH.exists():
        raise ConfigError(
            "فایل config.json پیدا نشد.\n"
            "۱) فایل config.example.json را کپی کنید و نام آن را config.json بگذارید.\n"
            "۲) توکن ربات را از BotFather بگیرید و در config.json وارد کنید.\n"
            "۳) آیدی عددی تلگرام مدیر فروشگاه را در admin_ids وارد کنید."
        )

    with CONFIG_PATH.open(encoding="utf-8") as f:
        config = json.load(f)

    token = str(config.get("bot_token", "")).strip()
    if not token or token.startswith("توکن"):
        raise ConfigError(
            "توکن ربات در config.json وارد نشده است. "
            "توکن را از BotFather بگیرید و در فایل config.json قرار دهید."
        )

    admin_ids = config.get("admin_ids", [])
    if not admin_ids:
        raise ConfigError(
            "لیست admin_ids در config.json خالی است. "
            "آیدی عددی تلگرام مدیر فروشگاه را وارد کنید."
        )

    return {
        "bot_token": token,
        "admin_ids": [int(a) for a in admin_ids],
        "shop_name": config.get("shop_name", "فروشگاه نمونه"),
        "currency": config.get("currency", "تومان"),
    }
