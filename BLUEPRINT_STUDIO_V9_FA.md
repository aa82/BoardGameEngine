# راهنمای Blueprint Studio V9

در V9، Blueprint فقط مسیر ساده‌ی اجرای Action نیست. کاربر می‌تواند ساختار بازی، متغیرها، Graphها، جریان‌های شرطی، حلقه‌ها، توقف‌های طولانی و Entityهای عمومی بردگیم را از داخل Studio تعریف کند.

## اجرا

```bash
python -m pip install -r requirements.txt
python -m tools.gui_debugger
```

آدرس‌ها:

```text
Debugger: http://127.0.0.1:5001/
Blueprint Studio: http://127.0.0.1:5001/graph
```

## منبع اصلی اجرای بازی

برای سه بازی نمونه‌ی فعلی، منبع اصلی اجرا Blueprint است:

```text
Simple Race → games/simple_race/blueprints/
Checkers    → games/checkers/blueprints/
Mafia Basic → games/mafia_basic/blueprints/
```

هر Action در `package.json` یک `graph_id` دارد. Runtime هنگام اجرای Action مستقیماً همان Graph را اجرا می‌کند:

```text
GameRuntime.perform_action
→ BlueprintActionDefinition.execute
→ BlueprintExecutor.execute_action
→ Nodeها و Subgraphها
→ GameState
```

## Package Editor

دکمه‌ی `Package / Variables` این بخش‌ها را باز می‌کند:

- اطلاعات عمومی بازی و نسخه
- Game Defaults و Player Defaults
- Variableها
- Phaseها
- Turnها
- Actionها و Graph متصل به آن‌ها
- Inputهای اجباری یا اختیاری و مقدار پیش‌فرض آن‌ها

پس برای اضافه‌کردن یک Action ساده، دیگر لازم نیست `package.json` را دستی ویرایش کنی:

1. Graph جدید بساز.
2. Nodeهای آن را بچین.
3. در Package Editor یک Action بساز و Graph را به آن وصل کن.
4. Action را به Turn موردنظر اضافه کن.
5. Package را ذخیره کن.

## Variableها

Scopeهای پشتیبانی‌شده:

```text
Game   → مشترک بین کل بازی
Player → مقدار جدا برای هر بازیکن
Turn   → با شروع یا تعویض Turn ریست می‌شود
Local  → فقط در همان اجرای Graph وجود دارد
```

هر Variable این مشخصات را دارد:

```text
id
label
data_type
scope
default
private
```

Nodeهای مربوط:

```text
Get Variable
Set Variable
Increment Variable
```

برای Variable بازیکن، Pin مربوط به `player_id` خودکار ساخته می‌شود. نوع Pin نیز از نوع Variable گرفته می‌شود.

## Flow و Collection

Nodeهای عمومی V9:

```text
Branch
Sequence
Switch
For Each
Filter
Count
Any
All
Compare
Constant
```

### Sequence

خروجی‌ها را به ترتیب اجرا می‌کند. تعداد و نام خروجی‌ها قابل تنظیم است.

### Switch

براساس مقدار ورودی، یکی از Caseها یا مسیر Default را اجرا می‌کند.

### For Each

برای هر عضو لیست یک بار خروجی `Loop Body` را اجرا می‌کند. انتهای بدنه باید دوباره به Node حلقه متصل شود. بعد از پایان لیست، مسیر `Completed` اجرا می‌شود.

## Wait و ادامه‌ی اجرای Graph

Nodeهای متوقف‌شونده:

```text
Wait For Action
Wait For All Players
Wait For Timer
```

وقتی اجرا به این Nodeها برسد، Thread باز نگه داشته نمی‌شود. Runtime یک Suspension ذخیره می‌کند که شامل Frame اجرای Graph، خروجی Nodeهای قبلی و Node ادامه است.

### Wait For Action

تا رسیدن Action مشخص از یکی از Actorهای مجاز صبر می‌کند.

### Wait For All Players

پاسخ بازیکنان لازم را جمع می‌کند و بعد از پاسخ همه، Graph را ادامه می‌دهد. گزینه‌ی `alive_only` نیز دارد.

### Wait For Timer

زمان Resume را ذخیره می‌کند. در اجرای Production یک Scheduler درون‌پردازه‌ای Timerهای رسیده را بررسی می‌کند. این Scheduler برای یک Worker مناسب است؛ در چند Worker باید با یک Backend مشترک مانند Redis/Job Queue جایگزین شود.

