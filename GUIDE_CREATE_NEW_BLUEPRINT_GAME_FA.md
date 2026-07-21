# راهنمای ساخت یک بازی جدید با Blueprint Studio V9

این راهنما فرض می‌کند می‌خواهی یک بازی را از صفر طراحی کنی و منطق اصلی آن در Graph باشد، نه در فایل‌های پراکنده‌ی Python.

مثال این راهنما بازی **Treasure Race / مسابقه گنج** است.

---

## 1. اول مدل ذهنی سیستم را درست بگیر

در V9 هر بازی از چهار بخش تشکیل می‌شود:

```text
Package
→ Phase / Turn / Action / Variable

Blueprint Graph
→ ترتیب و جریان اجرای Actionها

Custom Node
→ قانون پیچیده‌ای که با Nodeهای عمومی راحت ساخته نمی‌شود

Presentation
→ چیزی که هر بازیکن در Mini App می‌بیند
```

مسیر اجرای یک Action:

```text
بازیکن Action را می‌زند
→ Guardها بررسی می‌شوند
→ Graph متصل به Action پیدا می‌شود
→ Nodeها اجرا می‌شوند
→ GameState تغییر می‌کند
→ Player View جدید ساخته می‌شود
→ Mini App به‌روزرسانی می‌شود
```

قاعده‌ی مهم:

```text
Graph = جریان و تصمیم‌گیری
Custom Node = محاسبه یا قانون پیچیده
Presentation = نمایش
GameState = حقیقت قطعی بازی
```

---

## 2. چه چیزهایی را می‌توان از Studio ساخت؟

بعد از اینکه بازی در پروژه ثبت شد، از صفحه‌ی زیر می‌توانی این موارد را بسازی یا ویرایش کنی:

```text
http://127.0.0.1:5001/graph
```

از داخل Studio:

- Variable
- Phase
- Turn
- Action
- Input هر Action
- Guard هر Action
- Graph جدید
- Subgraph
- اتصال Nodeها
- Branch و Switch
- Sequence و For Each
- Wait و Timer
- Entityهای Board، Zone، Piece، Card، Deck، Token و Counter

اما فعلاً برای یک بازی کاملاً جدید، این کارهای اولیه هنوز کدنویسی می‌خواهند:

1. ساخت پوشه‌ی بازی.
2. ساخت کلاس اصلی بازی.
3. ثبت بازی در Runtime و Debugger.
4. ساخت ظاهر اختصاصی در `presentation.py`.
5. ساخت Custom Nodeهای خاص بازی، در صورت نیاز.

بهترین روش شروع این است که بازی `simple_race` را به‌عنوان Template کپی کنی.

---

# بخش اول: طراحی بازی قبل از کدنویسی

## 3. مثال پیشنهادی: Treasure Race

### ایده بازی

دو تا چهار بازیکن روی یک مسیر ۲۰ خانه‌ای حرکت می‌کنند. هر بازیکن در نوبتش تاس می‌ریزد.

خانه‌های خاص:

```text
خانه‌های 3، 7، 11، 15 و 19
→ یک سکه گنج

خانه‌های 5، 10 و 14
→ تله؛ دو خانه عقب برو
```

شرط برد:

```text
رسیدن به خانه 20
و
داشتن حداقل 3 سکه
```

اگر بازیکن به خانه ۲۰ برسد ولی سکه کافی نداشته باشد، در خانه ۲۰ می‌ماند و در نوبت‌های بعدی دوباره تاس می‌ریزد؛ برای نسخه‌ی اول می‌توانیم بگوییم سکه‌ها فقط از خانه‌های مسیر گرفته می‌شوند و هر خانه‌ی گنج یک‌بار برای هر بازیکن پاداش دارد.

### تعداد بازیکنان

```text
حداقل: 2
حداکثر: 4
```

### Phaseها

```text
lobby
playing
ended
```

### Turnها

```text
lobby_turn
play_turn
```

### Actionها

```text
join_game
start_game
roll_dice
```

### Variableها

```text
Game Scope:
- target_position: int = 20
- minimum_treasure: int = 3
- last_die: int = 0

Player Scope:
- position: int = 0
- coins: int = 0
- collected_tiles: list[string] = []
```

