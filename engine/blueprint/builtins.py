from __future__ import annotations

from copy import deepcopy
from time import time
from typing import Any, Callable

from engine.blueprint.models import PinSpec
from engine.blueprint.registry import NodeExecutionResult, NodeRegistry, NodeTypeDefinition
from engine.entities import EntityState


def _exec_pin(pin_id: str, label: str, direction: str) -> PinSpec:
    return PinSpec(pin_id, label, direction, kind="exec", data_type="exec")


def _data_pin(
    pin_id: str,
    label: str,
    direction: str,
    data_type: str = "any",
    *,
    required: bool = False,
    default: Any = None,
) -> PinSpec:
    return PinSpec(pin_id, label, direction, data_type=data_type, kind="data", required=required, default=default)


def _definition(
    type_id: str,
    label: str,
    category: str,
    executor: Callable,
    *,
    inputs: list[PinSpec] | None = None,
    outputs: list[PinSpec] | None = None,
    pure: bool = False,
    description: str = "",
    config_schema: dict[str, Any] | None = None,
) -> NodeTypeDefinition:
    return NodeTypeDefinition(
        type_id=type_id,
        label=label,
        category=category,
        executor=executor,
        input_pins=inputs or [],
        output_pins=outputs or [],
        pure=pure,
        description=description,
        config_schema=config_schema or {},
    )


