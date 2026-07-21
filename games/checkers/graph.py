from __future__ import annotations

from engine.graph import GraphTransition, make_graph_definition
from games.checkers.rules import COLOR_LABELS, legal_moves, opponent, piece_count


def resolve_move_flow(ctx, action, result) -> None:
    """Resolve only flow/outcome after MoveCheckersPieceOperation changed the board."""
    board = ctx.state.vars["board"]
    color = ctx.player.vars["color"]
    destination = result.data["to"]
    captured_piece_id = result.data.get("captured_piece_id")
    promoted = bool(result.data.get("promoted"))

    continuation = [] if promoted else legal_moves(board, color, destination)
    if captured_piece_id and continuation:
        ctx.state.vars["forced_piece"] = destination
        result.data["must_continue"] = True
        ctx.log(
            "checkers_multi_jump_required",
            {
                "player_id": ctx.player.user_id,
                "piece_id": result.data["piece_id"],
                "square": destination,
                "choices": [item["id"] for item in continuation],
            },
        )
        ctx.emit_presentation_event(
            "checkers_multi_jump_required",
            {"piece_id": result.data["piece_id"], "square": destination},
            target_user_id=ctx.player.user_id,
        )
        return

    ctx.state.vars["forced_piece"] = None
    enemy_color = opponent(color)
    enemy_player = next(
        (player for player in ctx.state.players.values() if player.vars.get("color") == enemy_color),
        None,
    )
    enemy_has_pieces = piece_count(board, enemy_color) > 0
    enemy_has_moves = bool(legal_moves(board, enemy_color)) if enemy_has_pieces else False

    if not enemy_has_pieces or not enemy_has_moves:
        winner_text = f"🏆 {ctx.player.name} برنده چکرز شد!"
        ctx.emit_presentation_event(
            "checkers_game_finished",
            {
                "winner_id": ctx.player.user_id,
                "winner_color": color,
                "reason": "no_pieces" if not enemy_has_pieces else "no_legal_moves",
            },
        )
        ctx.end_game([ctx.player.user_id], winner_text)
        return

    if int(ctx.state.vars.get("quiet_half_moves", 0)) >= 80:
        ctx.emit_presentation_event(
            "checkers_game_finished",
            {"winner_id": None, "reason": "draw_40_move_rule"},
        )
        ctx.end_game([], "🤝 بازی پس از ۴۰ حرکت بدون گرفتن مهره مساوی شد.")
        return

    ctx.next_turn()
    if enemy_player:
        ctx.log(
            "checkers_turn_changed",
            {
                "player_id": enemy_player.user_id,
                "player_name": enemy_player.name,
                "color": enemy_color,
                "color_label": COLOR_LABELS[enemy_color],
            },
        )


def build_checkers_graph(game_def):
    return make_graph_definition(
        game_def=game_def,
        title="Checkers Hybrid Game Graph",
        version="1.0",
        phase_turns={
            "lobby": "checkers_lobby_turn",
            "playing": "checkers_turn",
            "ended": None,
        },
        turn_actions={
            "checkers_lobby_turn": ["join_game", "start_game"],
            "checkers_turn": ["move_piece"],
        },
        transitions=[
            GraphTransition(
                id="start_checkers",
                from_phase_id="lobby",
                from_turn_id="checkers_lobby_turn",
                action_id="start_game",
                target_phase_id="playing",
                label="شروع بازی → ورود به صفحه چکرز",
            ),
            GraphTransition(
                id="resolve_checkers_move",
                from_phase_id="playing",
                from_turn_id="checkers_turn",
                action_id="move_piece",
                handler_id="resolve_move_flow",
                label="بررسی چندپرش، برد، مساوی یا نوبت بعد",
            ),
        ],
        handlers={"resolve_move_flow": resolve_move_flow},
        notes=(
            "جریان Phase/Turn/Action/Operation در گراف تعریف شده است؛ "
            "محاسبه حرکت‌های قانونی همچنان در games/checkers/rules.py باقی می‌ماند."
        ),
    )
