"""تنظیمات ربات رزرو نوبت — مقادیر از config.json خوانده می‌شوند."""
import json
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

DEFAULTS = {
    "bot_token": "",
    "admin_id": 0,
    "business_name": "کسب‌وکار من",
    "working_hours": {"start": "09:00", "end": "20:00"},
    "slot_minutes": 60,
    "book_days_ahead": 7,
}


def load_config() -> dict:
    """Load config.json (یا مقادیر پیش‌فرض اگر فایل نباشد)."""
    cfg = dict(DEFAULTS)
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    return cfg


def load_services() -> list:
    """لیست خدمات از services.json خوانده می‌شود."""
    path = os.path.join(BASE_DIR, "services.json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)
