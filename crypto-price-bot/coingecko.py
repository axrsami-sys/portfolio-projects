# کلاینت API عمومی و رایگان CoinGecko (بدون نیاز به کلید)
# https://www.coingecko.com/en/api — نسخه رایگان: حدود ۱۰ تا ۳۰ درخواست در دقیقه

import asyncio
import logging
import time

import aiohttp

logger = logging.getLogger("crypto-price-bot.coingecko")

BASE_URL = "https://api.coingecko.com/api/v3"
# نتایج قیمت ۶۰ ثانیه کش می‌شوند تا درخواست‌های تکراری به API نرود
CACHE_TTL = 60
# حداکثر زمان انتظار برای هر درخواست (ثانیه)
REQUEST_TIMEOUT = 15
# در صورت محدودیت نرخ (429)، این‌قدر صبر می‌کنیم و یک بار دیگر تلاش می‌کنیم
RATE_LIMIT_BACKOFF = 30


class CoinGeckoError(Exception):
    """خطای عمومی ارتباط با CoinGecko (شبکه، سرور، محدودیت نرخ و…)."""


class CoinNotFoundError(CoinGeckoError):
    """ارز درخواستی در CoinGecko پیدا نشد."""


class CoinGeckoClient:
    """کلاینت سبک CoinGecko با کش درون‌حافظه‌ای و درخواست دسته‌ای."""

    def __init__(self) -> None:
        self._session: aiohttp.ClientSession | None = None
        # کش: شناسه ارز -> (زمان دریافت، داده قیمت)
        self._cache: dict[str, tuple[float, dict]] = {}
        self._lock = asyncio.Lock()

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
            # trust_env=True تا متغیرهای محیطی پروکسی (HTTP_PROXY و…) رعایت شوند —
            # برای کاربرانی که پشت پروکسی هستند (مثلاً در ایران) لازم است.
            self._session = aiohttp.ClientSession(timeout=timeout, trust_env=True)
        return self._session

    async def close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()

    async def _fetch_prices(self, coin_ids: list[str]) -> dict[str, dict]:
        """یک درخواست دسته‌ای به /simple/price می‌فرستد (حداکثر ~۲۵۰ ارز در هر درخواست)."""
        session = await self._get_session()
        params = {
            "ids": ",".join(coin_ids),
            "vs_currencies": "usd",
            "include_24hr_change": "true",
            "include_last_updated_at": "true",
        }
        for attempt in (1, 2):
            try:
                async with session.get(f"{BASE_URL}/simple/price", params=params) as resp:
                    if resp.status == 429:
                        logger.warning("محدودیت نرخ CoinGecko (429) — تلاش دوباره پس از %s ثانیه", RATE_LIMIT_BACKOFF)
                        if attempt == 1:
                            await asyncio.sleep(RATE_LIMIT_BACKOFF)
                            continue
                        raise CoinGeckoError("محدودیت نرخ CoinGecko")
                    if resp.status != 200:
                        raise CoinGeckoError(f"پاسخ غیرمنتظره CoinGecko: HTTP {resp.status}")
                    return await resp.json()
            except aiohttp.ClientError as exc:
                raise CoinGeckoError(f"خطای شبکه در ارتباط با CoinGecko: {exc}") from exc
        raise CoinGeckoError("ارتباط با CoinGecko ناموفق بود")

    async def get_prices(self, coin_ids: list[str]) -> dict[str, dict]:
        """قیمت چند ارز را برمی‌گرداند: {شناسه: {price_usd, change_24h, ...}}.

        اول از کش استفاده می‌کند و فقط ارزهای کش‌نشده را در یک درخواست دسته‌ای می‌گیرد.
        """
        now = time.time()
        result: dict[str, dict] = {}
        missing: list[str] = []

        async with self._lock:
            for coin_id in coin_ids:
                cached = self._cache.get(coin_id)
                if cached and now - cached[0] < CACHE_TTL:
                    result[coin_id] = cached[1]
                else:
                    missing.append(coin_id)

            if missing:
                raw = await self._fetch_prices(missing)
                for coin_id in missing:
                    entry = raw.get(coin_id)
                    if entry is None or "usd" not in entry:
                        continue
                    data = {
                        "price_usd": float(entry["usd"]),
                        "change_24h": entry.get("usd_24h_change"),
                        "name": coin_id.replace("-", " ").title(),
                        "symbol": "",
                    }
                    self._cache[coin_id] = (now, data)
                    result[coin_id] = data

        return result

    async def get_price(self, coin_id: str) -> dict:
        """قیمت یک ارز را برمی‌گرداند؛ اگر ارز پیدا نشد CoinNotFoundError می‌دهد."""
        prices = await self.get_prices([coin_id])
        data = prices.get(coin_id)
        if data is None:
            raise CoinNotFoundError(f"ارز «{coin_id}» پیدا نشد")
        return data
