#!/usr/bin/env python3
"""اعتبارسنجی کارت بانکی، شماره شبا و کد ملی ایران — فقط استاندارد پایتون.

دستورها:
    python bankcard.py card 6037991123456789   # اعتبارسنجی شماره کارت + تشخیص بانک
    python bankcard.py sheba IR820150000001234567890123
    python bankcard.py national 0012345679     # اعتبارسنجی کد ملی
    python bankcard.py card --batch cards.txt  # بررسی دسته‌ای (یک شماره در هر خط)

ارقام فارسی و عربی هم پذیرفته می‌شوند؛ فاصله و خط تیره نادیده گرفته می‌شود.
"""

import argparse
import sys

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

# پیش‌شماره (BIN) بانک‌های ایران — ۶ رقم اول کارت
BANKS = {
    "603799": "بانک ملت",
    "610433": "بانک ملی ایران",
    "627648": "بانک تجارت",
    "621986": "بانک سامان",
    "627353": "بانک رفاه کارگران",
    "589210": "بانک سپه",
    "603770": "بانک کشاورزی",
    "628023": "بانک مسکن",
    "622106": "بانک پارسیان",
    "502229": "بانک پاسارگاد",
    "627412": "بانک اقتصاد نوین",
    "639346": "بانک سینا",
    "603769": "بانک صادرات ایران",
    "627961": "بانک صنعت و معدن",
    "505785": "بانک ایران زمین",
    "636214": "بانک آینده",
    "502908": "بانک توسعه تعاون",
    "505426": "بانک گردشگری",
    "606373": "بانک قرض‌الحسنه مهر ایران",
    "628157": "بانک توسعه صادرات ایران",
    "504706": "بانک شهر",
    "505759": "بانک دی",
    "585983": "بانک تجارت (کارت قدیمی)",
    "589463": "بانک رفاه کارگران (کارت قدیمی)",
    "627488": "بانک کارآفرین",
    "639370": "بانک مسکن (کارت قدیمی)",
    "505808": "بانک توسعه صادرات (کارت قدیمی)",
}


def normalize(raw: str) -> str:
    """ارقام فارسی/عربی را انگلیسی و فاصله و خط تیره را حذف می‌کند."""
    text = raw.strip().translate(FA_DIGITS).translate(AR_DIGITS)
    return text.replace(" ", "").replace("-", "").replace("_", "")


def luhn_valid(number: str) -> bool:
    """الگوریتم لون: رقم کنترل شماره کارت را بررسی می‌کند."""
    total = 0
    for i, ch in enumerate(reversed(number)):
        digit = int(ch)
        if i % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def check_card(raw: str) -> dict:
    """شماره کارت ۱۶ رقمی را بررسی و بانک صادرکننده را تشخیص می‌دهد."""
    number = normalize(raw)
    result = {"number": number, "valid": False, "bank": None, "error": None}
    if not number.isdigit():
        result["error"] = "شماره کارت فقط باید رقم داشته باشد."
        return result
    if len(number) != 16:
        result["error"] = f"شماره کارت باید ۱۶ رقم باشد؛ {len(number)} رقم وارد شد."
        return result
    result["bank"] = BANKS.get(number[:6], "بانک ناشناخته (پیش‌شماره ثبت نشده)")
    if not luhn_valid(number):
        result["error"] = "رقم کنترل (لون) درست نیست؛ شماره کارت معتبر نیست."
        return result
    result["valid"] = True
    return result


def check_sheba(raw: str) -> dict:
    """شماره شبا (IR + ۲۴ رقم) را با الگوریتم mod-97 بررسی می‌کند."""
    sheba = normalize(raw).upper()
    result = {"sheba": sheba, "valid": False, "error": None}
    if not sheba.startswith("IR"):
        result["error"] = "شماره شبا باید با IR شروع شود."
        return result
    if len(sheba) != 26 or not sheba[2:].isdigit():
        result["error"] = "شماره شبا باید IR و ۲۴ رقم باشد."
        return result
    # حروف را به عدد تبدیل می‌کنیم (A=10 ... Z=35) و ۴ کاراکتر اول را به انتها می‌بریم
    rearranged = sheba[4:] + sheba[:4]
    numeric = "".join(
        str(ord(ch) - 55) if ch.isalpha() else ch for ch in rearranged
    )
    if int(numeric) % 97 != 1:
        result["error"] = "باقی‌مانده mod-97 برابر ۱ نیست؛ شبا معتبر نیست."
        return result
    result["valid"] = True
    return result


def check_national(raw: str) -> dict:
    """کد ملی ۱۰ رقمی را با رقم کنترل بررسی می‌کند."""
    code = normalize(raw)
    result = {"code": code, "valid": False, "error": None}
    if not code.isdigit() or len(code) != 10:
        result["error"] = "کد ملی باید ۱۰ رقم باشد."
        return result
    if len(set(code)) == 1:
        result["error"] = "کد ملی نمی‌تواند همه ارقامش یکسان باشد."
        return result
    checksum = sum(int(code[i]) * (10 - i) for i in range(9)) % 11
    check_digit = int(code[9])
    expected = checksum if checksum < 2 else 11 - checksum
    if check_digit != expected:
        result["error"] = "رقم کنترل کد ملی درست نیست."
        return result
    result["valid"] = True
    return result


def print_result(label: str, result: dict) -> bool:
    status = "✅ معتبر" if result["valid"] else "❌ نامعتبر"
    print(f"{label}: {status}")
    if result.get("bank"):
        print(f"   بانک: {result['bank']}")
    if result.get("error"):
        print(f"   دلیل: {result['error']}")
    return result["valid"]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="اعتبارسنجی کارت بانکی، شبا و کد ملی ایران"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_card = sub.add_parser("card", help="اعتبارسنجی شماره کارت ۱۶ رقمی")
    p_card.add_argument("number", nargs="?", help="شماره کارت")
    p_card.add_argument("--batch", help="فایل متنی؛ یک شماره کارت در هر خط")

    p_sheba = sub.add_parser("sheba", help="اعتبارسنجی شماره شبا")
    p_sheba.add_argument("number", help="شماره شبا (با IR)")

    p_nat = sub.add_parser("national", help="اعتبارسنجی کد ملی")
    p_nat.add_argument("code", help="کد ملی ۱۰ رقمی")

    args = parser.parse_args(argv)

    if args.command == "card":
        if args.batch:
            ok = bad = 0
            try:
                with open(args.batch, encoding="utf-8") as f:
                    lines = [line.strip() for line in f if line.strip()]
            except OSError as exc:
                print(f"خطا در خواندن فایل: {exc}", file=sys.stderr)
                return 1
            for line in lines:
                if print_result(f"کارت {normalize(line)}", check_card(line)):
                    ok += 1
                else:
                    bad += 1
            print(f"\nجمع‌بندی: {ok} معتبر، {bad} نامعتبر از {len(lines)} کارت.")
            return 0 if bad == 0 else 1
        if not args.number:
            parser.error("شماره کارت را بدهید یا از --batch استفاده کنید.")
        return 0 if print_result("کارت", check_card(args.number)) else 1

    if args.command == "sheba":
        return 0 if print_result("شبا", check_sheba(args.number)) else 1

    if args.command == "national":
        return 0 if print_result("کد ملی", check_national(args.code)) else 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