### Graphهای لازم

```text
join_game
start_game
roll_dice
```

برای نسخه‌ی تمیزتر می‌توانیم این Subgraph را هم داشته باشیم:

```text
resolve_tile
```

---

## 4. قبل از بازکردن Studio این جدول را پر کن

برای هر بازی جدید اول این موارد را مشخص کن:

```text
نام بازی:
شناسه بازی:
تعداد بازیکنان:
شرط شروع:
شرط برد:
Phaseها:
Turn هر Phase:
Actionهای هر Turn:
Variableهای مشترک:
Variableهای هر بازیکن:
اطلاعات مخفی:
Entityهای لازم:
رویدادهای انیمیشن:
قوانینی که Custom Node لازم دارند:
```

اگر این جدول نامشخص باشد، Graph خیلی زود تبدیل به یک کلاف سیم می‌شود.

---

# بخش دوم: ساخت Bootstrap بازی

## 5. پوشه‌ی Template را کپی کن

از ریشه‌ی پروژه:

```text
games/simple_race
```

یک کپی بساز و نامش را بگذار:

```text
games/treasure_race
```

ساختار موردنیاز:

```text
games/treasure_race/
├── __init__.py
├── game.py
├── presentation.py
├── blueprint_nodes.py
└── blueprints/
    ├── package.json
    ├── join_game.json
    ├── start_game.json
    └── roll_dice.json
```

فایل‌های قدیمی مثل `actions.py`، `operations.py` و `graph.py` برای بازی Blueprint-first لازم نیستند؛ می‌توانی حذفشان کنی یا فعلاً نگه داری، ولی نباید منبع اجرای بازی باشند.

---

## 6. کلاس اصلی بازی را بساز

فایل:

```text
games/treasure_race/game.py
```

نمونه‌ی حداقلی:

```python
from pathlib import Path

from engine.blueprint import BlueprintGameDefinition, NodeRegistry
from games.treasure_race.blueprint_nodes import register_treasure_race_nodes
from games.treasure_race.presentation import build_treasure_race_player_view


class TreasureRaceGame(BlueprintGameDefinition):
    game_id = "treasure_race"
    name = "Treasure Race"
    description = "مسابقه‌ای برای جمع‌آوری گنج و رسیدن به خط پایان."

    min_players = 2
    max_players = 4
    auto_join_host = True

    blueprint_package_path = (
        Path(__file__).with_name("blueprints") / "package.json"
    )

    def register_blueprint_nodes(self, registry: NodeRegistry) -> None:
        register_treasure_race_nodes(registry)

    def build_player_view(
        self,
        state,
        viewer_user_id: int,
        controls,
        messages,
        events=None,
    ) -> dict:
        return build_treasure_race_player_view(
            self,
            state,
            viewer_user_id,
            controls,
            messages,
            events or [],
        )
```

سه مقدار باید دقیقاً با هم یکسان باشند:

```text
TreasureRaceGame.game_id
package.json → game_id
نامی که Runtime برای ساخت بازی دریافت می‌کند
```

در این مثال هر سه باید باشند:

```text
treasure_race
```

---

## 7. بازی را در Runtime ثبت کن

فعلاً باید بازی در سه محل ثبت شود.

### اجرای محلی تلگرام

فایل:

```text
main.py
```

Import:

```python
from games.treasure_race.game import TreasureRaceGame
```

ثبت:

```python
runtime.register_game(TreasureRaceGame())
```

### اجرای Production

فایل:

```text
webapp.py
```

Import و Register مشابه اضافه کن:

```python
from games.treasure_race.game import TreasureRaceGame
```

```python
value.register_game(TreasureRaceGame())
```

### Debugger محلی

فایل:

```text
tools/gui_debugger/session.py
```

Import:

```python
from games.treasure_race.game import TreasureRaceGame
```

داخل `_new_runtime`:

```python
runtime.register_game(TreasureRaceGame())
```

بعد از Restart برنامه، بازی باید در فهرست Debugger و Blueprint Studio دیده شود.

---

