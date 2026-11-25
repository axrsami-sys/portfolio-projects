#!/usr/bin/env python3
"""مرتب‌کننده فایل‌ها — ابزار خط فرمان (فقط کتابخانه استاندارد پایتون).

فایل‌های یک پوشه را بر اساس پسوند، در پوشه‌های دسته‌بندی‌شده می‌چیند؛
با گزینه --by-date به‌جای دسته، بر اساس سال و ماهِ تاریخ تغییر فایل می‌چیند.
قبل از هر جابه‌جایی، می‌توانید با --dry-run پیش‌نمایش بگیرید و با --undo
آخرین مرتب‌سازی را برگردانید.

مثال‌ها:
    python organizer.py ~/Downloads
    python organizer.py ~/Downloads --dry-run
    python organizer.py ~/Downloads --by-date
    python organizer.py ~/Downloads --undo
    python organizer.py ~/Downloads --categories my-cats.json
"""
import argparse
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

# دسته‌بندی پیش‌فرض: نام پوشه → پسوندها
DEFAULT_CATEGORIES = {
    "تصاویر": [".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".svg", ".heic", ".tiff"],
    "ویدیو": [".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm"],
    "موسیقی": [".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac"],
    "اسناد": [".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt", ".xls", ".xlsx", ".csv", ".ppt", ".pptx"],
    "فشرده": [".zip", ".rar", ".7z", ".tar", ".gz"],
    "برنامه‌ها": [".exe", ".msi", ".apk", ".dmg", ".deb", ".appimage"],
    "کد": [".py", ".js", ".html", ".css", ".json", ".sql", ".sh"],
}

OTHER_FOLDER = "دیگر"
LOG_FILENAME = ".organizer-log.json"


def load_categories(path: str | None) -> dict[str, list[str]]:
    """خواندن دسته‌بندی از فایل JSON دلخواه، یا استفاده از پیش‌فرض."""
    if not path:
        return DEFAULT_CATEGORIES
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("فایل دسته‌بندی باید یک آبجکت JSON باشد: {نام‌پوشه: [پسوندها]}")
    return {name: [ext.lower() for ext in exts] for name, exts in data.items()}


def category_for(filename: str, categories: dict[str, list[str]]) -> str:
    """دسته یک فایل بر اساس پسوندش؛ اگر هیچ دسته‌ای نخورد، «دیگر»."""
    ext = Path(filename).suffix.lower()
    for name, exts in categories.items():
        if ext in exts:
            return name
    return OTHER_FOLDER


def unique_target(folder: Path, filename: str) -> Path:
    """اگر فایلی با همین نام در مقصد باشد، نام را شماره‌گذاری می‌کند: فایل (۱).pdf"""
    target = folder / filename
    if not target.exists():
        return target
    stem, suffix = Path(filename).stem, Path(filename).suffix
    i = 1
    while True:
        candidate = folder / f"{stem} ({i}){suffix}"
        if not candidate.exists():
            return candidate
        i += 1


def plan_moves(
    source: Path,
    categories: dict[str, list[str]],
    by_date: bool,
    recursive: bool,
) -> list[tuple[Path, Path]]:
    """لیست جابه‌جایی‌ها را می‌سازد؛ هیچ فایلی را واقعاً جابه‌جا نمی‌کند."""
    files = (
        [p for p in source.rglob("*") if p.is_file()]
        if recursive
        else [p for p in source.iterdir() if p.is_file()]
    )
    moves = []
    for src in sorted(files):
        # لاگ مرتب‌سازی و خود پوشه‌های دسته را رد کن
        if src.name == LOG_FILENAME or src.parent != source and src.parent.name in categories:
            continue
        if by_date:
            mtime = datetime.fromtimestamp(src.stat().st_mtime)
            dest_folder = source / f"{mtime.year}" / f"{mtime.month:02d}"
        else:
            dest_folder = source / category_for(src.name, categories)
        if src.parent == dest_folder:
            continue  # فایل همین حالا هم سر جایش است
        moves.append((src, unique_target(dest_folder, src.name)))
    return moves


def save_log(source: Path, moves: list[tuple[Path, Path]]) -> None:
    """ذخیره لاگ جابه‌جایی‌ها برای برگرداندن بعدی (--undo)."""
    log_path = source / LOG_FILENAME
    data = [{"from": str(dst), "to": str(src)} for src, dst in moves]
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def undo_last(source: Path, dry_run: bool) -> int:
    """برگرداندن آخرین مرتب‌سازی بر اساس لاگ؛ تعداد فایل‌های برگردانده‌شده."""
    log_path = source / LOG_FILENAME
    if not log_path.exists():
        print("لاگی برای برگرداندن نیست؛ هنوز مرتب‌سازی‌ای انجام نشده است.")
        return 0
    with open(log_path, encoding="utf-8") as f:
        entries = json.load(f)
    restored = 0
    for entry in entries:
        moved, original = Path(entry["from"]), Path(entry["to"])
        if not moved.exists():
            print(f"  ⚠ پیدا نشد، رد شد: {moved.name}")
            continue
        target = unique_target(original.parent, original.name)
        if dry_run:
            print(f"  [پیش‌نمایش] {moved} → {target}")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(moved), str(target))
            restored += 1
    if not dry_run:
        log_path.unlink(missing_ok=True)
    return restored


