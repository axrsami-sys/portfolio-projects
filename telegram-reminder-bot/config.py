"""خواندن تنظیمات از config.json (ساخته‌شده از روی config.example.json)."""
import json
import os

CONFIG_PATH = os.environ.get("REMINDER_CONFIG", "config.json")


def load_config() -> dict:
    """تنظیمات را می‌خواند؛ اگر فایل نباشد خطای واضح می‌دهد."""
    if not os.path.exists(CONFIG_PATH):
        raise FileNotFoundError(
            f"فایل {CONFIG_PATH} پیدا نشد؛ اول آن را از روی config.example.json بسازید "
            "و توکن ربات را در آن بگذارید."
        )
    with open(CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    if not cfg.get("bot_token") or cfg["bot_token"].startswith("123456:"):
        raise ValueError(
            "توکن ربات در config.json معتبر نیست؛ توکن واقعی را از @BotFather بگیرید."
        )
    return cfg
