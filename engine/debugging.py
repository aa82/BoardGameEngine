from __future__ import annotations

import re
from typing import Any


STAGE_LABELS = {
    "runtime": "Runtime",
    "game": "Game",
    "phase": "Phase",
    "turn": "Turn",
    "action": "Action",
    "operation": "Operation",
    "context": "Context",
}

TECHNICAL_NAMES = {
    "SimpleRaceGame": "بازی مسابقه ساده",
    "MafiaBasicGame": "بازی مافیای پایه",
    "CheckersGame": "بازی چکرز",
    "LobbyPhase": "فاز لابی",
    "RacePhase": "فاز مسابقه",
    "NightMafiaPhase": "فاز شب مافیا",
    "NightDoctorPhase": "فاز شب دکتر",
    "NightDetectivePhase": "فاز شب کارآگاه",
    "DayVotePhase": "فاز رأی‌گیری روز",
    "EndedPhase": "فاز پایان",
    "LobbyTurn": "نوبت لابی",
    "RaceTurn": "نوبت مسابقه",
    "MafiaKillTurn": "نوبت انتخاب مافیا",
    "DoctorTurn": "نوبت دکتر",
    "DetectiveTurn": "نوبت کارآگاه",
    "VoteTurn": "نوبت رأی‌گیری",
    "CheckersTurn": "نوبت حرکت چکرز",
    "JoinGameAction": "اکشن ورود به بازی",
    "StartGameAction": "اکشن شروع بازی",
    "RollDiceAction": "اکشن تاس‌ریزی",
    "ChooseKillTargetAction": "اکشن انتخاب هدف مافیا",
    "ChooseSaveTargetAction": "اکشن محافظت دکتر",
    "InvestigateTargetAction": "اکشن بررسی کارآگاه",
    "VotePlayerAction": "اکشن رأی دادن",
    "MovePieceAction": "اکشن حرکت مهره چکرز",
    "JoinPlayerOperation": "عملیات افزودن بازیکن",
    "MarkGameStartedOperation": "عملیات شروع مسابقه",
    "RollDiceAndMoveOperation": "عملیات تاس و حرکت",
    "StartMafiaGameOperation": "عملیات پخش نقش‌ها و شروع مافیا",
    "ChooseKillTargetOperation": "عملیات ثبت هدف مافیا",
    "ChooseSaveTargetOperation": "عملیات ثبت محافظت دکتر",
    "InvestigateTargetOperation": "عملیات بررسی نقش",
    "VotePlayerOperation": "عملیات ثبت رأی",
    "StartCheckersGameOperation": "عملیات چیدن صفحه چکرز",
    "MoveCheckersPieceOperation": "عملیات حرکت مهره چکرز",
}

ACTION_LABELS = {
    "join_game": "ورود به بازی",
    "start_game": "شروع بازی",
    "roll_dice": "تاس‌ریزی",
    "choose_kill_target": "رأی شب مافیا",
    "choose_save_target": "محافظت دکتر",
    "investigate_target": "بررسی کارآگاه",
    "vote_player": "رأی دادن",
    "move_piece": "حرکت مهره چکرز",
}

EVENT_LABELS = {
    "game_created": "ساخت بازی",
    "player_joined": "ورود بازیکن",
    "game_started": "شروع مسابقه",
    "dice_rolled": "تاس‌ریزی",
    "mafia_game_started": "شروع مافیا",
    "night_started": "شروع شب",
    "day_started": "شروع روز",
    "mafia_target_chosen": "ثبت هدف مافیا",
    "doctor_save_chosen": "ثبت محافظت دکتر",
    "detective_investigated": "بررسی کارآگاه",
    "player_voted": "ثبت رأی",
    "night_resolved": "حل نتیجه شب",
    "vote_resolved": "حل نتیجه رأی‌گیری",
    "game_ended": "پایان بازی",
    "checkers_game_started": "شروع چکرز",
    "checkers_piece_moved": "حرکت مهره چکرز",
    "checkers_multi_jump_required": "اجبار ادامه مهره‌گیری",
    "checkers_turn_changed": "تغییر نوبت چکرز",
}