def organize(source: Path, categories, by_date, recursive, dry_run) -> int:
    """اجرای مرتب‌سازی؛ تعداد فایل‌های جابه‌جا‌شده را برمی‌گرداند."""
    moves = plan_moves(source, categories, by_date, recursive)
    if not moves:
        print("فایلی برای مرتب‌سازی نیست. ✅")
        return 0
    print(f"{len(moves)} فایل برای مرتب‌سازی:")
    for src, dst in moves:
        rel = dst.relative_to(source)
        if dry_run:
            print(f"  [پیش‌نمایش] {src.name} → {rel}")
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            print(f"  ✓ {src.name} → {rel}")
    if not dry_run:
        save_log(source, moves)
        print(f"\n✅ {len(moves)} فایل مرتب شد. لاگ در {LOG_FILENAME} ذخیره شد (برای برگرداندن: --undo)")
    else:
        print("\nپیش‌نمایش بود؛ هیچ فایلی جابه‌جا نشد. برای اجرای واقعی --dry-run را بردارید.")
    return len(moves)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="مرتب‌کننده فایل‌ها: فایل‌های یک پوشه را بر اساس پسوند یا تاریخ، در پوشه‌ها می‌چیند.",
    )
    parser.add_argument("source", help="پوشه‌ای که باید مرتب شود")
    parser.add_argument("--by-date", action="store_true",
                        help="به‌جای دسته، بر اساس سال/ماهِ تاریخ تغییر فایل بچین")
    parser.add_argument("--recursive", "-r", action="store_true",
                        help="زیرپوشه‌ها را هم مرتب کن")
    parser.add_argument("--dry-run", action="store_true",
                        help="فقط پیش‌نمایش؛ هیچ فایلی جابه‌جا نمی‌شود")
    parser.add_argument("--categories", default=None,
                        help="فایل JSON دسته‌بندی دلخواه (نمونه: categories.json)")
    parser.add_argument("--undo", action="store_true",
                        help="برگرداندن آخرین مرتب‌سازی")
    args = parser.parse_args(argv)

    source = Path(args.source).expanduser()
    if not source.is_dir():
        print(f"خطا: «{source}» پوشه نیست.", file=sys.stderr)
        return 1

    if args.undo:
        count = undo_last(source, args.dry_run)
        if count:
            print(f"✅ {count} فایل برگردانده شد." if not args.dry_run else f"{count} فایل برمی‌گردد.")
        return 0

    try:
        categories = load_categories(args.categories)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"خطا در خواندن دسته‌بندی: {exc}", file=sys.stderr)
        return 1

    organize(source, categories, args.by_date, args.recursive, args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
