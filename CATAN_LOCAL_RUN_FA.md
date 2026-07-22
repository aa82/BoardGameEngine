# اجرای محلی کاتان V12

## نصب

در PowerShell یا CMD وارد پوشه‌ای شو که `main.py` داخل آن است:

```cmd
cd /d "PATH_TO_PROJECT"
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## اجرای GUI Debugger

```cmd
python -m tools.gui_debugger
```

آدرسی که در Terminal چاپ می‌شود را باز کن. معمولاً:

```text
http://127.0.0.1:5001/
```

در Debugger:

1. بازی `Catan Base` را انتخاب کن.
2. تعداد بازیکنان را ۳ یا ۴ بگذار.
3. بازی را بساز.
4. با Player Switcher بین بازیکنان جابه‌جا شو.
5. میزبان `شروع کاتان` را بزند.
6. آبادی و جاده اولیه را مستقیم روی Board انتخاب کن.

ابزارهای `Force Dice` و `Give Resource` فقط وقتی Debug Mode روشن باشد نمایش داده و در Server پذیرفته می‌شوند.

## اجرای تست‌ها

```cmd
python -m pytest -q
```

برای تست واقعی DOM با Chromium:

```cmd
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
set CHROMIUM_PATH=C:\Path\To\chromium.exe
python tools\browser_tests\catan_smoke.py
```

اگر Chromium در PATH استاندارد سیستم باشد، متغیر `CHROMIUM_PATH` لازم نیست.

## Reset دیتابیس Debugger

برای شروع کاملاً تازه، برنامه را ببند و فایل زیر را حذف کن:

```text
data/gui_debugger.sqlite3
```

این فایل داخل ZIP نهایی قرار نگرفته است و هنگام اجرا دوباره ساخته می‌شود.
