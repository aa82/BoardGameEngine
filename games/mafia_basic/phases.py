from engine.definitions import PhaseDefinition


class LobbyPhase(PhaseDefinition):
    id = "lobby"
    name = "Lobby Phase"

    def on_enter(self, ctx) -> None:
        ctx.set_turn("lobby_turn")


class NightMafiaPhase(PhaseDefinition):
    id = "night_mafia"
    name = "Night: Mafia"

    def on_enter(self, ctx) -> None:
        ctx.state.vars["night"] = ctx.state.vars.get("night", 0) + 1
        ctx.state.private_vars["mafia_targets"] = {}
        ctx.state.private_vars.pop("doctor_save_target", None)
        ctx.state.private_vars.pop("detective_done", None)
        ctx.log("night_started", {"night": ctx.state.vars["night"]})
        ctx.send_public(f"🌙 شب {ctx.state.vars['night']} شروع شد. بازیکن‌های دارای نقش شبانه تصمیم می‌گیرند.")
        ctx.set_turn("mafia_kill_turn")


class NightDoctorPhase(PhaseDefinition):
    id = "night_doctor"
    name = "Night: Doctor"

    def on_enter(self, ctx) -> None:
        ctx.set_turn("doctor_turn")


class NightDetectivePhase(PhaseDefinition):
    id = "night_detective"
    name = "Night: Detective"

    def on_enter(self, ctx) -> None:
        ctx.set_turn("detective_turn")


class DayVotePhase(PhaseDefinition):
    id = "day_vote"
    name = "Day Vote"

    def on_enter(self, ctx) -> None:
        ctx.state.vars["day"] = ctx.state.vars.get("day", 0) + 1
        ctx.state.vars["votes"] = {}
        for player in ctx.state.players.values():
            player.vars["voted"] = False
        ctx.log("day_started", {"day": ctx.state.vars["day"]})
        ctx.send_public(f"☀️ روز {ctx.state.vars['day']} شروع شد. بازیکن‌های زنده باید رأی خود را ثبت کنند.")
        ctx.set_turn("vote_turn")


class EndedPhase(PhaseDefinition):
    id = "ended"
    name = "Ended Phase"

    def on_enter(self, ctx) -> None:
        ctx.set_turn(None)
