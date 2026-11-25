#!/usr/bin/env python3
"""
ابزار بکاپ‌گیری خودکار (فقط کتابخانه استاندارد پایتون)
- از یک یا چند پوشه، آرشیو ZIP با مهر زمانی می‌سازد.
- پوشه‌های خالی را نادیده نمی‌گیرد؛ فایل‌های موقت و کش را رد می‌کند.
- سیاست نگهداری: فقط N بکاپ آخر را نگه می‌دارد و بقیه را حذف می‌کند.
- حالت --dry-run فقط نشان می‌دهد چه کارهایی انجام می‌شود، بدون نوشتن فایل.
- با --list بکاپ‌های موجود را فهرست می‌کند.

مثال:
    python backup.py --source ~/Documents --source ~/Pictures \\
        --dest ~/Backups --keep 7
    python backup.py --config config.example.json
    python backup.py --list --dest ~/Backups
"""
import argparse
import fnmatch
import json
import sys
import zipfile
from datetime import datetime
from pathlib import Path

DEFAULT_EXCLUDES = {
    "__pycache__", "*.pyc", "*.pyo", ".git", ".venv", "venv",
    "node_modules", "*.tmp", "*.log", "Thumbs.db", ".DS_Store",
}

BACKUP_PREFIX = "backup-"


def load_config(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        sys.exit(f"فایل پیکربندی پیدا نشد: {path}")
    except json.JSONDecodeError as exc:
        sys.exit(f"فایل پیکربندی معتبر نیست: {exc}")


def is_excluded(relative: Path, patterns: set[str]) -> bool:
    for part in relative.parts:
        for pattern in patterns:
            if fnmatch.fnmatch(part, pattern):
                return True
    return False


def collect_files(sources: list[Path], excludes: set[str]) -> list[tuple[Path, Path]]:
    """بازگرداندن لیست (مسیر روی دیسک، مسیر داخل آرشیو) برای همه فایل‌ها."""
    collected: list[tuple[Path, Path]] = []
    for source in sources:
        if not source.exists():
            print(f"⚠ منبع پیدا نشد و رد شد: {source}")
            continue
        if source.is_file():
            if not is_excluded(source.name, excludes):
                collected.append((source, Path(source.name)))
            continue
        for path in sorted(source.rglob("*")):
            if path.is_file():
                relative = path.relative_to(source)
                if is_excluded(relative, excludes):
                    continue
                collected.append((path, Path(source.name) / relative))
    return collected


def list_backups(dest: Path) -> list[Path]:
    if not dest.exists():
        return []
    backups = [p for p in dest.glob(BACKUP_PREFIX + "*.zip") if p.is_file()]
    return sorted(backups, key=lambda p: p.stat().st_mtime)


def prune_old_backups(dest: Path, keep: int, dry_run: bool) -> list[Path]:
    backups = list_backups(dest)
    if keep < 1:
        keep = 1
    to_delete = backups[:-keep] if len(backups) > keep else []
    for old in to_delete:
        if dry_run:
            print(f"  [dry-run] حذف می‌شود: {old.name}")
        else:
            old.unlink()
            print(f"  🗑 حذف بکاپ قدیمی: {old.name}")
    return to_delete


def create_backup(sources: list[Path], dest: Path, keep: int,
                  excludes: set[str], dry_run: bool) -> Path | None:
    files = collect_files(sources, excludes)
    if not files:
        print("هیچ فایلی برای بکاپ پیدا نشد.")
        return None
    total_bytes = sum(p.stat().st_size for p, _ in files)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    archive = dest / f"{BACKUP_PREFIX}{stamp}.zip"
    print(f"📦 {len(files)} فایل ({total_bytes / 1024 / 1024:.1f} مگابایت)")
    if dry_run:
        for _, arc in files:
            print(f"  [dry-run] {arc}")
        print(f"  [dry-run] آرشیو ساخته می‌شود: {archive.name}")
        return archive
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for disk_path, arc_path in files:
            zf.write(disk_path, arc_path)
    print(f"✅ بکاپ ساخته شد: {archive} ({archive.stat().st_size / 1024 / 1024:.1f} مگابایت)")
    prune_old_backups(dest, keep, dry_run=False)
    return archive


def main() -> None:
    parser = argparse.ArgumentParser(description="ابزار بکاپ‌گیری خودکار")
    parser.add_argument("--source", action="append", default=[],
                        help="پوشه یا فایل مبدأ (قابل تکرار)")
    parser.add_argument("--dest", help="پوشه مقصد بکاپ‌ها")
    parser.add_argument("--keep", type=int, default=7,
                        help="تعداد بکاپ‌های آخری که نگه داشته شوند (پیش‌فرض ۷)")
    parser.add_argument("--exclude", action="append", default=[],
                        help="الگوی اضافی برای رد کردن (مثل *.mp4)")
    parser.add_argument("--config", help="خواندن تنظیمات از فایل JSON")
    parser.add_argument("--dry-run", action="store_true",
                        help="فقط نمایش کارها، بدون نوشتن فایل")
    parser.add_argument("--list", action="store_true",
                        help="فهرست بکاپ‌های موجود در مقصد")
    args = parser.parse_args()

    config: dict = {}
    if args.config:
        config = load_config(Path(args.config))

    sources = [Path(s).expanduser() for s in (args.source or config.get("sources", []))]
    dest = Path(args.dest or config.get("dest", "")).expanduser()
    keep = args.keep if args.keep != 7 else config.get("keep", 7)
    excludes = set(DEFAULT_EXCLUDES) | set(args.exclude) | set(config.get("exclude", []))

    if args.list:
        if not dest or str(dest) == ".":
            sys.exit("--dest برای --list لازم است.")
        backups = list_backups(dest)
        if not backups:
            print("بکاپی در مقصد پیدا نشد.")
        for backup in backups:
            size_mb = backup.stat().st_size / 1024 / 1024
            mtime = datetime.fromtimestamp(backup.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            print(f"{backup.name} — {size_mb:.1f} MB — {mtime}")
        return

    if not sources:
        sys.exit("حداقل یک --source لازم است (یا در فایل config تعریف کنید).")
    if not dest or str(dest) == ".":
        sys.exit("--dest لازم است (یا در فایل config تعریف کنید).")

    create_backup(sources, dest, keep, excludes, args.dry_run)


if __name__ == "__main__":
    main()
