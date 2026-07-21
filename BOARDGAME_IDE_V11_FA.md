# راهنمای Boardgame Blueprint IDE V11

V11 محیط Graph قبلی را به یک IDE چهاربخشی تبدیل می‌کند:

```text
Project Explorer | Workspace | Inspector
-----------------------------------------
Problems / Console / History / Tests
```

آدرس اجرا:

```text
http://127.0.0.1:5001/graph
```

## حالت‌های اصلی

### Design

برای ساخت و اتصال Nodeها، تعریف Action، Variable و Subgraph.

### Components

برای ساخت اشیای فیزیکی بازی شامل Board، Zone، Piece، Card، Deck، Dice، Token، Counter، Marker و Tile.

### Play

برای ساخت بازی آزمایشی و مشاهده Player View بازیکنان مختلف در نمای Mobile، Desktop یا Telegram Mini App.

### Debug

برای فعال‌کردن Breakpoint، Continue، Step Into و Step Over. Node فعال و مسیر اجرا روی Graph مشخص می‌شود.

## Project Explorer

پنل چپ شامل این بخش‌هاست:

- Game Settings
- Phases
- Turns
- Actions
- Graphs
- Variables
- Components
- Templates
- Assets
- Favorite Nodes
- Recent Nodes

Variable یا Component را می‌توان روی Canvas کشید. هنگام رهاکردن، IDE می‌پرسد Get/Set یا Reference/Spawn ساخته شود.

## ساخت Node

روی Canvas راست‌کلیک کن و نام Node را جست‌وجو کن. اگر منو از یک Pin باز شده باشد فقط Nodeهای سازگار با نوع آن Pin نمایش داده می‌شوند.

Nodeها را می‌توان Favorite کرد. Nodeهای اخیراً استفاده‌شده نیز در Explorer باقی می‌مانند.

## Inspector

با انتخاب Node، Wire یا Comment تنظیمات آن در پنل راست باز می‌شود. برای Nodeها می‌توان:

- عنوان را تغییر داد.
- Config را ویرایش کرد.
- Breakpoint گذاشت.
- Node ID را Refactor کرد.
- از Event Node یک Action ساخت یا Action موجود را Sync کرد.
- مستندات و Pinها را دید.

## Graphهای تو در تو

Subgraph با دوبار کلیک باز می‌شود. Breadcrumb بالای Canvas مسیر را نشان می‌دهد:

```text
Game › Action Graph › Resolve Move › Check Winner
```

## مرتب‌سازی Graph

ابزارهای زیر در Toolbar وجود دارند:

- Auto Layout
- Fit
- Align Left
- Align Top
- Distribute Horizontally
- Distribute Vertically
- Reroute Node
- Comment Box

Comment Box واقعی قابل جابه‌جایی، تغییر اندازه و Collapse است و Nodeهای درون خود را همراهش حرکت می‌دهد.

## Undo، Draft و History

- `Ctrl+Z`: Undo
- `Ctrl+Y`: Redo
- `Ctrl+C`: Copy
- `Ctrl+V`: Paste
- `Delete`: حذف
- `Ctrl+S`: ذخیره

Draft ذخیره‌نشده در Local Storage نگه‌داری می‌شود. هر Save سرور نیز Snapshot تاریخچه می‌سازد و از تب History قابل مشاهده یا Restore است.

## Problems Panel

Validator خطاها و هشدارهای زیر را قبل از اجرا پیدا می‌کند:

- اتصال نوع ناسازگار
- Node غیرقابل دسترسی
- Graph بدون خروجی
- Branch ناقص
- Wait بدون Resume
- Subgraph بازگشتی مستقیم
- Action بدون Graph
- Graph استفاده‌نشده
- Phase یا Turn بدون مسیر استفاده
- Component یا Reference نامعتبر

با کلیک روی Problem، Graph و Node مربوط باز می‌شود.

## Template Library

Templateهای اولیه در Explorer نمایش داده می‌شوند و روی Canvas قابل Drag هستند:

- Standard Lobby
- Turn-Based Loop
- Roll Physical Dice
- Draw From Persistent Deck
- Wait For All Players

Template فقط Nodeهای قابل ویرایش می‌سازد؛ بعد از ورود به Graph می‌توان اتصال‌ها و Config آن را تغییر داد.

## Asset Browser

از بخش Assets تصویر آپلود کن. URL تصویر در Component Workshop برای Board، Card، Dice Face یا Piece قابل استفاده است.

## Debugger

1. وارد Play Mode شو و بازی آزمایشی بساز.
2. به Design یا Debug برگرد.
3. روی Node موردنظر Breakpoint بگذار.
4. Debug را فعال کن.
5. Action را از Player View اجرا کن.
6. Graph روی Node متوقف می‌شود.
7. از Continue، Step Into یا Step Over استفاده کن.

خاموش‌کردن Debug، Suspensionهای Debug را ادامه می‌دهد تا بازی در حالت متوقف باقی نماند.

## Test Lab

تب Tests اعتبارسنجی Package، وجود Lobby و سلامت Component Library را اجرا می‌کند. تست‌های Python پروژه نیز از خارج Studio با دستور زیر اجرا می‌شوند:

```bash
python -m unittest discover -v
```
