from engine.definitions import ActionResult, Operation
from games.mafia_basic.rules import (
    build_role_deck,
    public_role_name,
    role_description,
)


class JoinPlayerOperation(Operation):
    name = "join_player"

    def execute(self, ctx, payload, result: ActionResult) -> None:
        ctx.add_player(ctx.actor_user_id, ctx.actor_name or f"user_{ctx.actor_user_id}")


class StartMafiaGameOperation(Operation):
    name = "start_mafia_game"

    def execute(self, ctx, payload, result: ActionResult) -> None:
        player_ids = list(ctx.state.players.keys())
        ctx.shuffle(player_ids)
        roles = build_role_deck(len(player_ids))
        ctx.shuffle(roles)

        for user_id, role in zip(player_ids, roles):
            player = ctx.state.players[user_id]
            player.private_vars["role"] = role
            player.private_vars["investigations"] = []
            player.vars["alive"] = True
            player.vars["voted"] = False

        mafia_players = [
            player for player in ctx.state.players.values()
            if player.private_vars.get("role") == "mafia"
        ]
        mafia_names = "، ".join(player.name for player in mafia_players)

        for player in ctx.state.players.values():
            role = player.private_vars["role"]
            text = f"🎭 نقش تو: {public_role_name(role)}\n{role_description(role)}"
            if role == "mafia":
                teammates = [item.name for item in mafia_players if item.user_id != player.user_id]
                text += "\nهم‌تیمی‌های تو: " + ("، ".join(teammates) if teammates else "نداری")
            ctx.send_private(player.user_id, text)

        ctx.state.started = True
        ctx.state.vars["day"] = 0
        ctx.state.vars["night"] = 0
        ctx.state.private_vars["mafia_team_ids"] = [player.user_id for player in mafia_players]
        ctx.log(
            "mafia_game_started",
            {
                "players": player_ids,
                "mafia_count": len(mafia_players),
                "mafia_names_debug": mafia_names,
            },
        )
        ctx.send_public("🎭 نقش‌ها پخش شدند. شب اول شروع می‌شود.")


class ChooseKillTargetOperation(Operation):
    name = "choose_kill_target"

    def execute(self, ctx, payload, result: ActionResult) -> None:
        target_id = int(payload["target_player"])
        ctx.state.private_vars.setdefault("mafia_targets", {})
        ctx.state.private_vars["mafia_targets"][ctx.actor_user_id] = target_id
        target = ctx.state.players[target_id]
        result.data["target_id"] = target_id
        ctx.log("mafia_target_chosen", {"mafia_id": ctx.actor_user_id, "target_id": target_id})
        ctx.send_private(ctx.actor_user_id, f"رأی شب تو ثبت شد: {target.name}")


class ChooseSaveTargetOperation(Operation):
    name = "choose_save_target"

    def execute(self, ctx, payload, result: ActionResult) -> None:
        target_id = int(payload["target_player"])
        ctx.state.private_vars["doctor_save_target"] = target_id
        target = ctx.state.players[target_id]
        result.data["target_id"] = target_id
        ctx.log("doctor_save_chosen", {"doctor_id": ctx.actor_user_id, "target_id": target_id})
        ctx.send_private(ctx.actor_user_id, f"محافظت این شب ثبت شد: {target.name}")


class InvestigateTargetOperation(Operation):
    name = "investigate_target"

    def execute(self, ctx, payload, result: ActionResult) -> None:
        target_id = int(payload["target_player"])
        target = ctx.state.players[target_id]
        is_mafia = target.private_vars.get("role") == "mafia"
        verdict = "مافیا است" if is_mafia else "مافیا نیست"
        investigation = {
            "night": ctx.state.vars.get("night", 0),
            "target_id": target_id,
            "target_name": target.name,
            "is_mafia": is_mafia,
            "verdict": verdict,
        }
        ctx.player.private_vars.setdefault("investigations", []).append(investigation)
        result.data.update({"target_id": target_id, "is_mafia": is_mafia})
        ctx.log("detective_investigated", {"detective_id": ctx.actor_user_id, "target_id": target_id, "is_mafia": is_mafia})
        ctx.send_private(ctx.actor_user_id, f"🔎 نتیجه بررسی {target.name}: {verdict}.")


class VotePlayerOperation(Operation):
    name = "vote_player"

    def execute(self, ctx, payload, result: ActionResult) -> None:
        target_id = int(payload["target_player"])
        ctx.state.vars.setdefault("votes", {})
        ctx.state.vars["votes"][ctx.actor_user_id] = target_id
        ctx.player.vars["voted"] = True
        target = ctx.state.players[target_id]
        result.data["target_id"] = target_id
        ctx.log(
            "player_voted",
            {
                "voter_id": ctx.actor_user_id,
                "voter_name": ctx.player.name,
                "target_id": target_id,
                "target_name": target.name,
            },
        )
        ctx.send_private(ctx.actor_user_id, f"رأی تو به {target.name} ثبت شد.")
