from engine.definitions import PhaseDefinition


class LobbyPhase(PhaseDefinition):
    id = "lobby"
    name = "Checkers Lobby Phase"

    def on_enter(self, ctx) -> None:
        ctx.set_turn("checkers_lobby_turn")


class PlayingPhase(PhaseDefinition):
    id = "playing"
    name = "Checkers Playing Phase"

    def on_enter(self, ctx) -> None:
        ctx.set_turn("checkers_turn")


class EndedPhase(PhaseDefinition):
    id = "ended"
    name = "Checkers Ended Phase"

    def on_enter(self, ctx) -> None:
        ctx.set_turn(None)
