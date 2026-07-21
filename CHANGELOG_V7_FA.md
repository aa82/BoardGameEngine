# تغییرات V7 — Hybrid Game Graph

## اضافه‌شده

- `engine/graph/` با مدل‌های Phase، Turn، Action و Operation.
- تولید خودکار Source Reference شامل فایل، کلاس و شماره خط.
- اعتبارسنجی Graph هنگام `GameRuntime.register_game()`.
- اجرای Transitionها از `GameGraphDefinition.apply_after_action()`.
- صفحه `/graph` در Graphical Debugger.
- SVG Graph با گره‌ها و یال‌های قابل کلیک.
- پنل نمایش مسیر فایل، Symbol، خط و Metadata.
- Visual Graph Editor برای ساخت و حذف گره و یال.
- Export مستقیم فایل Python از Editor.
- APIهای مشاهده و Export گراف.

## تبدیل بازی‌ها

- Checkers به مدل Hybrid منتقل شد.
- Simple Race به مدل Hybrid منتقل شد.
- Mafia Basic به مدل Hybrid منتقل شد.
- انتقال‌های جریان از `Phase.after_action` و `Turn.after_action` خارج شدند.
- قوانین پیچیده در فایل‌های `rules.py` و Handlerهای Python باقی ماندند.

## اصلاح معماری

- `ActionContext.end_game()` اکنون از ورود استاندارد به `EndedPhase` عبور می‌کند.
- Hookهای قدیمی `after_action` برای Extension حفظ شده‌اند، ولی در بازی‌های تبدیل‌شده صاحب Transition نیستند.
- Graph هنگام ثبت بازی، شناسه Phase/Turn/Action/Handlerها را بررسی می‌کند.

## تست

- تست Graph هر سه بازی.
- تست Source Metadata.
- تست Transition گراف چکرز.
- تست Code Generator.
- تست صفحه و API گراف.
- تست Export فایل Python.
