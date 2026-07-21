# تغییرات V10 — New Game Creator و Lobby Scaffold

## New Game Creator

- اضافه‌شدن دکمه `＋ بازی جدید` به Blueprint Studio
- فرم ساخت بازی با نام، شناسه، توضیح، حداقل و حداکثر بازیکن
- تولید خودکار شناسه برای نام‌های فارسی و غیرلاتین
- جلوگیری از بازنویسی بازی موجود
- ساخت اتمیک فایل‌ها در پوشه موقت و انتقال نهایی پس از موفقیت
- ثبت زنده بازی در Runtime بدون Restart
- بازشدن مستقیم Graph لابی پس از ساخت

## Lobby Scaffold

برای هر بازی جدید خودکار ساخته می‌شود:

- `lobby` Phase
- `lobby_turn`
- `join_game` Action و Graph
- `start_game` Action و Graph
- Guardهای ورود و شروع
- `playing` Phase
- `play_turn`
- `ended` Phase
- Presentation اولیه لابی و فهرست بازیکنان

## Node عمومی جدید

```text
state.start_game
```

کارکرد:

- فعال‌کردن بازی
- ایجاد ترتیب نوبت
- انتخاب بازیکن اول
- ثبت رویداد شروع

## Game Discovery

- اضافه‌شدن `games/loader.py`
- کشف خودکار تمام بازی‌ها از `games/*/game.py`
- حذف Registerهای دستی از `main.py`، `webapp.py`، Debugger و Debug Runner
- پشتیبانی از بازی‌های ساخته‌شده پس از Restart

## تست

- ساخت تمام فایل‌های بازی
- اعتبارسنجی Blueprint Package و Graphها
- اجرای واقعی لابی، ورود بازیکن و شروع بازی
- انتقال به `playing/play_turn`
- جلوگیری از Overwrite
- تست API ساخت و Hot Register
- تست ساخت شناسه از نام فارسی
- تست وجود کنترل‌ها و پیش‌نمایش لابی در Studio
