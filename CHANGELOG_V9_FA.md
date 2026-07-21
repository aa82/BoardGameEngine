# تغییرات V9 — Blueprint Studio و Boardgame Node Library

## Blueprint Studio

- Variable Editor با Scopeهای Game، Player، Turn و Local
- ساخت و حذف Graph از رابط
- تعریف و ویرایش Phase، Turn و Action از Package Editor
- اتصال Action به Graph بدون ویرایش دستی JSON
- Undo و Redo
- Copy و Paste چند Node همراه اتصال‌های داخلی
- انتخاب چندگانه و جابه‌جایی گروهی
- Group تصویری Nodeها
- Config Editor مبتنی بر Schema

## Runtime

- اجرای چندشاخه برای Sequence
- Switch با Caseهای پویا
- For Each با Frame و Loop State پایدار
- Filter، Count، Any و All
- رفع Cache قدیمی Pure Nodeها بعد از تغییر State
- Constant با Pin خروجی تایپ‌شده
- سازگاری نوعی برای Listها، Optionalها و Entityهای تخصصی

## Latent Graphs

- Wait For Action
- Wait For All Players
- Wait For Timer
- ذخیره‌ی Execution Frame و Resume بعدی
- ذخیره Suspensionها داخل GameState و SQLite
- Scheduler درون‌پردازه‌ای Production برای Timerها

## Entity System

- اضافه‌شدن `GameState.entities`
- مدل عمومی Board، Zone، Piece، Card، Deck، Token و Counter
- Nodeهای Create/Get/List/Move/Set Property/Destroy
- Shuffle Deck و Draw Card
- Counter Add
- ذخیره و Restore کامل Entityها در SQLite

## بازی‌ها

- Simple Race روی Blueprint-first باقی ماند و Variableهایش رسمی شدند.
- Checkers روی Blueprint-first و Subgraph واقعی باقی ماند.
- Mafia Basic به‌طور کامل از Hybrid به Blueprint-first تبدیل شد.

## تست

- تست Scopeهای Variable
- تست Sequence، Switch و For Each
- تست Filter، Any و All
- تست Wait Action، Wait All و Timer Resume
- تست Entityها، Deck Draw و SQLite
- تست ساخت/ذخیره/حذف Graph و Package
- تست کنترل‌های جدید Studio

## نتیجه نهایی کنترل کیفیت

- ۵۰ تست خودکار موفق
- Python `compileall` موفق
- Syntax Check تمام فایل‌های JavaScript اصلی موفق
- Smoke Test صفحه Blueprint Studio و APIها موفق
- Smoke Test Production Flask و Scheduler Timer موفق
