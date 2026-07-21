from engine.definitions import ActionDefinition, ActionResult, TurnDefinition


class LobbyTurn(TurnDefinition):
    id = "lobby_turn"
    name = "Lobby Turn"

    def action_ids_for(self, ctx, user_id: int) -> list[str]:
        actions = []
        if not ctx.state.started and user_id not in ctx.state.players:
            actions.append("join_game")
        if (
            user_id == ctx.state.host_user_id
            and user_id in ctx.state.players
            and len(ctx.state.players) >= ctx.game_def.min_players
        ):
            actions.append("start_game")
        return actions

    def action_ids_for_buttons(self, ctx) -> list[str]:
        return ["join_game", "start_game"]


class RaceTurn(TurnDefinition):
    id = "race_turn"
    name = "Player Race Turn"

    def action_ids_for(self, ctx, user_id: int) -> list[str]:
        if ctx.state.ended:
            return []
        if ctx.is_current_player(user_id):
            return ["roll_dice"]
        return []

    def action_ids_for_buttons(self, ctx) -> list[str]:
        return ["roll_dice"]

