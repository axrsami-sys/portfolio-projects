#!/usr/bin/env python3
"""
ابزار خط فرمان فشرده‌سازی و تغییر اندازه تصاویر
------------------------------------------------
- تغییر اندازه بر اساس عرض/ارتفاع یا درصد
- فشرده‌سازی JPEG با کیفیت قابل تنظیم
- تبدیل فرمت (JPG / PNG / WebP)
- پردازش یک فایل یا یک پوشه کامل (با زیرپوشه‌ها)
- حفظ نسبت تصویر؛ خروجی در پوشه جداگانه، فایل اصلی دست نمی‌خورد
- گزارش اندازه قبل و بعد + درصد کاهش حجم

فقط Pillow لازم است.
"""

import argparse
import sys
from pathlib import Path

from PIL import Image, UnidentifiedImageError

SUPPORTED_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tiff"}


# ---------------------------------------------------------------------------
# ابزارها
# ---------------------------------------------------------------------------

def fa_num(num) -> str:
    """عدد با ارقام فارسی و جداکننده هزارگان."""
    return f"{num:,}".replace(",", "٬").translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def human_size(size: int) -> str:
    for unit in ("بایت", "کیلوبایت", "مگابایت", "گیگابایت"):
        if size < 1024 or unit == "گیگابایت":
            return f"{size:.1f} {unit}" if unit != "بایت" else f"{size} بایت"
        size /= 1024
    return f"{size:.1f} گیگابایت"


def target_size(width: int, height: int, args) -> tuple[int, int]:
    """ابعاد هدف را از روی گزینه‌ها حساب می‌کند (نسبت تصویر حفظ می‌شود)."""
    if args.scale is not None:
        factor = args.scale / 100.0
        return max(1, round(width * factor)), max(1, round(height * factor))
    if args.width and args.height:
        # در بزرگ‌ترین بعد جا می‌شود؛ نسبت حفظ می‌شود
        scale = min(args.width / width, args.height / height)
        return max(1, round(width * scale)), max(1, round(height * scale))
    if args.width:
        scale = args.width / width
        return args.width, max(1, round(height * scale))
    if args.height:
        scale = args.height / height
        return max(1, round(width * scale)), args.height
    return width, height


def convert_format(img: Image.Image, out_format: str) -> Image.Image:
    """تبدیل حالت تصویر برای فرمت خروجی (JPEG شفافیت ندارد)."""
    if out_format == "JPEG" and img.mode in ("RGBA", "LA", "P"):
        background = Image.new("RGB", img.size, (255, 255, 255))
        alpha = img.convert("RGBA").split()[3]
        background.paste(img, mask=alpha)
        return background
    if out_format == "JPEG" and img.mode != "RGB":
        return img.convert("RGB")
    return img


def process_file(src: Path, dst: Path, args) -> tuple[int, int] | None:
    """یک فایل را پردازش می‌کند؛ (حجم قبل، حجم بعد) را برمی‌گرداند."""
    try:
        with Image.open(src) as img:
            new_w, new_h = target_size(img.width, img.height, args)
            if (new_w, new_h) != (img.width, img.height):
                img = img.resize((new_w, new_h), Image.LANCZOS)

            out_format = (args.format or img.format or "JPEG").upper()
            if out_format == "JPG":
                out_format = "JPEG"
            img = convert_format(img, out_format)

            dst.parent.mkdir(parents=True, exist_ok=True)
            save_kwargs: dict = {}
            if out_format == "JPEG":
                save_kwargs["quality"] = args.quality
                save_kwargs["optimize"] = True
            elif out_format == "PNG":
                save_kwargs["optimize"] = True
            elif out_format == "WEBP":
                save_kwargs["quality"] = args.quality
            img.save(dst, format=out_format, **save_kwargs)
    except UnidentifiedImageError:
        print(f"⚠️  رد شد (تصویر نیست): {src}", file=sys.stderr)
        return None
    except OSError as exc:
        print(f"⚠️  خطا در {src}: {exc}", file=sys.stderr)
        return None

    before = src.stat().st_size
    after = dst.stat().st_size
    saved = 100 * (1 - after / before) if before else 0
    print(
        f"✅ {src.name} → {dst.name} | "
        f"{human_size(before)} ← {human_size(after)} | "
        f"کاهش {fa_num(round(saved))}٪"
    )
    return before, after


