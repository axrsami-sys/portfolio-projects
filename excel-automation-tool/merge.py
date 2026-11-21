"""ادغام چند فایل اکسل در یک فایل واحد.

- فایل‌های ‎.xlsx‎ پوشه ورودی خوانده می‌شوند.
- ستون‌ها بر اساس نام سربرگ با هم تطبیق داده می‌شوند؛ ستونی که در
  یک فایل نیست، در ردیف‌های همان فایل خالی می‌ماند.
- هر فایل قبل از ادغام پاک‌سازی می‌شود (راستای cleaning.py).
- بعد از ادغام، ردیف‌های تکراریِ مشترک بین فایل‌ها هم حذف می‌شوند.
- خروجی دو شیت دارد: داده‌های ترکیبی و یک شیت خلاصه با آمار هر فایل.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment

from cleaning import clean_dataframe
from formatting import (
    TOTAL_FILL,
    TOTAL_FONT,
    auto_fit_columns,
    setup_rtl_sheet,
    style_data_cell,
    style_header_row,
)


def _find_input_files(input_dir: Path, recursive: bool) -> list[Path]:
    if not input_dir.is_dir():
        raise FileNotFoundError(f"پوشه ورودی پیدا نشد: {input_dir}")
    pattern = "**/*.xlsx" if recursive else "*.xlsx"
    files = sorted(
        p for p in input_dir.glob(pattern) if not p.name.startswith("~$")
    )
    if not files:
        raise FileNotFoundError(f"هیچ فایل ‎.xlsx‎ در {input_dir} پیدا نشد.")
    return files


def _write_merged_workbook(
    output_path: Path,
    combined: pd.DataFrame,
    per_file: list[dict],
    cross_file_duplicates: int,
) -> None:
    wb = Workbook()

    # --- شیت ۱: داده‌های ترکیبی ---
    ws = wb.active
    setup_rtl_sheet(ws, "داده‌های ترکیبی")
    headers = list(combined.columns)
    ws.append(headers)
    style_header_row(ws, 1, len(headers))
    for _, row in combined.iterrows():
        ws.append([None if pd.isna(v) else v for v in row])
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row, max_col=len(headers)):
        for cell in row:
            style_data_cell(cell)
    ws.freeze_panes = "A2"
    auto_fit_columns(ws)

    # --- شیت ۲: خلاصه ---
    summary = wb.create_sheet()
    setup_rtl_sheet(summary, "خلاصه")
    summary["A1"] = "خلاصه ادغام فایل‌ها"
    summary["A1"].font = TOTAL_FONT
    summary.append([])
    summary_headers = [
        "نام فایل",
        "ردیف‌های اولیه",
        "ردیف‌های خالی حذف‌شده",
        "ردیف‌های تکراری حذف‌شده",
        "ردیف‌های نهایی",
    ]
    summary.append(summary_headers)
    style_header_row(summary, 3, len(summary_headers))
    row_num = 4
    for entry in per_file:
        summary.append(
            [
                entry["file"],
                entry["rows_before"],
                entry["empty_removed"],
                entry["duplicates_removed"],
                entry["rows_after"],
            ]
        )
        for col in range(1, len(summary_headers) + 1):
            style_data_cell(summary.cell(row=row_num, column=col))
        summary.cell(row=row_num, column=1).alignment = Alignment(
            horizontal="right", vertical="center"
        )
        row_num += 1

    total_before = sum(e["rows_before"] for e in per_file)
    total_empty = sum(e["empty_removed"] for e in per_file)
    total_dupes = sum(e["duplicates_removed"] for e in per_file)
    total_after_files = sum(e["rows_after"] for e in per_file)
    summary.append(
        ["جمع کل", total_before, total_empty, total_dupes, total_after_files]
    )
    for col in range(1, len(summary_headers) + 1):
        cell = summary.cell(row=row_num, column=col)
        cell.fill = TOTAL_FILL
        cell.font = TOTAL_FONT
        style_data_cell(cell)
    row_num += 2
    summary.cell(row=row_num, column=1, value="تکراری‌های مشترک بین فایل‌ها").font = TOTAL_FONT
    summary.cell(row=row_num, column=2, value=cross_file_duplicates).font = TOTAL_FONT
    row_num += 1
    summary.cell(row=row_num, column=1, value="مجموع ردیف‌های نهایی").font = TOTAL_FONT
    summary.cell(row=row_num, column=2, value=len(combined)).font = TOTAL_FONT
    auto_fit_columns(summary)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)


def merge_excels(
    input_dir: str | Path,
    output_path: str | Path,
    recursive: bool = False,
) -> dict:
    """فایل‌های اکسل یک پوشه را ادغام می‌کند و آمار ادغام را برمی‌گرداند."""
    input_dir = Path(input_dir)
    output_path = Path(output_path)
    files = _find_input_files(input_dir, recursive)

    frames: list[pd.DataFrame] = []
    per_file: list[dict] = []
    for file_path in files:
        raw = pd.read_excel(file_path, dtype=str, keep_default_na=False)
        cleaned, stats = clean_dataframe(raw)
        frames.append(cleaned)
        per_file.append({"file": file_path.name, **stats})

    combined = pd.concat(frames, ignore_index=True, sort=False)
    before_dedup = len(combined)
    combined = combined.drop_duplicates(ignore_index=True)
    cross_file_duplicates = before_dedup - len(combined)

    _write_merged_workbook(output_path, combined, per_file, cross_file_duplicates)

    return {
        "output": str(output_path),
        "files": len(files),
        "per_file": per_file,
        "total_before": sum(e["rows_before"] for e in per_file),
        "total_empty_removed": sum(e["empty_removed"] for e in per_file),
        "total_duplicates_removed": sum(e["duplicates_removed"] for e in per_file),
        "cross_file_duplicates": cross_file_duplicates,
        "total_rows": len(combined),
    }