def build_builtin_registry() -> NodeRegistry:
    registry = NodeRegistry()

    # Editor helpers. They are serialized with the graph but do not mutate the
    # game. Comment nodes have no runtime pins; reroute nodes preserve data.
    registry.register(_definition(
        "editor.comment", "Comment Box", "Editor",
        lambda ctx, node, inputs: NodeExecutionResult(outputs={}, exec_output=None),
        pure=True, description="Resizable visual comment container used only by Blueprint Studio.",
        config_schema={"text": {"type": "string"}, "color": {"type": "string"}, "width": {"type": "int", "default": 420}, "height": {"type": "int", "default": 220}},
    ))
    registry.register(_definition(
        "flow.reroute", "Reroute", "Flow",
        lambda ctx, node, inputs: NodeExecutionResult(outputs={"value": inputs.get("value")}, exec_output=None),
        inputs=[_data_pin("value", "Value", "input", "any")],
        outputs=[_data_pin("value", "Value", "output", "any")], pure=True,
        description="Keeps long wires tidy without changing data.",
    ))

    # Events and subgraphs -------------------------------------------------------
    registry.register(_definition(
        "event.action", "On Action Submitted", "Events",
        lambda ctx, node, inputs: NodeExecutionResult(
            outputs={
                "actor_id": ctx.actor_user_id,
                "actor_name": ctx.actor_name,
                "payload": dict(ctx.payload),
                "action_id": str(node.config.get("action_id") or ctx.payload.get("_action_id") or ""),
            },
            exec_output="then",
        ),
        outputs=[
            _exec_pin("then", "Then", "output"),
            _data_pin("actor_id", "Actor ID", "output", "player_id"),
            _data_pin("actor_name", "Actor Name", "output", "string"),
            _data_pin("payload", "Payload", "output", "dict"),
            _data_pin("action_id", "Action ID", "output", "string"),
        ],
        description="Entry point for a player or system action.",
        config_schema={"action_id": {"type": "string"}},
    ))
    registry.register(_definition(
        "graph.input", "Graph Input", "Subgraphs",
        lambda ctx, node, inputs: NodeExecutionResult(outputs=dict(getattr(ctx, "_blueprint_graph_inputs", {}) or {}), exec_output="then"),
        outputs=[_exec_pin("then", "Then", "output")],
        description="Entry point of a callable subgraph; data pins come from input_types.",
    ))
    registry.register(_definition(
        "graph.output", "Graph Output", "Subgraphs", _graph_output,
        inputs=[_exec_pin("exec", "Exec", "input")],
        description="Terminal node; connected values become graph outputs.",
    ))
    registry.register(_definition(
        "blueprint.call_subgraph", "Call Subgraph", "Subgraphs",
        lambda ctx, node, inputs: NodeExecutionResult(outputs={}, exec_output="then"),
        inputs=[_exec_pin("exec", "Exec", "input")],
        outputs=[_exec_pin("then", "Then", "output")],
        description="Executes another graph. Pins are derived from its signature.",
        config_schema={"graph_id": {"type": "graph"}},
    ))

    # Flow ----------------------------------------------------------------------
    registry.register(_definition(
        "flow.branch", "Branch", "Flow",
        lambda ctx, node, inputs: NodeExecutionResult(exec_output="true" if bool(inputs.get("condition")) else "false"),
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("condition", "Condition", "input", "bool", required=True)],
        outputs=[_exec_pin("true", "True", "output"), _exec_pin("false", "False", "output")],
        description="Routes execution using a boolean condition.",
    ))
    registry.register(_definition(
        "flow.sequence", "Sequence", "Flow", _sequence,
        inputs=[_exec_pin("exec", "Exec", "input")],
        outputs=[_exec_pin("then_1", "Then 1", "output"), _exec_pin("then_2", "Then 2", "output")],
        description="Runs several execution outputs in order.",
        config_schema={"outputs": {"type": "list[string]", "default": ["then_1", "then_2"]}},
    ))
    registry.register(_definition(
        "flow.switch", "Switch", "Flow", _switch,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("value", "Value", "input", "any", required=True)],
        outputs=[_exec_pin("default", "Default", "output")],
        description="Chooses an execution output matching one configured case.",
        config_schema={"cases": {"type": "list[string]", "default": []}},
    ))
    registry.register(_definition(
        "flow.for_each", "For Each", "Flow", _for_each,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("items", "Items", "input", "list[any]", required=True)],
        outputs=[
            _exec_pin("loop", "Loop Body", "output"), _exec_pin("completed", "Completed", "output"),
            _data_pin("item", "Item", "output", "any"), _data_pin("index", "Index", "output", "int"),
            _data_pin("count", "Count", "output", "int"),
        ],
        description="Emits one item per pass. Connect the end of the body back to this node.",
    ))

    # Data and collections -------------------------------------------------------
    registry.register(_definition(
        "data.payload_get", "Get Payload Value", "Data",
        lambda ctx, node, inputs: NodeExecutionResult(outputs={"value": (inputs.get("payload") or {}).get(str(node.config.get("key") or ""))}, exec_output=None),
        inputs=[_data_pin("payload", "Payload", "input", "dict", required=True)],
        outputs=[_data_pin("value", "Value", "output", "any")],
        pure=True,
        description="Reads one key from the action payload.",
        config_schema={"key": {"type": "string"}},
    ))
    registry.register(_definition(
        "data.constant", "Constant", "Data",
        lambda ctx, node, inputs: NodeExecutionResult(outputs={"value": deepcopy(node.config.get("value"))}, exec_output=None),
        outputs=[_data_pin("value", "Value", "output", "any")], pure=True,
        config_schema={"value": {"type": "json"}, "data_type": {"type": "type", "default": "any"}},
    ))
    registry.register(_definition(
        "logic.compare", "Compare", "Logic", _compare,
        inputs=[_data_pin("left", "Left", "input", "any"), _data_pin("right", "Right", "input", "any")],
        outputs=[_data_pin("result", "Result", "output", "bool")], pure=True,
        config_schema={"operator": {"type": "enum", "values": ["eq", "ne", "gt", "gte", "lt", "lte", "contains", "in"]}},
    ))
    registry.register(_definition(
        "collection.count", "Count", "Collections",
        lambda ctx, node, inputs: NodeExecutionResult(outputs={"count": len(inputs.get("items") or [])}, exec_output=None),
        inputs=[_data_pin("items", "Items", "input", "list[any]", default=[])],
        outputs=[_data_pin("count", "Count", "output", "int")], pure=True,
    ))
    registry.register(_definition(
        "collection.filter", "Filter", "Collections", _filter,
        inputs=[_data_pin("items", "Items", "input", "list[any]", default=[]), _data_pin("value", "Value", "input", "any")],
        outputs=[_data_pin("items", "Filtered", "output", "list[any]")], pure=True,
        config_schema={"operator": {"type": "enum", "values": ["truthy", "equals", "not_equals", "property_equals"]}, "property": {"type": "string"}},
    ))
    registry.register(_definition(
        "collection.any", "Any", "Collections", _any,
        inputs=[_data_pin("items", "Items", "input", "list[any]", default=[]), _data_pin("value", "Value", "input", "any")],
        outputs=[_data_pin("result", "Result", "output", "bool")], pure=True,
        config_schema={"operator": {"type": "enum", "values": ["truthy", "equals", "property_equals"]}, "property": {"type": "string"}},
    ))
    registry.register(_definition(
        "collection.all", "All", "Collections", _all,
        inputs=[_data_pin("items", "Items", "input", "list[any]", default=[]), _data_pin("value", "Value", "input", "any")],
        outputs=[_data_pin("result", "Result", "output", "bool")], pure=True,
        config_schema={"operator": {"type": "enum", "values": ["truthy", "equals", "property_equals"]}, "property": {"type": "string"}},
    ))

    # Variables -----------------------------------------------------------------
    registry.register(_definition(
        "variable.get", "Get Variable", "Variables", _get_variable,
        outputs=[_data_pin("value", "Value", "output", "any")], pure=True,
        config_schema={"variable_id": {"type": "variable"}},
    ))
    registry.register(_definition(
        "variable.set", "Set Variable", "Variables", _set_variable,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("value", "Value", "input", "any")],
        outputs=[_exec_pin("then", "Then", "output"), _data_pin("value", "Value", "output", "any")],
        config_schema={"variable_id": {"type": "variable"}},
    ))
    registry.register(_definition(
        "variable.increment", "Increment Variable", "Variables", _increment_variable,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("amount", "Amount", "input", "int", default=1)],
        outputs=[_exec_pin("then", "Then", "output"), _data_pin("value", "Value", "output", "int")],
        config_schema={"variable_id": {"type": "variable"}},
    ))

    # Players and state ----------------------------------------------------------
    registry.register(_definition(
        "player.add_actor", "Add Actor To Game", "Players", _add_actor,
        inputs=[_exec_pin("exec", "Exec", "input")], outputs=[_exec_pin("then", "Then", "output")],
    ))
    registry.register(_definition(
        "state.start_game", "Start Game", "State", _start_game,
        inputs=[_exec_pin("exec", "Exec", "input")], outputs=[_exec_pin("then", "Then", "output")],
        description="Marks the game started and initializes turn order from joined players.",
    ))
    registry.register(_definition(
        "state.set_phase", "Set Phase", "State", _set_phase,
        inputs=[_exec_pin("exec", "Exec", "input")], outputs=[_exec_pin("then", "Then", "output")],
        config_schema={"phase_id": {"type": "phase"}},
    ))
    registry.register(_definition(
        "state.next_turn", "Next Turn", "State", _next_turn,
        inputs=[_exec_pin("exec", "Exec", "input")], outputs=[_exec_pin("then", "Then", "output")],
    ))
    registry.register(_definition(
        "state.end_game", "End Game", "State", _end_game,
        inputs=[
            _exec_pin("exec", "Exec", "input"),
            _data_pin("winner_ids", "Winner IDs", "input", "list[player_id]", default=[]),
            _data_pin("winner_text", "Winner Text", "input", "string", default="Game ended"),
        ],
        outputs=[_exec_pin("then", "Then", "output")],
    ))

    # Latent / wait --------------------------------------------------------------
    wait_outputs = [
        _exec_pin("then", "Then", "output"),
        _data_pin("actor_id", "Actor ID", "output", "player_id"),
        _data_pin("action_id", "Action ID", "output", "string"),
        _data_pin("payload", "Payload", "output", "dict"),
        _data_pin("responses", "Responses", "output", "dict"),
        _data_pin("actor_ids", "Actor IDs", "output", "list[player_id]"),
    ]
    registry.register(_definition(
        "wait.action", "Wait For Action", "Latent", _wait_action,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("actor_ids", "Allowed Actors", "input", "list[player_id]", default=[])],
        outputs=wait_outputs,
        config_schema={"action_id": {"type": "action"}},
        description="Pauses this execution until a matching action arrives.",
    ))
    registry.register(_definition(
        "wait.all_players", "Wait For All Players", "Latent", _wait_all_players,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("actor_ids", "Required Actors", "input", "list[player_id]", default=[])],
        outputs=wait_outputs,
        config_schema={"action_id": {"type": "action"}, "alive_only": {"type": "bool", "default": False}},
        description="Collects matching responses and resumes after every required actor responded.",
    ))
    registry.register(_definition(
        "wait.timer", "Wait For Timer", "Latent", _wait_timer,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("seconds", "Seconds", "input", "float", default=1.0)],
        outputs=[_exec_pin("then", "Then", "output"), _data_pin("elapsed", "Elapsed", "output", "bool")],
        description="Stores a durable continuation until its deadline.",
    ))

    # Authoritative entities -----------------------------------------------------
    entity_inputs = [
        _exec_pin("exec", "Exec", "input"),
        _data_pin("entity_id", "Entity ID", "input", "string", required=True),
        _data_pin("owner_id", "Owner ID", "input", "optional[player_id]"),
        _data_pin("zone_id", "Zone ID", "input", "optional[string]"),
        _data_pin("properties", "Properties", "input", "dict", default={}),
        _data_pin("private_to", "Private To", "input", "list[player_id]", default=[]),
        _data_pin("tags", "Tags", "input", "list[string]", default=[]),
    ]
    entity_outputs = [_exec_pin("then", "Then", "output"), _data_pin("entity_id", "Entity ID", "output", "string"), _data_pin("entity", "Entity", "output", "entity")]
    for entity_type, label in [
        ("entity", "Create Entity"), ("board", "Create Board"), ("zone", "Create Zone"),
        ("piece", "Create Piece"), ("card", "Create Card"), ("deck", "Create Deck"),
        ("token", "Create Token"), ("counter", "Create Counter"),
    ]:
        registry.register(_definition(
            f"{entity_type}.create" if entity_type != "entity" else "entity.create",
            label, "Entities", _create_entity(entity_type), inputs=entity_inputs, outputs=entity_outputs,
        ))
    registry.register(_definition(
        "entity.get", "Get Entity", "Entities", _get_entity,
        inputs=[_data_pin("entity_id", "Entity ID", "input", "string", required=True)],
        outputs=[_data_pin("entity", "Entity", "output", "entity")], pure=True,
    ))
    registry.register(_definition(
        "entity.list", "List Entities", "Entities", _list_entities,
        outputs=[_data_pin("entities", "Entities", "output", "list[entity]"), _data_pin("entity_ids", "Entity IDs", "output", "list[string]")], pure=True,
        config_schema={"entity_type": {"type": "string"}, "zone_id": {"type": "string"}, "owner_id": {"type": "int"}},
    ))
    registry.register(_definition(
        "entity.move", "Move Entity", "Entities", _move_entity,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("entity_id", "Entity ID", "input", "string", required=True), _data_pin("zone_id", "Zone ID", "input", "string", required=True)],
        outputs=[_exec_pin("then", "Then", "output"), _data_pin("entity", "Entity", "output", "entity")],
    ))
    registry.register(_definition(
        "entity.set_property", "Set Entity Property", "Entities", _set_entity_property,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("entity_id", "Entity ID", "input", "string", required=True), _data_pin("value", "Value", "input", "any")],
        outputs=[_exec_pin("then", "Then", "output"), _data_pin("entity", "Entity", "output", "entity")],
        config_schema={"property": {"type": "string"}},
    ))
    registry.register(_definition(
        "entity.destroy", "Destroy Entity", "Entities", _destroy_entity,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("entity_id", "Entity ID", "input", "string", required=True)],
        outputs=[_exec_pin("then", "Then", "output")],
    ))
    registry.register(_definition(
        "deck.shuffle", "Shuffle Deck", "Cards", _shuffle_deck,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("deck_id", "Deck ID", "input", "string", required=True)],
        outputs=[_exec_pin("then", "Then", "output"), _data_pin("card_ids", "Card IDs", "output", "list[string]")],
    ))
    registry.register(_definition(
        "deck.draw", "Draw Card", "Cards", _draw_card,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("deck_id", "Deck ID", "input", "string", required=True), _data_pin("target_zone_id", "Target Zone", "input", "optional[string]")],
        outputs=[_exec_pin("then", "Then", "output"), _data_pin("card_id", "Card ID", "output", "optional[string]"), _data_pin("card", "Card", "output", "optional[entity]")],
    ))
    registry.register(_definition(
        "counter.add", "Add To Counter", "Entities", _counter_add,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("counter_id", "Counter ID", "input", "string", required=True), _data_pin("amount", "Amount", "input", "int", default=1)],
        outputs=[_exec_pin("then", "Then", "output"), _data_pin("value", "Value", "output", "int")],
    ))

    # Design-time component references -------------------------------------------
    registry.register(_definition(
        "component.ref", "Get Physical Component", "Components", _component_ref,
        outputs=[
            _data_pin("entity_id", "Entity ID", "output", "optional[string]"),
            _data_pin("entity", "Entity", "output", "optional[entity]"),
            _data_pin("entity_ids", "All Instance IDs", "output", "list[string]"),
        ],
        pure=True,
        config_schema={"component_id": {"type": "component"}, "instance_index": {"type": "int", "default": 0}},
        description="Returns one persistent physical instance and all IDs created from a Component Workshop definition.",
    ))
    registry.register(_definition(
        "component.spawn", "Spawn Fresh Component", "Components", _component_spawn,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("entity_id", "New Entity ID", "input", "optional[string]")],
        outputs=[_exec_pin("then", "Then", "output"), _data_pin("entity_id", "Entity ID", "output", "string"), _data_pin("entity", "Entity", "output", "entity")],
        config_schema={"component_id": {"type": "component"}},
        description="Creates another fresh physical instance from a component definition.",
    ))
    registry.register(_definition(
        "dice.roll", "Roll Dice", "Components", _roll_dice_component,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("dice_id", "Dice ID", "input", "optional[string]")],
        outputs=[_exec_pin("then", "Then", "output"), _data_pin("value", "Value", "output", "any"), _data_pin("face", "Face", "output", "dict"), _data_pin("face_index", "Face Index", "output", "int")],
        config_schema={"component_id": {"type": "dice"}},
        description="Rolls a persistent dice instance using its individually editable faces.",
    ))
    registry.register(_definition(
        "deck.peek", "Peek Deck", "Components", _peek_deck,
        inputs=[_data_pin("deck_id", "Deck ID", "input", "optional[string]"), _data_pin("count", "Count", "input", "int", default=1)],
        outputs=[_data_pin("card_ids", "Card IDs", "output", "list[string]")], pure=True,
        config_schema={"component_id": {"type": "deck"}},
    ))
    registry.register(_definition(
        "deck.discard", "Discard Card", "Components", _discard_card,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("deck_id", "Deck ID", "input", "optional[string]"), _data_pin("card_id", "Card ID", "input", "string", required=True)],
        outputs=[_exec_pin("then", "Then", "output"), _data_pin("discard_ids", "Discard IDs", "output", "list[string]")],
        config_schema={"component_id": {"type": "deck"}},
    ))
    registry.register(_definition(
        "component.set_placement", "Set Component Placement", "Components", _set_component_placement,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("entity_id", "Entity ID", "input", "string", required=True), _data_pin("placement", "Placement", "input", "dict", default={})],
        outputs=[_exec_pin("then", "Then", "output"), _data_pin("entity", "Entity", "output", "entity")],
        description="Moves a physical component visually and authoritatively on a board/zone.",
    ))

    # Presentation ---------------------------------------------------------------
    registry.register(_definition(
        "presentation.message", "Show Message", "Presentation", _show_message,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("text", "Text", "input", "string", required=True), _data_pin("target_user_id", "Target User", "input", "optional[player_id]")],
        outputs=[_exec_pin("then", "Then", "output")],
    ))
    registry.register(_definition(
        "presentation.event", "Emit Animation/Event", "Presentation", _presentation_event,
        inputs=[_exec_pin("exec", "Exec", "input"), _data_pin("payload", "Payload", "input", "dict", default={}), _data_pin("target_user_id", "Target User", "input", "optional[player_id]")],
        outputs=[_exec_pin("then", "Then", "output")],
        config_schema={"event_type": {"type": "string"}},
    ))
    return registry


