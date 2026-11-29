#!/usr/bin/env python3
"""ابزار خط فرمان ساخت رمز عبور قوی (فقط کتابخانه استاندارد پایتون).

قابلیت‌ها:
- ساخت رمز عبور تصادفی با ماژول secrets (امن از نظر رمزنگاری)
- طول، تعداد و مجموعه کاراکترها قابل تنظیم (حروف کوچک/بزرگ، عدد، نماد)
- حذف کاراکترهای شبیه‌به‌هم (مثل l و 1 و O و 0) با --no-ambiguous
- حالت عبارت عبور (passphrase): چند کلمه تصادفی با جداکننده
- سنجش قدرت رمز (entropy) و امتیازدهی به آن
- بررسی رمز در برابر فهرست رمزهای رایج (۱۰۰ رمز پرتکرار)
- خروجی JSON یا متنی، و ذخیره اختیاری در فایل

مثال‌ها:
    python password_gen.py                      # یک رمز ۱۶ کاراکتری
    python password_gen.py -l 24 -n 5           # پنج رمز ۲۴ کاراکتری
    python password_gen.py --no-symbols --no-ambiguous
    python password_gen.py --passphrase -w 5    # عبارت عبور ۵ کلمه‌ای
    python password_gen.py --check 'MyPass123'  # سنجش قدرت یک رمز
    python password_gen.py -l 20 -o passwords.txt
"""

import argparse
import json
import math
import random
import secrets
import string
import sys

LOWER = string.ascii_lowercase
UPPER = string.ascii_uppercase
DIGITS = string.digits
SYMBOLS = "!@#$%^&*()-_=+[]{};:,.<>?"

# کاراکترهایی که در فونت‌ها شبیه هم دیده می‌شوند.
AMBIGUOUS = set("l1I|O0")

# فهرست کوتاهی از رمزهای خیلی رایج (بر اساس افشاگری‌های عمومی).
COMMON_PASSWORDS = {
    "123456", "123456789", "12345678", "12345", "1234567", "1234567890",
    "password", "qwerty", "abc123", "111111", "123123", "admin", "letmein",
    "welcome", "monkey", "dragon", "football", "iloveyou", "master",
    "sunshine", "princess", "qwertyuiop", "superman", "ashley", "bailey",
    "passw0rd", "shadow", "123321", "654321", "charlie", "aa123456",
    "donald", "password1", "qwerty123", "michael", "jesus", "696969",
    "000000", "1qaz2wsx", "qazwsx", "admin123", "1234", "123",
}

# واژه‌های کوتاه برای عبارت عبور (فقط برای نمونه؛ در استفاده واقعی
# می‌توانید فایل words.txt خودتان را با --wordlist بدهید).
DEFAULT_WORDS = [
    "apple", "river", "cloud", "stone", "light", "ocean", "forest",
    "tiger", "eagle", "moon", "star", "wind", "rain", "snow", "fire",
    "earth", "music", "dream", "brave", "happy", "swift", "calm",
    "gold", "silver", "copper", "iron", "amber", "coral", "jade",
    "maple", "cedar", "birch", "lotus", "rose", "iris", "sage",
    "acorn", "anchor", "arrow", "atlas", "aurora", "baker", "bamboo",
    "banana", "beacon", "beaver", "berry", "blade", "blaze", "bloom",
    "board", "brave", "bridge", "bronze", "brook", "cactus", "camel",
    "candle", "canyon", "castle", "cedar", "cherry", "chess", "citrus",
    "cliff", "clover", "cobra", "comet", "coral", "coyote", "crane",
    "crown", "crystal", "daisy", "dancer", "delta", "desert", "diamond",
    "dolphin", "dragon", "drift", "eagle", "ember", "engine", "falcon",
    "feather", "fern", "flame", "flint", "flower", "forest", "fox",
    "frost", "galaxy", "garden", "garnet", "giant", "ginger", "glacier",
    "globe", "granite", "grape", "grove", "guitar", "harbor", "hawk",
    "hazel", "heron", "honey", "horizon", "horse", "hunter", "indigo",
    "island", "ivory", "jasper", "jungle", "kangaroo", "kite", "koala",
    "lagoon", "lantern", "lavender", "lemon", "leopard", "liberty",
    "lilac", "lion", "lizard", "llama", "lotus", "lunar", "mango",
    "marble", "meadow", "melon", "mercury", "mermaid", "meteor",
    "midnight", "mint", "mist", "mocha", "mosaic", "mountain", "mouse",
    "nectar", "needle", "nebula", "noble", "noodle", "north", "nova",
    "oak", "obsidian", "olive", "onyx", "opal", "orchid", "otter",
    "oyster", "panda", "papaya", "peach", "peacock", "pearl", "pegasus",
    "pepper", "phoenix", "piano", "pirate", "planet", "plasma", "plaza",
    "pluto", "poppy", "prairie", "prism", "puma", "puzzle", "quartz",
    "quiver", "rabbit", "radar", "rainbow", "raven", "reef", "rocket",
    "ruby", "saddle", "saffron", "sailor", "salmon", "sapphire", "scarf",
    "scooter", "scout", "shadow", "shark", "shield", "silver", "singer",
    "skater", "slate", "sleet", "solar", "sonic", "sparrow", "sphinx",
    "spice", "spiral", "spirit", "spring", "squirrel", "stella", "storm",
    "summit", "sunset", "surfer", "swan", "swoop", "tango", "tiger",
    "timber", "topaz", "tornado", "tower", "trail", "travel", "treasure",
    "tulip", "tundra", "turbo", "turtle", "twilight", "ultra", "umber",
    "unicorn", "valley", "velvet", "venus", "violet", "violin", "viper",
    "volcano", "voyage", "walnut", "wander", "warrior", "water", "wave",
    "weaver", "willow", "winter", "wisdom", "wizard", "wolf", "wonder",
    "yacht", "yellow", "yoga", "youth", "zebra", "zephyr", "zenith",
    "zinc", "zodiac",
]


