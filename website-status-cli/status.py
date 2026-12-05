#!/usr/bin/env python3
"""ابزار خط فرمان بررسی وضعیت وب‌سایت‌ها (فقط استاندارد پایتون)

وضعیت، زمان پاسخ، زنجیره ریدایرکت و تاریخ انقضای گواهی SSL هر آدرس را
بررسی می‌کند؛ مناسب مانیتورینگ ساده سایت مشتری یا فروشگاه بدون ابزار سنگین.

استفاده:
    python status.py https://example.com https://google.com
    python status.py --file urls.txt
    python status.py --file urls.txt --json --timeout 5
    python status.py --file urls.txt --warn-days 30

خروجی JSON برای اتصال به اسکریپت‌های دیگر، و کد خروج غیرصفر وقتی
حداقل یک سایت پایین یا دارای مشکل باشد.
"""

import argparse
import json
import socket
import ssl
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urlparse


def fa_num(n) -> str:
    """تبدیل عدد به ارقام فارسی (فقط برای نمایش در جدول)."""
    return str(n).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def check_ssl(host: str, port: int, warn_days: int) -> dict:
    """انقضای گواهی SSL را برمی‌گرداند؛ اگر بررسی ممکن نبود خالی است."""
    info = {"ssl_ok": None, "ssl_expires_in_days": None, "ssl_warning": False}
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, port), timeout=10) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as secure:
                cert = secure.getpeercert()
        info["ssl_ok"] = True
        not_after = cert.get("notAfter")
        if not_after:
            expiry = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z")
            expiry = expiry.replace(tzinfo=timezone.utc)
            days = (expiry - datetime.now(timezone.utc)).days
            info["ssl_expires_in_days"] = days
            info["ssl_warning"] = days < warn_days
    except Exception as exc:
        # بررسی ممکن نشد (مثلاً شبکه از طریق پروکسی است)؛ با «ناموفق» اشتباه نشود
        info["ssl_ok"] = None
        info["ssl_error"] = str(exc)[:80]
    return info


def check_url(raw_url: str, timeout: int, warn_days: int) -> dict:
    """یک آدرس را بررسی می‌کند و نتیجه را به صورت دیکشنری برمی‌گرداند."""
    url = raw_url.strip()
    if not url:
        return {"url": raw_url, "status": "EMPTY", "ok": False}
    if "://" not in url:
        url = "https://" + url
    parsed = urlparse(url)

    result = {
        "url": url,
        "status": "DOWN",
        "http_code": None,
        "response_ms": None,
        "final_url": url,
        "redirects": 0,
        "ok": False,
        "error": None,
    }
    result.update(check_ssl(parsed.hostname, parsed.port or 443, warn_days)
                  if parsed.scheme == "https" else
                  {"ssl_ok": None, "ssl_expires_in_days": None, "ssl_warning": False})

    opener = urllib.request.build_opener(NoRedirectHandler())
    request = urllib.request.Request(url, method="GET", headers={"User-Agent": "site-status-cli/1.0"})
    start = time.monotonic()
    try:
        with opener.open(request, timeout=timeout) as response:
            result["http_code"] = response.status
            result["final_url"] = response.geturl()
            result["redirects"] = len(response.history) if hasattr(response, "history") else 0
            result["ok"] = 200 <= response.status < 400
            result["status"] = "UP" if result["ok"] else "HTTP_" + str(response.status)
    except urllib.error.HTTPError as exc:
        result["http_code"] = exc.code
        result["final_url"] = exc.geturl()
        result["status"] = "HTTP_" + str(exc.code)
        result["ok"] = False
    except urllib.error.URLError as exc:
        result["error"] = str(exc.reason)
        result["status"] = "DOWN"
    except (socket.timeout, TimeoutError):
        result["error"] = "timeout"
        result["status"] = "TIMEOUT"
    except Exception as exc:  # خطای غیرمنتظره؛ برنامه نباید کرش کند
        result["error"] = str(exc)
        result["status"] = "ERROR"
    finally:
        result["response_ms"] = round((time.monotonic() - start) * 1000)

    if result["http_code"] is None and result["error"] is None:
        result["error"] = "unknown"
    return result


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """ریدایرکت را دنبال نمی‌کند؛ کد 3xx را مستقیم برمی‌گرداند."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def load_urls(args) -> list:
    urls = list(args.url)
    if args.file:
        with open(args.file, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    urls.append(line)
    # تکراری‌ها را حذف کن، ترتیب را حفظ کن
    seen = set()
    unique = []
    for url in urls:
        if url not in seen:
            seen.add(url)
            unique.append(url)
    return unique


def print_table(results: list) -> None:
    header = f"{'وضعیت':<10} {'زمان':>10} {'کد':>5}  آدرس"
    print(header)
    print("-" * len(header))
    for r in results:
        status = r["status"]
        ms = f"{fa_num(r['response_ms'])}ms" if r["response_ms"] is not None else "-"
        code = str(r["http_code"]) if r["http_code"] is not None else "-"
        note = ""
        if r.get("ssl_warning"):
            note = f"  ⚠ گواهی SSL تا {fa_num(r['ssl_expires_in_days'])} روز دیگر منقضی می‌شود"
        if r.get("error"):
            note = f"  ({r['error']})"
        mark = "✅" if r["ok"] else "❌"
        print(f"{mark} {status:<8} {ms:>10} {code:>5}  {r['url']}{note}")
    up = sum(1 for r in results if r["ok"])
    print(f"\n{fa_num(up)} از {fa_num(len(results))} سایت در دسترس است.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="بررسی وضعیت وب‌سایت‌ها: کد HTTP، زمان پاسخ و انقضای SSL"
    )
    parser.add_argument("url", nargs="*", help="آدرس سایت (یک یا چند آدرس)")
    parser.add_argument("--file", "-f", help="فایل متنی با یک آدرس در هر خط (خط‌های # نادیده گرفته می‌شوند)")
    parser.add_argument("--timeout", "-t", type=int, default=10, help="مهلت هر درخواست به ثانیه (پیش‌فرض ۱۰)")
    parser.add_argument("--warn-days", type=int, default=14, help="هشدار انقضای SSL اگر کمتر از این روز مانده باشد (پیش‌فرض ۱۴)")
    parser.add_argument("--json", action="store_true", help="خروجی JSON به جای جدول")
    args = parser.parse_args()

    urls = load_urls(args)
    if not urls:
        parser.error("حداقل یک آدرس بدهید یا فایل آدرس‌ها را با --file مشخص کنید.")

    results = [check_url(url, args.timeout, args.warn_days) for url in urls]

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        print_table(results)

    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
