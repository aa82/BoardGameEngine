# تغییرات V11 — Boardgame IDE + Component Workshop

## IDE

- چیدمان Project Explorer / Workspace / Inspector / Bottom Panel
- حالت‌های Design، Components، Play و Debug
- Context Search سازگار با Pin
- Favorites و Recent Nodes
- Drag & Drop Variable، Component، Node و Template روی Canvas
- Breadcrumb برای Subgraph
- Breakpoint، Continue، Step Into و Step Over
- Problems Panel و تحلیل مسیرهای غیرقابل‌دسترسی
- Auto Layout، Align، Distribute و Reroute
- Comment Box واقعی، Resize و Collapse
- ساخت/Sync Action از Event Node
- Local Draft، History و Restore
- Asset Browser
- Template Library
- Player View Preview برای Mobile/Desktop/Telegram
- Refactor امن شناسه‌ها و Referenceها
- Test Lab

## Component Workshop

- ComponentDefinition و ComponentLibrary
- Board، Zone، Piece، Card، Deck، Dice، Token، Counter، Marker و Tile
- Appearance و Placement
- ویرایش مستقل وجه‌های Dice و وزن آن‌ها
- ترکیب Card Definitionها در Deck
- ویژگی‌های تخصصی Board، Zone، Card، Deck، Dice و Counter
- Reference و Spawn در Graph
- Renderer عمومی Component Scene

## Physical State

- ساخت نمونه مستقل برای هر GameState
- ماندگاری Shuffle، Draw، Discard، Roll و Move در SQLite
- Deck تازه فقط با Spawn یا بازی جدید
- شناسه غیرقابل حدس برای کارت‌های داخل Deck
- جلوگیری از نشت ترتیب Deck در Player View
- انتقال Privacy و Owner از Zone مقصد

## Runtime و API

- API ذخیره Component Library
- API Assetها
- API Problems، History، Refactor، Templates و Test Lab
- Debug Suspension پایدار و Resume
- Nodeهای component.ref، component.spawn، dice.roll، deck.peek، deck.discard و component.set_placement
- Auto Shuffle اختیاری هنگام Spawn
- Draw از بالا یا پایین Deck
- محدودکردن Counter به Min/Max

## آزمون‌ها

- ۶۳ تست خودکار برای Runtime، Blueprint، Lobby، Mafia، Checkers، Component Library، Deck/Dice persistence، Privacy، API و IDE
- Python compileall
- JavaScript syntax checks
- Flask API smoke tests

مرورگر Chromium محیط اجرا دسترسی به localhost را با `ERR_BLOCKED_BY_ADMINISTRATOR` مسدود کرد؛ بنابراین تست تعاملی مرورگر در این محیط ممکن نبود. API، HTML، CSS contract و JavaScript syntax به‌صورت خودکار بررسی شدند.
