"""خواندن تنظیمات ربات از config.json یا متغیر محیطی."""

import json
import os
from pathlib import Path

_CONFIG_PATH = Path(__file__).with_name("config.json")


def load_token() -> str:
    """توکن ربات را برمی‌گرداند؛ اگر نبود خطا می‌دهد."""
    token = os.environ.get("BOT_TOKEN", "").strip()
    if token:
        return token
    if _CONFIG_PATH.exists():
        with open(_CONFIG_PATH, encoding="utf-8") as f:
            data = json.load(f)
        token = str(data.get("bot_token", "")).strip()
        if token:
            return token
    raise RuntimeError(
        "توکن ربات پیدا نشد؛ یا BOT_TOKEN را در محیط تنظیم کنید "
        "یا config.json را از روی config.example.json بسازید."
    )