## Undo، Redo و ویرایش سریع

داخل Studio:

```text
Ctrl+Z       Undo
Ctrl+Y       Redo
Ctrl+C       Copy Nodeهای انتخاب‌شده
Ctrl+V       Paste
Delete       حذف
Shift/Ctrl   انتخاب چند Node
```

دکمه‌ی Group به Nodeهای انتخاب‌شده یک شناسه‌ی گروه تصویری مشترک می‌دهد. گروه فعلی برای مرتب‌سازی و خوانایی است و هنوز Container قابل تغییر اندازه مانند Unreal نیست.

## Custom Python Node

قوانین پیچیده را می‌توان به شکل یک Node کدنویسی‌شده ثبت کرد. نمونه‌ها:

```text
checkers.apply_move
checkers.analyze_resolution
mafia.resolve_night
mafia.resolve_vote
simple_race.roll_and_move
```

طراح بازی فقط Pinها و Node را می‌بیند؛ پیاده‌سازی تخصصی در `blueprint_nodes.py` باقی می‌ماند.

برای امنیت، V9 ویرایش و اجرای مستقیم کد Python دلخواه از مرورگر را فعال نمی‌کند. Custom Node باید در پروژه ثبت شود.

## Subgraph

Node نوع `Call Subgraph` ورودی و خروجی‌هایش را از امضای Graph مقصد می‌گیرد. در نتیجه اتصال به Pin خیالی یا نوع ناسازگار رد می‌شود.

چکرز از این مدل استفاده می‌کند:

```text
move_piece
→ checkers.apply_move
→ Call Subgraph: resolve_move
→ چندپرش / برد / نوبت بعد
```

## Entityهای عمومی بردگیم

وضعیت معتبر Entityها در `GameState.entities` ذخیره می‌شود و همراه بازی داخل SQLite باقی می‌ماند.

نوع‌های آماده:

```text
Board
Zone
Piece
Card
Deck
Token
Counter
Entity عمومی
```

Nodeهای اصلی:

```text
Create / Get / List / Move / Destroy Entity
Set Entity Property
Shuffle Deck
Draw Card
Add To Counter
```

ساختار مشترک Entity:

```text
entity_id
entity_type
owner_id
zone_id
properties
private_to
tags
```

این بخش وضعیت واقعی بازی است. Renderer عمومی کامل برای نمایش خودکار همه‌ی این Entityها مرحله‌ی بعدی پروژه است.

## مافیا Blueprint-first

جریان مافیا دیگر از Graph قدیمی Hybrid اجرا نمی‌شود. Graphهای اصلی:

```text
join_game
start_game
choose_kill_target
choose_save_target
investigate_target
resolve_night
vote_player
resolve_vote
```

منطق پیچیده‌ی نقش‌ها داخل Custom Nodeهاست؛ جابه‌جایی بین شب مافیا، دکتر، کارآگاه، حل شب، روز و رأی‌گیری از Graph انجام می‌شود.

## ذخیره و اعتبارسنجی

هنگام ذخیره Graph یا Package این موارد بررسی می‌شوند:

- Node Type ثبت‌شده باشد.
- Entry و Graph Output معتبر باشند.
- Pin و نوع اتصال صحیح باشد.
- هر Data Input فقط یک منبع داشته باشد.
- Variable، Graph، Phase، Turn و Action مرجع وجود داشته باشند.
- Graph استفاده‌شده توسط Action یا Subgraph بدون حذف وابستگی پاک نشود.

## محدودیت‌های فعلی

- Scheduler Timer درون Process است و برای Scale چند Worker باید مشترک شود.
- Groupها فعلاً گروه‌بندی تصویری هستند.
- Undo/Redo پس از Reload صفحه حفظ نمی‌شود.
- Custom Python Code از داخل مرورگر ساخته نمی‌شود؛ فقط Node ثبت‌شده استفاده می‌شود.
- Entity Model آماده است، اما Renderer عمومی Board/Card/Token هنوز کامل نشده است.
- اجرای اتمیک با `state_version` و `command_id` هنوز مرحله‌ی مهم بعدی است.

## کنترل کیفیت این نسخه

نسخه نهایی با ۵۰ تست خودکار بررسی شده است. تست‌ها اجرای واقعی Nodeها، Scope متغیرها، Loop، Switch، Collectionها، Waitها، Timer، Entityها، SQLite، جریان سه بازی و رابط Studio را پوشش می‌دهند.
