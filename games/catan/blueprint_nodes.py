from __future__ import annotations

from engine.blueprint import NodeExecutionResult, NodeRegistry, NodeTypeDefinition, PinSpec
from games.catan.operations import dispatch_action


def exec_pin(pin_id: str, label: str, direction: str) -> PinSpec:
    return PinSpec(pin_id, label, direction, data_type="exec", kind="exec")


def register_catan_nodes(registry: NodeRegistry) -> None:
    registry.register(NodeTypeDefinition(
        type_id="catan.dispatch_action",
        label="Execute Catan Action",
        category="Catan",
        input_pins=[exec_pin("exec", "Exec", "input")],
        output_pins=[exec_pin("then", "Then", "output")],
        executor=execute_catan_action,
        source="games/catan/blueprint_nodes.py",
        description="Runs the server-authoritative Catan operation selected by the action graph.",
    ))


def execute_catan_action(ctx, node, inputs):
    action_id = str(ctx.payload.get("_action_id") or node.config.get("action_id") or "")
    dispatch_action(ctx, action_id, dict(ctx.payload))
    return NodeExecutionResult(exec_output="then")
