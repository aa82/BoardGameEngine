# راهنمای New Game Creator — نسخه V10

در V10 برای ساخت بازی جدید دیگر لازم نیست پوشه، `game.py` یا فایل‌های لابی را دستی بسازی.

## اجرا

```bash
python -m pip install -r requirements.txt
python -m tools.gui_debugger
```

سپس Blueprint Studio را باز کن:

```text
http://127.0.0.1:5001/graph
```

## ساخت بازی جدید

1. روی دکمه **＋ بازی جدید** بزن.
2. نام نمایشی بازی را وارد کن.
3. شناسه فنی به‌صورت خودکار ساخته می‌شود. می‌توانی آن را عوض کنی.
4. حداقل و حداکثر بازیکن را تعیین کن.
5. مشخص کن میزبان خودکار وارد لابی شود یا نه.
6. روی **ساخت فایل‌ها و بازکردن بازی** بزن.

بازی بدون Restart داخل Runtime ثبت و Graph ورود به لابی باز می‌شود.

## لابی‌ای که خودکار ساخته می‌شود

ساختار Package اولیه:

```text
Phase: lobby
└── Turn: lobby_turn
    ├── Action: join_game
    └── Action: start_game

Phase: playing
└── Turn: play_turn
    └── فعلاً بدون Action اختصاصی

Phase: ended
└── بدون Turn
```

### `join_game`

Guardها:

```text
game_not_started
actor_not_joined
capacity_available
```

Graph:

```text
On Join Game
→ Add Actor To Lobby
→ Graph Output
```

### `start_game`

Guardها:

```text
game_not_started
host_only
actor_joined
minimum_players
```

Graph:

```text
On Start Game
→ Start Game
→ Set Phase: playing
→ Graph Output
```

گره عمومی `state.start_game` این کارها را انجام می‌دهد:

```text
state.started = true
ساخت turn_order از بازیکنان حاضر
قرار دادن current_turn_index روی صفر
ثبت game_started در Log
```

## فایل‌های ساخته‌شده

برای بازی با شناسه `treasure_race`:

```text
games/treasure_race/
├── __init__.py
├── game.py
├── presentation.py
├── blueprint_nodes.py
├── README_FA.md
└── blueprints/
    ├── package.json
    ├── join_game.json
    └── start_game.json
```

### `game.py`

شناسنامه بازی، تعداد بازیکنان، مسیر Blueprint Package و اتصال Presentation را نگه می‌دارد.

### `presentation.py`

یک نمای اولیه آماده دارد:

- صفحه لابی
- نمایش میزبان
- نمایش بازیکنان حاضر
- نمایش بازیکن صاحب نوبت
- اخطار برای اینکه هنوز Action اصلی بازی ساخته نشده است

### `blueprint_nodes.py`

برای ثبت Custom Code Nodeهای اختصاصی بازی آماده است. در شروع خالی است چون لابی فقط از Nodeهای عمومی موتور استفاده می‌کند.

### `package.json`

Phase، Turn، Action، Guard و Graphهای بازی را تعریف می‌کند.

## ادامه ساخت بازی

بعد از ساخته‌شدن بازی:

1. از دکمه **Graph جدید** یک Graph برای اکشن اصلی بساز.
2. Nodeهای آن را بچین.
3. وارد **Package / Variables** شو.
4. Action جدید تعریف کن و `graph_id` را به Graph جدید وصل کن.
5. شناسه Action را داخل `play_turn` قرار بده.
6. Package را ذخیره کن.
7. از Debugger بازی را بساز و تست کن.

مثال:

```text
Graph: roll_dice
Action: roll_dice
Turn: play_turn → roll_dice
```

## ثبت خودکار بازی‌ها

V10 فایل‌های `game.py` داخل پوشه `games/` را کشف می‌کند. بنابراین دیگر لازم نیست بازی را دستی در این فایل‌ها Import و Register کنی:

```text
main.py
webapp.py
tools/gui_debugger/session.py
```

بازی ساخته‌شده:

- همان لحظه داخل Debugger ثبت می‌شود.
- پس از Restart دوباره خودکار پیدا می‌شود.
- در اجرای Telegram و Web App نیز ثبت می‌شود.

## محدودیت مهم

New Game Creator باید در محیطی اجرا شود که پروژه اجازه نوشتن روی پوشه `games/` داشته باشد. این قابلیت برای توسعه محلی و سرور مدیریتی خصوصی طراحی شده است و نباید بدون احراز هویت در اینترنت عمومی در دسترس قرار گیرد.
