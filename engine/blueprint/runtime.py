from __future__ import annotations

from dataclasses import dataclass, field
from time import time
from typing import Any
from uuid import uuid4

from engine.blueprint.models import BlueprintGraph, BlueprintNode, BlueprintPackage, PinSpec
from engine.blueprint.registry import NodeExecutionResult, NodeRegistry
from engine.definitions import ActionResult


@dataclass
class BlueprintExecutionFrame:
    graph_id: str
    graph_inputs: dict[str, Any] = field(default_factory=dict)
    node_outputs: dict[str, dict[str, Any]] = field(default_factory=dict)
    visited_nodes: list[str] = field(default_factory=list)
    graph_outputs: dict[str, Any] = field(default_factory=dict)
    locals: dict[str, Any] = field(default_factory=dict)
    loop_states: dict[str, dict[str, Any]] = field(default_factory=dict)
    pending_nodes: list[str] = field(default_factory=list)
    pure_node_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "graph_id": self.graph_id,
            "graph_inputs": dict(self.graph_inputs),
            "node_outputs": {key: dict(value) for key, value in self.node_outputs.items()},
            "visited_nodes": list(self.visited_nodes),
            "graph_outputs": dict(self.graph_outputs),
            "locals": dict(self.locals),
            "loop_states": {key: dict(value) for key, value in self.loop_states.items()},
            "pending_nodes": list(self.pending_nodes),
            "pure_node_ids": list(self.pure_node_ids),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BlueprintExecutionFrame":
        return cls(
            graph_id=str(data["graph_id"]),
            graph_inputs=dict(data.get("graph_inputs") or {}),
            node_outputs={str(key): dict(value or {}) for key, value in (data.get("node_outputs") or {}).items()},
            visited_nodes=[str(item) for item in data.get("visited_nodes") or []],
            graph_outputs=dict(data.get("graph_outputs") or {}),
            locals=dict(data.get("locals") or {}),
            loop_states={str(key): dict(value or {}) for key, value in (data.get("loop_states") or {}).items()},
            pending_nodes=[str(item) for item in data.get("pending_nodes") or []],
            pure_node_ids=[str(item) for item in data.get("pure_node_ids") or []],
        )


@dataclass
class BlueprintExecutionReport:
    graph_id: str
    visited_nodes: list[str]
    outputs: dict[str, Any]
    nested_reports: list[dict[str, Any]] = field(default_factory=list)
    suspended: bool = False
    suspension_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "graph_id": self.graph_id,
            "visited_nodes": list(self.visited_nodes),
            "outputs": dict(self.outputs),
            "nested_reports": list(self.nested_reports),
            "suspended": self.suspended,
            "suspension_id": self.suspension_id,
        }


