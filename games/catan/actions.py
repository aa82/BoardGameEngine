from __future__ import annotations

# Central action catalogue. Blueprint package generation and tests import this
# list so action identifiers do not drift across Python, JSON and PlayerView.
ACTION_LABELS = {
    "join_game": "➕ ورود به بازی",
    "start_game": "🚀 شروع کاتان",
    "place_initial_settlement": "ساخت آبادی اولیه",
    "place_initial_road": "ساخت جاده اولیه",
    "roll_dice": "🎲 ریختن تاس",
    "discard_resources": "🗑 دور ریختن کارت‌ها",
    "move_robber": "🥷 جابه‌جایی راهزن",
    "steal_resource": "🎭 انتخاب قربانی",
    "begin_build_road": "🛣 ساخت جاده",
    "begin_build_settlement": "🏠 ساخت آبادی",
    "begin_build_city": "🏙 ارتقای شهر",
    "cancel_build": "لغو انتخاب ساخت",
    "place_road": "قرار دادن جاده",
    "place_settlement": "قرار دادن آبادی",
    "place_city": "قرار دادن شهر",
    "buy_development": "🃏 خرید Development Card",
    "play_knight": "♞ بازی شوالیه",
    "play_road_building": "🛤 بازی راه‌سازی",
    "play_year_of_plenty": "🌈 بازی سال فراوانی",
    "play_monopoly": "👑 بازی انحصار",
    "bank_trade": "🏦 معامله با بانک/بندر",
    "create_trade_offer": "🤝 پیشنهاد معامله",
    "counter_trade": "↔️ Counter Offer",
    "accept_trade": "✅ پذیرش پیشنهاد",
    "reject_trade": "❌ رد پیشنهاد",
    "finalize_trade": "🔒 نهایی‌کردن معامله",
    "cancel_trade": "لغو معامله",
    "end_turn": "⏭ پایان نوبت",
    "debug_force_dice": "🧪 تنظیم تاس تستی",
    "debug_give_resource": "🧪 افزودن منبع تستی",
}

BOARD_ACTION_IDS = {
    "place_initial_settlement", "place_initial_road", "move_robber",
    "place_road", "place_settlement", "place_city",
}