# Core executors -----------------------------------------------------------------
def _graph_output(ctx, node, inputs):
    return NodeExecutionResult(outputs={key: value for key, value in inputs.items() if key != "exec"}, exec_output=None, stop=True)


def _sequence(ctx, node, inputs):
    names = node.config.get("outputs") or [f"then_{index + 1}" for index in range(int(node.config.get("count") or 2))]
    return NodeExecutionResult(exec_outputs=[str(item) for item in names])


def _switch(ctx, node, inputs):
    value = str(inputs.get("value"))
    cases = [str(item) for item in node.config.get("cases") or []]
    return NodeExecutionResult(exec_output=f"case:{value}" if value in cases else "default")


def _for_each(ctx, node, inputs):
    frame = getattr(ctx, "_blueprint_frame", None)
    if frame is None:
        raise RuntimeError("For Each requires an active Blueprint frame")
    items = list(inputs.get("items") or [])
    loop = frame.loop_states.get(node.id)
    if loop is None:
        loop = {"items": items, "index": 0}
        frame.loop_states[node.id] = loop
    else:
        loop["index"] = int(loop.get("index", 0)) + 1
        if loop.get("items") != items:
            loop["items"] = items
    index = int(loop["index"])
    if index >= len(items):
        frame.loop_states.pop(node.id, None)
        return NodeExecutionResult(outputs={"item": None, "index": index, "count": len(items)}, exec_output="completed")
    return NodeExecutionResult(outputs={"item": items[index], "index": index, "count": len(items)}, exec_output="loop")


