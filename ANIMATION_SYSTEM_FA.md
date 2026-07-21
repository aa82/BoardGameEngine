# سیستم انیمیشن V5

## اصل معماری

انیمیشن نتیجه بازی را تعیین نمی‌کند. مسیر قطعی اجرا:

```text
Mini App interaction
→ engine/runtime.py → GameRuntime.perform_action
→ Action → Operation
→ GameState قطعی
→ PresentationEvent
→ Mini App Animation Queue
```

اگر انیمیشن خاموش باشد، قطع شود، صفحه Reload شود یا اینترنت کاربر لحظه‌ای قطع شود، Mini App آخرین `GameState` را مستقیم نمایش می‌دهد.

## رویدادهای فعلی

- `checkers_board_ready`
- `checkers_piece_moved`
- `checkers_multi_jump_required`
- `checkers_game_finished`
- `dice_rolled`
- `race_piece_moved`

## حالت‌های سرعت

- Off: بدون انیمیشن
- Fast: حدود ۴۵٪ زمان عادی
- Normal: سرعت استاندارد
- Cinematic: حدود ۱٫۸ برابر زمان عادی

انتخاب کاربر در `localStorage` نگهداری می‌شود.

## حریم اطلاعات

رویدادهای نمایشی نیز مانند Player View فیلتر می‌شوند. رویدادی که `target_user_id` دارد فقط برای همان بازیکن ارسال می‌شود. نمونه: پیام اجباری ادامه چندپرش فقط برای بازیکنی نمایش داده می‌شود که باید حرکت را ادامه دهد.

## فایل‌های اصلی

```text
engine/state.py
  PresentationEvent + presentation_events

engine/context.py
  ActionContext.emit_presentation_event

engine/runtime.py
  GameRuntime.get_visible_presentation_events

tools/gui_debugger/static/miniapp.js
  AnimationManager + Animation Queue

tools/gui_debugger/static/miniapp.css
  Checkers renderer + visual effects
```