def build_charset(use_lower=True, use_upper=True, use_digits=True,
                  use_symbols=True, no_ambiguous=False) -> str:
    charset = ""
    if use_lower:
        charset += LOWER
    if use_upper:
        charset += UPPER
    if use_digits:
        charset += DIGITS
    if use_symbols:
        charset += SYMBOLS
    if no_ambiguous:
        charset = "".join(c for c in charset if c not in AMBIGUOUS)
    if not charset:
        raise ValueError("حداقل یک گروه کاراکتر باید فعال باشد.")
    return charset


def generate_password(length: int, charset: str) -> str:
    return "".join(secrets.choice(charset) for _ in range(length))


def generate_passphrase(words: list[str], count: int, separator: str,
                        capitalize: bool, add_number: bool) -> str:
    rng = random.SystemRandom()
    picked = [rng.choice(words) for _ in range(count)]
    if capitalize:
        picked = [w.capitalize() for w in picked]
    phrase = separator.join(picked)
    if add_number:
        phrase += separator + str(rng.randint(10, 99))
    return phrase


def entropy_bits(password: str, charset_size: int) -> float:
    if charset_size <= 1:
        return 0.0
    return len(password) * math.log2(charset_size)


def detect_charset_size(password: str) -> int:
    size = 0
    if any(c in LOWER for c in password):
        size += len(LOWER)
    if any(c in UPPER for c in password):
        size += len(UPPER)
    if any(c in DIGITS for c in password):
        size += len(DIGITS)
    if any(c not in LOWER + UPPER + DIGITS for c in password):
        size += len(SYMBOLS)
    return size


def strength_label(bits: float) -> str:
    if bits < 28:
        return "خیلی ضعیف"
    if bits < 36:
        return "ضعیف"
    if bits < 60:
        return "متوسط"
    if bits < 80:
        return "قوی"
    return "خیلی قوی"


def check_password(password: str) -> dict:
    size = detect_charset_size(password)
    bits = entropy_bits(password, size)
    warnings = []
    if password.lower() in COMMON_PASSWORDS:
        warnings.append("این رمز در فهرست رمزهای خیلی رایج است!")
    if len(password) < 8:
        warnings.append("رمز کوتاه‌تر از ۸ کاراکتر است.")
    if password.isalpha() or password.isdigit():
        warnings.append("رمز فقط از یک نوع کاراکتر ساخته شده است.")
    return {
        "password": password,
        "length": len(password),
        "charset_size": size,
        "entropy_bits": round(bits, 1),
        "strength": strength_label(bits),
        "warnings": warnings,
    }


