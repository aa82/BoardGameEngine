# تست گرافیکی محلی Boardgame Engine

این ابزار یک Adapter آزمایشی است و منطق بازی را تغییر نمی‌دهد.

## اجرا در ویندوز

در ترمینال VS Code، داخل پوشه اصلی پروژه:

```bash
python -m pip install -r requirements.txt
python -m tools.gui_debugger
```

مرورگر معمولاً خودکار روی این آدرس باز می‌شود:

```text
http://127.0.0.1:5001
```

برای توقف سرور در ترمینال `Ctrl+C` بزن.

## اجزای انجین که پنل استفاده می‌کند

- ساخت بازی: `engine/runtime.py → GameRuntime.create_game`
- محاسبه دکمه‌ها: `engine/runtime.py → GameRuntime.get_action_controls`
- تشخیص اکشن مجاز: `TurnDefinition.action_ids_for`
- تعیین اکشن‌های قابل نمایش: `TurnDefinition.action_ids_for_buttons`
- ساخت ورودی دکمه‌ها: `ActionDefinition.input_specs` و `get_input_options`
- اجرای دکمه: `engine/runtime.py → GameRuntime.perform_action`
- اجرای عملیات: `ActionDefinition.execute → Operation.execute`

## Debug روشن یا خاموش

سوییچ «ثبت Debug» فقط روی `GameState.debug_enabled` اثر می‌گذارد. وقتی خاموش باشد، رویداد ریز جدیدی ذخیره نمی‌شود.

خود پنل گرافیکی داخل `tools/gui_debugger/` قرار دارد و هیچ‌کدام از فایل‌های اجرای Telegram یا Railway آن را import نمی‌کنند؛ بنابراین برای نسخه نهایی می‌توان کل این پوشه را حذف کرد، بدون اینکه انجین یا بازی‌ها خراب شوند.

فایل `engine/debugging.py` فقط هنگامی import می‌شود که Debug روشن باشد. هر رویداد دو بخش دارد:

1. `description`: توضیح کوتاه و قابل‌خواندن فارسی
2. `function`: مسیر فنی دقیق، مثل `GameRuntime.perform_action.start`

## Player View و Mini App Preview

نسخه جدید در بخش «نمای همان بازیکن» یک قاب Mini App واقعی نشان می‌دهد. انتخاب بازیکن سمت راست/چپ فقط Viewer را عوض می‌کند و UI از مسیر زیر دوباره ساخته می‌شود:

```text
GameRuntime.get_player_view → games/<game>/presentation.py
```

برای بازکردن نمای مستقل موبایلی نیز از لینک «بازکردن تمام‌صفحه» استفاده کن.

اطلاعات کامل نقش‌ها فقط در `Admin Debug View` قرار دارد و داخل نمای بازیکن استفاده نمی‌شود.
