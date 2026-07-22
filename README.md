# Boardgame Engine V12 — Catan Base

نسخه `12.0.0` بازی کامل کاتان پایه را به انجین پنج‌سطحی اضافه می‌کند. Board شامل ۱۹ Hex، ۵۴ رأس و ۷۲ یال با مختصات ثابت است و بازی از چیدمان مارپیچی تا تاس، تولید، راهزن، تجارت، Development Card، Longest Road، Largest Army و برد ۱۰ امتیازی را پوشش می‌دهد.

اجرای سریع:

```bash
python -m pip install -r requirements.txt
python -m tools.gui_debugger
```

مستندات V12:

- `CHANGELOG_V12_FA.md`
- `CATAN_ARCHITECTURE_FA.md`
- `CATAN_LOCAL_RUN_FA.md`
- `CATAN_RAILWAY_DEPLOY_FA.md`
- `CATAN_TELEGRAM_FA.md`
- `CATAN_TEST_REPORT_FA.md`
- `CATAN_LIMITATIONS_FA.md`

---

# Boardgame Engine V11 — Boardgame IDE + Component Workshop

V11 محیط Blueprint را به یک IDE کامل‌تر برای ساخت بردگیم تبدیل می‌کند و یک Component Workshop جدا برای طراحی Board، Zone، Piece، Card، Deck، Dice، Token و Counter اضافه می‌کند.

تعریف Component فقط الگوی اولیه است. هنگام ساخت هر بازی، نمونه‌های فیزیکی مستقل داخل `GameState.entities` ساخته می‌شوند. بنابراین Shuffle، Draw، Discard، Roll و Move روی همان بازی باقی می‌مانند و در SQLite Restore می‌شوند؛ بازی جدید یا `Spawn Fresh Component` نمونه تازه می‌سازد.

راهنماهای اصلی:

- `BOARDGAME_IDE_V11_FA.md`
- `COMPONENT_WORKSHOP_V11_FA.md`
- `CHANGELOG_V11_FA.md`
- `NEW_GAME_CREATOR_V10_FA.md`

اجرای سریع:

```bash
python -m pip install -r requirements.txt
python -m tools.gui_debugger
```

```text
Debugger: http://127.0.0.1:5001/
Boardgame Blueprint Studio: http://127.0.0.1:5001/graph
```

---

# Boardgame Engine V10 — New Game Creator + Blueprint Studio

V10 یک New Game Creator به Blueprint Studio اضافه می‌کند. با زدن دکمه «بازی جدید» و واردکردن نام بازی، پوشه و فایل‌های بازی، لابی کامل، `join_game`، `start_game`، فاز `playing` و Presentation اولیه ساخته می‌شوند. بازی همان لحظه داخل Runtime ثبت می‌شود و پس از Restart نیز به‌صورت خودکار کشف خواهد شد.

راهنمای اصلی این نسخه: `NEW_GAME_CREATOR_V10_FA.md`


V9 پروژه را از یک Blueprint Runtime اولیه به یک محیط جدی‌تر برای ساخت بردگیم ارتقا می‌دهد. هر سه بازی نمونه‌ی `Simple Race`، `Checkers` و `Mafia Basic` اکنون **Blueprint-first** هستند. کاربر می‌تواند Graph، Variable، Phase، Turn و Action را از Studio تعریف کند و Runtime همان Graph را مستقیم اجرا می‌کند.

اجرای سریع:

```bash
python -m pip install -r requirements.txt
python -m tools.gui_debugger
```

آدرس‌ها:

```text
Debugger: http://127.0.0.1:5001/
Blueprint Studio: http://127.0.0.1:5001/graph
Legacy Graph Viewer: http://127.0.0.1:5001/hybrid-graph
```

قابلیت‌های اصلی V9:

- Variable Editor با Scopeهای Game، Player، Turn و Local
- ساخت Phase، Turn، Action و Graph از رابط
- Sequence، Switch، For Each، Filter، Any و All
- Wait For Action، Wait For All Players و Timer پایدار
- Undo/Redo، Copy/Paste، Multi-select و Group
- تبدیل کامل Mafia Basic به Blueprint-first
- مدل و Nodeهای عمومی Board، Zone، Piece، Card، Deck، Token و Counter
- ذخیره Graph State، Suspension و Entityها در SQLite

