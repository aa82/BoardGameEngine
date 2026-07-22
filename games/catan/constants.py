from __future__ import annotations

GAME_VERSION = "12.0.0"
STATE_SCHEMA_VERSION = 1
GAME_DEFINITION_VERSION = "12.0.0"

PLAYER_COLORS = [
    {"id": "red", "label": "قرمز", "hex": "#e84c4f"},
    {"id": "blue", "label": "آبی", "hex": "#3a7bd5"},
    {"id": "white", "label": "سفید", "hex": "#f4f1e8"},
    {"id": "orange", "label": "نارنجی", "hex": "#f39a32"},
]

RESOURCES = ("wood", "brick", "wool", "grain", "ore")
RESOURCE_LABELS = {
    "wood": "چوب",
    "brick": "آجر",
    "wool": "پشم",
    "grain": "گندم",
    "ore": "سنگ معدن",
}
RESOURCE_ICONS = {
    "wood": "🌲",
    "brick": "🧱",
    "wool": "🐑",
    "grain": "🌾",
    "ore": "⛰️",
}

TERRAIN_TO_RESOURCE = {
    "forest": "wood",
    "hills": "brick",
    "pasture": "wool",
    "fields": "grain",
    "mountains": "ore",
    "desert": None,
}
TERRAIN_LABELS = {
    "forest": "جنگل",
    "hills": "تپه",
    "pasture": "مرتع",
    "fields": "مزرعه",
    "mountains": "کوه",
    "desert": "بیابان",
}
TERRAIN_COLORS = {
    "forest": "#397a4b",
    "hills": "#b85e3c",
    "pasture": "#87b85f",
    "fields": "#d8bd54",
    "mountains": "#7f8791",
    "desert": "#d8bd87",
}
TERRAIN_COUNTS = {
    "forest": 4,
    "pasture": 4,
    "fields": 4,
    "hills": 3,
    "mountains": 3,
    "desert": 1,
}
NUMBER_TOKENS = [2, 3, 3, 4, 4, 5, 5, 6, 6, 8, 8, 9, 9, 10, 10, 11, 11, 12]

PIECE_LIMITS = {"roads": 15, "settlements": 5, "cities": 4}
BUILD_COSTS = {
    "road": {"wood": 1, "brick": 1},
    "settlement": {"wood": 1, "brick": 1, "wool": 1, "grain": 1},
    "city": {"ore": 3, "grain": 2},
    "development": {"wool": 1, "grain": 1, "ore": 1},
}

DEV_CARD_COUNTS = {
    "knight": 14,
    "victory_point": 5,
    "road_building": 2,
    "year_of_plenty": 2,
    "monopoly": 2,
}
DEV_CARD_LABELS = {
    "knight": "شوالیه",
    "victory_point": "امتیاز پیروزی",
    "road_building": "راه‌سازی",
    "year_of_plenty": "سال فراوانی",
    "monopoly": "انحصار",
}

PORT_TYPES = [
    "generic", "wood", "generic", "brick", "generic", "grain", "generic", "wool", "ore"
]
PORT_LABELS = {
    "generic": "۳:۱",
    "wood": "چوب ۲:۱",
    "brick": "آجر ۲:۱",
    "wool": "پشم ۲:۱",
    "grain": "گندم ۲:۱",
    "ore": "سنگ معدن ۲:۱",
}

BANK_RESOURCE_COUNT = 19
VICTORY_TARGET = 10
