from engine.definitions import TurnDefinition


class LobbyTurn(TurnDefinition):
    id = "checkers_lobby_turn"
    name = "Checkers Lobby Turn"

    def action_ids_for(self, ctx, user_id: int) -> list[str]:
        actions: list[str] = []
        if not ctx.state.started and user_id not in ctx.state.players and len(ctx.state.players) < ctx.game_def.max_players:
            actions.append("join_game")
        if (
            user_id == ctx.state.host_user_id
            and user_id in ctx.state.players
            and len(ctx.state.players) == 2
        ):
            actions.append("start_game")
        return actions

    def action_ids_for_buttons(self, ctx) -> list[str]:
        return ["join_game", "start_game"]


class CheckersTurn(TurnDefinition):
    id = "checkers_turn"
    name = "Checkers Player Turn"

    def action_ids_for(self, ctx, user_id: int) -> list[str]:
        if ctx.state.ended or not ctx.state.started:
            return []
        if ctx.state.current_player_id() == user_id:
            return ["move_piece"]
        return []

    def action_ids_for_buttons(self, ctx) -> list[str]:
        return ["move_piece"]
