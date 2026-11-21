# -*- coding: utf-8 -*-
"""بارگذاری تنظیمات ربات از فایل config.json.

توکن ربات و شناسهٔ ادمین فقط از فایل config.json خوانده می‌شوند.
این فایل در گیت ثبت نمی‌شود (.gitignore) و کاربر باید آن را از روی
فایل config.example.json بسازد.
"""

import json
import os
import sys

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


class ConfigError(Exception):
    """خطای مربوط به تنظیمات."""


def load_config(path: str = CONFIG_PATH) -> dict:
    """فایل config.json را می‌خواند و مقادیر لازم را اعتبارسنجی می‌کند."""
    if not os.path.exists(path):
        raise ConfigError(
            "فایل config.json پیدا نشد!\n"
            "یک کپی از config.example.json با نام config.json بسازید و "
            "توکن ربات و شناسهٔ عددی ادمین را در آن وارد کنید."
        )

    with open(path, "r", encoding="utf-8") as f:
        try:
            config = json.load(f)
        except json.JSONDecodeError as exc:
            raise ConfigError(f"فایل config.json معتبر نیست: {exc}") from exc

    token = str(config.get("bot_token", "")).strip()
    if not token or token == "PUT_YOUR_BOT_TOKEN_HERE":
        raise ConfigError(
            "توکن ربات در config.json وارد نشده است.\n"
            "از BotFather توکن بگیرید و آن را در config.json قرار دهید."
        )

    admin_id = config.get("admin_id")
    if not isinstance(admin_id, int) or admin_id <= 0:
        raise ConfigError(
            "شناسهٔ عددی ادمین (admin_id) در config.json معتبر نیست.\n"
            "شناسهٔ عددی تلگرام ادمین را (مثلاً با ربات @userinfobot) بگیرید."
        )

    config["bot_token"] = token
    config["admin_id"] = admin_id
    config.setdefault("database_path", "tickets.db")
    return config


if __name__ == "__main__":
    try:
        cfg = load_config()
    except ConfigError as err:
        print(err, file=sys.stderr)
        sys.exit(1)
    print("تنظیمات معتبر است.")
    print(f"admin_id: {cfg['admin_id']}")
    print(f"database: {cfg['database_path']}")
