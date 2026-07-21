from __future__ import annotations

from engine.definitions import ActionDefinition, ActionInputOption, ActionInputSpec
from games.checkers.operations import JoinCheckersPlayerOperation, MoveCheckersPieceOperation, StartCheckersGameOperation
from games.checkers.rules import COLOR_LABELS, legal_moves, move_label


class JoinGameAction(ActionDefinition):
    id = "join_game"
    label = "➕ ورود به بازی"
    operations = [JoinCheckersPlayerOperation()]


class StartGameAction(ActionDefinition):
    id = "start_game"
    label = "🚀 شروع چکرز"
    operations = [StartCheckersGameOperation()]


class MovePieceAction(ActionDefinition):
    id = "move_piece"
    label = "♟ حرکت مهره"
    input_specs = [
        ActionInputSpec(
            id="move_id",
            label="حرکت مجاز",
            kind="select",
        )
    ]
    operations = [MoveCheckersPieceOperation()]

    def get_input_options(self, ctx, input_spec):
        player = ctx.state.players.get(ctx.actor_user_id)
        if player is None or ctx.state.ended:
            return []
        color = player.vars.get("color")
        if not color or ctx.state.current_player_id() != ctx.actor_user_id:
            return []
        board = ctx.state.vars.get("board", {})
        forced_square = ctx.state.vars.get("forced_piece")
        return [
            ActionInputOption(
                value=move["id"],
                label=f"{move_label(move)} • {COLOR_LABELS.get(color, color)}",
            )
            for move in legal_moves(board, color, forced_square)
        ]
