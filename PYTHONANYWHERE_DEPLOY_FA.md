# راه‌اندازی نسخه اصلاح‌شده روی PythonAnywhere

این نسخه مثل پروژه One Night Werewolf تنظیمات را از فایل `.env` خود پروژه می‌خواند.
دیگر لازم نیست توکن را در مرورگر، PowerShell یا فایل WSGI بنویسی.

## 1) نصب وابستگی‌ها

```bash
workon boardgame-venv
cd /home/Alirezaazr/boardgame_bot/boardgame_bot/boardgame_engine_5level_bot_v3_pythonanywhere_webhook
pip install -r requirements.txt
```

## 2) ساخت تنظیمات و تشخیص خودکار پروکسی

```bash
python tools/configure_pythonanywhere.py Alirezaazr.pythonanywhere.com
```

توکن BotFather را Paste کن و Enter بزن. هنگام تایپ چیزی دیده نمی‌شود؛ طبیعی است.
این ابزار `$http_proxy` پایتون‌انی‌ور را خودش تشخیص می‌دهد و در `.env` ذخیره می‌کند.

## 3) فایل WSGI

تمام محتوای فایل WSGI را با این عوض کن:

```python
import sys

project_home = "/home/Alirezaazr/boardgame_bot/boardgame_bot/boardgame_engine_5level_bot_v3_pythonanywhere_webhook"

if project_home not in sys.path:
    sys.path.insert(0, project_home)

from webapp import application
```

Save و سپس از تب Web دکمه Reload را بزن.

## 4) تست سایت

باز کن:

```text
https://Alirezaazr.pythonanywhere.com/health
```

باید `ok: true` و `proxy_enabled: true` ببینی.

## 5) تست توکن و تنظیم webhook از همان Bash

```bash
python tools/set_webhook.py --getme
python tools/set_webhook.py
python tools/set_webhook.py --info
```

دیگر به PowerShell یا URL بلند مرورگر نیاز نیست.

## 6) تست ربات

در تلگرام:

```text
/start
/newgame
```

مسیر اجرا:

```text
Telegram
→ webapp.py
→ adapters/telegram/bot.py
→ engine/runtime.py → GameRuntime.perform_action
→ games/... Action
→ games/... Operation
```

## نکته

وضعیت بازی اکنون در SQLite ذخیره می‌شود؛ اما WebSocket این نسخه برای اجرای محلی یا Railway طراحی شده است. در PythonAnywhere ممکن است اتصال لحظه‌ای در دسترس نباشد.
