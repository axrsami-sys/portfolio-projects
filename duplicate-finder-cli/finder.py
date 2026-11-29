"""پیدا کردن فایل‌های تکراری با هش SHA-256 — فقط با کتابخانه استاندارد پایتون.

روش کار: اول فایل‌ها را بر اساس اندازه گروه‌بندی می‌کند (فایل‌هایی با
اندازه یکتا نمی‌توانند تکراری باشند)، بعد فقط برای گروه‌های هم‌اندازه
هش می‌گیرد؛ پس روی پوشه‌های بزرگ هم سریع است.
"""
import argparse
import fnmatch
import hashlib
import json
import os
import sys
from collections import defaultdict

CHUNK_SIZE = 1024 * 1024  # خواندن فایل به قطعه‌های ۱ مگابایتی


def human_size(size: int) -> str:
    """نمایش خوانای اندازه؛ مثلاً 1536 -> '1.5 KB'."""
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(size)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024
    return f"{size} B"


def file_hash(path: str) -> str | None:
    """هش SHA-256 فایل؛ در صورت خطای خواندن None برمی‌گرداند."""
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            while chunk := f.read(CHUNK_SIZE):
                digest.update(chunk)
    except OSError as exc:
        print(f"هشدار: خواندن «{path}» ممکن نشد: {exc}", file=sys.stderr)
        return None
    return digest.hexdigest()


def collect_files(paths: list[str], min_size: int, excludes: list[str],
                  follow_symlinks: bool) -> list[tuple[str, int]]:
    """همه فایل‌های مسیرها را جمع می‌کند؛ پوشه‌های حذف‌شده و فایل‌های کوچک رد می‌شوند."""
    found: list[tuple[str, int]] = []
    for root_path in paths:
        if os.path.isfile(root_path):
            if _is_excluded(root_path, excludes):
                continue
            try:
                size = os.path.getsize(root_path)
            except OSError:
                continue
            if size >= min_size:
                found.append((root_path, size))
            continue
        for dirpath, dirnames, filenames in os.walk(root_path, followlinks=follow_symlinks):
            dirnames[:] = [d for d in dirnames
                           if not _is_excluded(os.path.join(dirpath, d), excludes)]
            for name in filenames:
                full = os.path.join(dirpath, name)
                if _is_excluded(full, excludes):
                    continue
                try:
                    if not follow_symlinks and os.path.islink(full):
                        continue
                    size = os.path.getsize(full)
                except OSError:
                    continue
                if size >= min_size:
                    found.append((full, size))
    return found


def _is_excluded(path: str, patterns: list[str]) -> bool:
    base = os.path.basename(path)
    return any(fnmatch.fnmatch(base, pat) or fnmatch.fnmatch(path, pat) for pat in patterns)


def find_duplicates(files: list[tuple[str, int]]) -> list[dict]:
    """گروه‌های تکراری را پیدا می‌کند؛ هر گروه: فایل‌های هم‌اندازه و هم‌هش."""
    by_size: dict[int, list[str]] = defaultdict(list)
    for path, size in files:
        by_size[size].append(path)

    groups: list[dict] = []
    for size, same_size in by_size.items():
        if len(same_size) < 2:
            continue
        by_hash: dict[str, list[str]] = defaultdict(list)
        for path in same_size:
            digest = file_hash(path)
            if digest is not None:
                by_hash[digest].append(path)
        for digest, paths in by_hash.items():
            if len(paths) > 1:
                paths.sort()
                groups.append({
                    "size": size,
                    "hash": digest,
                    "files": paths,
                    "wasted": size * (len(paths) - 1),
                })
    groups.sort(key=lambda g: g["wasted"], reverse=True)
    return groups


def report(groups: list[dict], total_files: int) -> None:
    """گزارش خوانای گروه‌های تکراری."""
    total_wasted = sum(g["wasted"] for g in groups)
    dup_files = sum(len(g["files"]) - 1 for g in groups)
    print(f"بررسی شد: {total_files} فایل")
    print(f"گروه تکراری: {len(groups)} گروه — {dup_files} فایل اضافه")
    print(f"فضای قابل آزادسازی: {human_size(total_wasted)}")
    print()
    for idx, group in enumerate(groups, start=1):
        print(f"[{idx}] {len(group['files'])} فایل × {human_size(group['size'])}"
              f" — هدررفت {human_size(group['wasted'])}")
        for path in group["files"]:
            print(f"    {path}")
        print()


