# تغییرات V8 — Blueprint Runtime

## تغییر بنیادی

- `Simple Race` و `Checkers` از مدل Hybrid V7 به مدل Graph-first منتقل شدند.
- Graph منبع اصلی اجرای Action است.
- Runtime گره‌ها را مستقیم اجرا می‌کند.
- گراف قدیمی V7 برای Mafia و سازگاری در `/hybrid-graph` باقی مانده است.

## موتور Blueprint

اضافه شد:

```text
engine/blueprint/models.py
engine/blueprint/registry.py
engine/blueprint/runtime.py
engine/blueprint/builtins.py
engine/blueprint/game.py
```

قابلیت‌ها:

- Exec Pin و Data Pin
- Pinهای تایپ‌شده
- Node Registry
- Graph Validator
- Graph Executor
- Pure Data Node
- Custom Python Node
- Subgraph Call
- Nested Execution Report
- محدودیت تعداد Step برای جلوگیری از Loop بی‌نهایت

## بازی Simple Race

Graphهای واقعی:

```text
join_game
start_game
roll_dice
```

`roll_dice` شامل Node کدنویسی‌شده، Branch برد، End Game و Next Turn است.

## بازی Checkers

Graphهای واقعی:

```text
join_game
start_game
move_piece
resolve_move
```

`move_piece` از Custom Code Node و Subgraph استفاده می‌کند.

`resolve_move` شامل Branchهای واقعی برای:

- چندپرش
- پایان بازی
- مساوی
- تغییر نوبت

## Blueprint Studio

مسیر:

```text
http://127.0.0.1:5001/graph
```

قابلیت‌ها:

- انتخاب بازی و Graph
- نمایش Pinها و سیم‌های Exec/Data
- Drag کردن Node
- افزودن Node از Palette
- اتصال Pinها
- بررسی نوع داده در مرورگر و سرور
- ویرایش Config JSON
- حذف Node یا Connection
- ذخیره مستقیم Graph JSON
- Reload خودکار Runtime
- بازکردن Subgraph با دوبار کلیک
- نمایش مسیر آخرین اجرای Graph

## API

```text
GET  /api/blueprints
GET  /api/blueprint/<game_id>
GET  /api/blueprint/<game_id>/graph/<graph_id>
POST /api/blueprint/<game_id>/graph/<graph_id>
GET  /api/blueprint-trace
```

## تست

- ۴۰ تست خودکار موفق
- Python compileall موفق
- JavaScript syntax check برای Blueprint Studio موفق
- جریان‌های قبلی Mafia، Mini App، SQLite، Telegram initData و WebSocket بدون Regression
