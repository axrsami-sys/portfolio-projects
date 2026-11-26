"""ابزار تمیزکردن داده‌های CSV — فقط با کتابخانه استاندارد پایتون.

کارهایی که انجام می‌دهد:
  • تبدیل ارقام فارسی/عربی به انگلیسی (برای ستون‌های عددی و موبایل)
  • یکسان‌سازی حروف عربی «ي/ك» به «ی/ک» و حذف نیم‌فاصله‌های اضافه
  • حذف فاصله‌های اضافی اول/آخر و چند فاصله پشت سر هم
  • یکسان‌سازی جداکننده تاریخ (۱۴۰۳/۰۵/۱۲ یا 1403-5-12 ← 1403/05/12)
  • حذف ردیف‌های کاملاً خالی و حذف ردیف‌های تکراری (اختیاری)
  • پر کردن یا حذف سلول‌های خالی (اختیاری)
  • استانداردسازی شماره موبایل ایرانی (۰۹۱۲...، +98912... ← 0912...)

مثال:
  python cleaner.py data.csv -o cleaned.csv --dedupe --fill-missing "نامشخص"
  python cleaner.py data.csv --dry-run        # فقط گزارش، بدون خروجی
"""
import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path

FA_AR_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "0123456789" * 2)
AR_TO_FA = str.maketrans("يك", "یک")

DATE_RE = re.compile(r"^(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})$")
PHONE_RE = re.compile(r"^(\+?98|0)?9\d{9}$")


def normalize_digits(text: str) -> str:
    return text.translate(FA_AR_DIGITS)


def normalize_text(text: str) -> str:
    """تمیزکردن متن: حروف عربی، نیم‌فاصله، فاصله‌های اضافه."""
    text = text.translate(AR_TO_FA)
    text = text.replace("\u200c", " ")  # نیم‌فاصله ← فاصله (برای مقایسه یکسان)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def normalize_date(text: str) -> str:
    m = DATE_RE.match(text.strip())
    if not m:
        return text
    year, month, day = (int(x) for x in m.groups())
    if 1300 <= year <= 1500 and 1 <= month <= 12 and 1 <= day <= 31:
        return f"{year:04d}/{month:02d}/{day:02d}"
    return text


def normalize_phone(text: str) -> str:
    digits = normalize_digits(text.strip()).replace(" ", "").replace("-", "")
    if PHONE_RE.match(digits):
        if digits.startswith("+98"):
            return "0" + digits[3:]
        if digits.startswith("98"):
            return "0" + digits[2:]
        return digits
    return text


def looks_numeric(value: str) -> bool:
    return bool(re.fullmatch(r"[0-9۰-۹٠-٩]+([.,/][0-9۰-۹٠-٩]+)?", value.strip()))


def clean_cell(value, *, digits: bool) -> str:
    if value is None:
        return ""
    text = str(value)
    if digits and looks_numeric(text):
        text = normalize_digits(text)
    text = normalize_text(text)
    text = normalize_date(text)
    return text


def detect_delimiter(sample: str) -> str:
    try:
        return csv.Sniffer().sniff(sample, delimiters=[",", ";", "\t", "|"]).delimiter
    except csv.Error:
        return ","


