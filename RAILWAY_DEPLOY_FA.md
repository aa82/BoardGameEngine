# راه‌اندازی بات Boardgame Engine روی Railway

## متغیرهای لازم

در Service > Variables این چهار مقدار را اضافه کنید:

- `BOT_TOKEN`: توکن واقعی BotFather
- `WEBHOOK_SECRET`: یک رشته بلند و تصادفی برای مسیر webhook
- `TELEGRAM_SECRET_TOKEN`: یک رشته تصادفی شامل حروف، عدد، `_` و `-`
- `WEBHOOK_SETUP_SECRET`: یک رشته بلند و تصادفی برای صفحه تنظیم webhook
- `DATABASE_PATH=/data/boardgame.sqlite3`
- `MINIAPP_URL=https://YOUR-DOMAIN.up.railway.app/miniapp`

`PROXY_URL` را روی Railway تعریف نکنید. برای SQLite یک Volume بسازید و روی `/data` Mount کنید.

## استقرار

1. پوشه پروژه را در GitHub قرار دهید.
2. در Railway گزینه New Project > Deploy from GitHub repo را بزنید.
3. Repository را انتخاب کنید.
4. بعد از Deploy، در Service > Settings > Networking روی Generate Domain بزنید.
5. یک Redeploy انجام دهید تا `RAILWAY_PUBLIC_DOMAIN` در برنامه موجود باشد.
6. آدرس زیر را در مرورگر باز کنید:

`https://YOUR-DOMAIN.up.railway.app/admin/setup-webhook/YOUR-WEBHOOK-SETUP-SECRET`

7. خروجی باید `"ok": true` نشان دهد.
8. بات را با `/start` تست کنید.

## نکته معماری

بازی‌ها در SQLite ذخیره می‌شوند و پس از Restart بازیابی می‌شوند. با این حال Runtime و RealtimeEventBus داخل هر Process هستند؛ بنابراین فعلاً Gunicorn Worker و Railway Replica را روی 1 نگه دارید. `railway.json` برای WebSocket از Threadهای متعدد استفاده می‌کند.
