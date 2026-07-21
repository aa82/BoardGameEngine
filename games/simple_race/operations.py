from engine.definitions import ActionResult, Operation


class JoinPlayerOperation(Operation):
    name = "join_player"

    def execute(self, ctx, payload, result: ActionResult) -> None:
        ctx.add_player(ctx.actor_user_id, ctx.actor_name or f"user_{ctx.actor_user_id}")


class MarkGameStartedOperation(Operation):
    name = "mark_game_started"

    def execute(self, ctx, payload, result: ActionResult) -> None:
        ctx.state.started = True
        ctx.setup_turn_order()
        ctx.log("game_started", {"turn_order": ctx.state.turn_order})


class RollDiceAndMoveOperation(Operation):
    name = "roll_dice_and_move"

    def execute(self, ctx, payload, result: ActionResult) -> None:
        dice = ctx.random_int(1, 6)
        old_position = ctx.player.vars["position"]
        new_position = old_position + dice
        ctx.player.vars["position"] = new_position

        result.data.update({"dice": dice, "from": old_position, "to": new_position})
        ctx.emit_presentation_event(
            "dice_rolled",
            {
                "player_id": ctx.player.user_id,
                "player_name": ctx.player.name,
                "dice": dice,
            },
        )
        ctx.emit_presentation_event(
            "race_piece_moved",
            {
                "player_id": ctx.player.user_id,
                "player_name": ctx.player.name,
                "from": old_position,
                "to": new_position,
                "dice": dice,
            },
        )
        ctx.log(
            "dice_rolled",
            {
                "player_id": ctx.player.user_id,
                "player_name": ctx.player.name,
                "dice": dice,
                "from": old_position,
                "to": new_position,
            },
        )