# بخش سوم: تعریف Package

## 8. فایل Package اولیه

فایل:

```text
games/treasure_race/blueprints/package.json
```

نمونه:

```json
{
  "game_id": "treasure_race",
  "title": "Treasure Race",
  "version": "1.0",
  "initial_phase_id": "lobby",
  "phase_turns": {
    "lobby": "lobby_turn",
    "playing": "play_turn",
    "ended": null
  },
  "turn_actions": {
    "lobby_turn": [
      "join_game",
      "start_game"
    ],
    "play_turn": [
      "roll_dice"
    ]
  },
  "game_defaults": {
    "target_position": 20,
    "minimum_treasure": 3,
    "last_die": 0
  },
  "player_defaults": {
    "position": 0,
    "coins": 0,
    "collected_tiles": []
  },
  "variables": [
    {
      "id": "target_position",
      "label": "Target Position",
      "data_type": "int",
      "scope": "game",
      "default": 20
    },
    {
      "id": "minimum_treasure",
      "label": "Minimum Treasure",
      "data_type": "int",
      "scope": "game",
      "default": 3
    },
    {
      "id": "last_die",
      "label": "Last Die",
      "data_type": "int",
      "scope": "game",
      "default": 0
    },
    {
      "id": "position",
      "label": "Player Position",
      "data_type": "int",
      "scope": "player",
      "default": 0
    },
    {
      "id": "coins",
      "label": "Player Coins",
      "data_type": "int",
      "scope": "player",
      "default": 0
    },
    {
      "id": "collected_tiles",
      "label": "Collected Treasure Tiles",
      "data_type": "list[string]",
      "scope": "player",
      "default": []
    }
  ],
  "actions": [
    {
      "id": "join_game",
      "label": "➕ ورود به بازی",
      "graph_id": "join_game",
      "guard_ids": [
        "game_not_started",
        "actor_not_joined",
        "capacity_available"
      ]
    },
    {
      "id": "start_game",
      "label": "🚀 شروع بازی",
      "graph_id": "start_game",
      "guard_ids": [
        "game_not_started",
        "host_only",
        "actor_joined",
        "minimum_players"
      ]
    },
    {
      "id": "roll_dice",
      "label": "🎲 ریختن تاس",
      "graph_id": "roll_dice",
      "guard_ids": [
        "actor_joined",
        "current_player"
      ]
    }
  ],
  "graph_files": {
    "join_game": "join_game.json",
    "start_game": "start_game.json",
    "roll_dice": "roll_dice.json"
  }
}
```

بعد از اینکه بازی بدون خطا Load شد، ادامه‌ی ویرایش Package را از دکمه‌ی زیر انجام بده:

```text
Package / Variables
```

---

# بخش چهارم: ساخت Graphها

## 9. Graph ورود بازیکن

این Graph کاملاً با Nodeهای عمومی ساخته می‌شود:

```text
On Action Submitted
→ Add Actor To Game
→ Graph Output
```

Nodeها:

```text
event.action
player.add_actor
graph.output
```

Config گره Event:

```text
action_id = join_game
```

این Graph هیچ Custom Code لازم ندارد.

---

## 10. Graph شروع بازی

جریان پیشنهادی:

```text
On Start Game
→ Initialize Treasure Race
→ Set Phase: playing
→ Graph Output
```

Nodeها:

```text
event.action
treasure_race.start_game
state.set_phase
graph.output
```

Config گره Phase:

```text
phase_id = playing
```

گره اختصاصی `start_game` باید این کارها را انجام دهد:

```text
state.started = true
ساخت turn_order
قرار دادن بازیکن اول به‌عنوان صاحب نوبت
ثبت Log شروع بازی
```

---

## 11. Graph تاس و حرکت

نسخه‌ی ساده:

```text
On Roll Dice
→ Roll And Resolve Tile
→ Branch: Has Winner?

True
→ End Game
→ Graph Output

False
→ Next Turn
→ Graph Output
```

Data Wireها:

```text
roll.has_winner
→ branch.condition

roll.winner_ids
→ end_game.winner_ids

roll.winner_text
→ end_game.winner_text
```

