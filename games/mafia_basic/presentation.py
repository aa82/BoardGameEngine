from __future__ import annotations

from engine.presentation import build_base_player_view
from games.mafia_basic.rules import (
    REVEAL_ROLE_ON_DEATH,
    alive_players,
    public_role_name,
    role_description,
)


PHASE_COPY = {
    "lobby": ("لابی بازی", "بازیکن‌ها وارد می‌شوند و میزبان بازی را شروع می‌کند."),
    "night_mafia": ("شب: تصمیم مافیا", "اعضای زنده مافیا باید رأی شب خود را ثبت کنند."),
    "night_doctor": ("شب: نوبت دکتر", "دکتر یک بازیکن را برای محافظت انتخاب می‌کند."),
    "night_detective": ("شب: نوبت کارآگاه", "کارآگاه یک بازیکن را بررسی می‌کند."),
    "day_vote": ("روز: رأی‌گیری", "همه بازیکن‌های زنده باید رأی خود را ثبت کنند."),
    "ended": ("پایان بازی", "نتیجه نهایی مشخص شده است."),
}

ROLE_TONES = {
    "mafia": "danger",
    "doctor": "success",
    "detective": "info",
    "villager": "neutral",
}


def _viewer_notice(state, viewer, controls) -> dict:
    if viewer is None:
        return {
            "type": "notice",
            "tone": "warning",
            "title": "تماشاگر",
            "text": "تو عضو این بازی نیستی و فقط اطلاعات عمومی را می‌بینی.",
        }
    if state.ended:
        return {
            "type": "notice",
            "tone": "success" if viewer.user_id in state.winner_ids else "neutral",
            "title": "بازی تمام شد",
            "text": state.winner_text,
        }
    if not viewer.vars.get("alive", True):
        return {
            "type": "notice",
            "tone": "danger",
            "title": "از بازی حذف شده‌ای",
            "text": "می‌توانی ادامه بازی را ببینی، اما دیگر اکشنی انجام نمی‌دهی.",
        }
    allowed = [control for control in controls if control.allowed]
    if allowed:
        return {
            "type": "notice",
            "tone": "action",
            "title": "نوبت اقدام توست",
            "text": "اکشن فعال پایین صفحه را انجام بده.",
        }
    role = viewer.private_vars.get("role")
    waiting = {
        "night_mafia": "در انتظار ثبت رأی اعضای مافیا هستی.",
        "night_doctor": "در انتظار تصمیم دکتر هستی.",
        "night_detective": "در انتظار بررسی کارآگاه هستی.",
        "day_vote": "رأی تو ثبت شده؛ منتظر رأی بقیه بازیکن‌ها هستی.",
        "lobby": "منتظر شروع بازی توسط میزبان هستی.",
    }
    if state.phase_id == "night_mafia" and role == "mafia":
        waiting["night_mafia"] = "رأی شب تو ثبت شده؛ منتظر سایر اعضای مافیا هستی."
    return {
        "type": "notice",
        "tone": "info",
        "title": "در انتظار ادامه بازی",
        "text": waiting.get(state.phase_id, "فعلاً اکشنی برای تو وجود ندارد."),
    }


