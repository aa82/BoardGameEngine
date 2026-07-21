from __future__ import annotations

from engine.presentation import build_base_player_view
from games.checkers.rules import BLACK, COLOR_LABELS, RED, king_count, legal_moves, piece_count


def build_checkers_player_view(game, state, viewer_user_id: int, controls, messages, events) -> dict:
    viewer = state.players.get(viewer_user_id)
    viewer_color = viewer.vars.get("color") if viewer else None
    current = state.current_player()
    board = state.vars.get("board", {})
    forced_piece = state.vars.get("forced_piece")

    if state.phase_id == "lobby":
        title = "لابی چکرز"
        subtitle = "دو بازیکن وارد می‌شوند و میزبان بازی را شروع می‌کند."
    elif state.ended:
        title = "چکرز تمام شد"
        subtitle = state.winner_text
    else:
        title = "چکرز ۸×۸"
        subtitle = f"نوبت {current.name}" if current else "در انتظار بازیکن بعدی"

    components: list[dict] = [
        {
            "type": "hero",
            "eyebrow": "American / English Checkers",
            "title": title,
            "subtitle": subtitle,
            "badges": [
                {"label": f"حرکت {state.vars.get('move_number', 0)}", "tone": "neutral"},
                {"label": "گرفتن اجباری", "tone": "warning"},
                {"label": "چندپرش", "tone": "info"},
            ],
        }
    ]

    if viewer is None:
        components.append(
            {
                "type": "notice",
                "tone": "warning",
                "title": "تماشاگر",
                "text": "برای حرکت‌دادن مهره‌ها باید عضو این بازی باشی.",
            }
        )
    elif state.phase_id == "lobby":
        components.append(
            {
                "type": "notice",
                "tone": "info",
                "title": "در انتظار شروع",
                "text": "با دو بازیکن، میزبان می‌تواند بازی را شروع کند.",
            }
        )
    elif state.ended:
        components.append(
            {
                "type": "notice",
                "tone": "success" if viewer_user_id in state.winner_ids else "neutral",
                "title": "نتیجه بازی",
                "text": state.winner_text,
            }
        )
    elif state.current_player_id() == viewer_user_id:
        text = "مهره درخشان را انتخاب کن و سپس روی خانه مقصد بزن."
        if forced_piece:
            text = f"باید گرفتن را با همان مهره روی خانه {forced_piece} ادامه بدهی."
        components.append(
            {
                "type": "notice",
                "tone": "action",
                "title": "نوبت توست",
                "text": text,
            }
        )
    else:
        components.append(
            {
                "type": "notice",
                "tone": "info",
                "title": "منتظر نوبت",
                "text": f"الان نوبت {current.name if current else 'بازیکن دیگر'} است.",
            }
        )

    players = []
    for player in state.players.values():
        color = player.vars.get("color")
        players.append(
            {
                "id": player.user_id,
                "name": player.name,
                "status": "active" if player.user_id == state.current_player_id() and not state.ended else "waiting",
                "status_label": "نوبت فعلی" if player.user_id == state.current_player_id() and not state.ended else "در بازی",
                "role": COLOR_LABELS.get(color, "هنوز تعیین نشده"),
                "badges": [
                    *( ["تو"] if player.user_id == viewer_user_id else [] ),
                    *( ["میزبان"] if player.user_id == state.host_user_id else [] ),
                    *( [f"{piece_count(board, color)} مهره"] if color else [] ),
                    *( [f"{king_count(board, color)} شاه"] if color else [] ),
                ],
            }
        )
    components.append({"type": "player_grid", "title": "بازیکن‌ها", "players": players})

    legal = []
    if (
        viewer
        and viewer_color
        and state.current_player_id() == viewer_user_id
        and not state.ended
        and state.phase_id == "playing"
    ):
        legal = legal_moves(board, viewer_color, forced_piece)

    pieces = [
        {
            "id": piece["id"],
            "square": square,
            "color": piece["color"],
            "king": bool(piece.get("king")),
        }
        for square, piece in board.items()
    ]
    components.append(
        {
            "type": "checkers_board",
            "id": "main_checkers_board",
            "title": "صفحه بازی",
            "orientation": viewer_color or RED,
            "viewer_color": viewer_color,
            "current_color": current.vars.get("color") if current else None,
            "forced_piece": forced_piece,
            "pieces": pieces,
            "legal_moves": legal,
            "interaction": {
                "action_id": "move_piece",
                "input_id": "move_id",
                "enabled": bool(legal),
            },
        }
    )

    last_move = state.vars.get("last_move")
    if last_move:
        components.append(
            {
                "type": "checkers_last_move",
                "title": "آخرین حرکت",
                "player": last_move.get("player_name"),
                "from": last_move.get("from"),
                "to": last_move.get("to"),
                "captured": bool(last_move.get("captured_piece_id")),
                "promoted": bool(last_move.get("promoted")),
            }
        )

    if state.ended:
        components.append(
            {
                "type": "result",
                "title": "نتیجه چکرز",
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
        theme={
            "variant": "checkers",
            "background": "wood",
            "accent": "amber",
        },
        controls=controls,
        messages=messages,
        events=events,
        components=components,
        meta={
            "viewer_color": viewer_color,
            "current_player_id": state.current_player_id(),
            "forced_piece": forced_piece,
            "move_number": state.vars.get("move_number", 0),
        },
    )
