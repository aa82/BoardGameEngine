import secrets
from dataclasses import dataclass

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, Message

from adapters.telegram.renderer import actions_keyboard, game_list_keyboard, input_keyboard, miniapp_open_keyboard
from app_config import miniapp_url
from engine.runtime import GameRuntime


@dataclass
class PendingInput:
    chat_id: int
    action_id: str
    input_id: str
    user_id: int


def display_name(user) -> str:
    if user.full_name:
        return user.full_name
    return f"user_{user.id}"


async def flush_outbox(bot: Bot, runtime: GameRuntime, chat_id: int) -> None:
    events = runtime.consume_outbox(chat_id)
    for event in events:
        if event.is_private and event.target_user_id is not None:
            try:
                await bot.send_message(event.target_user_id, event.text)
            except Exception:
                await bot.send_message(
                    chat_id,
                    "⚠️ نتونستم پیام خصوصی بفرستم. بازیکن باید اول ربات را در PV باز کند و /start بزند.",
                )
        else:
            await bot.send_message(chat_id, event.text)


def _game_board_text(runtime: GameRuntime, chat_id: int, prefix: str | None = None) -> str:
    parts = []
    if prefix:
        parts.append(f"✅ {prefix}")
    parts.append(runtime.render_public_state(chat_id))
    parts.append(
        "━━━━━━━━━━━━━━\n"
        "🎛 دکمه‌ها عمومی‌اند؛ انجین قبل از اجرای هر اکشن مجوز تو را چک می‌کند.\n"
        "👤 برای دیدن اکشن‌های مجاز خودت، «اکشن‌های من» را بزن."
    )
    return "\n\n".join(parts)


def _get_board_message_id(runtime: GameRuntime, chat_id: int) -> int | None:
    state = runtime.get_game(chat_id)
    if state is None:
        return None
    return state.vars.get("_telegram_board_message_id")


def _set_board_message_id(runtime: GameRuntime, chat_id: int, message_id: int) -> None:
    state = runtime.get_game(chat_id)
    if state is not None:
        state.vars["_telegram_board_message_id"] = message_id
        runtime._commit(state, "telegram_board_updated")


async def publish_game_board(
    bot: Bot,
    runtime: GameRuntime,
    chat_id: int,
    prefix: str | None = None,
    source_message: Message | None = None,
) -> None:
    """Show the current public board.

    If possible, edit the existing board message instead of spamming the chat.
    This is Telegram-adapter logic; the game state is still rendered by the game definition.
    """

    text = _game_board_text(runtime, chat_id, prefix)
    markup = actions_keyboard(runtime.get_actions_for_buttons(chat_id))

    if source_message is not None and source_message.chat.id == chat_id:
        try:
            await source_message.edit_text(text, reply_markup=markup)
            _set_board_message_id(runtime, chat_id, source_message.message_id)
            return
        except Exception:
            pass

    board_message_id = _get_board_message_id(runtime, chat_id)
    if board_message_id is not None:
        try:
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=board_message_id,
                text=text,
                reply_markup=markup,
            )
            return
        except Exception:
            pass

    sent = await bot.send_message(chat_id, text, reply_markup=markup)
    _set_board_message_id(runtime, chat_id, sent.message_id)


async def send_input_request(
    bot: Bot,
    runtime: GameRuntime,
    pending_inputs: dict[str, PendingInput],
    callback: CallbackQuery,
    input_result,
) -> None:
    token = secrets.token_urlsafe(6)
    pending_inputs[token] = PendingInput(
        chat_id=callback.message.chat.id,
        action_id=input_result.input_request.action_id,
        input_id=input_result.input_request.input_id,
        user_id=callback.from_user.id,
    )

    text = (
        f"🎮 بازی در چت: {callback.message.chat.title or callback.message.chat.id}\n\n"
        f"{input_result.input_request.prompt}"
    )
    markup = input_keyboard(input_result.input_request, token)

    if callback.message.chat.type == "private":
        await callback.message.answer(text, reply_markup=markup)
        await callback.answer()
        return

    try:
        await bot.send_message(callback.from_user.id, text, reply_markup=markup)
        await callback.answer("انتخاب‌ها در پی‌وی برات فرستاده شد.", show_alert=True)
    except Exception:
        pending_inputs.pop(token, None)
        await callback.answer(
            "برای انتخاب خصوصی، اول ربات را در PV باز کن و /start بزن؛ بعد دوباره این اکشن را بزن.",
            show_alert=True,
        )


