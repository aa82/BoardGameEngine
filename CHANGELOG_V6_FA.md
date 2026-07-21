# تغییرات نسخه V6

این نسخه شش قابلیت اصلی را روی Animated Checkers و Mini App اضافه می‌کند.

## ۱) Drag & Drop

- مهره‌های مجاز با ماوس یا لمس قابل کشیدن هستند.
- مقصدهای حرکت و گرفتن هنگام Drag مشخص می‌شوند.
- Drop فقط یک درخواست اکشن می‌فرستد؛ اعتبار حرکت همچنان در:

```text
engine/runtime.py -> GameRuntime.perform_action
-> games/checkers/actions.py
-> games/checkers/rules.py
```

انجام می‌شود.

## ۲) Timeline و Replay

- آخرین رویدادهای نمایشی در Timeline دیده می‌شوند.
- هر رویداد قابل بازپخش است.
- دکمه «آخرین حرکت» سریع‌ترین Replay را انجام می‌دهد.
- Replay فقط Visual State را اجرا می‌کند و GameState را تغییر نمی‌دهد.

## ۳) صدا

صداهای حرکت، گرفتن، شاه‌شدن، پایان بازی و تاس با Web Audio API تولید می‌شوند و فایل صوتی خارجی لازم ندارند. صدا قابل خاموش‌کردن است.

## ۴) SQLite

- وضعیت کامل بازی بعد از ساخت بازی و هر اکشن در SQLite ذخیره می‌شود.
- بازیکن‌ها، State، پیام‌ها، رویدادهای نمایشی و Debug قابل بازیابی‌اند.
- Runtime بعد از Restart بازی‌ها را Restore می‌کند.

مسیر اصلی:

```text
engine/persistence/sqlite_store.py
```

## ۵) اتصال امن Telegram Mini App

- Mini App مقدار `Telegram.WebApp.initData` را به بک‌اند می‌فرستد.
- امضای HMAC در بک‌اند با BOT_TOKEN بررسی می‌شود.
- سرور Telegram User ID را خودش استخراج می‌کند.
- کاربر نمی‌تواند با تغییر `?user_id=` اطلاعات بازیکن دیگری را ببیند.
- دستور `/play` در PV ربات، دکمه Web App را باز می‌کند.

حالت `?user_id=` فقط در Graphical Debugger محلی فعال است.

## ۶) WebSocket

- Polling دوره‌ای حذف شده است.
- تغییر GameState از طریق RealtimeEventBus منتشر می‌شود.
- هر Mini App متصل با WebSocket بلافاصله Player View تازه را می‌گیرد.
- اتصال در صورت قطع‌شدن با Backoff دوباره برقرار می‌شود.

## تست

نسخه با ۳۱ تست خودکار، تست واقعی WebSocket روی سرور محلی، و تست API تولیدی Mini App بررسی شده است.
