"""ابزار خط فرمان ساخت QR کد — متن، لینک، وای‌فای، شماره تماس و کارت ویزیت.

اجرا:
    pip install -r requirements.txt
    python qr_gen.py "https://example.com" -o qrcode.png
    python qr_gen.py --wifi "MyWiFi" --wifi-password "secret123" -o wifi.png
    python qr_gen.py --vcard "علی رضایی" --phone 09123456789 -o card.png
    python qr_gen.py --batch links.txt --out-dir codes/

بدون هیچ آرگومانی، متن را به‌صورت تعاملی می‌پرسد.
"""

import argparse
import sys
from pathlib import Path

import qrcode
from qrcode.constants import ERROR_CORRECT_M
from qrcode.image.svg import SvgImage


def build_qr(data: str, error_correction: int = ERROR_CORRECT_M) -> qrcode.QRCode:
    qr = qrcode.QRCode(
        error_correction=error_correction,
        box_size=10,
        border=4,
    )
    qr.add_data(data)
    qr.make(fit=True)
    return qr


def save_qr(data: str, output: Path, fill: str = "black",
            back: str = "white") -> Path:
    """QR را می‌سازد و بر اساس پسوند (png/svg) ذخیره می‌کند."""
    qr = build_qr(data)
    if output.suffix.lower() == ".svg":
        img = qr.make_image(image_factory=SvgImage)
        with open(output, "wb") as f:
            img.save(f)
    else:
        img = qr.make_image(fill_color=fill, back_color=back)
        img.save(output)
    return output


def wifi_payload(ssid: str, password: str | None, security: str,
                 hidden: bool = False) -> str:
    """ساخت رشته استاندارد WIFI: برای اتصال سریع با اسکن."""
    security = security.upper()
    if security not in {"WPA", "WEP", "NOPASS"}:
        raise ValueError("نوع امنیت وای‌فای باید WPA یا WEP یا NOPASS باشد.")
    pwd = password or ""
    return f"WIFI:T:{security};S:{ssid};P:{pwd};H:{str(hidden).lower()};;"


def vcard_payload(name: str, phone: str | None, email: str | None,
                  org: str | None) -> str:
    lines = ["BEGIN:VCARD", "VERSION:3.0", f"FN:{name}"]
    if phone:
        lines.append(f"TEL;TYPE=CELL:{phone}")
    if email:
        lines.append(f"EMAIL:{email}")
    if org:
        lines.append(f"ORG:{org}")
    lines.append("END:VCARD")
    return "\n".join(lines)


def sms_payload(phone: str, body: str | None) -> str:
    return f"SMSTO:{phone}:{body or ''}"


def read_batch_file(path: Path) -> list[tuple[str, str]]:
    """هر خط فایل: «متن» یا «نام فایل خروجی | متن» — خط خالی و # نادیده گرفته می‌شود."""
    jobs = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "|" in line:
            name, text = line.split("|", 1)
            jobs.append((name.strip(), text.strip()))
        else:
            jobs.append((f"qr_{len(jobs) + 1}", line))
    return jobs


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="ساخت QR کد از متن، لینک، وای‌فای یا کارت ویزیت"
    )
    parser.add_argument("text", nargs="?", help="متن یا لینک برای کد QR")
    parser.add_argument("-o", "--output", default="qrcode.png",
                        help="مسیر فایل خروجی (پیش‌فرض: qrcode.png)")
    parser.add_argument("--fill", default="black", help="رنگ کد (پیش‌فرض: black)")
    parser.add_argument("--back", default="white",
                        help="رنگ پس‌زمینه (پیش‌فرض: white)")
    parser.add_argument("--wifi", metavar="SSID",
                        help="ساخت QR اتصال به وای‌فای با این نام شبکه")
    parser.add_argument("--wifi-password", default="",
                        help="رمز وای‌فای (با --wifi)")
    parser.add_argument("--wifi-security", default="WPA",
                        choices=["WPA", "WEP", "NOPASS"],
                        help="نوع امنیت وای‌فای (پیش‌فرض: WPA)")
    parser.add_argument("--wifi-hidden", action="store_true",
                        help="شبکه مخفی است")
    parser.add_argument("--vcard", metavar="NAME",
                        help="ساخت کارت ویزیت با این نام")
    parser.add_argument("--phone", help="شماره موبایل (برای vCard یا پیامک)")
    parser.add_argument("--email", help="ایمیل (برای vCard)")
    parser.add_argument("--org", help="نام شرکت/سازمان (برای vCard)")
    parser.add_argument("--sms", action="store_true",
                        help="ساخت QR پیامک به شماره --phone")
    parser.add_argument("--batch", type=Path,
                        help="فایل متنی با چند متن (هر خط یک QR)")
    parser.add_argument("--out-dir", type=Path, default=Path("codes"),
                        help="پوشه خروجی حالت دسته‌ای (پیش‌فرض: codes)")
    return parser.parse_args(argv)


def resolve_payload(args: argparse.Namespace) -> str:
    if args.wifi:
        return wifi_payload(args.wifi, args.wifi_password,
                            args.wifi_security, args.wifi_hidden)
    if args.vcard:
        return vcard_payload(args.vcard, args.phone, args.email, args.org)
    if args.sms:
        if not args.phone:
            raise ValueError("برای پیامک، --phone لازم است.")
        return sms_payload(args.phone, args.text)
    if args.text:
        return args.text
    raise ValueError("متنی برای ساخت QR داده نشده است.")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    if args.batch:
        if not args.batch.exists():
            print(f"فایل پیدا نشد: {args.batch}", file=sys.stderr)
            return 1
        jobs = read_batch_file(args.batch)
        if not jobs:
            print("فایل دسته‌ای خالی است.", file=sys.stderr)
            return 1
        args.out_dir.mkdir(parents=True, exist_ok=True)
        for name, text in jobs:
            output = args.out_dir / f"{name}.png"
            save_qr(text, output, fill=args.fill, back=args.back)
            print(f"ساخته شد: {output}")
        print(f"تمام شد: {len(jobs)} کد QR در {args.out_dir}")
        return 0

    try:
        payload = resolve_payload(args)
    except ValueError as exc:
        if not args.text and not (args.wifi or args.vcard or args.sms):
            # حالت تعاملی
            text = input("متن یا لینک QR را بنویسید: ").strip()
            if not text:
                print("متنی وارد نشد.", file=sys.stderr)
                return 1
            payload = text
        else:
            print(f"خطا: {exc}", file=sys.stderr)
            return 1

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    save_qr(payload, output, fill=args.fill, back=args.back)
    print(f"ساخته شد: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