class BlueprintExecutor:
    def __init__(self, package: BlueprintPackage, registry: NodeRegistry, *, max_steps: int = 2000) -> None:
        self.package = package
        self.registry = registry
        self.max_steps = max_steps

    def execute_action(self, ctx: Any, action_id: str, payload: dict[str, Any]) -> ActionResult:
        resumed_reports = self.resume_for_action(ctx, action_id, payload)
        self.resume_due(ctx)
        action_spec = self.package.action_specs[action_id]
        outputs, report = self.execute_graph(
            ctx,
            action_spec.graph_id,
            {
                "actor_id": ctx.actor_user_id,
                "actor_name": ctx.actor_name,
                "payload": dict(payload),
                "action_id": action_id,
            },
        )
        result = ActionResult(data=dict(outputs))
        report_data = report.to_dict()
        report_data["action_id"] = action_id
        if resumed_reports:
            report_data["resumed_reports"] = [item.to_dict() for item in resumed_reports]
        result.data["_blueprint_report"] = report_data
        ctx.state.vars["_last_blueprint_execution"] = report_data
        return result

    def execute_graph(
        self,
        ctx: Any,
        graph_id: str,
        graph_inputs: dict[str, Any] | None = None,
        *,
        _depth: int = 0,
    ) -> tuple[dict[str, Any], BlueprintExecutionReport]:
        if _depth > 24:
            raise ValueError("Blueprint subgraph nesting is too deep.")
        graph = self.package.graph(graph_id)
        validation_errors = validate_graph(graph, self.registry, self.package)
        if validation_errors:
            raise ValueError("Invalid Blueprint graph: " + "; ".join(validation_errors))
        frame = BlueprintExecutionFrame(graph_id=graph_id, graph_inputs=dict(graph_inputs or {}))
        if bool(getattr(ctx, "_blueprint_pause_on_entry", False)):
            frame.locals["_debug_pause_next"] = True
            ctx._blueprint_pause_on_entry = False
        entry_nodes = [node for node in graph.nodes if node.type_id in {"event.action", "graph.input"}]
        if len(entry_nodes) != 1:
            raise ValueError(f"Graph {graph_id} must contain exactly one entry node.")
        return self._run_frame(ctx, graph, frame, entry_nodes[0].id, _depth=_depth)

    def _run_frame(
        self,
        ctx: Any,
        graph: BlueprintGraph,
        frame: BlueprintExecutionFrame,
        current_node_id: str | None,
        *,
        _depth: int,
    ) -> tuple[dict[str, Any], BlueprintExecutionReport]:
        previous_graph_inputs = getattr(ctx, "_blueprint_graph_inputs", None)
        previous_frame = getattr(ctx, "_blueprint_frame", None)
        previous_executor = getattr(ctx, "_blueprint_executor", None)
        ctx._blueprint_graph_inputs = frame.graph_inputs
        ctx._blueprint_frame = frame
        ctx._blueprint_executor = self
        nested_reports: list[dict[str, Any]] = []
        steps = 0
        suspended = False
        suspension_id: str | None = None
        try:
            while current_node_id is not None:
                steps += 1
                if steps > self.max_steps:
                    raise ValueError(f"Blueprint graph exceeded {self.max_steps} execution steps: {graph.graph_id}")
                node = graph.node_by_id(current_node_id)
                debug_control = ctx.state.private_vars.get("_blueprint_debug_control") or {}
                debug_enabled = bool(debug_control.get("enabled")) and not bool(getattr(ctx, "_blueprint_debug_suppressed", False))
                skip_node = frame.locals.pop("_debug_skip_node", None)
                pause_next = bool(frame.locals.pop("_debug_pause_next", False))
                if debug_enabled and skip_node != node.id and (pause_next or bool(node.config.get("breakpoint"))):
                    suspension_id = self._store_debug_pause(ctx, graph, node, frame)
                    frame.graph_outputs = {"suspended": True, "suspension_id": suspension_id, "reason": "breakpoint"}
                    suspended = True
                    break
                definition = self.registry.get(node.type_id)
                if definition.pure:
                    raise ValueError(f"Pure node cannot be in execution chain: {node.id}")
                inputs = self._resolve_node_inputs(ctx, graph, node, frame, _depth)
                ctx.trace(
                    "blueprint",
                    "BlueprintExecutor.node.start",
                    {"graph_id": graph.graph_id, "node_id": node.id, "type_id": node.type_id, "inputs": _safe_trace(inputs)},
                )
                if node.type_id == "blueprint.call_subgraph":
                    subgraph_id = str(node.config.get("graph_id") or "")
                    sub_inputs = {key: value for key, value in inputs.items() if key != "exec"}
                    step_mode = str(frame.locals.get("_debug_step_mode") or "")
                    previous_suppressed = bool(getattr(ctx, "_blueprint_debug_suppressed", False))
                    if step_mode == "step_over":
                        ctx._blueprint_debug_suppressed = True
                    try:
                        sub_outputs, sub_report = self.execute_graph(ctx, subgraph_id, sub_inputs, _depth=_depth + 1)
                    finally:
                        ctx._blueprint_debug_suppressed = previous_suppressed
                    execution = NodeExecutionResult(outputs=sub_outputs, exec_output="then")
                    nested_reports.append(sub_report.to_dict())
                else:
                    execution = definition.executor(ctx, node, inputs)
                    if execution is None:
                        execution = NodeExecutionResult()
                    if not isinstance(execution, NodeExecutionResult):
                        raise TypeError(f"Node executor returned invalid result: {node.type_id}")
                # Pure data nodes may depend on mutable GameState. Once an
                # impure node runs, their cached values are stale and must be
                # evaluated again on the next branch/loop pass. Impure node
                # outputs stay cached because downstream nodes often consume
                # them directly.
                for pure_node_id in frame.pure_node_ids:
                    frame.node_outputs.pop(pure_node_id, None)
                frame.pure_node_ids.clear()
                frame.node_outputs[node.id] = dict(execution.outputs)
                frame.visited_nodes.append(node.id)
                ctx.trace(
                    "blueprint",
                    "BlueprintExecutor.node.end",
                    {
                        "graph_id": graph.graph_id,
                        "node_id": node.id,
                        "type_id": node.type_id,
                        "exec_output": execution.exec_output,
                        "exec_outputs": execution.exec_outputs,
                        "outputs": _safe_trace(execution.outputs),
                        "suspend": _safe_trace(execution.suspend),
                    },
                )
                if frame.locals.pop("_debug_step_mode", None) in {"step", "step_over", "step_into"}:
                    frame.locals["_debug_pause_next"] = True

                if execution.suspend is not None:
                    next_nodes = self._targets_for_outputs(graph, node.id, execution.exec_outputs or [execution.exec_output or "then"])
                    suspension_id = self._store_suspension(
                        ctx,
                        graph,
                        node,
                        frame,
                        next_nodes,
                        execution.suspend,
                    )
                    frame.graph_outputs = {"suspended": True, "suspension_id": suspension_id}
                    suspended = True
                    break

                if execution.jump_to:
                    current_node_id = execution.jump_to
                    continue

                if node.type_id == "graph.output":
                    frame.graph_outputs.update(execution.outputs)
                    if frame.pending_nodes:
                        current_node_id = frame.pending_nodes.pop(0)
                        continue
                    break

                if execution.stop:
                    frame.graph_outputs.update(execution.outputs)
                    break

                output_ids = execution.exec_outputs
                if output_ids is None:
                    output_ids = [execution.exec_output] if execution.exec_output is not None else []
                targets = self._targets_for_outputs(graph, node.id, [item for item in output_ids if item])
                if targets:
                    current_node_id = targets[0]
                    if len(targets) > 1:
                        frame.pending_nodes = targets[1:] + frame.pending_nodes
                elif frame.pending_nodes:
                    current_node_id = frame.pending_nodes.pop(0)
                else:
                    current_node_id = None
        finally:
            if previous_graph_inputs is None:
                if hasattr(ctx, "_blueprint_graph_inputs"):
                    delattr(ctx, "_blueprint_graph_inputs")
            else:
                ctx._blueprint_graph_inputs = previous_graph_inputs
            if previous_frame is None:
                if hasattr(ctx, "_blueprint_frame"):
                    delattr(ctx, "_blueprint_frame")
            else:
                ctx._blueprint_frame = previous_frame
            if previous_executor is None:
                if hasattr(ctx, "_blueprint_executor"):
                    delattr(ctx, "_blueprint_executor")
            else:
                ctx._blueprint_executor = previous_executor
        report = BlueprintExecutionReport(
            graph_id=graph.graph_id,
            visited_nodes=list(frame.visited_nodes),
            outputs=dict(frame.graph_outputs),
            nested_reports=nested_reports,
            suspended=suspended,
            suspension_id=suspension_id,
        )
        return dict(frame.graph_outputs), report

    def _targets_for_outputs(self, graph: BlueprintGraph, node_id: str, outputs: list[str]) -> list[str]:
        targets: list[str] = []
        for output_id in outputs:
            outgoing = graph.outgoing(node_id, output_id, "exec")
            if len(outgoing) > 1:
                raise ValueError(f"Exec pin has more than one outgoing connection: {graph.graph_id}.{node_id}.{output_id}")
            if outgoing:
                targets.append(outgoing[0].target_node_id)
        return targets

    def _resolve_node_inputs(
        self,
        ctx: Any,
        graph: BlueprintGraph,
        node: BlueprintNode,
        frame: BlueprintExecutionFrame,
        depth: int,
    ) -> dict[str, Any]:
        inputs: dict[str, Any] = {}
        for pin in effective_pins(graph, node, self.registry, self.package, "input"):
            if pin.kind == "exec":
                continue
            incoming = graph.incoming(node.id, pin.id, "data")
            if len(incoming) > 1:
                raise ValueError(f"Data input has more than one connection: {graph.graph_id}.{node.id}.{pin.id}")
            if incoming:
                connection = incoming[0]
                source_outputs = self._evaluate_data_node(ctx, graph, connection.source_node_id, frame, depth)
                if connection.source_pin_id not in source_outputs:
                    raise ValueError(
                        f"Source pin did not produce a value: {graph.graph_id}.{connection.source_node_id}.{connection.source_pin_id}"
                    )
                inputs[pin.id] = source_outputs[connection.source_pin_id]
            elif pin.id in node.config:
                inputs[pin.id] = node.config[pin.id]
            elif pin.default is not None:
                inputs[pin.id] = pin.default
            elif pin.required:
                raise ValueError(f"Required input is not connected: {graph.graph_id}.{node.id}.{pin.id}")
            else:
                inputs[pin.id] = None
        return inputs

    def _evaluate_data_node(
        self,
        ctx: Any,
        graph: BlueprintGraph,
        node_id: str,
        frame: BlueprintExecutionFrame,
        depth: int,
    ) -> dict[str, Any]:
        if node_id in frame.node_outputs:
            return frame.node_outputs[node_id]
        node = graph.node_by_id(node_id)
        definition = self.registry.get(node.type_id)
        if not definition.pure:
            raise ValueError(f"Data depends on an impure node that has not executed: {graph.graph_id}.{node_id}")
        inputs = self._resolve_node_inputs(ctx, graph, node, frame, depth)
        execution = definition.executor(ctx, node, inputs)
        if not isinstance(execution, NodeExecutionResult):
            raise TypeError(f"Pure node executor returned invalid result: {node.type_id}")
        frame.node_outputs[node.id] = dict(execution.outputs)
        if node.id not in frame.pure_node_ids:
            frame.pure_node_ids.append(node.id)
        if node.id not in frame.visited_nodes:
            frame.visited_nodes.append(node.id)
        ctx.trace(
            "blueprint",
            "BlueprintExecutor.pure_node",
            {"graph_id": graph.graph_id, "node_id": node.id, "type_id": node.type_id, "outputs": _safe_trace(execution.outputs)},
        )
        return frame.node_outputs[node.id]

    # --- durable latent execution -------------------------------------------------
    def _suspensions(self, ctx: Any) -> list[dict[str, Any]]:
        return ctx.state.private_vars.setdefault("_blueprint_suspensions", [])

    def _store_suspension(
        self,
        ctx: Any,
        graph: BlueprintGraph,
        node: BlueprintNode,
        frame: BlueprintExecutionFrame,
        next_nodes: list[str],
        wait: dict[str, Any],
    ) -> str:
        suspension_id = uuid4().hex
        payload = {
            "id": suspension_id,
            "game_id": self.package.game_id,
            "graph_id": graph.graph_id,
            "wait_node_id": node.id,
            "next_nodes": list(next_nodes),
            "frame": frame.to_dict(),
            "actor_user_id": ctx.actor_user_id,
            "actor_name": ctx.actor_name,
            "wait": dict(wait),
            "created_at": time(),
            "responses": {},
        }
        self._suspensions(ctx).append(payload)
        ctx.trace("blueprint", "BlueprintExecutor.suspended", {"suspension_id": suspension_id, "wait": wait})
        return suspension_id

    def _store_debug_pause(self, ctx: Any, graph: BlueprintGraph, node: BlueprintNode, frame: BlueprintExecutionFrame) -> str:
        suspension_id = uuid4().hex
        payload = {
            "id": suspension_id,
            "game_id": self.package.game_id,
            "graph_id": graph.graph_id,
            "wait_node_id": node.id,
            "next_nodes": [node.id],
            "frame": frame.to_dict(),
            "actor_user_id": ctx.actor_user_id,
            "actor_name": ctx.actor_name,
            "wait": {"type": "debug", "node_id": node.id},
            "created_at": time(),
            "responses": {},
        }
        self._suspensions(ctx).append(payload)
        ctx.state.private_vars["_blueprint_debug_pause"] = {
            "suspension_id": suspension_id, "graph_id": graph.graph_id, "node_id": node.id,
            "frame": frame.to_dict(),
        }
        ctx.trace("blueprint", "BlueprintExecutor.debug_paused", {"suspension_id": suspension_id, "graph_id": graph.graph_id, "node_id": node.id})
        return suspension_id

    def resume_debug(self, ctx: Any, suspension_id: str, mode: str = "continue") -> BlueprintExecutionReport:
        suspension = next((item for item in self._suspensions(ctx) if item.get("id") == suspension_id and (item.get("wait") or {}).get("type") == "debug"), None)
        if suspension is None:
            raise KeyError("Blueprint debug suspension not found")
        self._suspensions(ctx).remove(suspension)
        graph = self.package.graph(str(suspension["graph_id"]))
        frame = BlueprintExecutionFrame.from_dict(dict(suspension["frame"]))
        current = str((suspension.get("wait") or {}).get("node_id") or suspension.get("wait_node_id"))
        frame.locals["_debug_skip_node"] = current
        if mode in {"step", "step_over", "step_into"}:
            frame.locals["_debug_step_mode"] = mode
        old_actor_id, old_actor_name = ctx.actor_user_id, ctx.actor_name
        ctx.actor_user_id = suspension.get("actor_user_id")
        ctx.actor_name = suspension.get("actor_name")
        ctx.state.private_vars.pop("_blueprint_debug_pause", None)
        try:
            _, report = self._run_frame(ctx, graph, frame, current, _depth=0)
        finally:
            ctx.actor_user_id, ctx.actor_name = old_actor_id, old_actor_name
        return report

    def resume_for_action(self, ctx: Any, action_id: str, payload: dict[str, Any]) -> list[BlueprintExecutionReport]:
        reports: list[BlueprintExecutionReport] = []
        suspensions = list(self._suspensions(ctx))
        for suspension in suspensions:
            wait = suspension.get("wait") or {}
            wait_type = wait.get("type")
            if wait_type not in {"action", "all_players"}:
                continue
            expected_action = str(wait.get("action_id") or "")
            if expected_action and expected_action != action_id:
                continue
            allowed = [int(item) for item in wait.get("actor_ids") or []]
            if allowed and ctx.actor_user_id not in allowed:
                continue
            if wait_type == "all_players":
                responses = suspension.setdefault("responses", {})
                if ctx.actor_user_id is not None:
                    responses[str(ctx.actor_user_id)] = {"action_id": action_id, "payload": dict(payload)}
                required = allowed or [int(item) for item in ctx.state.players]
                if not all(str(item) in responses for item in required):
                    continue
                output_values = {
                    "actor_id": ctx.actor_user_id,
                    "action_id": action_id,
                    "payload": dict(payload),
                    "responses": dict(responses),
                    "actor_ids": required,
                }
            else:
                output_values = {
                    "actor_id": ctx.actor_user_id,
                    "action_id": action_id,
                    "payload": dict(payload),
                    "responses": {},
                    "actor_ids": [ctx.actor_user_id] if ctx.actor_user_id is not None else [],
                }
            self._suspensions(ctx).remove(suspension)
            reports.append(self._resume_suspension(ctx, suspension, output_values))
        return reports

    def resume_due(self, ctx: Any, *, now: float | None = None) -> list[BlueprintExecutionReport]:
        now = time() if now is None else now
        reports: list[BlueprintExecutionReport] = []
        for suspension in list(self._suspensions(ctx)):
            wait = suspension.get("wait") or {}
            if wait.get("type") != "timer":
                continue
            if float(wait.get("resume_at") or 0) > now:
                continue
            self._suspensions(ctx).remove(suspension)
            reports.append(self._resume_suspension(ctx, suspension, {"elapsed": True, "timestamp": now}))
        return reports

    def _resume_suspension(
        self,
        ctx: Any,
        suspension: dict[str, Any],
        wait_outputs: dict[str, Any],
    ) -> BlueprintExecutionReport:
        graph = self.package.graph(str(suspension["graph_id"]))
        frame = BlueprintExecutionFrame.from_dict(dict(suspension["frame"]))
        wait_node_id = str(suspension["wait_node_id"])
        frame.node_outputs[wait_node_id] = dict(wait_outputs)
        next_nodes = [str(item) for item in suspension.get("next_nodes") or []]
        if not next_nodes:
            return BlueprintExecutionReport(graph_id=graph.graph_id, visited_nodes=frame.visited_nodes, outputs=frame.graph_outputs)
        current = next_nodes[0]
        frame.pending_nodes = next_nodes[1:] + frame.pending_nodes
        old_actor_id, old_actor_name = ctx.actor_user_id, ctx.actor_name
        ctx.actor_user_id = suspension.get("actor_user_id")
        ctx.actor_name = suspension.get("actor_name")
        try:
            _, report = self._run_frame(ctx, graph, frame, current, _depth=0)
        finally:
            ctx.actor_user_id, ctx.actor_name = old_actor_id, old_actor_name
        ctx.trace("blueprint", "BlueprintExecutor.resumed", {"suspension_id": suspension.get("id")})
        return report