def clean_csv(input_path: Path, output_path: Path | None, *,
              dedupe: bool, drop_empty_rows: bool,
              fill_missing: str | None, normalize_digit_cols: bool,
              dry_run: bool) -> dict:
    text = input_path.read_text(encoding="utf-8-sig")
    delimiter = detect_delimiter(text[:4096])
    rows = list(csv.reader(text.splitlines(), delimiter=delimiter))
    if not rows:
        return {"error": "فایل خالی است."}

    header = [normalize_text(h) for h in rows[0]]
    data = rows[1:]

    stats = Counter(
        rows_in=len(data),
        empty_rows_removed=0,
        duplicates_removed=0,
        empty_cells_filled=0,
        phones_fixed=0,
        dates_fixed=0,
    )

    cleaned = []
    seen = set()
    for row in data:
        row = [clean_cell(c, digits=normalize_digit_cols) for c in row]
        # تکمیل ردیف کوتاه با سلول خالی
        row += [""] * (len(header) - len(row))
        row = row[:len(header)]

        if drop_empty_rows and all(not c for c in row):
            stats["empty_rows_removed"] += 1
            continue

        # استانداردسازی موبایل در ستون‌هایی که نامشان موبایل/تلفن/شماره است
        for i, col in enumerate(header):
            if any(k in col for k in ("موبایل", "تلفن", "شماره", "phone", "mobile")):
                fixed = normalize_phone(row[i])
                if fixed != row[i]:
                    stats["phones_fixed"] += 1
                    row[i] = fixed
            if any(k in col for k in ("تاریخ", "date")):
                fixed = normalize_date(row[i])
                if fixed != row[i]:
                    stats["dates_fixed"] += 1
                    row[i] = fixed

        if fill_missing is not None:
            for i, c in enumerate(row):
                if not c:
                    row[i] = fill_missing
                    stats["empty_cells_filled"] += 1

        key = tuple(row)
        if dedupe:
            if key in seen:
                stats["duplicates_removed"] += 1
                continue
            seen.add(key)
        cleaned.append(row)

    stats["rows_out"] = len(cleaned)
    if not dry_run and output_path is not None:
        with output_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, delimiter=",")
            writer.writerow(header)
            writer.writerows(cleaned)
    return dict(stats)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="تمیزکردن فایل CSV: ارقام فارسی، فاصله‌ها، تاریخ، موبایل، ردیف تکراری."
    )
    parser.add_argument("input", type=Path, help="فایل CSV ورودی")
    parser.add_argument("-o", "--output", type=Path, help="فایل CSV خروجی (پیش‌فرض: input_cleaned.csv)")
    parser.add_argument("--dedupe", action="store_true", help="حذف ردیف‌های تکراری")
    parser.add_argument("--drop-empty-rows", action="store_true", help="حذف ردیف‌های کاملاً خالی")
    parser.add_argument("--fill-missing", metavar="VALUE", help="پر کردن سلول‌های خالی با این مقدار")
    parser.add_argument("--no-digit-normalize", action="store_true",
                        help="ارقام فارسی را به انگلیسی تبدیل نکن")
    parser.add_argument("--dry-run", action="store_true", help="فقط گزارش بده، فایل ننویس")
    args = parser.parse_args(argv)

    if not args.input.exists():
        print(f"خطا: فایل {args.input} پیدا نشد.", file=sys.stderr)
        return 1

    output = args.output
    if output is None and not args.dry_run:
        output = args.input.with_name(args.input.stem + "_cleaned.csv")

    stats = clean_csv(
        args.input, output,
        dedupe=args.dedupe,
        drop_empty_rows=args.drop_empty_rows,
        fill_missing=args.fill_missing,
        normalize_digit_cols=not args.no_digit_normalize,
        dry_run=args.dry_run,
    )
    if "error" in stats:
        print(f"خطا: {stats['error']}", file=sys.stderr)
        return 1

    print("📊 گزارش تمیزکردن:")
    print(f"  ردیف ورودی: {stats['rows_in']}")
    print(f"  ردیف خروجی: {stats['rows_out']}")
    print(f"  ردیف خالی حذف‌شده: {stats['empty_rows_removed']}")
    print(f"  ردیف تکراری حذف‌شده: {stats['duplicates_removed']}")
    print(f"  سلول خالی پرشده: {stats['empty_cells_filled']}")
    print(f"  شماره موبایل اصلاح‌شده: {stats['phones_fixed']}")
    print(f"  تاریخ اصلاح‌شده: {stats['dates_fixed']}")
    if not args.dry_run:
        print(f"✅ خروجی ذخیره شد: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
