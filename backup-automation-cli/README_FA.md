# ابزار بکاپ‌گیری خودکار

ابزار خط فرمان برای بکاپ‌گیری منظم از پوشه‌های مهم؛ فقط با کتابخانه استاندارد پایتون، بدون هیچ وابستگی خارجی.

## چه کار می‌کند؟

- از یک یا چند پوشه (یا فایل)، یک آرشیو ZIP با مهر زمانی می‌سازد.
- فایل‌های موقت، کش، `.git`، `node_modules` و فایل‌های `__pycache__` را به‌صورت خودکار رد می‌کند.
- سیاست نگهداری: فقط N بکاپ آخر را نگه می‌دارد و بکاپ‌های قدیمی‌تر را حذف می‌کند.
- حالت `--dry-run` قبل از اجرای واقعی نشان می‌دهد چه فایل‌هایی بکاپ گرفته می‌شوند.
- با `--list` بکاپ‌های موجود را با حجم و تاریخ فهرست می‌کند.

## اجرا

نیازی به نصب هیچ کتابخانه‌ای نیست؛ فقط پایتون ۳.۸ یا جدیدتر.

```bash
# بکاپ ساده
python backup.py --source ~/Documents --source ~/Pictures --dest ~/Backups --keep 7

# پیش‌نمایش بدون نوشتن فایل
python backup.py --source ~/Documents --dest ~/Backups --dry-run

# فهرست بکاپ‌ها
python backup.py --list --dest ~/Backups

# خواندن تنظیمات از فایل
cp config.example.json config.json
# سپس config.json را ویرایش کنید
python backup.py --config config.json
```

## تنظیمات (config.json)

```json
{
  "sources": ["~/Documents", "~/Pictures"],
  "dest": "~/Backups",
  "keep": 7,
  "exclude": ["*.mp4", "*.mkv"]
}
```

## خودکارسازی

برای بکاپ روزانه، در لینوکس یک کرون‌جاب بسازید:

```bash
crontab -e
# هر روز ساعت ۲۳:۰۰
0 23 * * * python3 /path/to/backup.py --config /path/to/config.json
```

در ویندوز از Task Scheduler با همین دستور استفاده کنید.
