# اجرای تست بازی بدون تلگرام + Debug Trace

این نسخه یک ابزار ترمینالی دارد که بدون اجرای بات تلگرام، خود `GameRuntime` را اجرا می‌کند. با این ابزار می‌توانی جای چند بازیکن بازی کنی و بعد از هر اکشن ببینی کدام تابع‌های انجین و بازی ران شده‌اند.

## اجرای سریع

از ریشه پروژه:

```powershell
python tools/debug_play.py --game simple_race --players 3 --seed 7
```

برای مافیا:

```powershell
python tools/debug_play.py --game mafia_basic --players 5 --seed 1
```

## دستورهای داخل محیط debug

```text
help                         نمایش راهنما
state | board                 نمایش وضعیت فعلی بازی
players                       نمایش بازیکن‌های تست
actions <player_id|all>       اکشن‌های مجاز یک بازیکن یا همه
options <player_id> <action>  گزینه‌های ورودی یک اکشن، مثل هدف رأی یا هدف مافیا
do <player_id> <action> [key=value ...]
                             اجرای اکشن از طرف یک بازیکن
joinall                       همه بازیکن‌های تست وارد بازی شوند
start                         میانبر do 1 start_game
logs                          نمایش لاگ‌های بازی
outbox                        نمایش پیام‌های عمومی/خصوصی تولیدشده
roles                         فقط برای دیباگ Mafia: نقش‌های همه را نشان می‌دهد
trace [n]                     نمایش آخرین n رویداد دیباگ
trace clear                   پاک کردن trace
autotrace on|off              نمایش خودکار trace بعد از هر action
seed <number>                 تنظیم seed برای random
exit | quit                   خروج
```

## سناریوی ساده برای Simple Race

```text
joinall
start
actions all
do 1 roll_dice
do 2 roll_dice
trace 40
```

در trace می‌بینی:

```text
GameRuntime.perform_action.start
GameRuntime._validate_action.start
RaceTurn.action_ids_for
GameRuntime._validate_action.allowed
RollDiceAction.execute.start
RollDiceAndMoveOperation.execute.start
ActionContext.random_int
ActionContext.log
RaceTurn.after_action.start
ActionContext.next_turn
RaceTurn.after_action.end
GameRuntime.perform_action.end
```

یعنی مسیر واقعی اجرای بازی این است:

```text
Runtime → Validate Turn → Action → Operation → Turn.after_action → Phase.after_action → Game.after_action
```

## سناریوی ساده برای Mafia

```text
joinall
start
roles
actions all
options 1 choose_kill_target
do 1 choose_kill_target target_player=3
```

برای اکشن‌هایی که ورودی می‌خواهند، اول با `options` گزینه‌های معتبر را ببین، بعد با `do` مقدار بده. مثال:

```text
options 4 vote_player
do 4 vote_player target_player=1
```

## فایل‌های اضافه/تغییرکرده

- `tools/debug_play.py`: اجرای دستی بازی از ترمینال بدون تلگرام.
- `engine/state.py`: اضافه شدن `debug_events` و `debug_enabled`.
- `engine/context.py`: اضافه شدن `ctx.trace(...)` و trace برای `set_phase`, `set_turn`, `next_turn`, `end_game`, `random_int`, `log`, ...
- `engine/runtime.py`: اضافه شدن `GameRuntime(debug=True)`, `get_debug_trace`, `clear_debug_trace`, و trace برای validate/perform.
- `engine/definitions/action.py`: trace دور اجرای Action و Operationها.
- `tests/test_debug_trace.py`: تست اتوماتیک برای اطمینان از اینکه trace درست ثبت می‌شود.

## نکته مهم

این ابزار جای تلگرام را شبیه‌سازی نمی‌کند؛ بلکه مستقیماً خود انجین را ران می‌کند. یعنی برای فهمیدن منطق بازی عالی است، چون adapter تلگرام از مسیر حذف می‌شود و دقیقاً می‌بینی خود انجین چه می‌کند.
