#!/usr/bin/env python3
"""ساخت فایل‌های نمونه ورودی برای ابزار اتوماسیون اکسل.

اجرا:
    python make_samples.py

فایل‌های ساخته‌شده در پوشه samples/:
- sales-mehr-1405.xlsx: فروش مهر؛ ستون‌ها به ترتیب تاریخ، محصول، تعداد، قیمت
- sales-aban-1405.xlsx: فروش آبان؛ ترتیب ستون‌ها متفاوت است و یک ستون
  اضافه («توضیحات») دارد تا تطبیق ستون‌ها بر اساس نام سربرگ آزمایش شود
- sales.xlsx: فایل فروش تمیز برای ساخت فاکتور نمونه

هر دو فایل ماهانه عمداً داده کثیف دارند تا پاک‌سازی آزمایش شود:
فاصله اضافی، ارقام فارسی، ردیف خالی، ردیف تکراری و قالب‌های مختلف تاریخ.
"""

from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook

BASE_DIR = Path(__file__).resolve().parent
SAMPLES_DIR = BASE_DIR / "samples"


def _write_sheet(path: Path, headers: list[str], rows: list[list]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "فروش"
    ws.sheet_view.rightToLeft = True
    ws.append(headers)
    for row in rows:
        ws.append(row)
    for column in ws.columns:
        letter = column[0].column_letter
        max_length = max(len(str(c.value)) for c in column if c.value is not None)
        ws.column_dimensions[letter].width = min(32, max(14, max_length + 2))
    wb.save(path)
    print(f"ساخته شد: {path}")


def make_mehr() -> None:
    """فروش مهر: ۶ ردیف که بعد از پاک‌سازی ۴ ردیف می‌شود."""
    headers = ["تاریخ", "محصول", "تعداد", "قیمت واحد (تومان)"]
    rows = [
        ["2026-10-03", "قهوه اسپرسو", 2, 185000],
        ["2026/10/05", "چای سبز", "۳", 95000],  # رقم فارسی در تعداد
        ["2026.10.07", " قهوه ترک ", 1, "۲۱۰٬۰۰۰"],  # فاصله اضافی + رقم فارسی
        ["2026-10-03", "قهوه اسپرسو", 2, 185000],  # ردیف تکراری
        [None, None, None, None],  # ردیف خالی
        ["2026-10-09", "دمنوش بابونه", 4, 120000],
    ]
    _write_sheet(SAMPLES_DIR / "sales-mehr-1405.xlsx", headers, rows)


def make_aban() -> None:
    """فروش آبان: ۵ ردیف که بعد از پاک‌سازی ۳ ردیف می‌شود."""
    headers = ["محصول", "قیمت واحد (تومان)", "تعداد", "تاریخ", "توضیحات"]
    rows = [
        ["قهوه اسپرسو", 185000, 1, "2026-11-02", "فروش حضوری"],
        ["شکلات تلخ", 145000, 5, "2026/11/04", None],
        ["چای ماسالا", "۱۷۵۰۰۰", 2, "2026-11-06", "فروش آنلاین"],  # رقم فارسی
        [None, None, None, None, None],  # ردیف خالی
        ["شکلات تلخ", 145000, 5, "2026/11/04", None],  # ردیف تکراری
    ]
    _write_sheet(SAMPLES_DIR / "sales-aban-1405.xlsx", headers, rows)


def make_sales() -> None:
    """فایل فروش برای فاکتور نمونه.

    جمع اقلام: ۱٬۶۳۵٬۰۰۰ تومان
    مالیات ۱۰٪: ۱۶۳٬۵۰۰ تومان
    جمع کل: ۱٬۷۹۸٬۵۰۰ تومان
    """
    headers = ["محصول", "تعداد", "قیمت واحد (تومان)"]
    rows = [
        ["قهوه اسپرسو", 2, 185000],  # 370,000
        ["چای سبز", "۳", 95000],  # 285,000 — رقم فارسی در تعداد
        ["قهوه ترک", 1, "۲۱۰٬۰۰۰"],  # 210,000 — رقم فارسی در قیمت
        ["دمنوش بابونه", 4, 120000],  # 480,000
        ["شکلات تلخ", 2, 145000],  # 290,000
    ]
    _write_sheet(SAMPLES_DIR / "sales.xlsx", headers, rows)


def main() -> None:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    make_mehr()
    make_aban()
    make_sales()
    print("همه فایل‌های نمونه ساخته شدند.")


if __name__ == "__main__":
    main()
