#!/usr/bin/env python3
"""ساخت فاکتور فروش فارسی (HTML + متن ساده) از روی فایل اقلام JSON.

مثال:
    python invoice.py --items items.example.json --seller "فروشگاه نمونه" \\
        --buyer "مشتری گرامی" --vat 10 --discount 5
    python invoice.py --items items.json --seller "فروشگاه الف" --buyer "آقای رضایی" \\
        --number 1042 --out my-invoice

اقلام در فایل JSON به این شکل‌اند:
    [
      {"name": "کالا یا خدمت", "qty": 2, "unit_price": 150000},
      {"name": "نصب و راه‌اندازی", "qty": 1, "unit_price": 50000}
    ]
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def fa_num(n: int | float, persian: bool = True) -> str:
    """عدد را با جداکننده هزارگان برمی‌گرداند؛ اگر persian باشد با ارقام فارسی."""
    text = f"{n:,.0f}" if float(n).is_integer() else f"{n:,.2f}"
    return text.translate(FA_DIGITS) if persian else text


def load_items(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list) or not data:
        raise ValueError("فایل اقلام باید یک لیست غیرخالی از قلم‌ها باشد.")
    items = []
    for i, row in enumerate(data, 1):
        if not isinstance(row, dict) or "name" not in row:
            raise ValueError(f"قلم شماره {i}: فیلد name ندارد.")
        try:
            qty = float(row.get("qty", 1))
            price = float(row["unit_price"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"قلم شماره {i}: تعداد یا قیمت معتبر نیست.") from exc
        if qty <= 0 or price < 0:
            raise ValueError(f"قلم شماره {i}: تعداد و قیمت باید مثبت باشند.")
        items.append({"name": str(row["name"]), "qty": qty, "unit_price": price})
    return items


def compute_totals(items: list[dict], vat: float, discount: float) -> dict:
    subtotal = sum(item["qty"] * item["unit_price"] for item in items)
    discount_amount = subtotal * discount / 100
    after_discount = subtotal - discount_amount
    vat_amount = after_discount * vat / 100
    total = after_discount + vat_amount
    return {
        "subtotal": subtotal,
        "discount": discount_amount,
        "vat": vat_amount,
        "total": total,
    }


def next_invoice_number(counter_path: Path) -> int:
    """شماره بعدی فاکتور را از فایل شمارنده می‌خواند و آن را یک واحد جلو می‌برد."""
    current = 0
    if counter_path.exists():
        try:
            current = int(counter_path.read_text(encoding="utf-8").strip())
        except ValueError:
            current = 0
    counter_path.write_text(str(current + 1), encoding="utf-8")
    return current + 1


def render_text(inv: dict, items: list[dict], totals: dict, persian: bool) -> str:
    lines = [
        f"فاکتور فروش شماره {fa_num(inv['number'], persian)}",
        f"تاریخ: {inv['date']}",
        f"فروشنده: {inv['seller']}",
        f"خریدار: {inv['buyer']}",
        "-" * 40,
    ]
    for i, item in enumerate(items, 1):
        line_total = item["qty"] * item["unit_price"]
        lines.append(
            f"{fa_num(i, persian)}. {item['name']} — "
            f"{fa_num(item['qty'], persian)} × {fa_num(item['unit_price'], persian)} = "
            f"{fa_num(line_total, persian)} تومان"
        )
    lines += [
        "-" * 40,
        f"جمع اقلام: {fa_num(totals['subtotal'], persian)} تومان",
        f"تخفیف ({fa_num(inv['discount'], persian)}٪): {fa_num(totals['discount'], persian)} تومان",
        f"مالیات بر ارزش افزوده ({fa_num(inv['vat'], persian)}٪): {fa_num(totals['vat'], persian)} تومان",
        f"مبلغ نهایی: {fa_num(totals['total'], persian)} تومان",
    ]
    return "\n".join(lines) + "\n"


def render_html(inv: dict, items: list[dict], totals: dict) -> str:
    rows = "\n".join(
        f"<tr><td>{i}</td><td>{item['name']}</td>"
        f"<td>{fa_num(item['qty'])}</td>"
        f"<td>{fa_num(item['unit_price'])} تومان</td>"
        f"<td>{fa_num(item['qty'] * item['unit_price'])} تومان</td></tr>"
        for i, item in enumerate(items, 1)
    )
    return f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<title>فاکتور {fa_num(inv['number'])}</title>
<style>
  body {{ font-family: Tahoma, sans-serif; margin: 40px; color: #222; }}
  h1 {{ text-align: center; }}
  .meta {{ display: flex; justify-content: space-between; margin: 20px 0; }}
  table {{ width: 100%; border-collapse: collapse; }}
  th, td {{ border: 1px solid #999; padding: 8px; text-align: center; }}
  th {{ background: #eee; }}
  td:nth-child(2) {{ text-align: right; }}
  .totals {{ margin-top: 16px; text-align: left; line-height: 2; }}
  .grand {{ font-weight: bold; font-size: 1.2em; }}
  @media print {{ body {{ margin: 0; }} }}
</style>
</head>
<body>
<h1>فاکتور فروش</h1>
<div class="meta">
  <span>شماره فاکتور: {fa_num(inv['number'])}</span>
  <span>تاریخ: {inv['date']}</span>
</div>
<div class="meta">
  <span>فروشنده: {inv['seller']}</span>
  <span>خریدار: {inv['buyer']}</span>
</div>
<table>
  <tr><th>ردیف</th><th>شرح</th><th>تعداد</th><th>قیمت واحد</th><th>مبلغ</th></tr>
{rows}
</table>
<div class="totals">
  <div>جمع اقلام: {fa_num(totals['subtotal'])} تومان</div>
  <div>تخفیف ({fa_num(inv['discount'])}٪): {fa_num(totals['discount'])} تومان</div>
  <div>مالیات بر ارزش افزوده ({fa_num(inv['vat'])}٪): {fa_num(totals['vat'])} تومان</div>
  <div class="grand">مبلغ نهایی: {fa_num(totals['total'])} تومان</div>
</div>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ساخت فاکتور فروش فارسی")
    parser.add_argument("--items", required=True, help="مسیر فایل JSON اقلام")
    parser.add_argument("--seller", required=True, help="نام فروشنده")
    parser.add_argument("--buyer", required=True, help="نام خریدار")
    parser.add_argument("--vat", type=float, default=10.0, help="درصد مالیات (پیش‌فرض ۱۰)")
    parser.add_argument("--discount", type=float, default=0.0, help="درصد تخفیف (پیش‌فرض ۰)")
    parser.add_argument("--number", type=int, help="شماره فاکتور (اگر ندهید خودکار است)")
    parser.add_argument("--date", default=date.today().isoformat(), help="تاریخ فاکتور")
    parser.add_argument("--out", default="invoice", help="نام پایه فایل خروجی (بدون پسوند)")
    parser.add_argument("--latin-digits", action="store_true", help="استفاده از ارقام لاتین در فایل متنی")
    args = parser.parse_args(argv)

    if not 0 <= args.vat <= 100 or not 0 <= args.discount <= 100:
        print("خطا: درصد مالیات و تخفیف باید بین ۰ تا ۱۰۰ باشد.", file=sys.stderr)
        return 2

    try:
        items = load_items(Path(args.items))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"خطا در خواندن اقلام: {exc}", file=sys.stderr)
        return 2

    counter_path = Path(".invoice_counter")
    number = args.number if args.number is not None else next_invoice_number(counter_path)
    inv = {
        "number": number,
        "date": args.date,
        "seller": args.seller,
        "buyer": args.buyer,
        "vat": args.vat,
        "discount": args.discount,
    }
    totals = compute_totals(items, args.vat, args.discount)
    persian = not args.latin_digits

    html_path = Path(f"{args.out}.html")
    txt_path = Path(f"{args.out}.txt")
    html_path.write_text(render_html(inv, items, totals), encoding="utf-8")
    txt_path.write_text(render_text(inv, items, totals, persian), encoding="utf-8")

    print(f"فاکتور شماره {fa_num(number, persian)} ساخته شد.")
    print(f"مبلغ نهایی: {fa_num(totals['total'], persian)} تومان")
    print(f"خروجی‌ها: {html_path} ، {txt_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