def build_mafia_player_view(game, state, viewer_user_id: int, controls, messages, events=None) -> dict:
    viewer = state.players.get(viewer_user_id)
    role = viewer.private_vars.get("role") if viewer else None
    phase_title, phase_subtitle = PHASE_COPY.get(state.phase_id, (state.phase_id, ""))

    components: list[dict] = [
        {
            "type": "hero",
            "eyebrow": f"روز {state.vars.get('day', 0)} • شب {state.vars.get('night', 0)}",
            "title": phase_title,
            "subtitle": phase_subtitle,
            "badges": [
                {"label": f"{len(alive_players(state))} زنده", "tone": "success"},
                {"label": f"{len(state.players)} بازیکن", "tone": "neutral"},
            ],
        }
    ]

    if viewer and role:
        role_card = {
            "type": "role_card",
            "role_id": role,
            "title": public_role_name(role),
            "description": role_description(role),
            "tone": ROLE_TONES.get(role, "neutral"),
            "icon": {"mafia": "🎭", "doctor": "🛡", "detective": "🔎", "villager": "🏘"}.get(role, "🎴"),
            "details": [],
        }
        if role == "mafia":
            team = [
                player.name
                for player in state.players.values()
                if player.private_vars.get("role") == "mafia" and player.user_id != viewer_user_id
            ]
            role_card["details"].append({"label": "هم‌تیمی‌ها", "value": "، ".join(team) if team else "نداری"})
        if role == "doctor" and state.private_vars.get("last_doctor_save_target"):
            previous = state.players.get(state.private_vars["last_doctor_save_target"])
            if previous:
                role_card["details"].append({"label": "محافظت شب قبل", "value": previous.name})
        components.append(role_card)

    components.append(_viewer_notice(state, viewer, controls))

    mafia_team_ids = {
        player.user_id for player in state.players.values()
        if player.private_vars.get("role") == "mafia"
    }
    player_cards = []
    for player in state.players.values():
        alive = player.vars.get("alive", True)
        badges = []
        visible_role = None
        if state.ended or (not alive and REVEAL_ROLE_ON_DEATH):
            visible_role = public_role_name(player.private_vars.get("role", "unknown"))
        elif role == "mafia" and player.user_id in mafia_team_ids:
            visible_role = "مافیا"
        if player.user_id == viewer_user_id:
            badges.append("تو")
        if player.user_id == state.host_user_id:
            badges.append("میزبان")
        if state.phase_id == "day_vote" and alive and player.vars.get("voted", False):
            badges.append("رأی داده")
        player_cards.append(
            {
                "id": player.user_id,
                "name": player.name,
                "status": "alive" if alive else "dead",
                "status_label": "زنده" if alive else "حذف‌شده",
                "role": visible_role,
                "badges": badges,
            }
        )
    components.append({"type": "player_grid", "title": "بازیکن‌ها", "players": player_cards})

    if role == "mafia" and state.phase_id.startswith("night") and not state.ended:
        mafia_votes = []
        for mafia_id, target_id in state.private_vars.get("mafia_targets", {}).items():
            mafia = state.players.get(mafia_id)
            target = state.players.get(target_id)
            if mafia and target:
                mafia_votes.append({"actor": mafia.name, "target": target.name})
        components.append(
            {
                "type": "private_list",
                "title": "رأی‌های تیم مافیا",
                "empty_text": "هنوز رأیی ثبت نشده است.",
                "items": mafia_votes,
                "tone": "danger",
            }
        )

    if role == "detective" and viewer:
        investigations = list(viewer.private_vars.get("investigations", []))
        components.append(
            {
                "type": "investigation_list",
                "title": "یادداشت‌های کارآگاه",
                "items": investigations,
                "empty_text": "هنوز کسی را بررسی نکرده‌ای.",
            }
        )

    if state.phase_id == "day_vote":
        votes = state.vars.get("votes", {})
        components.append(
            {
                "type": "progress",
                "title": "پیشرفت رأی‌گیری",
                "value": len(votes),
                "max": len(alive_players(state)),
                "label": f"{len(votes)} از {len(alive_players(state))} رأی ثبت شده",
            }
        )

    if state.ended:
        components.append(
            {
                "type": "result",
                "title": "نتیجه بازی",
                "text": state.winner_text,
                "is_winner": bool(viewer and viewer.user_id in state.winner_ids),
            }
        )

    return build_base_player_view(
        state=state,
        game_id=game.game_id,
        game_name=game.name,
        viewer_user_id=viewer_user_id,
        phase_title=phase_title,
        phase_subtitle=phase_subtitle,
        theme={
            "variant": "mafia",
            "background": "night" if state.phase_id.startswith("night") else "day",
            "accent": "crimson",
        },
        controls=controls,
        messages=messages,
        events=events or [],
        components=components,
        meta={
            "day": state.vars.get("day", 0),
            "night": state.vars.get("night", 0),
            "role": role,
        },
    )
