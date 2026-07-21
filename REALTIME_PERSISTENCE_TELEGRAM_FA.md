# راهنمای Realtime، SQLite و Telegram Mini App

## اجرای محلی

```bash
python -m pip install -r requirements.txt
python -m tools.gui_debugger
```

دیتابیس تست محلی در این مسیر ساخته می‌شود:

```text
data/gui_debugger.sqlite3
```

با بستن و اجرای مجدد Debugger، بازی قبلی Restore می‌شود. برای شروع کاملاً تازه، از دکمه Reset استفاده کن یا فایل دیتابیس را حذف کن.

## اجرای Mini App واقعی

متغیرهای لازم:

```env
BOT_TOKEN=...
APP_BASE_URL=https://YOUR-DOMAIN
MINIAPP_URL=https://YOUR-DOMAIN/miniapp
DATABASE_PATH=/data/boardgame.sqlite3
DEV_MINIAPP_AUTH=0
```

در BotFather، آدرس Mini App باید روی دامنه HTTPS سرور تنظیم شود. کاربر پس از Join شدن در بازی، در PV ربات دستور زیر را می‌زند:

```text
/play
```

ربات یک دکمه Web App می‌فرستد. Telegram هنگام بازشدن صفحه `initData` امضاشده تولید می‌کند. مسیر اعتبارسنجی:

```text
Mini App -> X-Telegram-Init-Data
-> telegram_miniapp_auth.py
-> user_id معتبر
-> GameRuntime.find_active_chat_for_user
-> GameRuntime.get_player_view
```

## Railway و SQLite

فایل‌سیستم Deploymentهای Railway دائمی محسوب نمی‌شود. برای نگه‌داشتن SQLite یک Volume بساز و آن را روی `/data` Mount کن، سپس:

```env
DATABASE_PATH=/data/boardgame.sqlite3
```

قرار بده.

فعلاً یک Replica و یک Gunicorn Worker نگه دار؛ WebSocketها با Threadهای Gunicorn سرو می‌شوند و `railway.json` روی ۳۲ Thread تنظیم شده است.

## WebSocket

Endpoint:

```text
/ws/game
```

بعد از اتصال، Client اولین پیام را برای احراز هویت می‌فرستد. در نسخه واقعی این پیام شامل `init_data` است و در نسخه محلی شامل `user_id` تستی.

WebSocket فقط Notification تغییر وضعیت می‌فرستد. داده اصلی و محرمانه همیشه دوباره از API Player View خوانده می‌شود؛ بنابراین اطلاعات بازیکن دیگر داخل Broadcast قرار نمی‌گیرد.