این Graph باید جریان را کنترل کند، اما محاسبات زیر بهتر است در یک Custom Node باشند:

- تولید عدد تصادفی تاس
- حرکت بازیکن
- بررسی خانه گنج
- جلوگیری از دوباره‌گرفتن همان گنج
- اجرای تله
- تشخیص شرط برد
- ساخت Event انیمیشن

علت این تصمیم این است که V9 هنوز Node عمومی تولید عدد تصادفی و کار راحت با Set/List پیشرفته ندارد. بعداً می‌توان این Custom Node را به چند Node عمومی کوچک‌تر شکست.

---

# بخش پنجم: ساخت Custom Node

## 12. فایل Nodeهای اختصاصی

فایل:

```text
games/treasure_race/blueprint_nodes.py
```

نمونه‌ی کامل:

```python
from __future__ import annotations

from engine.blueprint import (
    NodeExecutionResult,
    NodeRegistry,
    NodeTypeDefinition,
    PinSpec,
)


def exec_pin(pin_id: str, label: str, direction: str) -> PinSpec:
    return PinSpec(
        pin_id,
        label,
        direction,
        data_type="exec",
        kind="exec",
    )


def data_pin(
    pin_id: str,
    label: str,
    direction: str,
    data_type: str,
    *,
    required: bool = False,
    default=None,
) -> PinSpec:
    return PinSpec(
        pin_id,
        label,
        direction,
        data_type=data_type,
        kind="data",
        required=required,
        default=default,
    )


def register_treasure_race_nodes(registry: NodeRegistry) -> None:
    registry.register(
        NodeTypeDefinition(
            type_id="treasure_race.start_game",
            label="Initialize Treasure Race",
            category="Treasure Race",
            input_pins=[
                exec_pin("exec", "Exec", "input"),
            ],
            output_pins=[
                exec_pin("then", "Then", "output"),
            ],
            executor=start_game,
            source="games/treasure_race/blueprint_nodes.py",
            description="Starts the game and creates turn order.",
        )
    )

    registry.register(
        NodeTypeDefinition(
            type_id="treasure_race.roll_and_resolve",
            label="Roll Dice And Resolve Tile",
            category="Treasure Race",
            input_pins=[
                exec_pin("exec", "Exec", "input"),
            ],
            output_pins=[
                exec_pin("then", "Then", "output"),
                data_pin("has_winner", "Has Winner", "output", "bool"),
                data_pin(
                    "winner_ids",
                    "Winner IDs",
                    "output",
                    "list[player_id]",
                ),
                data_pin(
                    "winner_text",
                    "Winner Text",
                    "output",
                    "string",
                ),
                data_pin("dice", "Dice", "output", "int"),
                data_pin("position", "Position", "output", "int"),
                data_pin("coins", "Coins", "output", "int"),
                data_pin(
                    "tile_event",
                    "Tile Event",
                    "output",
                    "string",
                ),
            ],
            executor=roll_and_resolve,
            source="games/treasure_race/blueprint_nodes.py",
            description="Rolls, moves, resolves treasure/trap and checks victory.",
        )
    )


def start_game(ctx, node, inputs):
    ctx.state.started = True
    ctx.setup_turn_order()
    ctx.log(
        "treasure_race_started",
        {
            "turn_order": list(ctx.state.turn_order),
            "source": "blueprint",
        },
    )
    return NodeExecutionResult(exec_output="then")


def roll_and_resolve(ctx, node, inputs):
    if ctx.player is None:
        raise ValueError("بازیکن عضو بازی نیست.")

    dice = ctx.random_int(1, 6)
    target = int(ctx.state.vars.get("target_position", 20))
    minimum_treasure = int(
        ctx.state.vars.get("minimum_treasure", 3)
    )

    old_position = int(ctx.player.vars.get("position", 0))
    new_position = min(old_position + dice, target)
    coins = int(ctx.player.vars.get("coins", 0))
    collected = list(
        ctx.player.vars.get("collected_tiles", []) or []
    )

    treasure_tiles = {3, 7, 11, 15, 19}
    trap_tiles = {5, 10, 14}
    tile_event = "normal"

    tile_key = str(new_position)

    if new_position in treasure_tiles and tile_key not in collected:
        coins += 1
        collected.append(tile_key)
        tile_event = "treasure"

    elif new_position in trap_tiles:
        new_position = max(0, new_position - 2)
        tile_event = "trap"

    ctx.player.vars["position"] = new_position
    ctx.player.vars["coins"] = coins
    ctx.player.vars["collected_tiles"] = collected
    ctx.state.vars["last_die"] = dice

    has_winner = (
        new_position >= target
        and coins >= minimum_treasure
    )

    winner_ids = [ctx.player.user_id] if has_winner else []
    winner_text = (
        f"🏆 {ctx.player.name} با {coins} گنج برنده شد!"
        if has_winner
        else ""
    )

    event = {
        "player_id": ctx.player.user_id,
        "player_name": ctx.player.name,
        "dice": dice,
        "from": old_position,
        "to": new_position,
        "coins": coins,
        "tile_event": tile_event,
    }

    ctx.log("treasure_race_move", event)
    ctx.emit_presentation_event("dice_rolled", event)
    ctx.emit_presentation_event("race_piece_moved", event)

    if tile_event == "treasure":
        ctx.emit_presentation_event("treasure_collected", event)
    elif tile_event == "trap":
        ctx.emit_presentation_event("trap_triggered", event)

    return NodeExecutionResult(
        outputs={
            "has_winner": has_winner,
            "winner_ids": winner_ids,
            "winner_text": winner_text,
            "dice": dice,
            "position": new_position,
            "coins": coins,
            "tile_event": tile_event,
        },
        exec_output="then",
    )
```

