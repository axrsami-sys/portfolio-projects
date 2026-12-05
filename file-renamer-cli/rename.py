#!/usr/bin/env python3
"""تغییر نام دسته‌ای فایل‌ها — ابزار خط فرمان (فقط استاندارد پایتون).

پیشوند/پسوند، جایگزینی متن، شماره‌گذاری با صفرهای پیش‌فرض،
الگوی نام با {n} و {name}، فیلتر پسوند، حالت خشک (پیش‌نمایش بدون تغییر)
و جلوگیری از بازنویسی فایل‌های موجود.
"""

import argparse
import os
import re
import sys
from pathlib import Path


def build_new_name(
    name: str,
    index: int,
    args: argparse.Namespace,
) -> str:
    stem, ext = os.path.splitext(name)
    new_stem = stem

    if args.replace:
        old, new = args.replace
        new_stem = new_stem.replace(old, new)

    if args.regex_replace:
        pattern, repl = args.regex_replace
        new_stem = re.sub(pattern, repl, new_stem)

    if args.lower:
        new_stem = new_stem.lower()
    if args.upper:
        new_stem = new_stem.upper()
    if args.spaces:
        new_stem = re.sub(r"\s+", args.spaces, new_stem.strip())

    if args.pattern:
        num = str(index).zfill(args.pad)
        new_stem = args.pattern.format(n=num, name=new_stem)

    if args.prefix:
        new_stem = args.prefix + new_stem
    if args.suffix:
        new_stem = new_stem + args.suffix

    return new_stem + ext


def collect_files(directory: Path, args: argparse.Namespace) -> list[Path]:
    if args.recursive:
        files = [p for p in directory.rglob("*") if p.is_file()]
    else:
        files = [p for p in directory.iterdir() if p.is_file()]
    if args.ext:
        wanted = {e.lower().lstrip(".") for e in args.ext}
        files = [p for p in files if p.suffix.lower().lstrip(".") in wanted]
    if args.match:
        rx = re.compile(args.match)
        files = [p for p in files if rx.search(p.name)]
    return sorted(files)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="تغییر نام دسته‌ای فایل‌ها (پیش‌نمایش با --dry-run)"
    )
    parser.add_argument("directory", help="پوشه‌ای که فایل‌ها در آن هستند")
    parser.add_argument("--prefix", help="پیشوند به ابتدای نام فایل")
    parser.add_argument("--suffix", help="پسوند به انتهای نام فایل (قبل از پسوند فایل)")
    parser.add_argument(
        "--replace",
        nargs=2,
        metavar=("OLD", "NEW"),
        help="جایگزینی متن در نام فایل",
    )
    parser.add_argument(
        "--regex-replace",
        nargs=2,
        metavar=("PATTERN", "REPL"),
        help="جایگزینی با عبارت باقاعده (regex)",
    )
    parser.add_argument(
        "--pattern",
        help="الگوی نام جدید؛ {n} شماره و {name} نام فعلی است. مثال: 'photo-{n}'",
    )
    parser.add_argument("--start", type=int, default=1, help="شماره شروع (پیش‌فرض: 1)")
    parser.add_argument("--pad", type=int, default=3, help="تعداد ارقام شماره (پیش‌فرض: 3)")
    parser.add_argument("--lower", action="store_true", help="نام‌ها را کوچک کنید")
    parser.add_argument("--upper", action="store_true", help="نام‌ها را بزرگ کنید")
    parser.add_argument(
        "--spaces",
        metavar="CHAR",
        help="جایگزینی فاصله‌ها با کاراکتر داده‌شده (مثلاً _ یا -)",
    )
    parser.add_argument("--ext", nargs="+", help="فقط این پسوندها (مثلاً jpg png)")
    parser.add_argument("--match", help="فقط فایل‌هایی که نامشان با این regex می‌خواند")
    parser.add_argument("-r", "--recursive", action="store_true", help="شامل زیرپوشه‌ها")
    parser.add_argument(
        "--dry-run", action="store_true", help="فقط پیش‌نمایش؛ هیچ فایلی تغییر نمی‌کند"
    )
    parser.add_argument(
        "-y", "--yes", action="store_true", help="بدون پرسیدن تأیید، تغییر نام بدهید"
    )
    args = parser.parse_args(argv)

    if not any(
        [
            args.prefix,
            args.suffix,
            args.replace,
            args.regex_replace,
            args.pattern,
            args.lower,
            args.upper,
            args.spaces,
        ]
    ):
        parser.error("حداقل یک عملیات تغییر نام لازم است (مثل --prefix یا --pattern)")

    directory = Path(args.directory)
    if not directory.is_dir():
        print(f"خطا: پوشه «{directory}» پیدا نشد.", file=sys.stderr)
        return 1

    files = collect_files(directory, args)
    if not files:
        print("هیچ فایلی مطابق شرایط پیدا نشد.")
        return 0

    planned: list[tuple[Path, Path]] = []
    seen_targets: set[str] = set()
    for i, path in enumerate(files, start=args.start):
        new_name = build_new_name(path.name, i, args)
        target = path.with_name(new_name)
        if target == path:
            continue
        if target.exists() or str(target).lower() in seen_targets:
            print(f"رد شد (مقصد موجود است): {path.name} -> {new_name}")
            continue
        seen_targets.add(str(target).lower())
        planned.append((path, target))

    if not planned:
        print("هیچ تغییری لازم نیست.")
        return 0

    for src, dst in planned:
        print(f"{src.name}  ->  {dst.name}")

    if args.dry_run:
        print(f"\nپیش‌نمایش: {len(planned)} فایل (بدون تغییر).")
        return 0

    if not args.yes:
        answer = input(f"\n{len(planned)} فایل تغییر نام داده شود؟ [y/N] ").strip().lower()
        if answer not in ("y", "yes", "بله"):
            print("لغو شد.")
            return 0

    done = 0
    for src, dst in planned:
        try:
            src.rename(dst)
            done += 1
        except OSError as exc:
            print(f"خطا در تغییر نام {src.name}: {exc}", file=sys.stderr)
    print(f"\nانجام شد: {done} فایل از {len(planned)} فایل.")
    return 0 if done == len(planned) else 2


if __name__ == "__main__":
    raise SystemExit(main())