def _humanize_identifier(value: str) -> str:
    if not value:
        return "بخش نامشخص"
    if value in TECHNICAL_NAMES:
        return TECHNICAL_NAMES[value]
    value = re.sub(r"(?<!^)(?=[A-Z])", " ", value)
    return value.replace("_", " ").strip()


def _action_name(action_id: Any) -> str:
    value = str(action_id or "")
    return ACTION_LABELS.get(value, value or "اکشن نامشخص")


def _player_ref(data: dict[str, Any]) -> str:
    name = data.get("user_name") or data.get("name") or data.get("player_name")
    user_id = data.get("user_id") or data.get("player_id")
    if name and user_id is not None:
        return f"{name} (#{user_id})"
    if name:
        return str(name)
    if user_id is not None:
        return f"بازیکن #{user_id}"
    return "بازیکن"


def _technical_subject(function: str) -> str:
    owner = function.split(".", 1)[0]
    return _humanize_identifier(owner)


def describe_debug_event(
    stage: str,
    function: str,
    data: dict[str, Any],
    *,
    phase_id: str | None = None,
    turn_id: str | None = None,
    current_player_id: int | None = None,
) -> tuple[str, str]:
    """Return a readable Persian description and a severity level.

    The technical function name is intentionally kept outside this function by
    GameState, so the GUI can show both the readable story and exact code path.
    """

    if function == "GameRuntime.create_game.start":
        return f"درخواست ساخت بازی «{data.get('game_type', 'نامشخص')}» دریافت شد.", "info"
    if function == "GameRuntime.create_game.end":
        return f"بازی ساخته شد و وارد فاز «{data.get('phase_id') or phase_id}» شد.", "success"
    if function == "GameRuntime.perform_action.start":
        return f"{_player_ref(data)} اکشن «{_action_name(data.get('action_id'))}» را درخواست کرد.", "info"
    if function == "GameRuntime.perform_action.end":
        return f"اکشن «{_action_name(data.get('action_id'))}» کامل شد؛ فاز فعلی «{data.get('phase_id') or phase_id}» است.", "success"
    if function == "GameRuntime._validate_action.start":
        return f"انجین در حال بررسی مجاز بودن اکشن «{_action_name(data.get('action_id'))}» است.", "info"
    if function == "GameRuntime._validate_action.allowed":
        return f"اکشن «{_action_name(data.get('action_id'))}» برای این بازیکن مجاز است.", "success"
    if function == "GameRuntime._validate_action.denied":
        return f"اکشن رد شد: {data.get('message', 'اجازه اجرای آن وجود ندارد.')}", "warning"
    if function == "GameRuntime._validate_action.invalid_action":
        return f"اکشن با شناسه «{data.get('action_id')}» در تعریف بازی پیدا نشد.", "error"
    if function == "GameRuntime.perform_action.invalid_payload":
        return f"ورودی اکشن معتبر نبود و اجرا متوقف شد: {data.get('message', 'ورودی نامعتبر')}", "warning"
    if function == "GameRuntime.perform_action.rule_error":
        return f"قانون بازی اجازه اجرای اکشن را نداد: {data.get('message', 'حرکت نامعتبر')}", "warning"
    if function == "GameRuntime.get_available_actions":
        return f"اکشن‌های مجاز بازیکن #{data.get('user_id')} برای نوبت «{data.get('turn_id') or turn_id}» محاسبه شد.", "info"
    if function == "GameRuntime.get_actions_for_buttons":
        return f"دکمه‌های قابل نمایش برای نوبت «{data.get('turn_id') or turn_id}» ساخته شد.", "info"
    if function == "GameRuntime.get_action_controls":
        return f"کنترل‌های گرافیکی بازیکن #{data.get('user_id')} آماده شد.", "info"
    if function == "GameRuntime.request_input":
        return f"اکشن «{_action_name(data.get('action_id'))}» به ورودی «{data.get('input_id')}» نیاز دارد.", "info"

    if function == "ActionContext.add_player":
        return f"{_player_ref(data)} برای اضافه‌شدن به بازی بررسی شد.", "info"
    if function == "ActionContext.add_player.already_joined":
        return f"بازیکن #{data.get('user_id')} از قبل عضو بازی بود؛ ورودی تکراری نادیده گرفته شد.", "warning"
    if function == "ActionContext.set_phase":
        return f"فاز بازی از «{data.get('from')}» به «{data.get('to')}» تغییر کرد.", "success"
    if function == "ActionContext.set_turn":
        return f"نوبت فعال از «{data.get('from')}» به «{data.get('to')}» تغییر کرد.", "success"
    if function == "ActionContext.setup_turn_order":
        return f"ترتیب نوبت بازیکن‌ها تنظیم شد: {data.get('turn_order', [])}.", "success"
    if function == "ActionContext.next_turn":
        return f"نوبت از بازیکن #{data.get('from_player_id')} به بازیکن #{data.get('to_player_id')} رسید.", "success"
    if function == "ActionContext.end_game":
        winner_text = data.get("winner_text") or "نتیجه بازی ثبت شد."
        return f"بازی پایان یافت: {winner_text}", "success"
    if function == "ActionContext.random_int":
        return f"عدد تصادفی بین {data.get('min')} و {data.get('max')} تولید شد: {data.get('value')}.", "info"
    if function == "ActionContext.shuffle":
        return "ترتیب آیتم‌ها به‌صورت تصادفی بر زده شد.", "info"
    if function == "ActionContext.log":
        event_type = str(data.get("event_type") or "رویداد")
        return f"رویداد «{EVENT_LABELS.get(event_type, event_type)}» در تاریخچه بازی ثبت شد.", "info"
    if function == "ActionContext.emit_presentation_event":
        target = data.get("target_user_id")
        suffix = f" برای بازیکن #{target}" if target is not None else " برای همه بازیکن‌ها"
        return f"رویداد نمایشی «{data.get('event_type')}»{suffix} ساخته شد.", "info"
    if function == "ActionContext.send_public":
        return f"یک پیام عمومی آماده ارسال شد: {data.get('text', '')}", "info"
    if function == "ActionContext.send_private":
        return f"یک پیام خصوصی برای بازیکن #{data.get('target_user_id')} آماده شد.", "info"

    subject = _technical_subject(function)
    if function.endswith(".execute.start"):
        if stage == "action":
            return f"{subject} شروع به اجرا کرد.", "info"
        if stage == "operation":
            return f"{subject} در حال اعمال تغییر روی وضعیت بازی است.", "info"
    if function.endswith(".execute.end"):
        if stage == "action":
            return f"{subject} با موفقیت تمام شد.", "success"
        if stage == "operation":
            return f"{subject} تغییرات خود را کامل کرد.", "success"
    if function.endswith(".on_enter.start"):
        return f"ورود به {subject} آغاز شد.", "info"
    if function.endswith(".on_enter.end"):
        return f"تنظیمات ورود به {subject} کامل شد.", "success"
    if function.endswith(".after_action.start"):
        return f"{subject} در حال بررسی نتیجه اکشن و تعیین ادامه جریان است.", "info"
    if function.endswith(".after_action.end"):
        return f"بررسی پس از اکشن در {subject} کامل شد.", "success"
    if function.endswith(".setup_game.start"):
        return f"مقادیر اولیه {subject} در حال ساخته‌شدن است.", "info"
    if function.endswith(".setup_game.end"):
        return f"مقادیر اولیه {subject} آماده شد.", "success"
    if function.endswith(".action_ids_for"):
        allowed = data.get("allowed_action_ids", [])
        readable = [_action_name(item) for item in allowed]
        return f"{subject} اکشن‌های مجاز را مشخص کرد: {readable or ['هیچ‌کدام']}.", "info"

    stage_label = STAGE_LABELS.get(stage, stage)
    return f"یک رویداد در لایه {stage_label} اجرا شد: {_humanize_identifier(function)}.", "info"
