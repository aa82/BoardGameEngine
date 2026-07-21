from __future__ import annotations

from engine.presentation import build_base_player_view


def ordered_players(state):
    if not state.turn_order:
        return list(state.players.values())
    result = []
    seen = set()
    for user_id in state.turn_order:
        player = state.players.get(user_id)
        if player is not None:
            result.append(player)
            seen.add(user_id)
    result.extend(player for user_id, player in state.players.items() if user_id not in seen)
    return result


def build_simple_race_player_view(game, state, viewer_user_id: int, controls, messages, events=None) -> dict:
    viewer = state.players.get(viewer_user_id)
    target = int(state.vars.get("target_position", 20))
    current = state.current_player()

    if state.phase_id == "lobby":
        title = "آماده‌سازی مسابقه"
        subtitle = "بازیکن‌ها وارد می‌شوند و میزبان مسابقه را شروع می‌کند."
    elif state.ended:
        title = "مسابقه تمام شد"
        subtitle = state.winner_text
    else:
        title = "مسابقه در حال اجرا"
        subtitle = f"نوبت {current.name}" if current else "منتظر نوبت بعدی"

    components = [
        {
            "type": "hero",
            "eyebrow": f"هدف: خانه {target}",
            "title": title,
            "subtitle": subtitle,
            "badges": [
                {"label": f"{len(state.players)} بازیکن", "tone": "neutral"},
                {"label": "نوبتی", "tone": "info"},
            ],
        }
    ]

    if viewer is None:
        notice = {"type": "notice", "tone": "warning", "title": "تماشاگر", "text": "برای بازی‌کردن ابتدا وارد مسابقه شو."}
    elif state.ended:
        notice = {
            "type": "notice",
            "tone": "success" if viewer_user_id in state.winner_ids else "neutral",
            "title": "نتیجه مسابقه",
            "text": state.winner_text,
        }
    elif state.phase_id == "race" and state.current_player_id() == viewer_user_id:
        notice = {"type": "notice", "tone": "action", "title": "نوبت توست", "text": "دکمه تاس را بزن و مهره‌ات را حرکت بده."}
    elif state.phase_id == "race":
        notice = {"type": "notice", "tone": "info", "title": "منتظر نوبت", "text": f"الان نوبت {current.name if current else 'بازیکن بعدی'} است."}
    else:
        notice = {"type": "notice", "tone": "info", "title": "لابی", "text": "منتظر شروع مسابقه توسط میزبان باش."}
    components.append(notice)

    tracks = []
    for index, player in enumerate(ordered_players(state), start=1):
        position = min(int(player.vars.get("position", 0)), target)
        tracks.append(
            {
                "id": player.user_id,
                "name": player.name,
                "position": position,
                "target": target,
                "percent": round((position / target) * 100) if target else 0,
                "is_viewer": player.user_id == viewer_user_id,
                "is_current": player.user_id == state.current_player_id() and not state.ended,
                "rank": index,
            }
        )
    components.append({"type": "race_track", "title": "مسیر مسابقه", "target": target, "players": tracks})

    dice_logs = [log for log in state.logs if log["type"] == "dice_rolled"]
    if dice_logs:
        data = dice_logs[-1]["data"]
        components.append(
            {
                "type": "last_move",
                "title": "آخرین حرکت",
                "player": data["player_name"],
                "dice": data["dice"],
                "from": data["from"],
                "to": min(data["to"], target),
            }
        )

    if state.ended:
        components.append(
            {
                "type": "result",
                "title": "برنده مسابقه",
                "text": state.winner_text,
                "is_winner": viewer_user_id in state.winner_ids,
            }
        )

    return build_base_player_view(
        state=state,
        game_id=game.game_id,
        game_name=game.name,
        viewer_user_id=viewer_user_id,
        phase_title=title,
        phase_subtitle=subtitle,
        theme={"variant": "race", "background": "track", "accent": "electric"},
        controls=controls,
        messages=messages,
        events=events or [],
        components=components,
        meta={"target_position": target, "current_player_id": state.current_player_id()},
    )
