"""بارگذاری کاتالوگ محصولات از فایل products.json."""
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PRODUCTS_PATH = BASE_DIR / "products.json"


def _load_data() -> dict:
    with PRODUCTS_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def get_categories() -> list[dict]:
    """لیست دسته‌بندی‌ها را برمی‌گرداند."""
    return _load_data()["categories"]


def get_category(category_id: str) -> dict | None:
    """یک دسته‌بندی را با شناسه‌اش پیدا می‌کند."""
    for category in get_categories():
        if category["id"] == category_id:
            return category
    return None


def get_products(category_id: str | None = None) -> list[dict]:
    """لیست محصولات؛ اگر دسته‌بندی داده شود، فقط محصولات همان دسته."""
    products = _load_data()["products"]
    if category_id is None:
        return products
    return [p for p in products if p["category"] == category_id]


def get_product(product_id: int) -> dict | None:
    """یک محصول را با شناسه عددی‌اش پیدا می‌کند."""
    for product in get_products():
        if product["id"] == product_id:
            return product
    return None


def format_price(price: int, currency: str = "تومان") -> str:
    """قیمت را با جداکننده هزارگان و واحد پول نمایش می‌دهد."""
    return f"{price:,} {currency}"
