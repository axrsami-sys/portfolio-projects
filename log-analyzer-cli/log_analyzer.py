#!/usr/bin/env python3
"""تحلیل‌گر فایل لاگ — فقط کتابخانه استاندارد پایتون.

فایل لاگ (متنی یا فرمت Apache/Nginx) را می‌خواند و گزارش می‌دهد:
تعداد خطوط، سطح خطاها، پرتکرارترین IPها و URLها، توزیع ساعتی و نمونه خطاها.

استفاده:
    python log_analyzer.py access.log
    python log_analyzer.py app.log --top 20 --json report.json
    python log_analyzer.py server.log --errors-only
"""

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime

# نمونه: 192.168.1.10 - - [02/Dec/2026:11:20:33 +0330] "GET /index.html HTTP/1.1" 200 1234
APACHE_RE = re.compile(
    r'^(?P<ip>\S+) \S+ \S+ \[(?P<time>[^\]]+)\] '
    r'"(?P<method>\S+) (?P<url>\S+) [^"]*" (?P<status>\d{3}) (?P<size>\S+)'
)
IP_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
LEVEL_RE = re.compile(r"\b(ERROR|CRITICAL|WARNING|WARN|INFO|DEBUG)\b")
URL_RE = re.compile(r'"(?:GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS) (\S+)')

LEVEL_WEIGHT = {"ERROR": 4, "CRITICAL": 5, "WARNING": 3, "WARN": 3, "INFO": 2, "DEBUG": 1}


def parse_time(raw: str):
    """زمان لاگ آپاچی را به ساعت تبدیل می‌کند؛ در صورت ناموفق بودن None."""
    try:
        return datetime.strptime(raw.split()[0], "%d/%b/%Y:%H:%M:%S")
    except (ValueError, IndexError):
        return None


def analyze(path: str, top_n: int = 10) -> dict:
    stats = {
        "file": path,
        "total_lines": 0,
        "empty_lines": 0,
        "levels": Counter(),
        "status_codes": Counter(),
        "methods": Counter(),
        "ips": Counter(),
        "urls": Counter(),
        "hours": Counter(),
        "error_samples": [],
        "unparsed_lines": 0,
    }
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\n")
            stats["total_lines"] += 1
            if not line.strip():
                stats["empty_lines"] += 1
                continue

            matched = False
            m = APACHE_RE.match(line)
            if m:
                matched = True
                stats["ips"][m.group("ip")] += 1
                stats["methods"][m.group("method")] += 1
                stats["status_codes"][m.group("status")] += 1
                stats["urls"][m.group("url")] += 1
                t = parse_time(m.group("time"))
                if t:
                    stats["hours"][t.hour] += 1
                if m.group("status").startswith(("4", "5")):
                    if len(stats["error_samples"]) < 10:
                        stats["error_samples"].append(line[:300])

            level = LEVEL_RE.search(line)
            if level:
                matched = True
                stats["levels"][level.group(1)] += 1
                if LEVEL_WEIGHT.get(level.group(1), 0) >= 4:
                    if len(stats["error_samples"]) < 10 and line not in stats["error_samples"]:
                        stats["error_samples"].append(line[:300])

            if not matched:
                for ip in IP_RE.findall(line):
                    stats["ips"][ip] += 1
                stats["unparsed_lines"] += 1

    stats["top_ips"] = stats["ips"].most_common(top_n)
    stats["top_urls"] = stats["urls"].most_common(top_n)
    stats["top_hours"] = sorted(stats["hours"].items())
    return stats


