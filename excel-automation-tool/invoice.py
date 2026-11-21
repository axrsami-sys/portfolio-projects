"""ساخت فاکتور فروش قالب‌بندی‌شده از روی یک فایل اکسل فروش.

ورودی باید سه ستون داشته باشد (با نام فارسی یا انگلیسی):
- محصول (product / محصول / کالا / نام محصول ...)
- تعداد (quantity / تعداد ...)
- قیمت واحد (unit_price / قیمت واحد / قیمت ...)

خروجی یک شیت فاکتور فارسی است با مبلغ هر ردیف، جمع اقلام،
مالیات بر ارزش افزوده با درصد قابل تنظیم و جمع کل.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment

from cleaning import is_blank, normalize_digits, normalize_header, to_number
from formatting import (
    THIN_BORDER,
    TITLE_FONT,
    TOTAL_FILL,
    TOTAL_FONT,
    setup_rtl_sheet,
    style_header_row,
)

PRODUCT_ALIASES = {
    "product",
    "item",
    "محصول",
    "کالا",
    "نام محصول",
    "نام کالا",
    "شرح کالا",
}

QUANTITY_ALIASES = {
    "quantity",
    "qty",
    "count",
    "تعداد",
}

PRICE_ALIASES = {
    "unit_price",
    "unit price",
    "unitprice",
    "price",
    "فی",
    "قیمت",
    "قیمت واحد",
    "قیمت واحد (تومان)",
    "قیمت واحد تومان",
}


def _find_column(columns, aliases: set[str]) -> str | None:
    for col in columns:
        if normalize_header(col).lower() in aliases:
            return col
    return None


def load_invoice_items(input_path: str | Path) -> tuple[list[dict], int]:
    """اقلام فروش را از فایل ورودی می‌خواند.

    برمی‌گرداند: (فهرست اقلام، تعداد ردیف‌های ردشده).
    ردیف کاملاً خالی نادیده گرفته می‌شود؛ ردیفی که محصول یا تعداد یا
    قیمت معتبر نداشته باشد، رد و شمرده می‌شود.
    """
    input_path = Path(input_path)
    if not input_path.is_file():
        raise FileNotFoundError(f"فایل ورودی پیدا نشد: {input_path}")
    df = pd.read_excel(input_path, dtype=str, keep_default_na=False)
    df.columns = [normalize_header(c) for c in df.columns]

    product_col = _find_column(df.columns, PRODUCT_ALIASES)
    quantity_col = _find_column(df.columns, QUANTITY_ALIASES)
    price_col = _find_column(df.columns, PRICE_ALIASES)
    missing = [
        label
        for label, col in (
            ("محصول", product_col),
            ("تعداد", quantity_col),
            ("قیمت واحد", price_col),
        )
        if col is None
    ]
    if missing:
        found = "، ".join(df.columns) if len(df.columns) else "هیچ"
        raise ValueError(
            f"ستون‌های لازم پیدا نشد: {'، '.join(missing)}. "
            f"ستون‌های موجود در فایل: {found}"
        )

    items: list[dict] = []
    skipped = 0
    for _, row in df.iterrows():
        if all(is_blank(v) for v in row):
            continue
        product = normalize_digits(str(row[product_col])).strip()
        quantity = to_number(row[quantity_col])
        unit_price = to_number(row[price_col])
        if is_blank(product) or quantity is None or unit_price is None:
            skipped += 1
            continue
        items.append(
            {
                "product": product,
                "quantity": quantity,
                "unit_price": unit_price,
                "line_total": quantity * unit_price,
            }
        )
    if not items:
        raise ValueError("هیچ ردیف فروش معتبری در فایل ورودی پیدا نشد.")
    return items, skipped


def build_invoice_workbook(
    output_path: str | Path,
    items: list[dict],
    tax_percent: float = 10.0,
    customer: str | None = None,
    invoice_date: str | None = None,
    invoice_number: str | None = None,
    title: str = "فاکتور فروش",
) -> dict:
    """شیت فاکتور را می‌سازد و در مسیر خروجی ذخیره می‌کند."""
    output_path = Path(output_path)
    subtotal = sum(item["line_total"] for item in items)
    tax_amount = int(round(subtotal * tax_percent / 100))
    total = subtotal + tax_amount

    wb = Workbook()
    ws = wb.active
    setup_rtl_sheet(ws, "فاکتور")

    ws.merge_cells("A1:E1")
    title_cell = ws["A1"]
    title_cell.value = title
    title_cell.font = TITLE_FONT
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 30

    info_row = 2
    info_lines = []
    if invoice_number:
        info_lines.append(f"شماره فاکتور: {invoice_number}")
    if invoice_date:
        info_lines.append(f"تاریخ: {invoice_date}")
    if customer:
        info_lines.append(f"مشتری: {customer}")
    for line in info_lines:
        ws.merge_cells(f"A{info_row}:E{info_row}")
        cell = ws.cell(row=info_row, column=1, value=line)
        cell.alignment = Alignment(horizontal="right", vertical="center")
        info_row += 1

    header_row = info_row + 1
    headers = ["ردیف", "محصول", "تعداد", "قیمت واحد (تومان)", "مبلغ (تومان)"]
    for col, header in enumerate(headers, start=1):
        ws.cell(row=header_row, column=col, value=header)
    style_header_row(ws, header_row, len(headers))

    row = header_row + 1
    for index, item in enumerate(items, start=1):
        values = [
            index,
            item["product"],
            item["quantity"],
            item["unit_price"],
            item["line_total"],
        ]
        for col, value in enumerate(values, start=1):
            cell = ws.cell(row=row, column=col, value=value)
            cell.border = THIN_BORDER
            cell.alignment = Alignment(horizontal="center", vertical="center")
            if col == 2:
                cell.alignment = Alignment(horizontal="right", vertical="center")
            if isinstance(value, (int, float)) and col in (3, 4, 5):
                cell.number_format = "#,##0"
        row += 1

    totals = [
        ("جمع اقلام", subtotal),
        (f"مالیات بر ارزش افزوده ({tax_percent:g}٪)", tax_amount),
        ("جمع کل", total),
    ]
    for label, amount in totals:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=4)
        label_cell = ws.cell(row=row, column=1, value=label)
        label_cell.font = TOTAL_FONT
        label_cell.fill = TOTAL_FILL
        label_cell.alignment = Alignment(horizontal="right", vertical="center")
        amount_cell = ws.cell(row=row, column=5, value=amount)
        amount_cell.font = TOTAL_FONT
        amount_cell.fill = TOTAL_FILL
        amount_cell.number_format = "#,##0"
        amount_cell.alignment = Alignment(horizontal="center", vertical="center")
        row += 1

    widths = {"A": 8, "B": 32, "C": 12, "D": 20, "E": 20}
    for letter, width in widths.items():
        ws.column_dimensions[letter].width = width

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)

    return {
        "output": str(output_path),
        "items": len(items),
        "subtotal": subtotal,
        "tax_percent": tax_percent,
        "tax_amount": tax_amount,
        "total": total,
    }


def make_invoice(
    input_path: str | Path,
    output_path: str | Path,
    tax_percent: float = 10.0,
    customer: str | None = None,
    invoice_date: str | None = None,
    invoice_number: str | None = None,
    title: str = "فاکتور فروش",
) -> dict:
    """فاکتور را از فایل ورودی می‌سازد و آمار آن را برمی‌گرداند."""
    items, skipped = load_invoice_items(input_path)
    result = build_invoice_workbook(
        output_path,
        items,
        tax_percent=tax_percent,
        customer=customer,
        invoice_date=invoice_date,
        invoice_number=invoice_number,
        title=title,
    )
    result["skipped"] = skipped
    return result