مستندات اصلی:

- `BLUEPRINT_STUDIO_V9_FA.md`
- `BLUEPRINT_RUNTIME_FA.md`
- `CHANGELOG_V9_FA.md`
- `CHECKERS_RULES_FA.md`
- `MAFIA_BASIC_RULES_FA.md`
- `REALTIME_PERSISTENCE_TELEGRAM_FA.md`

---

# Board Game Engine Bot — 5-Level Architecture (v3)

این نسخه همان رفتار v2 را نگه می‌دارد، اما هر سطح معماری و هر بخش بازی در فایل جدا قرار گرفته است.

## مدل پنج‌سطحی

```text
Game
  └── Phase
        └── Turn / Action Window
              └── Action
                    └── Operation / Detail / Effect
```

## ساختار پروژه

```text
main.py
engine/
  state.py
  context.py
  runtime.py
  definitions/
    game.py
    phase.py
    turn.py
    action.py
    operation.py
    models.py
games/
  simple_race/
    game.py
    phases.py
    turns.py
    actions.py
    operations.py
  mafia_basic/
    game.py
    phases.py
    turns.py
    actions.py
    operations.py
    rules.py
adapters/
  telegram/
    bot.py
    renderer.py
tests/
  test_game_flows.py
```

## ترتیب خواندن یک بازی

برای فهمیدن یا ساختن هر بازی، فایل‌ها را با این ترتیب بخوان:

1. `game.py`: شناسنامه، اجزای ثبت‌شده، شرط برد و حل نتایج کلی
2. `phases.py`: مراحل اصلی و Turn فعال هنگام ورود به هر مرحله
3. `turns.py`: مجوز هر بازیکن و تصمیم بعد از هر Action
4. `actions.py`: نام اکشن، ورودی‌ها، گزینه‌ها و Operationهای آن
5. `operations.py`: تغییر واقعی State
6. `rules.py`: توابع مشترک قوانین بازی، در صورت نیاز

## ترتیب اجرای هر اکشن

```text
Telegram callback
→ GameRuntime.perform_action
→ Turn.action_ids_for (permission check)
→ Action.execute
→ Operation.execute
→ Turn.after_action
→ Phase.after_action
→ Game.after_action
```

## بازی‌های آماده

### Simple Race

بازیکن‌ها وارد می‌شوند، بازی شروع می‌شود و هر بازیکن در نوبت خود تاس می‌ریزد. اولین نفر در خانه ۲۰ برنده است.

### Mafia Basic

دارای نقش‌های Mafia، Doctor، Detective و Villager و شامل شب مافیا، دکتر، کارآگاه و رأی‌گیری روز است.

## نصب در PowerShell

```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
notepad .env
```

توکن BotFather را در `BOT_TOKEN` قرار بده و سپس اجرا کن:

```powershell
python main.py
```

در تلگرام:

```text
/newgame
```

## اجرای تست‌ها

```powershell
python -m unittest discover -s tests -v
```

## تغییرات نسخه telegram_playable

این نسخه برای تست واقعی داخل Telegram بهتر شده است:

- ساخت بازی در گروه یا PV با `/newgame`
- هاست بازی به‌صورت خودکار وارد بازی می‌شود
- فقط هاست می‌تواند `Start Game` را بزند
- پیام اصلی بازی به‌روزرسانی می‌شود و تا حد ممکن اسپم پیام جدید نمی‌سازد
- دکمه‌های عمومی نمایش داده می‌شوند، ولی مجوز واقعی هر اکشن در Runtime چک می‌شود
- دکمه `👤 اکشن‌های من` اکشن‌های مجاز همان کاربر را نشان می‌دهد
- ورودی‌های حساس مثل انتخاب هدف در Mafia در PV ارسال می‌شوند، نه داخل گروه
- نتیجه اکشن، وضعیت بازی، نوبت فعلی و آخرین حرکت روی صفحه بازی نمایش داده می‌شود

### روند تست پیشنهادی در گروه

1. ربات را به گروه اضافه کن.
2. در گروه بزن:

```text
/newgame
```

3. یکی از بازی‌ها را انتخاب کن.
4. سازنده بازی خودکار عضو بازی می‌شود.
5. بقیه بازیکن‌ها `Join Game` را می‌زنند.
6. هاست `Start Game` را می‌زند.
7. در بازی‌های نوبتی، اگر کسی که نوبتش نیست اکشن بزند، Runtime جلویش را می‌گیرد.