بعد از Restart، این Nodeها در Palette و دسته‌ی زیر دیده می‌شوند:

```text
Treasure Race
```

---

# بخش ششم: ساخت ظاهر بازی

## 13. Presentation چه کاری می‌کند؟

Graph نباید HTML تولید کند. Presentation فقط `GameState` را به Componentهای امن برای هر بازیکن تبدیل می‌کند.

فایل:

```text
games/treasure_race/presentation.py
```

برای شروع سریع، فایل زیر را کپی کن:

```text
games/simple_race/presentation.py
```

بعد این تغییرها را بده:

1. نام تابع را به `build_treasure_race_player_view` تغییر بده.
2. کنار Position تعداد Coin را هم بخوان.
3. در Player Track مقدار `coins` را اضافه کن.
4. آخرین Event خانه را نمایش بده.
5. برای گنج و تله Notice جدا بساز.
6. Theme را از `race` به یک Theme مثل `treasure` تغییر بده.

مثلاً داده‌ی هر بازیکن:

```python
tracks.append(
    {
        "id": player.user_id,
        "name": player.name,
        "position": position,
        "coins": int(player.vars.get("coins", 0)),
        "target": target,
        "is_viewer": player.user_id == viewer_user_id,
        "is_current": (
            player.user_id == state.current_player_id()
            and not state.ended
        ),
    }
)
```

نکته‌ی مهم:

```text
Entity Model آماده است
اما Renderer عمومی کامل هنوز آماده نیست
```

بنابراین اگر Board، Card یا Token بسازی، فعلاً باید Presentation مشخص کند چطور نمایش داده شوند.

---

# بخش هفتم: کار با Blueprint Studio

## 14. اجرای Studio

در ویندوز:

```text
run_gui_debugger.bat
```

یا:

```bash
python -m pip install -r requirements.txt
python -m tools.gui_debugger
```

آدرس‌ها:

```text
Debugger:
http://127.0.0.1:5001/

Blueprint Studio:
http://127.0.0.1:5001/graph
```

### ترتیب پیشنهادی کار

```text
1. بازی Treasure Race را انتخاب کن
2. Package / Variables را باز کن
3. Phaseها را بررسی کن
4. Turnها را بررسی کن
5. Variableها را بساز
6. Graph join_game را بساز
7. Graph start_game را بساز
8. Graph roll_dice را بساز
9. Actionها را به Graphها وصل کن
10. Package را ذخیره کن
11. Runtime را Reload کن
12. بازی را در Debugger تست کن
```