def delete_duplicates(groups: list[dict], keep: str, confirm: bool) -> tuple[int, int]:
    """در هر گروه فقط یک فایل را نگه می‌دارد و بقیه را حذف می‌کند.

    keep: 'first' یعنی نگه‌داشتن اولین فایل (مرتب‌شده)، 'newest' یعنی
    تازه‌ترین فایل بر اساس زمان تغییر. confirm=True یعنی قبل از هر گروه
    از کاربر تأیید می‌گیرد. برمی‌گرداند: (تعداد حذف‌شده، بایت آزادشده).
    """
    deleted = 0
    freed = 0
    for group in groups:
        files = list(group["files"])
        if keep == "newest":
            files.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        keeper = files[0]
        victims = files[1:]
        print(f"نگه‌داشتن: {keeper}")
        for path in victims:
            print(f"  حذف: {path}")
        if confirm:
            answer = input("حذف شود؟ (y/N) ").strip().lower()
            if answer not in ("y", "yes", "بله"):
                print("رد شد.")
                continue
        for path in victims:
            try:
                os.remove(path)
                deleted += 1
                freed += group["size"]
            except OSError as exc:
                print(f"هشدار: حذف «{path}» ممکن نشد: {exc}", file=sys.stderr)
    return deleted, freed


def self_test() -> int:
    """تست داخلی: یک پوشه موقت با فایل‌های تکراری می‌سازد و اسکن می‌کند."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        data = b"hello duplicate world\n" * 100
        paths = [
            os.path.join(tmp, "a.txt"),
            os.path.join(tmp, "b.txt"),
            os.path.join(tmp, "sub", "c.txt"),
        ]
        os.makedirs(os.path.join(tmp, "sub"))
        for path in paths:
            with open(path, "wb") as f:
                f.write(data)
        with open(os.path.join(tmp, "unique.txt"), "wb") as f:
            f.write(b"something else entirely")
        files = collect_files([tmp], 0, [], False)
        groups = find_duplicates(files)
        assert len(groups) == 1, groups
        assert len(groups[0]["files"]) == 3, groups
        assert groups[0]["wasted"] == len(data) * 2
        print("خودآزمایی موفق: ۱ گروه تکراری با ۳ فایل پیدا شد.")
        return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="پیدا کردن فایل‌های تکراری در یک یا چند پوشه (هش SHA-256)."
    )
    parser.add_argument("paths", nargs="*", help="پوشه یا فایل برای بررسی")
    parser.add_argument("--min-size", type=int, default=1,
                        help="کمترین اندازه فایل به بایت (پیش‌فرض: 1)")
    parser.add_argument("--exclude", action="append", default=[],
                        help="الگوی حذف؛ مثلاً --exclude '*.tmp' (قابل تکرار)")
    parser.add_argument("--follow-symlinks", action="store_true",
                        help="دنبال کردن لینک‌های نمادین")
    parser.add_argument("--json", action="store_true",
                        help="خروجی به صورت JSON به‌جای گزارش متنی")
    parser.add_argument("--delete", action="store_true",
                        help="حذف فایل‌های تکراری (فقط یکی در هر گروه می‌ماند)")
    parser.add_argument("--keep", choices=["first", "newest"], default="first",
                        help="کدام فایل بماند: first (اولین مسیر) یا newest (تازه‌ترین)")
    parser.add_argument("--yes", action="store_true",
                        help="بدون پرسیدن تأیید حذف کند (با --delete)")
    parser.add_argument("--self-test", action="store_true",
                        help="اجرای خودآزمایی داخلی و خروج")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.self_test:
        return self_test()
    if not args.paths:
        print("خطا: حداقل یک پوشه یا فایل بدهید. راهنما: python finder.py --help",
              file=sys.stderr)
        return 2
    missing = [p for p in args.paths if not os.path.exists(p)]
    if missing:
        print(f"خطا: این مسیرها وجود ندارند: {', '.join(missing)}", file=sys.stderr)
        return 2

    files = collect_files(args.paths, args.min_size, args.exclude, args.follow_symlinks)
    groups = find_duplicates(files)

    if args.json:
        print(json.dumps(groups, ensure_ascii=False, indent=2))
    else:
        report(groups, len(files))

    if args.delete:
        if not groups:
            print("فایل تکراری نیست؛ چیزی حذف نشد.")
            return 0
        deleted, freed = delete_duplicates(groups, args.keep, confirm=not args.yes)
        print(f"\nحذف شد: {deleted} فایل — آزاد شد: {human_size(freed)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
