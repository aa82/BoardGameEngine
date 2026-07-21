from __future__ import annotations

from engine.definitions import ActionResult, Operation
from games.checkers.rules import (
    BLACK,
    COLOR_LABELS,
    RED,
    find_legal_move,
    initial_board,
    legal_moves,
    opponent,
    piece_count,
    should_promote,
)


class JoinCheckersPlayerOperation(Operation):
    name = "join_checkers_player"

    def execute(self, ctx, payload, result: ActionResult) -> None:
        if len(ctx.state.players) >= ctx.game_def.max_players and ctx.actor_user_id not in ctx.state.players:
            raise ValueError("ظرفیت بازی چکرز کامل است.")
        ctx.add_player(ctx.actor_user_id, ctx.actor_name or f"user_{ctx.actor_user_id}")


class StartCheckersGameOperation(Operation):
    name = "start_checkers_game"

    def execute(self, ctx, payload, result: ActionResult) -> None:
        player_ids = list(ctx.state.players.keys())
        if len(player_ids) != 2:
            raise ValueError("چکرز دقیقاً به دو بازیکن نیاز دارد.")

        black_id, red_id = player_ids
        ctx.state.players[black_id].vars["color"] = BLACK
        ctx.state.players[red_id].vars["color"] = RED
        ctx.state.vars.update(
            {
                "board": initial_board(),
                "color_by_user": {str(black_id): BLACK, str(red_id): RED},
                "forced_piece": None,
                "move_number": 0,
                "quiet_half_moves": 0,
                "last_move": None,
            }
        )
        ctx.state.started = True
        ctx.setup_turn_order([black_id, red_id])
        ctx.log(
            "checkers_game_started",
            {
                "black_user_id": black_id,
                "red_user_id": red_id,
                "first_player_id": black_id,
            },
        )
        ctx.send_public(
            f"♟ بازی چکرز شروع شد. {ctx.state.players[black_id].name} با مهره‌های مشکی اولین حرکت را انجام می‌دهد."
        )
        ctx.emit_presentation_event(
            "checkers_board_ready",
            {
                "black_user_id": black_id,
                "red_user_id": red_id,
            },
        )


class MoveCheckersPieceOperation(Operation):
    name = "move_checkers_piece"

    def execute(self, ctx, payload, result: ActionResult) -> None:
        board = ctx.state.vars["board"]
        color = ctx.player.vars["color"]
        forced_square = ctx.state.vars.get("forced_piece")
        move = find_legal_move(board, color, str(payload.get("move_id") or ""), forced_square)
        if move is None:
            raise ValueError("این حرکت دیگر مجاز نیست؛ نمای بازی را تازه کن.")

        source = move["from"]
        destination = move["to"]
        piece = board.pop(source)
        captured_square = move.get("captured")
        captured_piece = board.pop(captured_square, None) if captured_square else None
        board[destination] = piece

        promoted = False
        if not piece.get("king") and should_promote(color, destination):
            piece["king"] = True
            promoted = True

        ctx.state.vars["move_number"] = int(ctx.state.vars.get("move_number", 0)) + 1
        if captured_piece:
            ctx.state.vars["quiet_half_moves"] = 0
        else:
            ctx.state.vars["quiet_half_moves"] = int(ctx.state.vars.get("quiet_half_moves", 0)) + 1

        move_data = {
            "move_id": move["id"],
            "piece_id": piece["id"],
            "player_id": ctx.player.user_id,
            "player_name": ctx.player.name,
            "color": color,
            "from": source,
            "to": destination,
            "captured_square": captured_square,
            "captured_piece_id": captured_piece.get("id") if captured_piece else None,
            "captured_color": captured_piece.get("color") if captured_piece else None,
            "captured_king": bool(captured_piece and captured_piece.get("king")),
            "promoted": promoted,
            "move_number": ctx.state.vars["move_number"],
        }
        ctx.state.vars["last_move"] = move_data
        ctx.log("checkers_piece_moved", move_data)
        ctx.emit_presentation_event("checkers_piece_moved", move_data)
        result.data.update(move_data)

        if captured_piece:
            ctx.send_public(
                f"{ctx.player.name} مهره را از {source} به {destination} برد و یک مهره گرفت."
            )
        else:
            ctx.send_public(f"{ctx.player.name} مهره را از {source} به {destination} برد.")

        # Turn changes, forced multi-jumps and winner detection are owned by
        # games/checkers/graph.py so the game flow is visible in Game Graph.
