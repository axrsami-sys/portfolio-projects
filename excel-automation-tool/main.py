#!/usr/bin/env python3
"""ابزار اتوماسیون اکسل — رابط خط فرمان.

دستورها:
    python main.py merge --input samples/ --output output/merged.xlsx
    python main.py invoice --input samples/sales.xlsx --output output/invoice.xlsx --tax 10
"""

from __future__ import annotations

import argparse
import sys

from invoice import make_invoice
from merge import merge_excels


def cmd_merge(args: argparse.Namespace) -> int:
    try:
        result = merge_excels(
            args.input, args.output, recursive=args.recursive
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"خطا: {exc}", file=sys.stderr)
        return 1

    print(f"ادغام {result['files']} فایل کامل شد.")
    for entry in result["per_file"]:
        print(
            f"  - {entry['file']}: {entry['rows_before']} ردیف اولیه، "
            f"{entry['empty_removed']} خالی و {entry['duplicates_removed']} تکراری "
            f"حذف شد ← {entry['rows_after']} ردیف"
        )
    print(f"مجموع ردیف‌های اولیه: {result['total_before']:,}")
    print(
        "تکراری‌های مشترک بین فایل‌ها که حذف شد: "
        f"{result['cross_file_duplicates']:,}"
    )
    print(f"مجموع ردیف‌های نهایی: {result['total_rows']:,}")
    print(f"فایل خروجی: {result['output']}")
    return 0


def cmd_invoice(args: argparse.Namespace) -> int:
    try:
        result = make_invoice(
            args.input,
            args.output,
            tax_percent=args.tax,
            customer=args.customer,
            invoice_date=args.date,
            invoice_number=args.number,
            title=args.title,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"خطا: {exc}", file=sys.stderr)
        return 1

    print(f"فاکتور با {result['items']} قلم ساخته شد.")
    if result["skipped"]:
        print(
            f"هشدار: {result['skipped']} ردیف به‌خاطر ناقص بودن "
            "نادیده گرفته شد."
        )
    print(f"جمع اقلام: {result['subtotal']:,} تومان")
    print(
        f"مالیات بر ارزش افزوده ({result['tax_percent']:g}٪): "
        f"{result['tax_amount']:,} تومان"
    )
    print(f"جمع کل: {result['total']:,} تومان")
    print(f"فایل خروجی: {result['output']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="ابزار اتوماسیون اکسل: ادغام فایل‌ها، پاک‌سازی داده و ساخت فاکتور."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    merge_parser = subparsers.add_parser(
        "merge",
        help="ادغام همه فایل‌های اکسل یک پوشه در یک فایل واحد",
        description=(
            "همه فایل‌های ‎.xlsx‎ پوشه ورودی را می‌خواند، پاک‌سازی می‌کند "
            "و در یک فایل ترکیب‌شده با شیت خلاصه ذخیره می‌کند."
        ),
    )
    merge_parser.add_argument(
        "--input", required=True, help="پوشه حاوی فایل‌های اکسل ورودی"
    )
    merge_parser.add_argument(
        "--output", required=True, help="مسیر فایل اکسل خروجی"
    )
    merge_parser.add_argument(
        "--recursive",
        action="store_true",
        help="جست‌وجوی فایل‌ها در زیرپوشه‌ها هم انجام شود",
    )
    merge_parser.set_defaults(func=cmd_merge)

    invoice_parser = subparsers.add_parser(
        "invoice",
        help="ساخت فاکتور فروش قالب‌بندی‌شده از روی فایل فروش",
        description=(
            "از روی فایل فروش (ستون‌های محصول، تعداد و قیمت واحد) "
            "یک فاکتور فارسی با مبلغ هر ردیف، جمع اقلام، مالیات و جمع کل می‌سازد."
        ),
    )
    invoice_parser.add_argument(
        "--input", required=True, help="فایل اکسل فروش ورودی"
    )
    invoice_parser.add_argument(
        "--output", required=True, help="مسیر فایل فاکتور خروجی"
    )
    invoice_parser.add_argument(
        "--tax",
        type=float,
        default=10.0,
        help="درصد مالیات بر ارزش افزوده (پیش‌فرض: 10)",
    )
    invoice_parser.add_argument("--customer", help="نام مشتری (اختیاری)")
    invoice_parser.add_argument("--date", help="تاریخ فاکتور (اختیاری)")
    invoice_parser.add_argument("--number", help="شماره فاکتور (اختیاری)")
    invoice_parser.add_argument(
        "--title", default="فاکتور فروش", help="عنوان فاکتور (اختیاری)"
    )
    invoice_parser.set_defaults(func=cmd_invoice)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
