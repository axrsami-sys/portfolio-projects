#!/usr/bin/env python3
"""تحلیل فضای دیسک — بزرگ‌ترین پوشه‌ها و فایل‌ها با نمودار متنی.

فقط کتابخانه استاندارد پایتون؛ بدون نیاز به نصب چیزی.

مثال‌ها:
    python disk_usage.py                 # پوشه جاری
    python disk_usage.py /home/user --top 15 --depth 3
    python disk_usage.py . --min-size 10M --files
    python disk_usage.py /var --exclude "*.log" --json
    python disk_usage.py . --csv > report.csv
"""

import argparse
import csv
import fnmatch
import json
import os
import shutil
import sys
from dataclasses import dataclass, field

SIZE_UNITS = ["B", "KB", "MB", "GB", "TB", "PB"]
BAR_WIDTH = 30


def human_size(size):
    """بایت -> رشته خوانا مثل '1.5 GB'."""
    value = float(size)
    for unit in SIZE_UNITS:
        if abs(value) < 1024 or unit == SIZE_UNITS[-1]:
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} PB"


def parse_size(text):
    """'10M', '500K', '2G' یا عدد خام بایت -> بایت."""
    text = text.strip().upper()
    multipliers = {"B": 1, "K": 1024, "KB": 1024, "M": 1024**2, "MB": 1024**2,
                   "G": 1024**3, "GB": 1024**3, "T": 1024**4, "TB": 1024**4}
    for suffix in ("KB", "MB", "GB", "TB", "K", "M", "G", "T", "B"):
        if text.endswith(suffix):
            number = text[: -len(suffix)]
            try:
                return int(float(number) * multipliers[suffix])
            except ValueError:
                raise argparse.ArgumentTypeError(f"اندازه نامعتبر: {text}")
    try:
        return int(float(text))
    except ValueError:
        raise argparse.ArgumentTypeError(f"اندازه نامعتبر: {text}")


def fa_digits(text):
    """تبدیل ارقام انگلیسی به فارسی (فقط برای نمایش)."""
    return str(text).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


@dataclass
class DirEntry:
    path: str
    size: int
    files: int = 0
    subdirs: list = field(default_factory=list)


def scan_dir(path, depth, max_depth, min_size, excludes, file_list, errors):
    """بازگشتی: اندازه کل پوشه + تعداد فایل + زیردایرکتوری‌های مستقیم."""
    total = 0
    files = 0
    subdirs = []
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                name = entry.name
                if any(fnmatch.fnmatch(name, pattern) for pattern in excludes):
                    continue
                try:
                    if entry.is_symlink():
                        continue  # لینک‌ها دنبال نمی‌شوند؛ از حلقه جلوگیری می‌کند
                    if entry.is_dir(follow_symlinks=False):
                        sub = scan_dir(
                            entry.path, depth + 1, max_depth, min_size,
                            excludes, file_list, errors,
                        )
                        total += sub.size
                        files += sub.files
                        if depth < max_depth:
                            subdirs.append(sub)
                    elif entry.is_file(follow_symlinks=False):
                        size = entry.stat(follow_symlinks=False).st_size
                        total += size
                        files += 1
                        if file_list is not None and size >= min_size:
                            file_list.append((entry.path, size))
                except OSError as exc:
                    errors.append(f"{entry.path}: {exc.strerror or exc}")
    except OSError as exc:
        errors.append(f"{path}: {exc.strerror or exc}")
    return DirEntry(path=path, size=total, files=files, subdirs=subdirs)


