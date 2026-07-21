# راهنمای Component Workshop V11

Component Workshop برای تعریف اشیای فیزیکی بازی است. تفاوت اصلی دو مفهوم زیر است:

```text
Component Definition
→ الگوی طراحی ذخیره‌شده در components.json

Physical Entity Instance
→ نمونه واقعی و قابل تغییر داخل GameState هر بازی
```

اگر `main_deck` را تعریف کنی، هر بازی جدید یک Deck فیزیکی مستقل می‌گیرد. Shuffle، Draw و Discard فقط همان نمونه را تغییر می‌دهند. بازی دیگری Deck تازه با ترتیب اولیه خودش می‌گیرد.

## انواع المان

- Board
- Zone
- Piece
- Card
- Deck
- Dice
- Token
- Counter
- Marker
- Tile

## ویژگی‌های مشترک

هر Component می‌تواند این مشخصات را داشته باشد:

- `component_id`
- نام نمایشی
- تعداد نمونه
- Spawn هنگام شروع بازی
- Prototype Only
- Owner
- Board و Zone اولیه
- Tags
- Private User IDs
- Appearance
- Placement
- Properties

Placement شامل این مقادیر است:

```text
x, y, width, height, rotation, z_index
```

## Board

در Board Designer می‌توان Layout، تعداد ردیف و ستون، Snap Size، نسبت تصویر و پس‌زمینه را تعریف کرد.

Layoutهای پیشنهادی:

- free
- grid
- track
- hex

## Zone

Zone روی Board یا خارج از آن قرار می‌گیرد و می‌تواند این ویژگی‌ها را داشته باشد:

- ظرفیت
- Layout: stack، fan، grid، row، column
- Visibility: public، owner، host، custom
- انواع Entity قابل قبول

وقتی Card یا Piece به Zone منتقل شود، Owner و Privacy آن از Zone مقصد به‌روزرسانی می‌شود.

## Card

برای Card می‌توان این موارد را تعریف کرد:

- متن رو و پشت
- تصویر رو و پشت
- Face Up
- Draggable
- Appearance
- Properties اختصاصی مثل cost، damage یا role

Card Definition می‌تواند `Prototype Only` باشد؛ یعنی به‌تنهایی Spawn نشود و فقط برای ساخت کارت‌های واقعی داخل Deck استفاده شود.

## Deck

Deck ترکیبی از Card Definitionها و تعداد هرکدام را نگه می‌دارد.

وضعیت فیزیکی Deck داخل GameState:

```text
card_ids
original_order
drawn_ids
discard_ids
shuffle_count
```

این وضعیت پس از هر Action و Restart در SQLite باقی می‌ماند.

رفتارهای قابل تنظیم:

- Draw From: top یا bottom
- Auto Shuffle On Spawn
- Visibility
- Show Count

ترتیب و شناسه کارت‌های داخل Deck به Player View ارسال نمی‌شود. فقط تعداد کارت‌ها نمایش داده می‌شود. کارت‌های داخل Deck شناسه‌های غیرقابل حدس دارند تا هویت آن‌ها از روی ID لو نرود.

## Dice

هر وجه Dice مستقل است و می‌تواند داشته باشد:

- Label
- Value
- Icon یا Image
- Weight

پس تاس محدود به اعداد ۱ تا ۶ نیست. مثال:

```text
Gold   → value=gold   weight=2
Trap   → value=trap   weight=1
Skip   → value=skip   weight=1
```

وضعیت فیزیکی Dice:

```text
faces
last_face_index
last_result
roll_history
```

## Piece، Token، Marker و Tile

می‌توان Shape، Icon، تصویر، Draggable، Selectable و Stackable بودن را تعریف کرد. موقعیت واقعی آن‌ها داخل EntityState باقی می‌ماند و با `Move Entity` یا `Set Component Placement` تغییر می‌کند.

## Counter

Counter دارای مقدار اولیه، حداقل، حداکثر و Step است. Node `Add To Counter` مقدار را داخل محدوده تعریف‌شده نگه می‌دارد.

## ورود Component به Graph

دو روش وجود دارد:

### Reference

```text
Get Physical Component
```

نمونه‌ای را که هنگام شروع بازی ساخته شده برمی‌گرداند. برای Componentهای Quantity بیشتر از یک، `instance_index` و خروجی `entity_ids` وجود دارد.

### Spawn

```text
Spawn Fresh Component
```

یک نمونه فیزیکی جدید می‌سازد. برای گرفتن Deck کاملاً تازه، باید Deck جدید Spawn شود؛ Reset کردن خودکار Deck موجود انجام نمی‌شود.

## Nodeهای فیزیکی

- Get Physical Component
- Spawn Fresh Component
- Move Entity
- Set Component Placement
- Set Entity Property
- Destroy Entity
- Shuffle Deck
- Draw Card
- Peek Deck
- Discard Card
- Roll Dice
- Add To Counter

## چرخه صحیح Deck

```text
شروع بازی
→ Deck Definition به Physical Deck تبدیل می‌شود
→ Shuffle Deck ترتیب card_ids را تغییر می‌دهد
→ Draw Card اولین/آخرین کارت را حذف و به drawn_ids اضافه می‌کند
→ استفاده بعدی همان Deck تغییرکرده را می‌خواند
→ SQLite همان ترتیب را Restore می‌کند
```

برای Deck تازه:

```text
Spawn Fresh Component(main_deck)
```

## Privacy

- Component خصوصی فقط برای کاربران مجاز در Player View دیده می‌شود.
- Zone با Visibility=owner محتوا را فقط به Owner نشان می‌دهد.
- کارت‌های داخل Deck به‌صورت فردی وارد Player View نمی‌شوند.
- Deck فقط Count عمومی را می‌دهد، نه ترتیب یا Card IDها.
- Card عمومی Face-down با اطلاعات Mask‌شده نمایش داده می‌شود.

## فایل‌ها

تعریف‌ها در این فایل ذخیره می‌شوند:

```text
games/<game_id>/blueprints/components.json
```

نمونه‌های فیزیکی در این بخش State هستند:

```text
GameState.entities
```
