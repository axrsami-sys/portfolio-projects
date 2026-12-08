"""ابزار خط فرمان پردازش متن فارسی (فقط کتابخانه استاندارد پایتون).

دستورها:
    normalize   یکسان‌سازی متن فارسی (حروف عربی به فارسی، نیم‌فاصله، علائم)
    digits      تبدیل ارقام فارسی/انگلیسی/عربی به یکدیگر
    stats       آمار متن: کلمه، حرف، جمله و پاراگراف
    fix         ترکیب normalize + تبدیل ارقام به فارسی (پرکاربردترین حالت)

ورودی از فایل یا stdin، خروجی به stdout یا با --in-place روی همان فایل.

مثال‌ها:
    python persian_text.py fix sample.txt
    python persian_text.py normalize --in-place متن.txt
    echo "سلام دنيا" | python persian_text.py normalize
    python persian_text.py digits fa2en فایل.txt
    python persian_text.py stats مقاله.txt
"""

import argparse
import re
import sys

# ---------------------------------------------------------------- ثابت‌ها
ARABIC_TO_PERSIAN = str.maketrans({
    "ي": "ی", "ك": "ک", "ة": "ه", "ؤ": "و",
    "إ": "ا", "أ": "ا", "ٱ": "ا", "ۀ": "ه",
})

# علائم اعراب و کشیدگی (تطویل) که در متن معمولی حذف می‌شوند
DIACRITICS = re.compile(r"[\u064b-\u0652\u0640\u0670]")

FA_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
EN_DIGITS = "0123456789"
AR_DIGITS = "٠١٢٣٤٥٦٧٨٩"

ZWNJ = "\u200c"  # نیم‌فاصله


# ---------------------------------------------------------------- توابع اصلی
def to_persian_letters(text: str) -> str:
    """حروف عربی (ي ك ة ؤ ...) را به معادل فارسی تبدیل می‌کند."""
    return text.translate(ARABIC_TO_PERSIAN)


def remove_diacritics(text: str) -> str:
    """اعراب و کشیدگی را حذف می‌کند."""
    return DIACRITICS.sub("", text)


def fix_half_space(text: str) -> str:
    """نیم‌فاصله را در موارد رایج اصلاح می‌کند.

    - «می شود» -> «می‌شود»، «نمی کنم» -> «نمی‌کنم»
    - «کتاب ها» -> «کتاب‌ها»، «خانه های» -> «خانه‌های»
    - نیم‌فاصله‌های اضافه و فاصله‌های دوتایی را تمیز می‌کند.
    """
    # نیم‌فاصله اشتباه (بعد از فاصله) را برمی‌داریم تا الگوها یکدست شوند
    text = text.replace(" " + ZWNJ, " ").replace(ZWNJ + " ", " ")
    # می / نمی + فعل
    text = re.sub(r"\b(می|نمی)\s+(\S)", rf"\1{ZWNJ}\2", text)
    # اسم + ها / های / هایی
    text = re.sub(r"(\S)\s+(ها|های|هایی)\b", rf"\1{ZWNJ}\2", text)
    # «این» و «آن» + «ها»: این ها -> این‌ها (با قانون بالا پوشش داده می‌شود)
    return text


def fix_punctuation_spacing(text: str) -> str:
    """فاصله قبل از علائم نگارشی را حذف و بعد از آن یک فاصله می‌گذارد."""
    text = re.sub(r"\s+([،؛؟!.؟»])", r"\1", text)
    text = re.sub(r"([،؛؟!])(\S)", r"\1 \2", text)
    # فاصله قبل از پرانتز بسته و بعد از پرانتز باز
    text = re.sub(r"\s+([)\]])", r"\1", text)
    text = re.sub(r"([(\[])\s+", r"\1", text)
    # چند فاصله پیاپی -> یک فاصله
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text


def normalize(text: str) -> str:
    """یکسان‌سازی کامل: حروف فارسی، اعراب، نیم‌فاصله و فاصله علائم."""
    text = to_persian_letters(text)
    text = remove_diacritics(text)
    text = fix_half_space(text)
    text = fix_punctuation_spacing(text)
    return text


def convert_digits(text: str, mode: str) -> str:
    """تبدیل ارقام بین فارسی، انگلیسی و عربی.

    mode: fa2en | en2fa | ar2fa | fa2ar
    """
    src, dst = mode[:2], mode[3:]
    tables = {"fa": FA_DIGITS, "en": EN_DIGITS, "ar": AR_DIGITS}
    if src not in tables or dst not in tables:
        raise ValueError(f"حالت نامعتبر: {mode}")
    return text.translate(str.maketrans(tables[src], tables[dst]))


def stats(text: str) -> dict:
    """آمار متن: تعداد کلمه، حرف، جمله و پاراگراف."""
    words = re.findall(r"\S+", text)
    letters = len(re.findall(r"[^\s]", text))
    sentences = [s for s in re.split(r"[.!؟\n]+", text) if s.strip()]
    paragraphs = [p for p in text.split("\n") if p.strip()]
    return {
        "words": len(words),
        "letters": letters,
        "sentences": len(sentences),
        "paragraphs": len(paragraphs),
    }


# ---------------------------------------------------------------- ورودی/خروجی
def read_input(path: str | None) -> str:
    if path:
        with open(path, encoding="utf-8") as f:
            return f.read()
    return sys.stdin.read()


def write_output(text: str, path: str | None, in_place: bool) -> None:
    if in_place and path:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        sys.stdout.write(text)


def _add_io_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("file", nargs="?", help="فایل ورودی (خالی = stdin)")
    parser.add_argument(
        "--in-place", action="store_true",
        help="نتیجه را روی همان فایل بنویس (فقط با فایل ورودی)",
    )


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="persian_text.py",
        description="ابزار خط فرمان پردازش متن فارسی",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_norm = sub.add_parser("normalize", help="یکسان‌سازی متن فارسی")
    _add_io_args(p_norm)

    p_digits = sub.add_parser("digits", help="تبدیل ارقام")
    p_digits.add_argument(
        "mode", choices=["fa2en", "en2fa", "ar2fa", "fa2ar"],
        help="جهت تبدیل ارقام",
    )
    _add_io_args(p_digits)

    p_stats = sub.add_parser("stats", help="آمار متن")
    _add_io_args(p_stats)

    p_fix = sub.add_parser(
        "fix", help="یکسان‌سازی + تبدیل ارقام به فارسی (پرکاربرد)")
    _add_io_args(p_fix)

    args = parser.parse_args(argv)

    if args.in_place and not args.file:
        parser.error("--in-place فقط با فایل ورودی کار می‌کند.")

    text = read_input(args.file)

    if args.command == "normalize":
        result = normalize(text)
    elif args.command == "digits":
        result = convert_digits(text, args.mode)
    elif args.command == "fix":
        result = convert_digits(normalize(text), "en2fa")
    elif args.command == "stats":
        s = stats(text)
        result = (
            f"کلمات: {s['words']}\n"
            f"حروف (بدون فاصله): {s['letters']}\n"
            f"جمله‌ها: {s['sentences']}\n"
            f"پاراگراف‌ها: {s['paragraphs']}\n"
        )
    else:  # pragma: no cover
        parser.error(f"دستور ناشناخته: {args.command}")

    write_output(result, args.file, args.in_place)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
