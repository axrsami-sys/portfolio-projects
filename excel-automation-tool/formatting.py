"""قالب‌بندی مشترک فایل‌های خروجی اکسل (رنگ، فونت، حاشیه و عرض ستون)."""

from __future__ import annotations

from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
TITLE_FONT = Font(name="Calibri", bold=True, size=14, color="1F4E79")
TOTAL_FILL = PatternFill("solid", fgColor="DDEBF7")
TOTAL_FONT = Font(name="Calibri", bold=True, size=11)
THIN_BORDER = Border(
    left=Side(style="thin", color="BFBFBF"),
    right=Side(style="thin", color="BFBFBF"),
    top=Side(style="thin", color="BFBFBF"),
    bottom=Side(style="thin", color="BFBFBF"),
)
NUMBER_FORMAT = "#,##0"


def setup_rtl_sheet(ws, title: str) -> None:
    """نام شیت را می‌گذارد و جهت آن را راست‌به‌چپ می‌کند."""
    ws.title = title
    ws.sheet_view.rightToLeft = True


def style_header_row(ws, row: int, ncols: int) -> None:
    """یک ردیف سربرگ را با پس‌زمینه آبی و فونت سفید قالب‌بندی می‌کند."""
    for col in range(1, ncols + 1):
        cell = ws.cell(row=row, column=col)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.border = THIN_BORDER
        cell.alignment = Alignment(horizontal="center", vertical="center")


def style_data_cell(cell) -> None:
    """قالب‌بندی عمومی سلول‌های داده: حاشیه، راست‌چین و فرمت عددی."""
    cell.border = THIN_BORDER
    cell.alignment = Alignment(horizontal="right", vertical="center")
    if isinstance(cell.value, (int, float)):
        cell.number_format = NUMBER_FORMAT


def auto_fit_columns(ws, min_width: int = 12, max_width: int = 42) -> None:
    """عرض ستون‌ها را بر اساس بلندترین مقدار هر ستون تنظیم می‌کند."""
    for column in ws.columns:
        max_length = 0
        letter = column[0].column_letter
        for cell in column:
            if cell.value is None:
                continue
            length = len(str(cell.value))
            if length > max_length:
                max_length = length
        ws.column_dimensions[letter].width = max(
            min_width, min(max_width, max_length + 2)
        )
