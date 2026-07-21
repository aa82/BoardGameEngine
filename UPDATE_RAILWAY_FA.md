# آپدیت نسخه جدید روی Railway

این پروژه از GitHub به Railway متصل است. برای انتشار نسخه جدید لازم نیست پروژه Railway تازه بسازی.

## روش پیشنهادی

1. فایل ZIP نسخه جدید را Extract کن.
2. تمام محتویات داخل پوشه نسخه جدید را روی پوشه Repository فعلی کپی کن و گزینه Replace را بزن.
3. پوشه مخفی `.git` داخل Repository فعلی را حذف نکن.
4. CMD یا PowerShell را داخل پوشه Repository باز کن.
5. دستورهای زیر را اجرا کن:

```bash
git status
git add -A
git commit -m "Fix SET rapid taps and stable card layout"
git push origin main
```

اگر Railway به شاخه دیگری وصل است، به‌جای `main` همان شاخه را Push کن.

## بررسی Railway

پس از Push، وارد Service پروژه شو و تب Deployments را باز کن. Deploy جدید باید خودکار ساخته شود. پس از Active شدن، Mini App را کامل ببند و دوباره باز کن. بالای صفحه باید نوشته باشد:

```text
Engine UI 11.9.0
```

اگر Deploy خودکار شروع نشد، در Railway از Command Palette گزینه `Deploy Latest Commit` را اجرا کن یا وضعیت GitHub Autodeploy را در تنظیمات Service بررسی کن.

## داده‌های بازی

Migration نسخه 11.9 خودکار است و دیتابیس موجود Railway را نگه می‌دارد. فایل دیتابیس محلی را داخل GitHub قرار نده.