def _compare(ctx, node, inputs):
    left, right = inputs.get("left"), inputs.get("right")
    op = str(node.config.get("operator") or "eq")
    mapping = {
        "eq": lambda: left == right, "ne": lambda: left != right,
        "gt": lambda: left > right, "gte": lambda: left >= right,
        "lt": lambda: left < right, "lte": lambda: left <= right,
        "contains": lambda: right in left, "in": lambda: left in right,
    }
    try:
        result = bool(mapping.get(op, mapping["eq"])())
    except (TypeError, KeyError):
        result = False
    return NodeExecutionResult(outputs={"result": result}, exec_output=None)


def _predicate(item: Any, node: Any, value: Any) -> bool:
    op = str(node.config.get("operator") or "truthy")
    if op == "truthy":
        return bool(item)
    if op == "equals":
        return item == value
    if op == "not_equals":
        return item != value
    if op == "property_equals":
        prop = str(node.config.get("property") or "")
        candidate = item.get(prop) if isinstance(item, dict) else getattr(item, prop, None)
        return candidate == value
    return False


def _filter(ctx, node, inputs):
    return NodeExecutionResult(outputs={"items": [item for item in (inputs.get("items") or []) if _predicate(item, node, inputs.get("value"))]}, exec_output=None)


def _any(ctx, node, inputs):
    return NodeExecutionResult(outputs={"result": any(_predicate(item, node, inputs.get("value")) for item in (inputs.get("items") or []))}, exec_output=None)


