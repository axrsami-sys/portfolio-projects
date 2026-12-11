# ابزار ساخت QR کد 📱

ابزار خط فرمان ساخت کد QR برای لینک، متن، وای‌فای، پیامک و کارت ویزیت — مناسب فروشگاه‌ها، رستوران‌ها و کارت‌های ویزیت.

## امکانات

- ساخت QR از هر متن یا لینک
- QR اتصال به وای‌فای (با اسکن، گوشی مستقیم وصل می‌شود)
- QR کارت ویزیت (vCard) با نام، موبایل، ایمیل و شرکت
- QR پیامک آماده به شماره مشخص
- حالت دسته‌ای: ساخت چند QR از یک فایل متنی
- خروجی PNG یا SVG با رنگ دلخواه
- حالت تعاملی (بدون آرگومان، متن را می‌پرسد)

## اجرا

```bash
pip install -r requirements.txt

# لینک ساده
python qr_gen.py "https://example.com" -o qrcode.png

# وای‌فای
python qr_gen.py --wifi "MyWiFi" --wifi-password "secret123" -o wifi.png

# کارت ویزیت
python qr_gen.py --vcard "علی رضایی" --phone 09123456789 --email ali@example.com -o card.png

# خروجی SVG با رنگ دلخواه
python qr_gen.py "https://example.com" -o qrcode.svg --fill darkblue

# دسته‌ای از فایل
python qr_gen.py --batch sample.txt --out-dir codes/
```

## قالب فایل دسته‌ای

هر خط یک QR؛ قالب `نام فایل | متن`:

```
website|https://example.com
phone|tel:+989123456789
```

## نیازمندی‌ها

- Python 3.10+
- qrcode و Pillow
