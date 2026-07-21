# تغییرات V11.3 — Interactive SET

## انتخاب مستقیم کارت‌ها

در `component_scene` قرارداد عمومی انتخاب چند شیء اضافه شد. بازی SET از این قرارداد استفاده می‌کند:

```text
کلیک روی کارت اول
→ کلیک روی کارت دوم
→ کلیک روی کارت سوم
→ ثبت SET
```

قابلیت‌ها:

- هایلایت کارت انتخاب‌شده
- علامت تیک روی کارت
- شمارنده `0/3` تا `3/3`
- دکمه پاک‌کردن انتخاب
- فعال‌شدن دکمه ثبت فقط پس از انتخاب سه کارت
- پشتیبانی از Keyboard با `Enter` و `Space`
- باقی‌ماندن Dropdownها به‌عنوان مسیر جایگزین در Adapterهای غیرگرافیکی

فایل‌های اصلی:

```text
games/set/game.py
tools/gui_debugger/static/miniapp.js
tools/gui_debugger/static/miniapp.css
```

## Claim اتمیک

Runtime از یک قفل سراسری به قفل مستقل برای هر `chat_id` منتقل شد:

```text
Game A → Lock A
Game B → Lock B
```

در نتیجه:

- دو اکشن روی یک بازی هم‌زمان State را تغییر نمی‌دهند.
- بازی‌های مختلف می‌توانند مستقل اجرا شوند.
- دو بازیکن نمی‌توانند برای همان سه کارت دوبار امتیاز بگیرند.

## Table Revision

هر بار ترکیب کارت‌های روی میز عوض شود، مقدار زیر افزایش پیدا می‌کند:

```text
table_revision
```

رابط کاربری Revision فعلی را همراه Claim می‌فرستد. اگر بازیکن با نمای قدیمی Claim کند، Runtime پاسخ می‌دهد:

```text
میز بازی تغییر کرده است؛ کارت‌ها را دوباره انتخاب کن.
```

## Assetهای Production

مسیر زیر به `webapp.py` اضافه شد تا SVG کارت‌ها در Mini App Production هم نمایش داده شوند:

```text
/game-assets/<game_type>/<filename>
```

## تست‌ها

تست‌های جدید شامل:

- قرارداد انتخاب گرافیکی سه کارت
- ردکردن Table Revision قدیمی
- دو Claim هم‌زمان از دو Thread
- ثبت فقط یک امتیاز و سه کارت Discard
- سروشدن SVG کارت‌ها

نتیجه نهایی:

```text
74 passed
Python compileall ✅
JavaScript syntax ✅
SET API smoke ✅
SVG asset smoke ✅
```

## محدودیت مقیاس‌پذیری

قفل فعلی داخل همان Process است و برای تنظیم Production فعلی با یک Worker کاملاً عمل می‌کند. اگر بعداً چند Worker یا چند Replica فعال شود، قفل باید به Redis، PostgreSQL advisory lock یا Command Queue مشترک منتقل شود.