def _all(ctx, node, inputs):
    return NodeExecutionResult(outputs={"result": all(_predicate(item, node, inputs.get("value")) for item in (inputs.get("items") or []))}, exec_output=None)


# Variable helpers ----------------------------------------------------------------
def _variable_spec(ctx, node):
    variable_id = str(node.config.get("variable_id") or "")
    spec = ctx.game_def.blueprint_package.variables.get(variable_id)
    if spec is None:
        raise KeyError(f"Blueprint variable not found: {variable_id}")
    return spec


def _variable_store(ctx, node, inputs):
    spec = _variable_spec(ctx, node)
    if spec.scope == "local":
        frame = getattr(ctx, "_blueprint_frame", None)
        if frame is None:
            raise RuntimeError("Local variable requires active frame")
        return frame.locals, spec
    if spec.scope == "turn":
        root = ctx.state.private_vars if spec.private else ctx.state.vars
        return root.setdefault("_blueprint_turn_vars", {}), spec
    if spec.scope == "player":
        player_id = inputs.get("player_id") or ctx.actor_user_id
        if player_id is None or int(player_id) not in ctx.state.players:
            raise ValueError(f"Player variable {spec.id} requires a valid player_id")
        player = ctx.state.players[int(player_id)]
        return player.private_vars if spec.private else player.vars, spec
    return (ctx.state.private_vars if spec.private else ctx.state.vars), spec


def _get_variable(ctx, node, inputs):
    store, spec = _variable_store(ctx, node, inputs)
    return NodeExecutionResult(outputs={"value": deepcopy(store.get(spec.id, spec.default))}, exec_output=None)


def _set_variable(ctx, node, inputs):
    store, spec = _variable_store(ctx, node, inputs)
    store[spec.id] = deepcopy(inputs.get("value"))
    return NodeExecutionResult(outputs={"value": deepcopy(store[spec.id])}, exec_output="then")