def print_tree(entry, total, prefix="", level=0, max_level=2):
    """چاپ درختی پوشه‌ها با نوار پیشرفت نسبی."""
    if level > max_level:
        return
    if total > 0:
        bar_len = max(1, round(entry.size / total * BAR_WIDTH)) if entry.size else 0
        bar = "█" * bar_len + "░" * (BAR_WIDTH - bar_len)
        percent = entry.size / total * 100
    else:
        bar = "░" * BAR_WIDTH
        percent = 0
    name = os.path.basename(entry.path.rstrip(os.sep)) or entry.path
    print(
        f"{prefix}{name:<35} {human_size(entry.size):>9} "
        f"{percent:5.1f}% {bar}"
    )
    children = sorted(entry.subdirs, key=lambda d: d.size, reverse=True)
    for child in children:
        print_tree(child, total, prefix + "  ", level + 1, max_level)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="تحلیل فضای دیسک: بزرگ‌ترین پوشه‌ها و فایل‌ها"
    )
    parser.add_argument("path", nargs="?", default=".",
                        help="پوشه مورد بررسی (پیش‌فرض: پوشه جاری)")
    parser.add_argument("--top", type=int, default=10,
                        help="تعداد ردیف‌های برتر در گزارش (پیش‌فرض: 10)")
    parser.add_argument("--depth", type=int, default=2,
                        help="عمق نمایش درخت پوشه‌ها (پیش‌فرض: 2)")
    parser.add_argument("--min-size", type=parse_size, default=0,
                        help="حداقل اندازه برای نمایش فایل/پوشه؛ مثل 10M یا 500K")
    parser.add_argument("--exclude", action="append", default=[],
                        help="الگوی نام برای نادیده گرفتن؛ مثل '*.log' (قابل تکرار)")
    parser.add_argument("--files", action="store_true",
                        help="نمایش بزرگ‌ترین فایل‌ها هم")
    parser.add_argument("--json", action="store_true",
                        help="خروجی JSON به‌جای گزارش متنی")
    parser.add_argument("--csv", action="store_true",
                        help="خروجی CSV به‌جای گزارش متنی")
    parser.add_argument("--fa", action="store_true",
                        help="نمایش اعداد با ارقام فارسی")
    args = parser.parse_args(argv)

    root = os.path.abspath(args.path)
    if not os.path.isdir(root):
        print(f"خطا: «{root}» پوشه نیست.", file=sys.stderr)
        return 2
    if args.top < 1 or args.depth < 0:
        print("خطا: --top باید حداقل ۱ و --depth حداقل ۰ باشد.", file=sys.stderr)
        return 2

    file_list = [] if args.files else None
    errors = []
    result = scan_dir(root, 0, args.depth, args.min_size, args.exclude,
                      file_list, errors)
    try:
        usage = shutil.disk_usage(root)
        free = usage.free
        disk_total = usage.total
    except OSError:
        free = disk_total = None

    top_dirs = sorted(result.subdirs, key=lambda d: d.size, reverse=True)
    top_dirs = [d for d in top_dirs if d.size >= args.min_size][: args.top]
    top_files = []
    if file_list is not None:
        top_files = sorted(file_list, key=lambda item: item[1], reverse=True)[: args.top]

    digits = fa_digits if args.fa else (lambda text: str(text))

    if args.json:
        payload = {
            "path": root,
            "total_size_bytes": result.size,
            "total_files": result.files,
            "disk_total_bytes": disk_total,
            "disk_free_bytes": free,
            "top_directories": [
                {"path": d.path, "size_bytes": d.size, "files": d.files}
                for d in top_dirs
            ],
            "top_files": [
                {"path": p, "size_bytes": s} for p, s in top_files
            ],
            "errors": errors,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if args.csv:
        writer = csv.writer(sys.stdout)
        writer.writerow(["type", "path", "size_bytes", "size_human", "files"])
        writer.writerow(["total", root, result.size, human_size(result.size),
                         result.files])
        for d in top_dirs:
            writer.writerow(["directory", d.path, d.size, human_size(d.size), d.files])
        for p, s in top_files:
            writer.writerow(["file", p, s, human_size(s), ""])
        return 0

    # --- گزارش متنی ---
    print(f"📁 پوشه: {root}")
    print(f"📦 حجم کل: {digits(human_size(result.size))}  |  "
          f"تعداد فایل‌ها: {digits(result.files)}")
    if disk_total is not None:
        print(f"💽 دیسک: {digits(human_size(disk_total))} کل، "
              f"{digits(human_size(free))} آزاد "
              f"({digits(round(free / disk_total * 100, 1))}٪)")
    print()
    print(f"📂 بزرگ‌ترین پوشه‌های مستقیم ({digits(len(top_dirs))}):")
    if top_dirs:
        for d in top_dirs:
            bar_len = max(1, round(d.size / result.size * BAR_WIDTH)) if result.size else 0
            bar = "█" * bar_len + "░" * (BAR_WIDTH - bar_len)
            percent = d.size / result.size * 100 if result.size else 0
            name = os.path.basename(d.path.rstrip(os.sep)) or d.path
            print(f"  {name:<30} {digits(human_size(d.size)):>9} "
                  f"{digits(f'{percent:.1f}')}٪ {bar}")
    else:
        print("  (موردی نیست)")
    print()
    if args.depth > 0 and result.subdirs:
        print("🌳 درخت پوشه‌ها:")
        print_tree(result, result.size, max_level=args.depth)
        print()
    if args.files:
        print(f"📄 بزرگ‌ترین فایل‌ها ({digits(len(top_files))}):")
        if top_files:
            for p, s in top_files:
                print(f"  {digits(human_size(s)):>9}  {p}")
        else:
            print("  (موردی نیست)")
        print()
    if errors:
        print(f"⚠️ {digits(len(errors))} خطای دسترسی (نادیده گرفته شد):")
        for err in errors[:10]:
            print(f"  - {err}")
        if len(errors) > 10:
            print(f"  ... و {digits(len(errors) - 10)} مورد دیگر")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
