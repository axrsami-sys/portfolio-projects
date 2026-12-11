"""تنظیمات ربات اوقات شرعی — خواندن config.json با مقادیر پیش‌فرض امن."""

import json
import os

DEFAULTS = {
    "bot_token": "",
    "timezone": "Asia/Tehran",
    "method": 7,
    "morning_hour": 5,
    "morning_minute": 0,
    "database_path": "prayer_bot.db",
}

_config = dict(DEFAULTS)

_config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
if os.path.exists(_config_path):
    with open(_config_path, encoding="utf-8") as f:
        _loaded = json.load(f)
    for key, value in _loaded.items():
        if key in DEFAULTS:
            _config[key] = value

BOT_TOKEN = _config["bot_token"]
TIMEZONE = _config["timezone"]
METHOD = int(_config["method"])
MORNING_HOUR = int(_config["morning_hour"])
MORNING_MINUTE = int(_config["morning_minute"])
DATABASE_PATH = _config["database_path"]

if not BOT_TOKEN:
    raise SystemExit(
        "توکن ربات تنظیم نشده است. اول config.example.json را به config.json کپی کنید "
        "و توکن واقعی را از @BotFather بگذارید."
    )