def _increment_variable(ctx, node, inputs):
    store, spec = _variable_store(ctx, node, inputs)
    current = store.get(spec.id, spec.default or 0)
    current = current + (inputs.get("amount") or 0)
    store[spec.id] = current
    return NodeExecutionResult(outputs={"value": current}, exec_output="then")


# State --------------------------------------------------------------------------
def _add_actor(ctx, node, inputs):
    if ctx.actor_user_id is None:
        raise ValueError("Actor is required.")
    ctx.add_player(ctx.actor_user_id, ctx.actor_name or f"user_{ctx.actor_user_id}")
    return NodeExecutionResult(exec_output="then")


def _start_game(ctx, node, inputs):
    if not ctx.state.players:
        raise ValueError("Cannot start a game without players.")
    ctx.state.started = True
    ctx.state.ended = False
    ctx.setup_turn_order()
    ctx.log("game_started", {"turn_order": list(ctx.state.turn_order), "source": "blueprint_builtin"})
    return NodeExecutionResult(exec_output="then")


def _set_phase(ctx, node, inputs):
    phase_id = str(node.config.get("phase_id") or "")
    if not phase_id:
        raise ValueError("state.set_phase requires config.phase_id")
    ctx.set_phase(phase_id)
    return NodeExecutionResult(exec_output="then")


def _next_turn(ctx, node, inputs):
    ctx.next_turn()
    return NodeExecutionResult(exec_output="then")


def _end_game(ctx, node, inputs):
    winner_ids = [int(item) for item in (inputs.get("winner_ids") or [])]
    winner_text = str(inputs.get("winner_text") or "Game ended")
    ctx.end_game(winner_ids, winner_text)
    return NodeExecutionResult(exec_output="then")


# Latent -------------------------------------------------------------------------
def _wait_action(ctx, node, inputs):
    return NodeExecutionResult(
        outputs={}, exec_output="then",
        suspend={"type": "action", "action_id": str(node.config.get("action_id") or ""), "actor_ids": [int(item) for item in inputs.get("actor_ids") or []]},
    )


def _wait_all_players(ctx, node, inputs):
    actor_ids = [int(item) for item in inputs.get("actor_ids") or []]
    if not actor_ids:
        if bool(node.config.get("alive_only")):
            actor_ids = [player.user_id for player in ctx.state.players.values() if player.vars.get("alive", True)]
        else:
            actor_ids = list(ctx.state.players)
    return NodeExecutionResult(
        outputs={}, exec_output="then",
        suspend={"type": "all_players", "action_id": str(node.config.get("action_id") or ""), "actor_ids": actor_ids},
    )


def _wait_timer(ctx, node, inputs):
    seconds = max(0.0, float(inputs.get("seconds") or 0.0))
    return NodeExecutionResult(outputs={}, exec_output="then", suspend={"type": "timer", "resume_at": time() + seconds, "seconds": seconds})


# Entities -----------------------------------------------------------------------
def _entity_dict(entity: EntityState | None):
    if entity is None:
        return None
    return {
        "id": entity.entity_id, "type": entity.entity_type, "owner_id": entity.owner_id,
        "zone_id": entity.zone_id, "properties": dict(entity.properties), "tags": list(entity.tags),
        "private_to": list(entity.private_to),
    }


def _create_entity(entity_type: str):
    def executor(ctx, node, inputs):
        entity_id = str(inputs.get("entity_id") or "")
        if not entity_id:
            raise ValueError("entity_id is required")
        if entity_id in ctx.state.entities:
            raise ValueError(f"Entity already exists: {entity_id}")
        entity = EntityState(
            entity_id=entity_id,
            entity_type=entity_type,
            owner_id=(int(inputs["owner_id"]) if inputs.get("owner_id") is not None else None),
            zone_id=(str(inputs["zone_id"]) if inputs.get("zone_id") not in (None, "") else None),
            properties=deepcopy(inputs.get("properties") or {}),
            private_to=[int(item) for item in inputs.get("private_to") or []],
            tags=[str(item) for item in inputs.get("tags") or []],
        )
        if entity_type == "deck":
            entity.properties.setdefault("card_ids", [])
        if entity_type == "counter":
            entity.properties.setdefault("value", 0)
        ctx.state.entities[entity_id] = entity
        ctx.log("entity_created", {"entity_id": entity_id, "entity_type": entity_type})
        return NodeExecutionResult(outputs={"entity_id": entity_id, "entity": _entity_dict(entity)}, exec_output="then")
    return executor


def _get_entity(ctx, node, inputs):
    entity = ctx.state.entities.get(str(inputs.get("entity_id") or ""))
    return NodeExecutionResult(outputs={"entity": _entity_dict(entity)}, exec_output=None)


def _list_entities(ctx, node, inputs):
    entity_type = str(node.config.get("entity_type") or "")
    zone_id = node.config.get("zone_id")
    owner_id = node.config.get("owner_id")
    entities = [
        entity for entity in ctx.state.entities.values()
        if (not entity_type or entity.entity_type == entity_type)
        and (zone_id in (None, "") or entity.zone_id == str(zone_id))
        and (owner_id in (None, "") or entity.owner_id == int(owner_id))
    ]
    return NodeExecutionResult(outputs={"entities": [_entity_dict(item) for item in entities], "entity_ids": [item.entity_id for item in entities]}, exec_output=None)


