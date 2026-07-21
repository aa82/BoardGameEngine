from __future__ import annotations

from engine.blueprint import NodeExecutionResult, NodeRegistry, NodeTypeDefinition, PinSpec


def exec_pin(pin_id: str, label: str, direction: str) -> PinSpec:
    return PinSpec(pin_id, label, direction, data_type="exec", kind="exec")


def data_pin(pin_id: str, label: str, direction: str, data_type: str, *, required=False, default=None) -> PinSpec:
    return PinSpec(pin_id, label, direction, data_type=data_type, kind="data", required=required, default=default)


def register_simple_race_nodes(registry: NodeRegistry) -> None:
    registry.register(NodeTypeDefinition(
        type_id="simple_race.start_game",
        label="Initialize Race",
        category="Simple Race",
        input_pins=[exec_pin("exec", "Exec", "input")],
        output_pins=[exec_pin("then", "Then", "output")],
        executor=start_game,
        source="games/simple_race/blueprint_nodes.py",
        description="Marks the race started and creates the turn order.",
    ))
    registry.register(NodeTypeDefinition(
        type_id="simple_race.roll_and_move",
        label="Roll Dice And Move",
        category="Simple Race",
        input_pins=[exec_pin("exec", "Exec", "input")],
        output_pins=[
            exec_pin("then", "Then", "output"),
            data_pin("has_winner", "Has Winner", "output", "bool"),
            data_pin("winner_ids", "Winner IDs", "output", "list[player_id]"),
            data_pin("winner_text", "Winner Text", "output", "string"),
            data_pin("dice", "Dice", "output", "int"),
            data_pin("from", "From", "output", "int"),
            data_pin("to", "To", "output", "int"),
        ],
        executor=roll_and_move,
        source="games/simple_race/blueprint_nodes.py",
        description="Custom code node for dice randomness and movement mutation.",
    ))


def start_game(ctx, node, inputs):
    ctx.state.started = True
    ctx.setup_turn_order()
    ctx.log("game_started", {"turn_order": list(ctx.state.turn_order), "source": "blueprint"})
    return NodeExecutionResult(exec_output="then")


def roll_and_move(ctx, node, inputs):
    if ctx.player is None:
        raise ValueError("بازیکن عضو مسابقه نیست.")
    dice = ctx.random_int(1, 6)
    old_position = int(ctx.player.vars.get("position", 0))
    new_position = old_position + dice
    ctx.player.vars["position"] = new_position
    target = int(ctx.state.vars.get("target_position", 20))
    has_winner = new_position >= target
    winner_ids = [ctx.player.user_id] if has_winner else []
    winner_text = f"🏆 {ctx.player.name} برنده شد!" if has_winner else ""
    event = {
        "player_id": ctx.player.user_id,
        "player_name": ctx.player.name,
        "dice": dice,
        "from": old_position,
        "to": new_position,
    }
    ctx.log("dice_rolled", event)
    ctx.emit_presentation_event("dice_rolled", event)
    ctx.emit_presentation_event("race_piece_moved", event)
    return NodeExecutionResult(
        outputs={
            "has_winner": has_winner,
            "winner_ids": winner_ids,
            "winner_text": winner_text,
            "dice": dice,
            "from": old_position,
            "to": new_position,
        },
        exec_output="then",
    )