def collect_files(path: Path, recursive: bool) -> list[Path]:
    if path.is_file():
        return [path]
    pattern = "**/*" if recursive else "*"
    return sorted(
        p for p in path.glob(pattern)
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS
    )


def output_path(src: Path, input_root: Path, out_dir: Path, args) -> Path:
    name = src.stem
    if args.suffix:
        name += args.suffix
    ext = "." + (args.format.lower() if args.format else src.suffix.lstrip(".").lower())
    if ext == ".jpg":
        ext = ".jpeg"
    try:
        rel = src.relative_to(input_root).parent
    except ValueError:
        rel = Path(".")
    return out_dir / rel / (name + ext)


# ---------------------------------------------------------------------------
# خط فرمان
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="فشرده‌سازی و تغییر اندازه تصاویر (یک فایل یا یک پوشه)",
        epilog="مثال: python img_compress.py photos -o photos-small --width 1200 --quality 75",
    )
    parser.add_argument("input", help="فایل تصویر یا پوشه ورودی")
    parser.add_argument("-o", "--output", required=True, help="پوشه خروجی")
    parser.add_argument("--width", type=int, help="عرض هدف (پیکسل)")
    parser.add_argument("--height", type=int, help="ارتفاع هدف (پیکسل)")
    parser.add_argument("--scale", type=float, help="تغییر اندازه درصدی (مثلاً 50)")
    parser.add_argument("--quality", type=int, default=80,
                        help="کیفیت JPEG/WebP از ۱ تا ۹۵ (پیش‌فرض ۸۰)")
    parser.add_argument("--format", choices=["jpg", "jpeg", "png", "webp"],
                        help="فرمت خروجی (پیش‌فرض: همان فرمت ورودی)")
    parser.add_argument("--suffix", default="_small",
                        help="پسوند نام فایل خروجی (پیش‌فرض: ‎_small)")
    parser.add_argument("-r", "--recursive", action="store_true",
                        help="پردازش زیرپوشه‌ها هم")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if not 1 <= args.quality <= 95:
        print("❌ کیفیت باید بین ۱ تا ۹۵ باشد.", file=sys.stderr)
        return 2
    if args.scale is not None and not 1 <= args.scale <= 200:
        print("❌ درصد تغییر اندازه باید بین ۱ تا ۲۰۰ باشد.", file=sys.stderr)
        return 2
    if args.width is not None and args.width <= 0:
        print("❌ عرض باید مثبت باشد.", file=sys.stderr)
        return 2
    if args.height is not None and args.height <= 0:
        print("❌ ارتفاع باید مثبت باشد.", file=sys.stderr)
        return 2

    src_path = Path(args.input)
    if not src_path.exists():
        print(f"❌ مسیر ورودی پیدا نشد: {args.input}", file=sys.stderr)
        return 2

    input_root = src_path if src_path.is_dir() else src_path.parent
    files = collect_files(src_path, args.recursive)
    if not files:
        print("❌ هیچ تصویر پشتیبانی‌شده‌ای پیدا نشد.", file=sys.stderr)
        return 1

    out_dir = Path(args.output)
    total_before = total_after = done = 0
    for src in files:
        dst = output_path(src, input_root, out_dir, args)
        result = process_file(src, dst, args)
        if result:
            total_before += result[0]
            total_after += result[1]
            done += 1

    if done == 0:
        print("❌ هیچ فایلی پردازش نشد.", file=sys.stderr)
        return 1
    saved = 100 * (1 - total_after / total_before) if total_before else 0
    print(
        f"\n📊 {fa_num(done)} فایل پردازش شد | "
        f"{human_size(total_before)} ← {human_size(total_after)} | "
        f"کاهش کلی {fa_num(round(saved))}٪"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
