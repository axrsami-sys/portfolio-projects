#!/usr/bin/env python3
"""ادغام چند فایل CSV در یک فایل — فقط با کتابخانه استاندارد پایتون.

- ستون‌های همه فایل‌ها را یکپارچه می‌کند (ستون‌های جاافتاده خالی می‌مانند)
- ترتیب ستون‌ها: ترتیب اولین فایل، بعد ستون‌های جدید به ترتیب دیدن
- با --dedupe ردیف‌های کاملاً تکراری حذف می‌شوند
- خروجی با کدگذاری utf-8-sig نوشته می‌شود تا در اکسل فارسی درست باز شود

مثال:
    python csv_merge.py a.csv b.csv -o merged.csv --dedupe
"""
import argparse
import csv
import sys
from pathlib import Path


def read_csv(path: Path, encoding: str):
    """خواندن یک CSV؛ برمی‌گرداند (لیست ردیف‌ها، لیست ستون‌ها)."""
    with open(path, newline="", encoding=encoding) as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            return [], []
        return list(reader), list(reader.fieldnames)


def merge_csvs(inputs, encoding: str, dedupe: bool):
    """ادغام فایل‌ها؛ برمی‌گرداند (ستون‌های نهایی، ردیف‌ها)."""
    all_columns: list[str] = []
    rows: list[dict] = []
    seen: set[tuple] = set()

    for path in inputs:
        file_rows, columns = read_csv(path, encoding)
        for col in columns:
            if col not in all_columns:
                all_columns.append(col)
        for row in file_rows:
            normalized = {col: (row.get(col) or "") for col in all_columns}
            if dedupe:
                key = tuple(normalized[col] for col in all_columns)
                if key in seen:
                    continue
                seen.add(key)
            rows.append(normalized)
    return all_columns, rows


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="ادغام چند فایل CSV در یک فایل خروجی"
    )
    parser.add_argument("inputs", nargs="+", help="فایل‌های CSV ورودی")
    parser.add_argument("-o", "--output", required=True, help="فایل CSV خروجی")
    parser.add_argument(
        "--dedupe", action="store_true",
        help="حذف ردیف‌های کاملاً تکراری",
    )
    parser.add_argument(
        "--encoding", default="utf-8-sig",
        help="کدگذاری فایل‌ها (پیش‌فرض: utf-8-sig)",
    )
    args = parser.parse_args(argv)

    for name in args.inputs:
        if not Path(name).is_file():
            print(f"خطا: فایل ورودی پیدا نشد: {name}", file=sys.stderr)
            return 1

    try:
        columns, rows = merge_csvs(
            [Path(n) for n in args.inputs], args.encoding, args.dedupe
        )
    except UnicodeDecodeError as exc:
        print(f"خطا در خواندن فایل (کدگذاری؟): {exc}", file=sys.stderr)
        return 1

    if not columns:
        print("خطا: هیچ ستونی در فایل‌های ورودی پیدا نشد.", file=sys.stderr)
        return 1

    with open(args.output, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    print(
        f"✅ {len(rows)} ردیف از {len(args.inputs)} فایل در "
        f"{args.output} ادغام شد ({len(columns)} ستون)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
