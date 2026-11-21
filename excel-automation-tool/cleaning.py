"""پاک‌سازی داده‌های اکسل.

کارهایی که این ماژول انجام می‌دهد:
- حذف فاصله‌های اضافی از ابتدا و انتهای متن‌ها
- حذف ردیف‌های کاملاً خالی
- حذف ردیف‌های دقیقاً تکراری
- تبدیل ارقام فارسی و عربی به ارقام انگلیسی در ستون‌های عددی
- استانداردسازی ستون تاریخ به قالب YYYY-MM-DD
"""

from __future__ import annotations

import math

import pandas as pd

PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
ARABIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"
ENGLISH_DIGITS = "0123456789"

_DIGIT_TABLE = str.maketrans(
    PERSIAN_DIGITS + ARABIC_DIGITS,
    ENGLISH_DIGITS + ENGLISH_DIGITS,
)

# نام ستون‌هایی که ذاتاً عددی هستند (فارسی و انگلیسی).
NUMERIC_COLUMN_NAMES = {
    "quantity",
    "qty",
    "count",
    "price",
    "unit_price",
    "unit price",
    "amount",
    "total",
    "تعداد",
    "قیمت",
    "قیمت واحد",
    "قیمت واحد (تومان)",
    "قیمت واحد تومان",
    "مبلغ",
    "مبلغ (تومان)",
    "جمع",
}

# نام ستون‌هایی که تاریخ هستند (فارسی و انگلیسی).
DATE_COLUMN_NAMES = {
    "date",
    "تاریخ",
    "تاريخ",
    "تاریخ فروش",
    "تاریخ ثبت",
}

_BLANK_STRINGS = {"", "nan", "none", "nat", "null"}


def normalize_header(name) -> str:
    """سربرگ ستون را یکدست می‌کند: حذف فاصله اضافی و یکسان‌سازی ی/ک عربی."""
    text = str(name).strip()
    text = text.replace("ي", "ی").replace("ك", "ک")
    return " ".join(text.split())


def normalize_digits(value):
    """ارقام فارسی و عربی داخل یک رشته را به ارقام انگلیسی تبدیل می‌کند."""
    if isinstance(value, str):
        return value.translate(_DIGIT_TABLE)
    return value


def is_blank(value) -> bool:
    """آیا سلول خالی است؟ (None ،NaN یا رشته‌های خالی/«nan» و مانند آن)."""
    if value is None:
        return True
    if isinstance(value, float) and (math.isnan(value) or pd.isna(value)):
        return True
    if isinstance(value, str):
        return value.strip().lower() in _BLANK_STRINGS
    return False


def to_number(value):
    """یک مقدار را به عدد تبدیل می‌کند؛ در صورت ناممکن بودن None برمی‌گرداند.

    ارقام فارسی/عربی، جداکننده هزارگان ("," ،"٬" ،"،") و پسوند «تومان»
    را تحمل می‌کند. عددهای صحیح به صورت int برگردانده می‌شوند.
    """
    if value is None or is_blank(value):
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return None
        return int(value) if float(value).is_integer() else value

    text = normalize_digits(str(value)).strip()
    text = (
        text.replace(",", "")
        .replace("٬", "")
        .replace("،", "")
        .replace(" ", "")
        .replace("\u00a0", "")
        .replace("تومان", "")
        .strip()
    )
    if text == "" or text.lower() in _BLANK_STRINGS:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return int(number) if number.is_integer() else number


def _looks_numeric(series: pd.Series, name: str) -> bool:
    """آیا این ستون عددی است؟

    اگر نام ستون در فهرست ستون‌های عددی باشد، یک مقدار عددی کافی است؛
    در غیر این صورت حداقل نیمی از مقدارهای غیرخالی باید عدد باشند.
    """
    values = [v for v in series if not is_blank(v)]
    if not values:
        return False
    parsed = sum(1 for v in values if to_number(v) is not None)
    if parsed == 0:
        return False
    if normalize_header(name).lower() in NUMERIC_COLUMN_NAMES:
        return True
    return parsed / len(values) >= 0.5


def _is_date_column(name: str) -> bool:
    key = normalize_header(name).lower()
    return key in DATE_COLUMN_NAMES or "تاریخ" in key or "date" in key


def _standardize_one_date(value):
    """یک مقدار تاریخ را به قالب YYYY-MM-DD تبدیل می‌کند.

    اگر مقدار قابل تشخیص به عنوان تاریخ نباشد، همان متن (با ارقام
    انگلیسی) بدون تغییر برگردانده می‌شود تا داده‌ای از دست نرود.
    """
    if is_blank(value):
        return None
    text = normalize_digits(str(value)).strip()
    text = text.replace(".", "-").replace("/", "-")
    try:
        parsed = pd.to_datetime(text, errors="coerce", format="mixed")
    except TypeError:  # نسخه‌های قدیمی‌تر pandas پارامتر format را ندارند
        parsed = pd.to_datetime(text, errors="coerce")
    if pd.isna(parsed):
        return text
    return parsed.strftime("%Y-%m-%d")


def clean_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """یک دیتافریم را پاک‌سازی می‌کند و آمار پاک‌سازی را برمی‌گرداند.

    آمار برگشتی شامل این کلیدهاست:
    rows_before ،empty_removed ،duplicates_removed ،rows_after
    """
    df = df.copy()
    df.columns = [normalize_header(col) for col in df.columns]
    rows_before = len(df)

    # ۱) حذف فاصله‌های اضافی از متن‌ها
    for col in df.columns:
        df[col] = df[col].map(
            lambda v: v.strip() if isinstance(v, str) else v
        )

    # ۲) تبدیل سلول‌های خالی به None و حذف ردیف‌های کاملاً خالی
    df = df.apply(lambda col: col.map(lambda v: None if is_blank(v) else v))
    empty_mask = df.isna().all(axis=1)
    empty_removed = int(empty_mask.sum())
    df = df.loc[~empty_mask].reset_index(drop=True)

    # ۳) تبدیل ارقام فارسی/عربی به انگلیسی و عددی‌کردن ستون‌های عددی
    for col in df.columns:
        if _looks_numeric(df[col], col):

            def _convert(value):
                if value is None:
                    return None
                number = to_number(value)
                # اگر مقدار عدد نبود، متن اصلی حفظ می‌شود تا داده از دست نرود.
                return number if number is not None else value

            df[col] = df[col].map(_convert)

    # ۴) استانداردسازی ستون(های) تاریخ
    for col in df.columns:
        if _is_date_column(col):
            df[col] = df[col].map(_standardize_one_date)

    # ۵) حذف ردیف‌های دقیقاً تکراری
    before_dedup = len(df)
    df = df.drop_duplicates(ignore_index=True)
    duplicates_removed = before_dedup - len(df)

    stats = {
        "rows_before": rows_before,
        "empty_removed": empty_removed,
        "duplicates_removed": duplicates_removed,
        "rows_after": len(df),
    }
    return df, stats