### میان‌برها

```text
Ctrl + Z   → Undo
Ctrl + Y   → Redo
Ctrl + C   → Copy
Ctrl + V   → Paste
Delete     → حذف Node
Shift/Ctrl → انتخاب چند Node
```

---

# بخش هشتم: جای درست هر منطق

## 15. چه چیزی Graph باشد؟

این موارد معمولاً Graph باشند:

- ترتیب عملیات
- Branch و تصمیم‌گیری
- تغییر Phase
- تغییر Turn
- پایان بازی
- Wait برای بازیکن‌ها
- Timer
- نمایش پیام
- پخش Event انیمیشن
- صدا زدن Subgraph
- Create یا Move کردن Entityهای عمومی

مثال:

```text
Roll
→ Resolve Tile
→ Branch Winner
→ End Game / Next Turn
```

## 16. چه چیزی Custom Node باشد؟

این موارد معمولاً Custom Node باشند:

- الگوریتم حرکت قانونی چکرز
- حل رأی مافیا
- Shuffle یا انتخاب تصادفی با قانون ویژه
- محاسبه ترکیبی پیچیده
- قانون چندمرحله‌ای که با ده‌ها Node ناخوانا می‌شود
- دسترسی کنترل‌شده به سرویس خارجی

Custom Node باید یک کار مشخص انجام دهد و Pinهای تمیز داشته باشد.

بد:

```text
Do Everything In Treasure Race
```

بهتر:

```text
Roll Dice And Move
Resolve Treasure Tile
Check Treasure Victory
```

در نسخه‌ی اول می‌توان یک Node بزرگ‌تر داشت، سپس وقتی مدل تثبیت شد آن را به چند Node کوچک‌تر تقسیم کرد.

## 17. چه چیزی Subgraph باشد؟

هر منطق تکراری یا شلوغ را Subgraph کن:

```text
Resolve Tile
Deal Starting Cards
Resolve Combat
Check Winner
Start New Round
```

Subgraph باید ورودی و خروجی مشخص داشته باشد.

مثلاً:

```text
Resolve Tile
Input:
- player_id
- position

Output:
- new_position
- coins_added
- event_type
```

---

# بخش نهم: تست بازی

## 18. تست دستی

در Debugger:

1. بازی `Treasure Race` را انتخاب کن.
2. تعداد بازیکنان را روی ۲ بگذار.
3. Auto Join روشن باشد.
4. بازی را بساز.
5. با میزبان `start_game` را اجرا کن.
6. مطمئن شو Phase روی `playing` قرار گرفته.
7. با صاحب نوبت `roll_dice` را اجرا کن.
8. وضعیت Position و Coins را بررسی کن.
9. بازیکن بعدی را انتخاب کن.
10. مسیر اجرای آخر را در Blueprint Studio روشن کن.

چیزهایی که باید تست شوند:

```text
بازیکن خارج از نوبت نمی‌تواند تاس بریزد
فقط میزبان می‌تواند شروع کند
بازی با کمتر از 2 بازیکن شروع نمی‌شود
گنج فقط یک‌بار برای هر بازیکن گرفته می‌شود
تله دو خانه عقب می‌برد
Position از صفر کمتر نمی‌شود
برد فقط با Position و Coin کافی رخ می‌دهد
بعد از برد Action دیگری اجرا نمی‌شود
```

---

## 19. تست خودکار پیشنهادی

فایل:

```text
tests/test_treasure_race.py
```

حداقل تست‌ها:

```text
test_join_and_start

test_only_current_player_can_roll

test_treasure_tile_adds_coin_once

test_trap_moves_player_back

test_reaching_finish_without_coins_does_not_win

test_reaching_finish_with_coins_wins

test_state_restores_from_sqlite

test_blueprint_graphs_are_valid
```

برای تست دقیق تاس، فعلاً می‌توان Seed تصادفی Debugger را تنظیم کرد یا تابع `random_int` را در تست Mock کرد.

---

# بخش دهم: عیب‌یابی

## 20. بازی در فهرست دیده نمی‌شود

این سه محل را بررسی کن:

```text
main.py
webapp.py
tools/gui_debugger/session.py
```

همچنین بررسی کن:

```text
TreasureRaceGame.game_id == package.json.game_id
```

## 21. خطای Graph not found

بررسی کن Action به یک `graph_id` معتبر اشاره کند و در `graph_files` هم ثبت شده باشد:

```json
"graph_files": {
  "roll_dice": "roll_dice.json"
}
```

## 22. Node در Palette دیده نمی‌شود

بررسی کن:

```python
def register_blueprint_nodes(self, registry):
    register_treasure_race_nodes(registry)
```

و `type_id` تکراری نباشد.

## 23. اتصال Pin رد می‌شود

نوع‌ها را بررسی کن:

```text
bool → bool
int → int
list[player_id] → list[player_id]
```

این اتصال نامعتبر است:

```text
string → int
```

## 24. Graph اجرا می‌شود ولی ظاهر تغییر نمی‌کند

ممکن است State درست تغییر کرده باشد، ولی `presentation.py` مقدار جدید را نمایش ندهد.

این مسیر را بررسی کن:

```text
Custom Node
→ GameState
→ build_player_view
→ Mini App Component
```

## 25. تغییر Graph اعمال نمی‌شود

بعد از Save:

```text
Reload Runtime
```

را بزن یا Debugger را Restart کن.

---

# نقشه‌ی کامل ساخت هر بازی جدید

```text
1. طراحی قوانین روی کاغذ
2. مشخص‌کردن Phase / Turn / Action
3. مشخص‌کردن Variable / Entity
4. کپی Template بازی ساده
5. تغییر game_id و کلاس بازی
6. ثبت بازی در سه Runtime
7. ساخت Package اولیه
8. بازکردن Blueprint Studio
9. ساخت Graphهای Action
10. ساخت Subgraphهای تکراری
11. ساخت Custom Nodeهای پیچیده
12. ساخت Presentation
13. تست دستی
14. تست خودکار
15. تست SQLite و Realtime
16. سپس اضافه‌کردن انیمیشن و ظاهر نهایی
```

---

# پیشنهاد مسیر یادگیری

برای اینکه سیستم را درست یاد بگیری، بازی‌ها را به این ترتیب بساز:

```text
1. Treasure Race
→ Variable، Turn، Branch، Custom Node ساده

2. Card Draw Duel
→ Card، Deck، Draw، Hand، اطلاعات خصوصی

3. Auction Game
→ Wait For All Players، Timer، انتخاب هم‌زمان

4. Area Control
→ Board، Zone، Piece، مالکیت و امتیاز منطقه

5. بازی نقش مخفی
→ اطلاعات خصوصی، Subgraphهای زیاد و جریان هم‌زمان
```

Treasure Race بهترین شروع است، چون هم ساده است و هم تقریباً تمام مسیر واقعی ساخت بازی را نشان می‌دهد؛ بدون اینکه مثل مافیا یا چکرز از همان ابتدا درگیر قانون‌های سنگین شوی.

---

# چک‌لیست نهایی

قبل از اینکه بگویی بازی آماده است، این موارد باید درست باشند:

```text
[ ] game_id در همه‌جا یکسان است
[ ] بازی در Runtime و Debugger ثبت شده است
[ ] Initial Phase معتبر است
[ ] هر Phase یک Turn معتبر دارد یا ended است
[ ] هر Action به Graph معتبر وصل است
[ ] Guardهای Action درست هستند
[ ] Variable Scopeها درست انتخاب شده‌اند
[ ] اطلاعات خصوصی در private state قرار دارند
[ ] Graph بدون Validation Error ذخیره می‌شود
[ ] بازیکن خارج از نوبت نمی‌تواند Action اجرا کند
[ ] Custom Node ورودی‌ها را دوباره اعتبارسنجی می‌کند
[ ] Player View اطلاعات مخفی را لو نمی‌دهد
[ ] پایان بازی درست ثبت می‌شود
[ ] State بعد از Restart از SQLite برمی‌گردد
[ ] مسیر آخر اجرای Graph قابل مشاهده است
[ ] تست‌های اصلی بازی پاس می‌شوند
```
