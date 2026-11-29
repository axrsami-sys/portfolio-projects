"""بارگذاری تنظیمات ربات کوییز از config.json."""
import json
import os

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
EXAMPLE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.example.json")


def load_config() -> dict:
    """تنظیمات را از config.json می‌خواند؛ اگر نبود راهنما می‌دهد."""
    path = CONFIG_PATH if os.path.exists(CONFIG_PATH) else EXAMPLE_PATH
    with open(path, encoding="utf-8") as f:
        config = json.load(f)
    if not config.get("bot_token") or config["bot_token"] == "PUT_YOUR_BOT_TOKEN_HERE":
        raise SystemExit(
            "توکن ربات تنظیم نشده است؛ config.example.json را به config.json کپی کنید "
            "و توکن دریافتی از BotFather را در آن بگذارید."
        )
    config.setdefault("admin_id", 0)
    config.setdefault("questions_shuffle", False)
    return config


CONFIG = load_config()
BOT_TOKEN = CONFIG["bot_token"]
ADMIN_ID = int(CONFIG.get("admin_id") or 0)
QUESTIONS_SHUFFLE = bool(CONFIG.get("questions_shuffle", False))
