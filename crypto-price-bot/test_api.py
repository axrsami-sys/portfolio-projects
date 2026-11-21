"""اسکریپت تست سریع API عمومی CoinGecko (بدون نیاز به نصب هیچ کتابخانه‌ای).

اجرا:
    python3 test_api.py

یک قیمت واقعی از CoinGecko می‌گیرد و چاپ می‌کند؛ برای اطمینان از سالم بودن
اتصال به API قبل از اجرای ربات.
"""

import json
import urllib.request

API_URL = (
    "https://api.coingecko.com/api/v3/simple/price"
    "?ids=bitcoin,ethereum&vs_currencies=usd&include_24hr_change=true"
)


def main() -> None:
    request = urllib.request.Request(API_URL, headers={"User-Agent": "crypto-price-bot-test/1.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        data = json.loads(response.read().decode("utf-8"))

    for coin_id, info in data.items():
        price = info["usd"]
        change = info.get("usd_24h_change")
        change_text = f"{change:+.2f}%" if change is not None else "نامشخص"
        print(f"{coin_id}: ${price:,.2f} — تغییر ۲۴ ساعته: {change_text}")

    print("✅ اتصال به CoinGecko موفق بود.")


if __name__ == "__main__":
    main()
