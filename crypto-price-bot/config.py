# خواندن تنظیمات ربات از فایل config.json
# توکن ربات فقط از این فایل خوانده می‌شود و هرگز داخل کد قرار نمی‌گیرد.

import json
import sys
from pathlib import Path

CONFIG_PATH = Path(__file__).with_name("config.json")
EXAMPLE_PATH = Path(__file__).with_name("config.example.json")


def load_config() -> dict:
    """فایل config.json را می‌خواند؛ اگر نباشد یا توکن خالی باشد، با پیام راهنما خارج می‌شود."""
    if not CONFIG_PATH.exists():
        print(
            "❌ فایل config.json پیدا نشد!\n"
            "۱) یک کپی از config.example.json با نام config.json بسازید.\n"
            "۲) توکن ربات را که از BotFather گرفته‌اید در آن وارد کنید.\n"
            "۳) دوباره ربات را اجرا کنید.",
            file=sys.stderr,
        )
        sys.exit(1)

    try:
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"❌ فایل config.json معتبر نیست: {exc}", file=sys.stderr)
        sys.exit(1)

    token = str(config.get("bot_token", "")).strip()
    if not token or token == "توکن-ربات-را-اینجا-وارد-کنید":
        print(
            "❌ توکن ربات در config.json وارد نشده است!\n"
            "توکن را از BotFather بگیرید و در فایل config.json قرار دهید.",
            file=sys.stderr,
        )
        sys.exit(1)

    config["bot_token"] = token
    config.setdefault("database_path", "alerts.db")
    config.setdefault("proxy", None)
    return config