def fa_digits(text: str) -> str:
    return text.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def print_report(stats: dict, top_n: int, errors_only: bool = False) -> None:
    total = stats["total_lines"]
    print(f"📄 فایل: {stats['file']}")
    print(f"📝 تعداد خطوط: {fa_digits(str(total))} (خالی: {fa_digits(str(stats['empty_lines']))})")

    if stats["levels"]:
        print("\n📊 سطح پیام‌ها:")
        for level, count in stats["levels"].most_common():
            pct = count / total * 100 if total else 0
            bar = "█" * max(1, int(pct / 2))
            print(f"  {level:<9} {fa_digits(str(count)):>8}  {pct:5.1f}% {bar}")

    if stats["status_codes"] and not errors_only:
        print("\n🌐 کدهای وضعیت HTTP:")
        for code, count in stats["status_codes"].most_common():
            pct = count / total * 100 if total else 0
            print(f"  {code}: {fa_digits(str(count))} ({pct:.1f}%)")

    if stats["methods"] and not errors_only:
        print("\n🔧 متدهای HTTP:")
        for method, count in stats["methods"].most_common():
            print(f"  {method}: {fa_digits(str(count))}")

    if stats["top_ips"]:
        print(f"\n🏆 {fa_digits(str(top_n))} آی‌پی پرتکرار:")
        for ip, count in stats["top_ips"]:
            print(f"  {ip:<16} {fa_digits(str(count))}")

    if stats["top_urls"] and not errors_only:
        print(f"\n🔗 {fa_digits(str(top_n))} آدرس پرتکرار:")
        for url, count in stats["top_urls"]:
            print(f"  {fa_digits(str(count)):>6}  {url}")

    if stats["top_hours"] and not errors_only:
        print("\n🕐 توزیع ساعتی درخواست‌ها:")
        peak = max(stats["top_hours"], key=lambda x: x[1])[1] if stats["top_hours"] else 0
        for hour, count in stats["top_hours"]:
            bar = "█" * max(1, int(count / peak * 30)) if peak else ""
            print(f"  {hour:02d}:00  {fa_digits(str(count)):>6}  {bar}")

    if stats["error_samples"]:
        print(f"\n❌ نمونه خطاها ({fa_digits(str(len(stats['error_samples'])))} مورد):")
        for sample in stats["error_samples"]:
            print(f"  • {sample}")

    if stats["unparsed_lines"]:
        print(
            f"\n⚠️ خطوط بدون قالب شناخته‌شده: "
            f"{fa_digits(str(stats['unparsed_lines']))}"
        )


def to_jsonable(stats: dict) -> dict:
    return {
        "file": stats["file"],
        "total_lines": stats["total_lines"],
        "empty_lines": stats["empty_lines"],
        "levels": dict(stats["levels"]),
        "status_codes": dict(stats["status_codes"]),
        "methods": dict(stats["methods"]),
        "top_ips": stats["top_ips"],
        "top_urls": stats["top_urls"],
        "hourly": dict(stats["top_hours"]),
        "error_samples": stats["error_samples"],
        "unparsed_lines": stats["unparsed_lines"],
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="تحلیل فایل لاگ: سطح خطاها، IPها، URLها و توزیع ساعتی"
    )
    parser.add_argument("logfile", help="مسیر فایل لاگ")
    parser.add_argument("--top", type=int, default=10, help="تعداد آیتم‌های برتر (پیش‌فرض: 10)")
    parser.add_argument("--json", dest="json_out", help="ذخیره گزارش به‌صورت JSON در این مسیر")
    parser.add_argument("--errors-only", action="store_true", help="فقط خطاها و IPها را نشان بده")
    args = parser.parse_args(argv)

    try:
        stats = analyze(args.logfile, args.top)
    except FileNotFoundError:
        print(f"خطا: فایل «{args.logfile}» پیدا نشد.", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"خطا در خواندن فایل: {exc}", file=sys.stderr)
        return 1

    if args.json_out:
        try:
            with open(args.json_out, "w", encoding="utf-8") as f:
                json.dump(to_jsonable(stats), f, ensure_ascii=False, indent=2)
            print(f"✅ گزارش JSON در «{args.json_out}» ذخیره شد.")
        except OSError as exc:
            print(f"خطا در نوشتن JSON: {exc}", file=sys.stderr)
            return 1
    else:
        print_report(stats, args.top, args.errors_only)
    return 0


if __name__ == "__main__":
    sys.exit(main())
