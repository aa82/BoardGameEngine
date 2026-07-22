# گزارش تست واقعی کاتان V12

تاریخ اجرای بسته نهایی: ۲۰۲۶-۰۷-۲۱

## تست‌های خودکار

```text
pytest -q
116 passed
```

این تعداد شامل تمام تست‌های قبلی انجین و تست‌های جدید کاتان است.

پوشش مهم کاتان:

- توپولوژی ۱۹ Hex، ۵۴ رأس و ۷۲ یال
- Seed قطعی
- عدم مجاورت ۶ و ۸
- Snake Setup
- قانون فاصله آبادی
- اتصال جاده
- Longest Road در مسیر، Cycle، Branch و قطع توسط حریف
- تولید منابع و کمبود بانک
- عدد ۷ و Discard
- راهزن و سرقت
- هزینه ساخت‌ها
- Trade بانک، بندر و بازیکن
- Development Cardها و کارت تازه‌خریداری‌شده
- Largest Army، Hidden Victory Point و برد ۱۰ امتیازی
- Privacy در Player View
- SQLite Restore
- Rollback در خطای Store
- Idempotency و State Version
- ثابت‌ماندن مختصات Board
- نمایش گزارش پایان بازی
- سرو SVG با Cache غیرفعال

## بررسی ساختاری

```text
Blueprint validation: 0 error
JSON parse: 32/32 files valid
python -m compileall: PASS
node --check miniapp.js: PASS
```

## تست Chromium واقعی

فایل:

```text
tools/browser_tests/catan_smoke.py
```

سناریوی اجراشده:

1. ساخت بازی سه‌نفره
2. کلیک واقعی آبادی اول
3. کلیک واقعی جاده اول
4. تکمیل Setup
5. Force Dice و Roll
6. تولید Resource
7. پیشنهاد و نهایی‌سازی Trade
8. ساخت جاده با کلیک واقعی روی Edge
9. مقایسه Style و مختصات هر ۱۹ Hex قبل و بعد از Actionها
10. بررسی نمایش دو Dice

نتیجه:

```text
PASS — مختصات هر ۱۹ Hex کاملاً ثابت ماند.
```

به‌دلیل محدودیت شبکه Sandbox، Fetchهای مرورگر به Flask Test Client درون Process هدایت شدند؛ DOM، JavaScript، CSS و کلیک‌ها در Chromium واقعی اجرا شدند.
