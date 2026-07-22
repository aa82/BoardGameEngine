# معماری بازی کاتان در Boardgame Engine V12

## مسیر خواندن کد

برای فهم بازی، فایل‌ها را با این ترتیب بخوان:

```text
games/catan/constants.py
→ games/catan/state.py
→ games/catan/board.py
→ games/catan/components.py
→ games/catan/rules.py
→ games/catan/operations.py
→ games/catan/actions.py
→ games/catan/game.py
→ games/catan/presentation.py
→ games/catan/blueprints/package.json
```

## نقش فایل‌ها

### `constants.py`

منابع، هزینه‌ها، تعداد کارت‌ها، رنگ بازیکنان، برچسب‌ها و نسخه Schema را نگه می‌دارد.

### `state.py`

مقادیر اولیه Game و Player و Migration داده‌های قدیمی را تعریف می‌کند.

### `board.py`

هندسه مستقل از UI را می‌سازد:

- ۱۹ مختصات Axial برای Hexها
- ۵۴ رأس یکتا
- ۷۲ یال یکتا
- همسایگی Hexها
- اتصال رأس‌ها و یال‌ها
- مختصات نرمال‌شده و ثابت برای Renderer
- Random قطعی و Seedدار

IDهای `h00`، `v00` و `e00` از توپولوژی ثابت تولید می‌شوند و به ترتیب رندر وابسته نیستند.

### `components.py`

Componentهای فیزیکی را داخل `GameState.entities` می‌سازد:

- Board و Tileها
- Slotهای رأس و یال
- راهزن و بندرها
- دو Dice
- کارت‌های Resource و Development
- Stock جاده، آبادی و شهر هر بازیکن

### `rules.py`

توابع خالص یا نزدیک به خالص قوانین را نگه می‌دارد:

- اعتبارسنجی ساخت
- پرداخت اتمیک
- تولید منابع
- Discard و راهزن
- تجارت
- Longest Road
- Largest Army
- امتیاز و برد

### `operations.py`

Actionهای بازیکن را به تغییر State تبدیل می‌کند. این فایل تنها از طریق Context انجین اجرا می‌شود و مستقیماً از UI فراخوانی نمی‌شود.

### `actions.py`

شناسه و برچسب Actionها و Actionهای مستقیم روی Board را یکجا نگه می‌دارد.

### `game.py`

شناسنامه بازی، Guardها، گزینه‌های ورودی، Migration، Player View و قرارداد تعامل مستقیم با Board را تعریف می‌کند.

### `presentation.py`

اطلاعات عمومی و خصوصی را بر اساس `viewer_user_id` جدا می‌کند. منابع و Development Cardهای سایر بازیکنان اصلاً در JSON آن‌ها ارسال نمی‌شود.

### `blueprints/`

هر Action یک Graph مستقل دارد. ترتیب بازی توسط Phase، Turn، Guard و Graph تعیین می‌شود و Flow Manager جداگانه‌ای وجود ندارد.

## جریان اجرای یک Action

```text
Telegram Mini App یا GUI Debugger
→ Generic Action Dispatcher
→ GameRuntime.perform_action
→ بررسی command_id و expected_state_version
→ ساخت Snapshot عمیق
→ Guardهای Blueprint
→ Graph اکشن
→ catan.dispatch_action
→ Rule و Operation
→ ذخیره Snapshot در SQLite
→ Commit داخل State زنده
→ انتشار WebSocket و Presentation Event
```

اگر هر مرحله قبل از ذخیره موفق خطا بدهد، Snapshot دور ریخته می‌شود و State قبلی دست‌نخورده می‌ماند.

## حریم خصوصی

این داده‌ها فقط به مالک ارسال می‌شوند:

- نوع و تعداد Resourceهای دست
- Development Cardها
- کارت‌های تازه خریداری‌شده
- انتخاب Discard
- نوع Resource دزدیده‌شده برای دزد و قربانی

سایر بازیکنان فقط تعداد کل Resource و Development Card را می‌بینند.

## Renderer شش‌ضلعی

Renderer عمومی بر اساس Propertyهای Entity کار می‌کند. Catan فقط داده می‌دهد:

```text
placement.x / y / width / height / rotation
appearance.shape
selectable_tag
selectable_ids
```

UI قوانین ساخت را تصمیم نمی‌گیرد. Client فقط ID انتخاب‌شده را می‌فرستد و Server دوباره اعتبارسنجی می‌کند.