def _safe_trace(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _safe_trace(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_safe_trace(item) for item in value[:50]]
    if isinstance(value, tuple):
        return [_safe_trace(item) for item in value[:50]]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return repr(value)


def validate_graph(graph: BlueprintGraph, registry: NodeRegistry, package: BlueprintPackage) -> list[str]:
    errors: list[str] = []
    node_ids = [node.id for node in graph.nodes]
    if len(node_ids) != len(set(node_ids)):
        errors.append("duplicate node id")
    node_map = {node.id: node for node in graph.nodes}
    entry_count = 0
    output_count = 0
    for node in graph.nodes:
        if not registry.has(node.type_id):
            errors.append(f"node type not registered: {node.type_id}")
            continue
        if node.type_id in {"event.action", "graph.input"}:
            entry_count += 1
        if node.type_id == "graph.output":
            output_count += 1
        if node.type_id == "blueprint.call_subgraph":
            target = str(node.config.get("graph_id") or "")
            if target not in package.graphs:
                errors.append(f"subgraph not found: {target}")
        if node.type_id in {"variable.get", "variable.set", "variable.increment"}:
            variable_id = str(node.config.get("variable_id") or "")
            if variable_id and variable_id not in package.variables:
                errors.append(f"variable not found: {variable_id}")
    if entry_count != 1:
        errors.append(f"expected exactly one entry node, got {entry_count}")
    if output_count < 1:
        errors.append("graph.output node is required")
    connection_ids: set[str] = set()
    data_targets: set[tuple[str, str]] = set()
    for connection in graph.connections:
        if connection.id in connection_ids:
            errors.append(f"duplicate connection id: {connection.id}")
        connection_ids.add(connection.id)
        source = node_map.get(connection.source_node_id)
        target = node_map.get(connection.target_node_id)
        if source is None:
            errors.append(f"source node not found: {connection.source_node_id}")
            continue
        if target is None:
            errors.append(f"target node not found: {connection.target_node_id}")
            continue
        if not registry.has(source.type_id) or not registry.has(target.type_id):
            continue
        source_pin = next((pin for pin in effective_pins(graph, source, registry, package, "output") if pin.id == connection.source_pin_id), None)
        target_pin = next((pin for pin in effective_pins(graph, target, registry, package, "input") if pin.id == connection.target_pin_id), None)
        if source_pin is None:
            errors.append(f"source pin not found: {source.id}.{connection.source_pin_id}")
            continue
        if target_pin is None:
            errors.append(f"target pin not found: {target.id}.{connection.target_pin_id}")
            continue
        if source_pin.kind != connection.kind or target_pin.kind != connection.kind:
            errors.append(f"connection kind mismatch: {connection.id}")
        if connection.kind == "data":
            target_key = (target.id, target_pin.id)
            if target_key in data_targets:
                errors.append(f"data input has multiple sources: {target.id}.{target_pin.id}")
            data_targets.add(target_key)
            if not types_compatible(source_pin.data_type, target_pin.data_type):
                errors.append(
                    f"incompatible data pins: {source.id}.{source_pin.id} ({source_pin.data_type}) -> "
                    f"{target.id}.{target_pin.id} ({target_pin.data_type})"
                )
    return errors


def effective_pins(
    graph: BlueprintGraph,
    node: BlueprintNode,
    registry: NodeRegistry,
    package: BlueprintPackage,
    direction: str,
) -> list[PinSpec]:
    definition = registry.get(node.type_id)
    if node.type_id == "graph.input":
        if direction == "input":
            return []
        return [PinSpec("then", "Then", "output", data_type="exec", kind="exec")] + [
            PinSpec(key, key, "output", data_type=value, kind="data") for key, value in graph.input_types.items()
        ]
    if node.type_id == "graph.output":
        if direction == "output":
            return []
        return [PinSpec("exec", "Exec", "input", data_type="exec", kind="exec")] + [
            PinSpec(key, key, "input", data_type=value, kind="data") for key, value in graph.output_types.items()
        ]
    if node.type_id == "blueprint.call_subgraph":
        target_id = str(node.config.get("graph_id") or "")
        target = package.graphs.get(target_id)
        if target is None:
            return definition.input_pins if direction == "input" else definition.output_pins
        if direction == "input":
            return [PinSpec("exec", "Exec", "input", data_type="exec", kind="exec")] + [
                PinSpec(key, key, "input", data_type=value, kind="data") for key, value in target.input_types.items()
            ]
        return [PinSpec("then", "Then", "output", data_type="exec", kind="exec")] + [
            PinSpec(key, key, "output", data_type=value, kind="data") for key, value in target.output_types.items()
        ]
    if node.type_id == "data.constant":
        if direction == "input":
            return []
        return [PinSpec("value", "Value", "output", data_type=str(node.config.get("data_type") or "any"), kind="data")]
    if node.type_id in {"variable.get", "variable.set", "variable.increment"}:
        variable = package.variables.get(str(node.config.get("variable_id") or ""))
        data_type = variable.data_type if variable else str(node.config.get("data_type") or "any")
        scope = variable.scope if variable else str(node.config.get("scope") or "game")
        player_pin = [PinSpec("player_id", "Player ID", direction, data_type="player_id", kind="data")] if scope == "player" else []
        if node.type_id == "variable.get":
            return player_pin if direction == "input" else [PinSpec("value", "Value", "output", data_type=data_type, kind="data")]
        if direction == "input":
            return [PinSpec("exec", "Exec", "input", data_type="exec", kind="exec")] + player_pin + [
                PinSpec("value" if node.type_id == "variable.set" else "amount", "Value" if node.type_id == "variable.set" else "Amount", "input", data_type=data_type, kind="data", default=1 if node.type_id == "variable.increment" else None)
            ]
        return [PinSpec("then", "Then", "output", data_type="exec", kind="exec"), PinSpec("value", "Value", "output", data_type=data_type, kind="data")]
    if node.type_id == "flow.sequence":
        if direction == "input":
            return [PinSpec("exec", "Exec", "input", data_type="exec", kind="exec")]
        names = node.config.get("outputs") or [f"then_{index + 1}" for index in range(int(node.config.get("count") or 2))]
        return [PinSpec(str(item), str(item), "output", data_type="exec", kind="exec") for item in names]
    if node.type_id == "flow.switch":
        if direction == "input":
            return [PinSpec("exec", "Exec", "input", data_type="exec", kind="exec"), PinSpec("value", "Value", "input", data_type="any", kind="data", required=True)]
        cases = [str(item) for item in node.config.get("cases") or []]
        return [PinSpec(f"case:{item}", item, "output", data_type="exec", kind="exec") for item in cases] + [PinSpec("default", "Default", "output", data_type="exec", kind="exec")]
    return list(definition.input_pins if direction == "input" else definition.output_pins)


def types_compatible(source_type: str, target_type: str) -> bool:
    source_type = str(source_type or "any")
    target_type = str(target_type or "any")
    if source_type == "any" or target_type == "any":
        return True
    if source_type == target_type:
        return True

    def unwrap(type_name: str, prefix: str) -> str | None:
        marker = f"{prefix}["
        return type_name[len(marker):-1] if type_name.startswith(marker) and type_name.endswith("]") else None

    source_optional = unwrap(source_type, "optional")
    target_optional = unwrap(target_type, "optional")
    if target_optional is not None and types_compatible(source_type, target_optional):
        return True
    if source_optional is not None and types_compatible(source_optional, target_type):
        return True

    source_item = unwrap(source_type, "list")
    target_item = unwrap(target_type, "list")
    if source_item is not None and target_item is not None:
        return target_item == "any" or types_compatible(source_item, target_item)

    if source_type == "int" and target_type == "float":
        return True
    if source_type in {"piece", "card", "deck", "token", "counter", "zone", "board"} and target_type == "entity":
        return True
    return False
