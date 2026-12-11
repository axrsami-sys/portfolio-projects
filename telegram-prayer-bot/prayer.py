"""دریافت اوقات شرعی از Aladhan API (رایگان، بدون نیاز به کلید) و قالب‌بندی فارسی.

منبع: https://aladhan.com/prayer-times-api — متد ۷ (دانشگاه علوم اسلامی کراچی)
روش محاسبه از طریق config.json قابل تغییر است.
"""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import aiohttp

API_URL = "https://api.aladhan.com/v1/timingsByCity"

# نام نمایشی فارسی -> (نام انگلیسی شهر برای API، کشور)
CITIES = {
    "تهران": ("Tehran", "Iran"),
    "مشهد": ("Mashhad", "Iran"),
    "اصفهان": ("Isfahan", "Iran"),
    "شیراز": ("Shiraz", "Iran"),
    "تبریز": ("Tabriz", "Iran"),
    "قم": ("Qom", "Iran"),
    "کرج": ("Karaj", "Iran"),
    "اهواز": ("Ahvaz", "Iran"),
    "کرمان": ("Kerman", "Iran"),
    "یزد": ("Yazd", "Iran"),
    "رشت": ("Rasht", "Iran"),
    "بندرعباس": ("Bandar Abbas", "Iran"),
    "ارومیه": ("Urmia", "Iran"),
    "زاهدان": ("Zahedan", "Iran"),
    "همدان": ("Hamadan", "Iran"),
    "اردبیل": ("Ardabil", "Iran"),
}

# ترتیب نمایش نمازها: (کلید API، نام فارسی، ایموجی)
PRAYER_ORDER = [
    ("Imsak", "امساک", "🌙"),
    ("Fajr", "اذان صبح", "🌅"),
    ("Sunrise", "طلوع آفتاب", "☀️"),
    ("Dhuhr", "اذان ظهر", "🕌"),
    ("Asr", "اذان عصر", "🌤️"),
    ("Sunset", "غروب آفتاب", "🌇"),
    ("Maghrib", "اذان مغرب", "🌆"),
    ("Isha", "اذان عشا", "🌃"),
    ("Midnight", "نیمه‌شب شرعی", "🌌"),
]

FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def fa_digits(text):
    """تبدیل ارقام انگلیسی به فارسی."""
    return str(text).translate(FA_DIGITS)


def _clean_time(value):
    """حذف پسوند منطقه زمانی مثل '05:12 (+03:30)'."""
    return value.split(" ")[0].strip()


async def fetch_timings(city_en, country, method, day=None):
    """اوقات شرعی یک روز را از API می‌گیرد؛ day=None یعنی امروز.

    برمی‌گرداند: dict با کلیدهای Fajr و... و مقدار 'HH:MM'، یا None در صورت خطا.
    """
    params = {"city": city_en, "country": country, "method": method}
    if day is not None:
        params["date"] = day.strftime("%d-%m-%Y")
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
            async with session.get(API_URL, params=params) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json()
    except (aiohttp.ClientError, TimeoutError, OSError):
        return None
    if data.get("code") != 200:
        return None
    timings = data["data"]["timings"]
    return {key: _clean_time(value) for key, value in timings.items()}


def parse_hhmm(value):
    """'05:12' -> time(5, 12)."""
    hour, minute = value.split(":")
    return time(int(hour), int(minute))


def format_timings_message(city_fa, timings, day, tz):
    """متن پیام اوقات شرعی یک روز."""
    lines = [
        f"🕌 <b>اوقات شرعی {city_fa}</b>",
        f"📅 {fa_digits(day.strftime('%Y/%m/%d'))}",
        "",
    ]
    for key, label, emoji in PRAYER_ORDER:
        if key in timings:
            lines.append(f"{emoji} {label}: <b>{fa_digits(timings[key])}</b>")
    return "\n".join(lines)


def next_prayer(timings, now):
    """نزدیک‌ترین نماز آینده نسبت به now (datetime آگاه از منطقه زمانی).

    برمی‌گرداند: (label, time_obj, timedelta باقی‌مانده) یا None اگر همه گذشته باشند.
    """
    upcoming = []
    for key, label, _emoji in PRAYER_ORDER:
        if key in ("Sunrise", "Sunset", "Midnight"):
            continue
        prayer_time = parse_hhmm(timings[key])
        prayer_dt = datetime.combine(now.date(), prayer_time, tzinfo=now.tzinfo)
        if prayer_dt > now:
            upcoming.append((label, prayer_time, prayer_dt - now))
    if not upcoming:
        return None
    upcoming.sort(key=lambda item: item[2])
    return upcoming[0]


def format_next_message(city_fa, timings, now):
    """متن «نماز بعدی» با زمان باقی‌مانده."""
    result = next_prayer(timings, now)
    if result is None:
        return (
            f"🌙 نمازهای امروز {city_fa} تمام شده است.\n"
            "با /tomorrow اوقات فردا را ببینید."
        )
    label, prayer_time, remaining = result
    total_minutes = int(remaining.total_seconds() // 60)
    hours, minutes = divmod(total_minutes, 60)
    if hours > 0:
        left = f"{fa_digits(hours)} ساعت و {fa_digits(minutes)} دقیقه"
    else:
        left = f"{fa_digits(minutes)} دقیقه"
    return (
        f"🕌 نماز بعدی در {city_fa}: <b>{label}</b> ساعت "
        f"<b>{fa_digits(prayer_time.strftime('%H:%M'))}</b>\n"
        f"⏳ زمان باقی‌مانده: <b>{left}</b>"
    )


def tehran_now(timezone_name):
    """زمان فعلی در منطقه زمانی ربات."""
    return datetime.now(ZoneInfo(timezone_name))


def tomorrow_date(timezone_name):
    """تاریخ فردا در منطقه زمانی ربات."""
    return tehran_now(timezone_name).date() + timedelta(days=1)