def load_wordlist(path: str) -> list[str]:
    with open(path, encoding="utf-8") as f:
        words = [line.strip() for line in f if line.strip() and not line.startswith("#")]
    if len(words) < 10:
        raise ValueError("فایل واژه‌ها باید حداقل ۱۰ واژه داشته باشد.")
    return words


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="ساخت رمز عبور قوی و سنجش قدرت رمز"
    )
    parser.add_argument("-l", "--length", type=int, default=16,
                        help="طول رمز (پیش‌فرض: 16)")
    parser.add_argument("-n", "--count", type=int, default=1,
                        help="تعداد رمزها (پیش‌فرض: 1)")
    parser.add_argument("--no-lower", action="store_true", help="بدون حروف کوچک")
    parser.add_argument("--no-upper", action="store_true", help="بدون حروف بزرگ")
    parser.add_argument("--no-digits", action="store_true", help="بدون عدد")
    parser.add_argument("--no-symbols", action="store_true", help="بدون نماد")
    parser.add_argument("--no-ambiguous", action="store_true",
                        help="حذف کاراکترهای شبیه‌به‌هم (l, 1, O, 0)")
    parser.add_argument("--passphrase", action="store_true",
                        help="ساخت عبارت عبور از چند کلمه")
    parser.add_argument("-w", "--words", type=int, default=4,
                        help="تعداد کلمات عبارت عبور (پیش‌فرض: 4)")
    parser.add_argument("--separator", default="-",
                        help="جداکننده کلمات (پیش‌فرض: -)")
    parser.add_argument("--capitalize", action="store_true",
                        help="بزرگ‌کردن حرف اول کلمات")
    parser.add_argument("--add-number", action="store_true",
                        help="افزودن عدد دو رقمی به انتهای عبارت عبور")
    parser.add_argument("--wordlist", help="مسیر فایل واژه‌ها (یک واژه در هر خط)")
    parser.add_argument("--check", metavar="PASSWORD",
                        help="سنجش قدرت یک رمز به‌جای ساخت رمز")
    parser.add_argument("--json", action="store_true", help="خروجی JSON")
    parser.add_argument("-o", "--output", help="ذخیره رمزها در فایل")
    args = parser.parse_args(argv)

    if args.check is not None:
        result = check_password(args.check)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(f"رمز: {result['password']}")
            print(f"طول: {result['length']} کاراکتر")
            print(f"آنتروپی: {result['entropy_bits']} بیت — {result['strength']}")
            for w in result["warnings"]:
                print(f"⚠️  {w}")
        return 0

    if args.length < 4 or args.length > 128:
        print("خطا: طول رمز باید بین ۴ تا ۱۲۸ باشد.", file=sys.stderr)
        return 2
    if args.count < 1 or args.count > 100:
        print("خطا: تعداد رمزها باید بین ۱ تا ۱۰۰ باشد.", file=sys.stderr)
        return 2

    if args.passphrase:
        words = load_wordlist(args.wordlist) if args.wordlist else DEFAULT_WORDS
        words = sorted(set(words))  # حذف واژه‌های تکراری
        results = [
            generate_passphrase(words, args.words, args.separator,
                                args.capitalize, args.add_number)
            for _ in range(args.count)
        ]
        charset_size = len(words)  # برای محاسبه آنتروپی عبارت عبور
        infos = [
            {"password": p,
             "entropy_bits": round(args.words * math.log2(len(words)), 1),
             "strength": strength_label(args.words * math.log2(len(words)))}
            for p in results
        ]
    else:
        try:
            charset = build_charset(
                use_lower=not args.no_lower,
                use_upper=not args.no_upper,
                use_digits=not args.no_digits,
                use_symbols=not args.no_symbols,
                no_ambiguous=args.no_ambiguous,
            )
        except ValueError as exc:
            print(f"خطا: {exc}", file=sys.stderr)
            return 2
        results = [generate_password(args.length, charset) for _ in range(args.count)]
        infos = [
            {"password": p,
             "entropy_bits": round(entropy_bits(p, len(charset)), 1),
             "strength": strength_label(entropy_bits(p, len(charset)))}
            for p in results
        ]

    if args.json:
        print(json.dumps(infos, ensure_ascii=False, indent=2))
    else:
        for info in infos:
            print(f"{info['password']}  ({info['entropy_bits']} بیت، {info['strength']})")

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write("\n".join(results) + "\n")
        print(f"💾 {len(results)} رمز در {args.output} ذخیره شد.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
