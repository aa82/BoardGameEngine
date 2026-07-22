# Deploy کاتان V12 روی Railway

## روش آپدیت Repository فعلی

فایل‌های نسخه V12 را روی پوشه Repository فعلی جایگزین کن. پوشه مخفی `.git` و فایل `.env` محلی را حذف نکن.

سپس داخل همان پوشه اجرا کن:

```cmd
git status
git add -A
git commit -m "Add Catan Base V12"
git push origin main
```

Railway در صورت فعال‌بودن GitHub Auto Deploy، Commit جدید را خودکار Build می‌کند.

## Start Command

پروژه از `railway.json` استفاده می‌کند:

```bash
gunicorn --workers 1 --threads 32 --timeout 120 --bind 0.0.0.0:$PORT webapp:application
```

فعلاً تعداد Worker را بیشتر از یک نکن؛ Lock و Event Bus این نسخه داخل همان Process هستند.

## متغیرهای لازم

```env
BOT_TOKEN=توکن_بات
APP_BASE_URL=https://YOUR_DOMAIN.up.railway.app
MINIAPP_URL=https://YOUR_DOMAIN.up.railway.app/miniapp
WEBHOOK_SECRET=یک_رشته_تصادفی
TELEGRAM_SECRET_TOKEN=یک_رشته_تصادفی
WEBHOOK_SETUP_SECRET=یک_رشته_تصادفی
DATABASE_PATH=/data/boardgame.sqlite3
DEV_MINIAPP_AUTH=0
MINIAPP_AUTH_MAX_AGE=86400
```

Secretها را داخل GitHub Commit نکن.

## Volume

یک Volume با Mount Path زیر بساز:

```text
/data
```

در غیر این صورت SQLite با جایگزینی Container ممکن است پاک شود.

## بررسی Deploy

```text
https://YOUR_DOMAIN.up.railway.app/health
```

پس از Deploy موفق، Mini App تلگرام را کامل ببند و دوباره باز کن. Build باید این باشد:

```text
Engine UI 12.0.0
```

## فعال‌سازی Webhook

```text
https://YOUR_DOMAIN.up.railway.app/admin/setup-webhook/WEBHOOK_SETUP_SECRET
```

برای بررسی:

```text
https://YOUR_DOMAIN.up.railway.app/admin/webhook-info/WEBHOOK_SETUP_SECRET
```
