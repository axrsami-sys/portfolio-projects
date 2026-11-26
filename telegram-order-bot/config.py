"""خواندن تنظیمات ربات از config.json (ساخته‌شده از روی config.example.json)."""
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def load_config() -> dict:
    path = BASE_DIR / "config.json"
    if not path.exists():
        raise FileNotFoundError(
            "config.json پیدا نشد؛ اول از روی config.example.json بسازید و توکن ربات را بگذارید."
        )
    cfg = json.loads(path.read_text(encoding="utf-8"))
    if not cfg.get("bot_token") or cfg["bot_token"].startswith("PUT_"):
        raise ValueError("bot_token را در config.json وارد کنید.")
    return cfg