def setup_handlers(dp: Dispatcher, runtime: GameRuntime) -> None:
    pending_inputs: dict[str, PendingInput] = {}

    @dp.message(CommandStart())
    async def start_handler(message: Message):
        await message.answer(
            "سلام 👋\n"
            "این ربات Board Game Engine پنج‌لولی را اجرا می‌کند.\n\n"
            "در گروه یا همین PV بزن /newgame و یک بازی بساز.\n"
            "بعد بازیکن‌ها Join Game می‌زنند و هاست Start Game را می‌زند."
        )

    @dp.message(Command("help"))
    async def help_handler(message: Message):
        await message.answer(
            "دستورها:\n\n"
            "/newgame - انتخاب و ساخت بازی\n"
            "/status - نمایش/به‌روزرسانی صفحه بازی\n"
            "/resetgame - ریست بازی فعلی\n\n"
            "نکته: در گروه، دکمه‌ها عمومی‌اند اما اجازه واقعی هر اکشن توسط انجین چک می‌شود."
        )


    @dp.message(Command("play"))
    async def play_handler(message: Message):
        url = miniapp_url()
        if message.chat.type != "private":
            await message.answer("برای بازکردن Mini App، اول در PV ربات /play را بزن.")
            return
        if not url:
            await message.answer("آدرس عمومی Mini App هنوز در تنظیمات سرور مشخص نشده است.")
            return
        chat_id = runtime.find_active_chat_for_user(message.from_user.id)
        if chat_id is None:
            await message.answer("فعلاً بازی فعالی برای این حساب تلگرام پیدا نشد. اول در گروه وارد بازی شو.")
            return
        await message.answer(
            "صفحه بازی مخصوص خودت را باز کن. هویتت با Telegram initData در سرور بررسی می‌شود.",
            reply_markup=miniapp_open_keyboard(url),
        )

    @dp.message(Command("newgame"))
    async def newgame_handler(message: Message):
        if runtime.get_game(message.chat.id) is not None:
            await publish_game_board(
                message.bot,
                runtime,
                message.chat.id,
                prefix="در این چت یک بازی فعال داریم.",
            )
            return
        await message.answer("🎮 کدوم بازی رو می‌خوای بسازی؟", reply_markup=game_list_keyboard(runtime.list_games()))

    @dp.message(Command("status"))
    async def status_handler(message: Message):
        state = runtime.get_game(message.chat.id)
        if state is None:
            await message.answer("هنوز بازی‌ای ساخته نشده. بزن /newgame")
            return
        await publish_game_board(message.bot, runtime, message.chat.id)

    @dp.message(Command("resetgame"))
    async def resetgame_handler(message: Message):
        runtime.reset_game(message.chat.id)
        await message.answer("بازی ریست شد ♻️\nبرای ساخت بازی جدید بزن /newgame")

    @dp.callback_query(F.data.startswith("newgame:"))
    async def choose_game_handler(callback: CallbackQuery, bot: Bot):
        game_type = callback.data.split(":", 1)[1]
        result = runtime.create_game(
            chat_id=callback.message.chat.id,
            game_type=game_type,
            creator_user_id=callback.from_user.id,
            creator_name=display_name(callback.from_user),
        )
        await callback.answer(result.message, show_alert=not result.ok)
        if not result.ok:
            if result.state is not None:
                await publish_game_board(bot, runtime, callback.message.chat.id, source_message=callback.message)
            return

        await publish_game_board(
            bot,
            runtime,
            callback.message.chat.id,
            prefix=result.message,
            source_message=callback.message,
        )
        await flush_outbox(bot, runtime, callback.message.chat.id)

    @dp.callback_query(F.data == "system:status")
    async def status_button_handler(callback: CallbackQuery, bot: Bot):
        state = runtime.get_game(callback.message.chat.id)
        if state is None:
            await callback.answer("هنوز بازی‌ای ساخته نشده.", show_alert=True)
            return
        await callback.answer()
        await publish_game_board(bot, runtime, callback.message.chat.id, source_message=callback.message)

    @dp.callback_query(F.data == "system:myactions")
    async def my_actions_handler(callback: CallbackQuery):
        state = runtime.get_game(callback.message.chat.id)
        if state is None:
            await callback.answer("هنوز بازی‌ای ساخته نشده.", show_alert=True)
            return

        actions = runtime.get_available_actions(callback.message.chat.id, callback.from_user.id)
        if not actions:
            current = state.current_player()
            extra = f"\nنوبت فعلی: {current.name}" if current else ""
            await callback.answer("فعلاً اکشن مجازی برای تو نیست." + extra, show_alert=True)
            return

        labels = "\n".join(f"• {a.label}" for a in actions)
        await callback.answer(f"اکشن‌های مجاز تو:\n{labels}", show_alert=True)

    @dp.callback_query(F.data == "system:reset")
    async def reset_button_handler(callback: CallbackQuery):
        runtime.reset_game(callback.message.chat.id)
        await callback.answer("بازی ریست شد ♻️")
        await callback.message.answer("بازی ریست شد ♻️\nبرای ساخت بازی جدید بزن /newgame")

    @dp.callback_query(F.data.startswith("action:"))
    async def action_handler(callback: CallbackQuery, bot: Bot):
        action_id = callback.data.split(":", 1)[1]
        chat_id = callback.message.chat.id

        input_result = runtime.request_input(chat_id, callback.from_user.id, action_id)
        if input_result.needs_input and input_result.input_request is not None:
            await send_input_request(bot, runtime, pending_inputs, callback, input_result)
            return

        if not input_result.ok:
            await callback.answer(input_result.message, show_alert=True)
            return

        result = runtime.perform_action(
            chat_id=chat_id,
            user_id=callback.from_user.id,
            user_name=display_name(callback.from_user),
            action_id=action_id,
            payload={},
        )
        await callback.answer(result.message, show_alert=not result.ok)
        if result.ok:
            await publish_game_board(bot, runtime, chat_id, prefix=result.message, source_message=callback.message)
            await flush_outbox(bot, runtime, chat_id)

    @dp.callback_query(F.data.startswith("pick:"))
    async def pick_handler(callback: CallbackQuery, bot: Bot):
        try:
            _, token, value = callback.data.split(":", 2)
        except ValueError:
            await callback.answer("انتخاب نامعتبر است.", show_alert=True)
            return

        pending = pending_inputs.pop(token, None)
        if pending is None:
            await callback.answer("این انتخاب منقضی شده یا قبلاً استفاده شده.", show_alert=True)
            return

        if pending.user_id != callback.from_user.id:
            await callback.answer("این انتخاب برای تو نیست.", show_alert=True)
            return

        result = runtime.perform_action(
            chat_id=pending.chat_id,
            user_id=callback.from_user.id,
            user_name=display_name(callback.from_user),
            action_id=pending.action_id,
            payload={pending.input_id: value},
        )
        await callback.answer(result.message, show_alert=not result.ok)
        if result.ok:
            await callback.message.answer("✅ انتخابت ثبت شد. برد بازی به‌روزرسانی شد.")
            await publish_game_board(bot, runtime, pending.chat_id, prefix=result.message)
            await flush_outbox(bot, runtime, pending.chat_id)

    @dp.message()
    async def fallback_handler(message: Message):
        await message.answer("پیامت رو گرفتم ✅\n\nبرای ساخت بازی بزن:\n/newgame")