برای Mafia، هر بازیکن باید یک بار ربات را در PV باز کند و `/start` بزند تا پیام نقش و انتخاب‌های خصوصی را بگیرد.

## PythonAnywhere webhook deployment

This version includes `webapp.py` for PythonAnywhere webhook mode. Use `main.py` for local polling and `webapp.py` through WSGI on PythonAnywhere. Full instructions are in `PYTHONANYWHERE_DEPLOY.md`.

## PythonAnywhere fixed deployment

For the simplified Persian setup that auto-detects the PythonAnywhere proxy, see:

```text
PYTHONANYWHERE_DEPLOY_FA.md
```


## Railway deployment
See `RAILWAY_DEPLOY_FA.md`. The included `railway.json` starts Gunicorn with one worker, WebSocket-capable threads, and checks `/health`.

## Graphical local debugger

For local game development without Telegram, run:

```bash
python -m pip install -r requirements.txt
python -m tools.gui_debugger
```

On Windows, you can also double-click `run_gui_debugger.bat`.

The browser panel is generated from the engine's current `Turn` and `Action` metadata. See `GUI_DEBUGGER_FA.md` for the Persian guide.

## Player-specific UI and Mini App preview

The graphical debugger now renders a privacy-safe screen for the selected player. Game-specific presentation builders live in:

```text
games/mafia_basic/presentation.py
games/simple_race/presentation.py
```

Run `run_gui_debugger.bat` on Windows and open `http://127.0.0.1:5001/`. The standalone mobile preview is available at `/miniapp?user_id=1`.

See `PLAYER_VIEW_MINIAPP_FA.md` and `MAFIA_BASIC_RULES_FA.md` for the data contract and exact Mafia Basic rules.


## V6 quick notes

- Drag or tap a legal Checkers piece.
- Use the animation timeline or replay button to replay visual events.
- Game snapshots are stored in SQLite.
- `/play` opens the authenticated Telegram Mini App in private chat.
- Realtime updates use WebSocket instead of periodic polling.

## V7: Game Graph Studio (Legacy)

برای مشاهده جریان واقعی بازی‌ها و ساخت تعریف جدید:

```bash
python -m tools.gui_debugger
```

سپس باز کن:

```text
http://127.0.0.1:5001/graph
```

راهنمای فارسی کامل:

```text
GAME_GRAPH_STUDIO_FA.md
```


## V8: Blueprint Studio

برای ویرایش Graph-first بازی ساده و چکرز، مسیر `/graph` را باز کن. تعریف بازی‌ها در `games/<game>/blueprints/` قرار دارد و Nodeهای کدنویسی‌شده در `games/<game>/blueprint_nodes.py` هستند. راهنمای کامل در `BLUEPRINT_RUNTIME_FA.md` است.


## V11.1 layout hotfix
Fixed Blueprint Studio panel overlap, hidden debug bar rendering, bottom-panel sizing, and responsive workspace clipping.

## V11.6 — SET Call Flow

بازی SET اکنون از جریان واقعی «اول SET بگو، سپس ۵ ثانیه کارت‌ها را انتخاب کن» استفاده می‌کند. جزئیات در `CHANGELOG_V11_6_FA.md` آمده است.

## V11.7 Engine Interaction Layer

نسخه V11.7 مسیر اجرای دکمه‌های Componentها را عمومی کرده است. بازی SET اکنون از Interactionهای استاندارد `action`، `selection`، `vote` و `status` استفاده می‌کند. رأی افزودن سه کارت فقط پس از موافقت تمام بازیکنان اجرا می‌شود و کارت‌های قدیمی/Discard شده دیگر روی Board ظاهر نمی‌شوند.

## V11.10 — بررسی خودکار کارت سوم

در بازی SET دیگر دکمه تأیید جداگانه وجود ندارد. پس از زدن `SET!`، انتخاب اول و دوم برای همه بازیکنان نمایش داده می‌شوند و انتخاب سوم مستقیماً روی سرور بررسی، امتیازدهی و نهایی می‌شود. جزئیات در `CHANGELOG_V11_10_FA.md` آمده است.
