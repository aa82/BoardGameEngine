from engine.definitions import ActionDefinition, ActionResult, PhaseDefinition


class LobbyPhase(PhaseDefinition):
    id = "lobby"
    name = "Lobby Phase"

    def on_enter(self, ctx) -> None:
        ctx.set_turn("lobby_turn")


class RacePhase(PhaseDefinition):
    id = "race"
    name = "Race Phase"

    def on_enter(self, ctx) -> None:
        ctx.set_turn("race_turn")


class EndedPhase(PhaseDefinition):
    id = "ended"
    name = "Ended Phase"

    def on_enter(self, ctx) -> None:
        ctx.set_turn(None)