def _apply_zone_visibility(entity, zone):
    if zone is None:
        return
    entity.owner_id = zone.owner_id if zone.owner_id is not None else entity.properties.get("definition_owner_id")
    zone_private = list(zone.private_to or [])
    base_private = list(entity.properties.get("definition_private_to") or [])
    entity.private_to = zone_private if zone_private else base_private


def _move_entity(ctx, node, inputs):
    entity_id = str(inputs.get("entity_id") or "")
    entity = ctx.state.entities[entity_id]
    old_zone = entity.zone_id
    entity.zone_id = str(inputs.get("zone_id") or "")
    _apply_zone_visibility(entity, ctx.state.entities.get(entity.zone_id))
    ctx.log("entity_moved", {"entity_id": entity_id, "from": old_zone, "to": entity.zone_id})
    return NodeExecutionResult(outputs={"entity": _entity_dict(entity)}, exec_output="then")


def _set_entity_property(ctx, node, inputs):
    entity = ctx.state.entities[str(inputs.get("entity_id") or "")]
    prop = str(node.config.get("property") or "")
    if not prop:
        raise ValueError("entity.set_property requires config.property")
    entity.properties[prop] = deepcopy(inputs.get("value"))
    return NodeExecutionResult(outputs={"entity": _entity_dict(entity)}, exec_output="then")


def _destroy_entity(ctx, node, inputs):
    entity_id = str(inputs.get("entity_id") or "")
    ctx.state.entities.pop(entity_id, None)
    for entity in ctx.state.entities.values():
        if entity.entity_type == "deck" and entity_id in entity.properties.get("card_ids", []):
            entity.properties["card_ids"].remove(entity_id)
    ctx.log("entity_destroyed", {"entity_id": entity_id})
    return NodeExecutionResult(exec_output="then")


def _shuffle_deck(ctx, node, inputs):
    deck = ctx.state.entities[str(inputs.get("deck_id") or "")]
    if deck.entity_type != "deck":
        raise ValueError("deck.shuffle requires a deck entity")
    card_ids = deck.properties.setdefault("card_ids", [])
    ctx.shuffle(card_ids)
    deck.properties["shuffle_count"] = int(deck.properties.get("shuffle_count") or 0) + 1
    ctx.log("deck_shuffled", {"deck_id": deck.entity_id, "card_ids": list(card_ids)})
    return NodeExecutionResult(outputs={"card_ids": list(card_ids)}, exec_output="then")


def _draw_card(ctx, node, inputs):
    deck = ctx.state.entities[str(inputs.get("deck_id") or "")]
    if deck.entity_type != "deck":
        raise ValueError("deck.draw requires a deck entity")
    card_ids = deck.properties.setdefault("card_ids", [])
    draw_from = str(deck.properties.get("draw_from") or "top").lower()
    card_id = (card_ids.pop() if draw_from == "bottom" else card_ids.pop(0)) if card_ids else None
    if card_id is not None:
        deck.properties.setdefault("drawn_ids", []).append(card_id)
    card = ctx.state.entities.get(card_id) if card_id else None
    if card is not None and inputs.get("target_zone_id") not in (None, ""):
        card.zone_id = str(inputs["target_zone_id"])
        _apply_zone_visibility(card, ctx.state.entities.get(card.zone_id))
    ctx.log("card_drawn", {"deck_id": deck.entity_id, "card_id": card_id, "target_zone_id": inputs.get("target_zone_id")})
    return NodeExecutionResult(outputs={"card_id": card_id, "card": _entity_dict(card)}, exec_output="then")


def _counter_add(ctx, node, inputs):
    counter = ctx.state.entities[str(inputs.get("counter_id") or "")]
    if counter.entity_type != "counter":
        raise ValueError("counter.add requires a counter entity")
    value = int(counter.properties.get("value") or 0) + int(inputs.get("amount") or 0)
    if counter.properties.get("min") not in (None, ""):
        value = max(int(counter.properties["min"]), value)
    if counter.properties.get("max") not in (None, ""):
        value = min(int(counter.properties["max"]), value)
    counter.properties["value"] = value
    return NodeExecutionResult(outputs={"value": value}, exec_output="then")


# Component definitions -----------------------------------------------------------
def _component_default_id(ctx, node, explicit=None):
    return str(explicit or node.config.get("component_id") or "")


def _component_ref(ctx, node, inputs):
    definition_id = _component_default_id(ctx, node)
    matching = [
        entity
        for entity in ctx.state.entities.values()
        if entity.entity_id == definition_id or entity.properties.get("definition_id") == definition_id
    ]
    matching.sort(key=lambda item: item.entity_id)
    index = max(0, int(node.config.get("instance_index") or 0))
    entity = matching[index] if index < len(matching) else None
    return NodeExecutionResult(outputs={
        "entity_id": entity.entity_id if entity is not None else None,
        "entity": _entity_dict(entity),
        "entity_ids": [item.entity_id for item in matching],
    }, exec_output=None)


