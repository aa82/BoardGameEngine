# راهنمای Game Graph Studio — نسخه V7

نسخه V7 یک مدل Hybrid برای تعریف بازی اضافه می‌کند:

```text
Game Graph
→ جریان Phase / Turn / Action / Operation و Transitionها

Python Rules
→ قوانین پیچیده، محاسبات، اعتبارسنجی و تغییر GameState
```

این یعنی گراف جای کد را کامل نمی‌گیرد. گراف بخش‌هایی را که ذاتاً جریان دارند خوانا می‌کند و قوانین پیچیده در فایل‌های Python تمیز باقی می‌مانند.

## اجرا

```bash
python -m pip install -r requirements.txt
python -m tools.gui_debugger
```

سپس:

```text
http://127.0.0.1:5001/graph
```

یا از صفحه اصلی Debugger روی دکمه `Game Graph و Editor` بزن.

## صفحه مشاهده گراف

از منوی بالای صفحه یکی از بازی‌ها را انتخاب کن:

- `Simple Race`
- `Mafia Basic`
- `Checkers`

ستون‌ها از چپ به راست در SVG این معنا را دارند:

```text
Phase → Turn → Action → Operation
```

یال قرمز خط‌چین یک Transition است؛ یعنی بعد از اجرای یک Action ممکن است فاز، نوبت یا جریان بازی تغییر کند.

## پیدا کردن کد متناظر هر گره

روی هر گره کلیک کن. پنل بازرسی این اطلاعات را نشان می‌دهد:

```text
games/checkers/actions.py:18 → MovePieceAction
```

در VS Code:

1. `Ctrl + P` را بزن.
2. مسیر فایل را Paste کن.
3. برای پیدا کردن کلاس، `Ctrl + Shift + F` را بزن و نام Symbol را جست‌وجو کن.

### مسیر نمونه حرکت چکرز

```text
Action: move_piece
→ games/checkers/actions.py → MovePieceAction

Operation: move_checkers_piece
→ games/checkers/operations.py → MoveCheckersPieceOperation

Graph flow handler
→ games/checkers/graph.py → resolve_move_flow

Complex rules
→ games/checkers/rules.py → legal_moves / find_legal_move
```

## فایل‌های Graph هر بازی

```text
games/checkers/graph.py
games/simple_race/graph.py
games/mafia_basic/graph.py
```

هر Game کلاس متد زیر را دارد:

```python
def graph_definition(self):
    ...
```

Runtime بعد از Action مسیر زیر را اجرا می‌کند:

```text
engine/runtime.py
→ GameRuntime.perform_action()
→ GameGraphDefinition.apply_after_action()
→ Transition handler / target phase / target turn
```

## مدل‌های Graph Engine

```text
engine/graph/models.py
```

کلاس‌های اصلی:

```text
GameGraphDefinition
PhaseGraphNode
TurnGraphNode
ActionGraphNode
OperationGraphNode
GraphTransition
GraphEdge
SourceReference
```

متادیتای فایل و کلاس با `inspect` از کلاس واقعی استخراج می‌شود. بنابراین نمودار با کد همگام باقی می‌ماند.

## Checkers به‌عنوان بازی Hybrid

در چکرز Operation فقط حرکت تأییدشده را روی صفحه اعمال می‌کند:

```text
games/checkers/operations.py
→ MoveCheckersPieceOperation
```

قوانین پیچیده در این فایل‌اند:

```text
games/checkers/rules.py
```

و تصمیم جریان بعد از حرکت در گراف است:

```text
games/checkers/graph.py
→ resolve_move_flow
```

این Handler تصمیم می‌گیرد:

```text
ادامه چندپرش
یا پایان با برد
یا مساوی
یا رفتن به نوبت بازیکن بعدی
```

## Mafia و Simple Race

انتقال‌های قدیمی از `after_action` به فایل Graph منتقل شده‌اند.

در مافیا:

```text
games/mafia_basic/graph.py
```

گراف ترتیب زیر را کنترل می‌کند:

```text
Lobby
→ Mafia Night
→ Doctor
→ Detective
→ Resolve Night
→ Day Vote
→ Mafia Night
```

حل رأی، نقش‌ها و تشخیص برنده هنوز در `game.py` و `rules.py` است.

در Simple Race:

```text
games/simple_race/graph.py
```

گراف شروع مسابقه و تصمیم «برد یا نوبت بعد» را کنترل می‌کند.

## Visual Graph Editor

در تب `Editor` می‌توانی:

- Game ID، نام و توضیح را تنظیم کنی.
- Phase اضافه کنی.
- Turn اضافه کنی.
- Action اضافه کنی.
- Operation اضافه کنی.
- اتصال‌های `Phase → Turn`، `Turn → Action` و `Action → Operation` بسازی.
- Transition از Action به Phase یا Turn اضافه کنی.
- گره و یال را انتخاب، تغییر نام یا حذف کنی.

دکمه `دانلود فایل Python` یک فایل کامل تولید می‌کند که شامل این موارد است:

```text
Phase classes
Turn classes
Action classes
Operation classes
GameDefinition
GameGraphDefinition
```

فایل تولیدشده Syntax معتبر دارد، ولی قسمت‌های علامت‌گذاری‌شده با `TODO` باید با قوانین واقعی بازی کامل شوند.

کد تولید فایل:

```text
engine/graph/codegen.py
→ generate_game_module()
```

API:

```text
GET  /api/game-graphs
GET  /api/game-graph/<game_id>
POST /api/game-graph/export
```

## نکته معماری

Graph نباید قوانین پیچیده را به مجموعه‌ای از شرط‌های تصویری غیرقابل نگهداری تبدیل کند. مرز پیشنهادی:

```text
Graph owns:
- Phase transitions
- Turn transitions
- Action-to-Operation wiring
- Flow handlers

Python owns:
- Legal move calculation
- Role and card rules
- Scoring
- Target validation
- State mutation
- Winner calculation
```
