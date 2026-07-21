from pathlib import Path

from engine.blueprint import BlueprintGameDefinition, NodeRegistry
from engine.definitions import ActionInputOption
from games.checkers.blueprint_nodes import register_checkers_nodes
from games.checkers.presentation import build_checkers_player_view
from games.checkers.rules import COLOR_LABELS, legal_moves, move_label, piece_count


class CheckersGame(BlueprintGameDefinition):
    game_id = "checkers"
    name = "Animated Checkers Blueprint"
    description = "چکرز ۸×۸ که اکشن‌ها، Branchها و Subgraphهای آن مستقیماً توسط Blueprint Runtime اجرا می‌شوند."
    min_players = 2
    max_players = 2
    auto_join_host = True
    blueprint_package_path = Path(__file__).with_name("blueprints") / "package.json"

    def register_blueprint_nodes(self, registry: NodeRegistry) -> None:
        register_checkers_nodes(registry)

    def custom_blueprint_guard(self, guard_id: str, ctx, user_id: int, action_id: str) -> bool:
        if guard_id == "checkers_has_legal_move":
            player = ctx.state.players.get(user_id)
            if player is None:
                return False
            return bool(legal_moves(ctx.state.vars.get("board", {}), player.vars.get("color"), ctx.state.vars.get("forced_piece")))
        return super().custom_blueprint_guard(guard_id, ctx, user_id, action_id)

    def custom_blueprint_input_options(self, provider_id: str, ctx, input_spec):
        if provider_id != "checkers_legal_moves":
            return super().custom_blueprint_input_options(provider_id, ctx, input_spec)
        player = ctx.state.players.get(ctx.actor_user_id)
        if player is None or ctx.state.ended or ctx.state.current_player_id() != ctx.actor_user_id:
            return []
        color = player.vars.get("color")
        return [
            ActionInputOption(value=move["id"], label=f"{move_label(move)} • {COLOR_LABELS.get(color, color)}")
            for move in legal_moves(ctx.state.vars.get("board", {}), color, ctx.state.vars.get("forced_piece"))
        ]

    def build_player_view(self, state, viewer_user_id: int, controls, messages, events=None) -> dict:
        return build_checkers_player_view(self, state, viewer_user_id, controls, messages, events or [])

    def unavailable_action_reason(self, state, user_id: int, action_id: str) -> str | None:
        if action_id == "move_piece" and state.phase_id == "playing":
            player = state.players.get(user_id)
            if player is None:
                return "تو عضو این بازی نیستی."
            if state.current_player_id() != user_id:
                current = state.current_player()
                return f"الان نوبت {current.name if current else 'بازیکن دیگر'} است."
            if not legal_moves(state.vars.get("board", {}), player.vars.get("color"), state.vars.get("forced_piece")):
                return "حرکت قانونی برای این بازیکن وجود ندارد."
        return None

    def render_public_state(self, state) -> str:
        lines = ["♟ Animated Checkers Blueprint", "━━━━━━━━━━━━━━"]
        if state.phase_id == "lobby":
            lines.append(f"لابی: {len(state.players)}/2 بازیکن")
            lines.extend(f"• {player.name}" for player in state.players.values())
            return "\n".join(lines)
        current = state.current_player()
        lines.append(f"وضعیت: {'پایان' if state.ended else 'در حال بازی'}")
        if current and not state.ended:
            lines.append(f"نوبت: {current.name} ({COLOR_LABELS.get(current.vars.get('color'), '')})")
        board = state.vars.get("board", {})
        for player in state.players.values():
            color = player.vars.get("color")
            lines.append(f"{player.name}: {piece_count(board, color)} مهره • {COLOR_LABELS.get(color, color)}")
        if state.vars.get("forced_piece"):
            lines.append(f"چندپرش اجباری از خانه {state.vars['forced_piece']}")
        if state.ended:
            lines.append(state.winner_text)
        return "\n".join(lines)
