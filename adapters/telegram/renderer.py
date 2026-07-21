from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

from engine.definitions import ActionView, InputRequest
from engine.runtime import GameView


def game_list_keyboard(games: list[GameView]) -> InlineKeyboardMarkup:
    rows = []
    for game in games:
        rows.append([InlineKeyboardButton(text=f"🎮 {game.name}", callback_data=f"newgame:{game.id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def actions_keyboard(actions: list[ActionView] | None) -> InlineKeyboardMarkup:
    rows = []
    for action in actions or []:
        rows.append([InlineKeyboardButton(text=action.label, callback_data=f"action:{action.id}")])
    rows.append([
        InlineKeyboardButton(text="👤 اکشن‌های من", callback_data="system:myactions"),
        InlineKeyboardButton(text="📊 Status", callback_data="system:status"),
    ])
    rows.append([InlineKeyboardButton(text="♻️ Reset", callback_data="system:reset")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def input_keyboard(request: InputRequest, token: str) -> InlineKeyboardMarkup:
    rows = []
    for option in request.options:
        rows.append([
            InlineKeyboardButton(
                text=option.label,
                callback_data=f"pick:{token}:{option.value}",
            )
        ])
    rows.append([InlineKeyboardButton(text="⬅️ Cancel", callback_data="system:status")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def miniapp_open_keyboard(url: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🎲 بازکردن صفحه بازی", web_app=WebAppInfo(url=url))
    ]])
