> **به‌روزرسانی V9:** Variable Editor، Package Editor، Loop/Collection Nodeها، Wait/Timer، Entity System و تبدیل مافیا به Blueprint-first اضافه شده‌اند. راهنمای کامل جدید در `BLUEPRINT_STUDIO_V9_FA.md` قرار دارد.

# راهنمای Blueprint Runtime V8

در V8، `Graph` دیگر فقط نمایش یا نقشه‌ی کد نیست. برای بازی‌های `Simple Race` و `Checkers`، خود Graph منبع اصلی اجرای Action است.

## اجرای سریع

```bash
python -m pip install -r requirements.txt
python -m tools.gui_debugger
```

سپس:

```text
Debugger: http://127.0.0.1:5001/
Blueprint Studio: http://127.0.0.1:5001/graph
Mini App: http://127.0.0.1:5001/miniapp?user_id=1
```

## مسیر اجرای یک Action

```text
Mini App / Telegram / Debugger
→ GameRuntime.perform_action
→ BlueprintActionDefinition.execute
→ BlueprintExecutor.execute_action
→ اجرای Nodeهای Graph
→ تغییر GameState
→ SQLite + WebSocket
→ Player View + Animation
```

در V8، فایل‌های قدیمی `actions.py` و `operations.py` برای Simple Race و Checkers دیگر منبع اجرای بازی نیستند. آن‌ها برای سابقه نسخه‌های قبلی در پروژه مانده‌اند، اما GameDefinition جدید از `BlueprintGameDefinition` ارث می‌برد.

## ساختار Blueprint

```text
engine/blueprint/
├── models.py       # Graph، Node، Pin و Connection
├── registry.py     # NodeRegistry و قرارداد هر Node Type
├── runtime.py      # اجرای گره‌به‌گره و فراخوانی Subgraph
├── builtins.py     # گره‌های عمومی
└── game.py         # اتصال Blueprint به GameRuntime قدیمی
```

تعریف بازی ساده:

```text
games/simple_race/blueprints/
├── package.json
├── join_game.json
├── start_game.json
└── roll_dice.json
```

تعریف چکرز:

```text
games/checkers/blueprints/
├── package.json
├── join_game.json
├── start_game.json
├── move_piece.json
└── resolve_move.json
```

## سه نوع Node مهم

### Built-in Node

گره عمومی موتور، مثل:

```text
flow.branch
player.add_actor
state.set_phase
state.next_turn
state.end_game
data.payload_get
```

پیاده‌سازی:

```text
engine/blueprint/builtins.py
```

### Custom Code Node

یک گره با ظاهر گرافیکی که داخلش Python اجرا می‌شود. مثال چکرز:

```text
checkers.apply_move
checkers.analyze_resolution
checkers.require_multi_jump
checkers.finish_game
```

پیاده‌سازی:

```text
games/checkers/blueprint_nodes.py
```

قوانین محاسباتی چکرز همچنان از این فایل استفاده می‌کنند:

```text
games/checkers/rules.py
```

پس طراح بازی فقط گره `Apply Legal Checkers Move` را می‌بیند، ولی برنامه‌نویس می‌تواند منطق پیچیده داخلی آن را توسعه دهد.

### Subgraph Node

گره زیر:

```text
blueprint.call_subgraph
```

یک Graph دیگر را داخل Graph فعلی اجرا می‌کند. در چکرز:

```text
move_piece.json
→ Call Subgraph: resolve_move
→ resolve_move.json
```

در Graph اصلی فقط یک گره `Resolve Move` دیده می‌شود. با دوبار کلیک روی آن در Studio، Graph داخلی باز می‌شود.

## جریان Move Piece در چکرز

```text
On Move Submitted
→ Get move_id
→ Apply Legal Checkers Move [Code Node]
→ Resolve Move [Subgraph]
→ Done
```

داخل Subgraph:

```text
Graph Input
→ Analyze Outcome [Pure Code Node]
→ Branch: Continue Capture?
   ├─ Yes → Require Multi Jump → Done
   └─ No  → Branch: Game Over?
            ├─ Yes → Finish Game → Done
            └─ No  → Next Turn → Log Turn → Done
```

این Branchها واقعاً توسط `BlueprintExecutor` اجرا می‌شوند.

## Exec Wire و Data Wire

هر اتصال یکی از این دو نوع است:

```text
exec  → ترتیب اجرای گره‌ها
data  → انتقال مقدار بین Pinها
```

مثلاً خروجی:

```text
has_winner: bool
```

از Node تاس به ورودی `condition` در Branch وصل است.

Pinها تایپ دارند:

```text
bool
int
string
player_id
square
optional[string]
list[player_id]
dict
any
```

Validator اتصال ناسازگار را رد می‌کند.

## فایل package.json

این فایل مشخص می‌کند:

- Phaseهای بازی و Turn هر Phase
- Actionهای هر Turn
- Guardهای هر Action
- ورودی‌های Action
- فایل Graph مربوط به هر Action
- مقدار اولیه Game و Player

مثال:

```json
{
  "id": "move_piece",
  "label": "♟ حرکت مهره",
  "graph_id": "move_piece",
  "guard_ids": [
    "actor_joined",
    "current_player",
    "checkers_has_legal_move"
  ],
  "input_specs": [
    {
      "id": "move_id",
      "label": "حرکت مجاز",
      "kind": "select",
      "option_provider_id": "checkers_legal_moves"
    }
  ]
}
```

## استفاده از Blueprint Studio

در `/graph`:

1. بازی را انتخاب کن.
2. Graph را انتخاب کن.
3. Nodeها را Drag کن.
4. برای اتصال، ابتدا Pin خروجی و بعد Pin ورودی را بزن.
5. Config هر Node را از Inspector تغییر بده.
6. روی `ذخیره Graph` بزن.
7. Runtime فایل JSON را Validate و دوباره Load می‌کند.
8. بازی را در Debugger اجرا کن.
9. روی `نمایش مسیر اجرای آخر` بزن تا Nodeهای اجراشده سبز شوند.

ذخیره از طریق Studio فقط برای ابزار توسعه محلی طراحی شده است؛ صفحه Editor را نباید بدون احراز هویت روی اینترنت عمومی منتشر کرد.

## Debug

آخرین اجرای Blueprint در State ذخیره می‌شود:

```text
state.vars["_last_blueprint_execution"]
```

نمونه:

```json
{
  "action_id": "move_piece",
  "graph_id": "move_piece",
  "visited_nodes": ["event", "move_id", "apply", "resolve", "done"],
  "nested_reports": [
    {
      "graph_id": "resolve_move",
      "visited_nodes": [
        "input",
        "analyze",
        "branch_jump",
        "branch_end",
        "next",
        "log_turn",
        "done_next"
      ]
    }
  ]
}
```

## محدودیت‌های نسخه V8

این نسخه یک MVP واقعی Blueprint است، اما هنوز کپی کامل Unreal نیست. موارد زیر هنوز اضافه نشده‌اند:

- گره‌های Await/Timer و توقف طولانی Graph
- Loop و For Each عمومی
- Variable Editor کامل در UI
- ساخت Action و Phase جدید از داخل Studio
- Undo/Redo ادیتور
- Copy/Paste چند Node
- کامپایل به IR بهینه
- Atomic command/versioning برای درخواست‌های کاملاً هم‌زمان

با این حال، دو بازی واقعی توسط خود Graph اجرا می‌شوند و Custom Code Node، Subgraph، Pin تایپ‌شده، Branch، Debug Trace و ذخیره Graph فعال‌اند.