def _component_spawn(ctx, node, inputs):
    definition_id = str(node.config.get("component_id") or "")
    if not definition_id:
        raise ValueError("component.spawn requires config.component_id")
    explicit = inputs.get("entity_id")
    entity_id = str(explicit) if explicit not in (None, "") else None
    if entity_id is not None and entity_id in ctx.state.entities:
        raise ValueError(f"Entity already exists: {entity_id}")
    library = ctx.game_def.blueprint_package.component_library
    entity = library.instantiate(definition_id, entity_id=entity_id, state=ctx.state, include_deck_cards=True)
    if entity.entity_id in ctx.state.entities:
        raise ValueError(f"Entity already exists: {entity.entity_id}")
    ctx.state.entities[entity.entity_id] = entity
    ctx.log("component_spawned", {"definition_id": definition_id, "entity_id": entity.entity_id})
    return NodeExecutionResult(outputs={"entity_id": entity.entity_id, "entity": _entity_dict(entity)}, exec_output="then")


def _roll_dice_component(ctx, node, inputs):
    dice_id = _component_default_id(ctx, node, inputs.get("dice_id"))
    dice = ctx.state.entities.get(dice_id)
    if dice is None or dice.entity_type != "dice":
        raise ValueError(f"Dice not found: {dice_id}")
    faces = list(dice.properties.get("faces") or [])
    if not faces:
        raise ValueError(f"Dice has no faces: {dice_id}")
    total_weight = sum(max(0.0, float(face.get("weight", 1))) for face in faces)
    if total_weight <= 0:
        raise ValueError("Dice face weights must contain a positive value")
    pick = ctx.random_int(1, 1_000_000) / 1_000_000 * total_weight
    cumulative = 0.0
    face_index = len(faces) - 1
    for index, face in enumerate(faces):
        cumulative += max(0.0, float(face.get("weight", 1)))
        if pick <= cumulative:
            face_index = index
            break
    face = deepcopy(faces[face_index])
    value = face.get("value", face.get("label", face_index + 1))
    dice.properties["last_face_index"] = face_index
    dice.properties["last_result"] = deepcopy(value)
    history = dice.properties.setdefault("roll_history", [])
    if not bool(dice.properties.get("keep_history", True)):
        history.clear()
    history.append({"face_index": face_index, "value": deepcopy(value)})
    ctx.log("dice_component_rolled", {"dice_id": dice_id, "face_index": face_index, "value": value})
    ctx.emit_presentation_event("dice_component_rolled", {"dice_id": dice_id, "face_index": face_index, "face": face, "value": value})
    return NodeExecutionResult(outputs={"value": value, "face": face, "face_index": face_index}, exec_output="then")


def _peek_deck(ctx, node, inputs):
    deck_id = _component_default_id(ctx, node, inputs.get("deck_id"))
    deck = ctx.state.entities.get(deck_id)
    if deck is None or deck.entity_type != "deck":
        raise ValueError(f"Deck not found: {deck_id}")
    count = max(0, int(inputs.get("count") or 0))
    return NodeExecutionResult(outputs={"card_ids": list(deck.properties.get("card_ids") or [])[:count]}, exec_output=None)


def _discard_card(ctx, node, inputs):
    deck_id = _component_default_id(ctx, node, inputs.get("deck_id"))
    deck = ctx.state.entities.get(deck_id)
    if deck is None or deck.entity_type != "deck":
        raise ValueError(f"Deck not found: {deck_id}")
    card_id = str(inputs.get("card_id") or "")
    card_ids = deck.properties.setdefault("card_ids", [])
    if card_id in card_ids:
        card_ids.remove(card_id)
    discard_ids = deck.properties.setdefault("discard_ids", [])
    if card_id not in discard_ids:
        discard_ids.append(card_id)
    card = ctx.state.entities.get(card_id)
    if card is not None:
        card.zone_id = f"{deck_id}:discard"
    return NodeExecutionResult(outputs={"discard_ids": list(discard_ids)}, exec_output="then")


def _set_component_placement(ctx, node, inputs):
    entity = ctx.state.entities[str(inputs.get("entity_id") or "")]
    placement = deepcopy(inputs.get("placement") or {})
    entity.properties["placement"] = placement
    if placement.get("zone_id") not in (None, ""):
        entity.zone_id = str(placement["zone_id"])
        _apply_zone_visibility(entity, ctx.state.entities.get(entity.zone_id))
    return NodeExecutionResult(outputs={"entity": _entity_dict(entity)}, exec_output="then")


# Presentation -------------------------------------------------------------------
def _show_message(ctx, node, inputs):
    target = inputs.get("target_user_id")
    if target is None:
        ctx.send_public(str(inputs.get("text") or ""))
    else:
        ctx.send_private(int(target), str(inputs.get("text") or ""))
    return NodeExecutionResult(exec_output="then")


def _presentation_event(ctx, node, inputs):
    event_type = str(node.config.get("event_type") or "blueprint_event")
    target = inputs.get("target_user_id")
    ctx.emit_presentation_event(event_type, dict(inputs.get("payload") or {}), int(target) if target is not None else None)
    return NodeExecutionResult(exec_output="then")
