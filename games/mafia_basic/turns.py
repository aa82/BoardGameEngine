from engine.definitions import TurnDefinition
from games.mafia_basic.rules import alive_mafia, alive_player_ids, players_with_role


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
            and ctx.game_def.min_players <= len(ctx.state.players) <= ctx.game_def.max_players
        ):
            actions.append("start_game")
        return actions

    def action_ids_for_buttons(self, ctx) -> list[str]:
        return ["join_game", "start_game"]


class MafiaKillTurn(TurnDefinition):
    id = "mafia_kill_turn"
    name = "Mafia Kill Turn"

    def action_ids_for(self, ctx, user_id: int) -> list[str]:
        player = ctx.state.players.get(user_id)
        if not player or not player.vars.get("alive", True):
            return []
        if player.private_vars.get("role") != "mafia":
            return []
        submitted = ctx.state.private_vars.get("mafia_targets", {})
        if user_id in submitted:
            return []
        return ["choose_kill_target"]

    def action_ids_for_buttons(self, ctx) -> list[str]:
        return ["choose_kill_target"]

class DoctorTurn(TurnDefinition):
    id = "doctor_turn"
    name = "Doctor Turn"

    def action_ids_for(self, ctx, user_id: int) -> list[str]:
        player = ctx.state.players.get(user_id)
        if not player or not player.vars.get("alive", True):
            return []
        if player.private_vars.get("role") != "doctor":
            return []
        if "doctor_save_target" in ctx.state.private_vars:
            return []
        return ["choose_save_target"]

    def action_ids_for_buttons(self, ctx) -> list[str]:
        return ["choose_save_target"]

class DetectiveTurn(TurnDefinition):
    id = "detective_turn"
    name = "Detective Turn"

    def action_ids_for(self, ctx, user_id: int) -> list[str]:
        player = ctx.state.players.get(user_id)
        if not player or not player.vars.get("alive", True):
            return []
        if player.private_vars.get("role") != "detective":
            return []
        if ctx.state.private_vars.get("detective_done"):
            return []
        return ["investigate_target"]

    def action_ids_for_buttons(self, ctx) -> list[str]:
        return ["investigate_target"]

class VoteTurn(TurnDefinition):
    id = "vote_turn"
    name = "Public Vote Turn"

    def action_ids_for(self, ctx, user_id: int) -> list[str]:
        player = ctx.state.players.get(user_id)
        if not player or not player.vars.get("alive", True):
            return []
        if player.vars.get("voted", False):
            return []
        return ["vote_player"]

    def action_ids_for_buttons(self, ctx) -> list[str]:
        return ["vote_player"]
