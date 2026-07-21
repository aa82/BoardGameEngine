from __future__ import annotations

from collections import defaultdict, deque
from typing import Any

from engine.blueprint.models import BlueprintPackage
from engine.blueprint.registry import NodeRegistry
from engine.blueprint.runtime import effective_pins, validate_graph


def analyze_blueprint_package(package: BlueprintPackage, registry: NodeRegistry) -> list[dict[str, Any]]:
    problems: list[dict[str, Any]] = []

    def add(level: str, code: str, message: str, *, graph_id: str | None = None, node_id: str | None = None, item_id: str | None = None):
        problems.append({
            "level": level,
            "code": code,
            "message": message,
            "graph_id": graph_id,
            "node_id": node_id,
            "item_id": item_id,
        })

    for error in package.component_library.validate():
        add("error", "component_invalid", error, item_id="components")

    for graph in package.graphs.values():
        for error in validate_graph(graph, registry, package):
            add("error", "graph_invalid", error, graph_id=graph.graph_id)

        entry = next((node for node in graph.nodes if node.type_id in {"event.action", "graph.input"}), None)
        outgoing_exec: dict[str, list[str]] = defaultdict(list)
        incoming_exec: dict[str, list[str]] = defaultdict(list)
        for connection in graph.connections:
            if connection.kind != "exec":
                continue
            outgoing_exec[connection.source_node_id].append(connection.target_node_id)
            incoming_exec[connection.target_node_id].append(connection.source_node_id)
        reachable: set[str] = set()
        if entry:
            queue = deque([entry.id])
            while queue:
                node_id = queue.popleft()
                if node_id in reachable:
                    continue
                reachable.add(node_id)
                queue.extend(outgoing_exec.get(node_id, []))
        for node in graph.nodes:
            definition = registry.get(node.type_id) if registry.has(node.type_id) else None
            if definition and definition.pure:
                # Pure nodes are reachable by data dependency, not exec wires.
                continue
            if node.type_id == "editor.comment":
                continue
            if node.id not in reachable:
                add("warning", "unreachable_node", f"گره «{node.title or node.id}» از Entry قابل دسترسی نیست.", graph_id=graph.graph_id, node_id=node.id)
            if node.type_id == "flow.branch":
                for pin in ("true", "false"):
                    if not graph.outgoing(node.id, pin, "exec"):
                        add("warning", "branch_path_missing", f"مسیر {pin} در Branch متصل نیست.", graph_id=graph.graph_id, node_id=node.id)
            if node.type_id.startswith("wait.") and not graph.outgoing(node.id, "then", "exec"):
                add("warning", "wait_resume_missing", "گره Wait مسیر ادامه ندارد.", graph_id=graph.graph_id, node_id=node.id)
            if node.type_id == "blueprint.call_subgraph" and str(node.config.get("graph_id") or "") == graph.graph_id:
                add("error", "direct_recursion", "Subgraph مستقیماً خودش را صدا می‌زند.", graph_id=graph.graph_id, node_id=node.id)

        # Required data pins without a connection or default.
        for node in graph.nodes:
            if not registry.has(node.type_id):
                continue
            for pin in effective_pins(graph, node, registry, package, "input"):
                if pin.kind != "data" or not pin.required:
                    continue
                if graph.incoming(node.id, pin.id, "data"):
                    continue
                config_value = node.config.get(pin.id)
                if config_value in (None, "") and pin.default is None:
                    add("error", "required_pin_unset", f"ورودی اجباری {pin.label} مقدار ندارد.", graph_id=graph.graph_id, node_id=node.id)

    used_graphs = {action.graph_id for action in package.action_specs.values()}
    for graph in package.graphs.values():
        for node in graph.nodes:
            if node.type_id == "blueprint.call_subgraph":
                used_graphs.add(str(node.config.get("graph_id") or ""))
    for graph_id in package.graphs:
        if graph_id not in used_graphs:
            add("warning", "unused_graph", f"Graph «{graph_id}» در هیچ Action یا Subgraph استفاده نشده است.", graph_id=graph_id)

    for action in package.action_specs.values():
        if not action.guard_ids:
            add("warning", "action_without_guard", f"Action «{action.id}» هیچ Guard ندارد.", item_id=action.id)
        if action.graph_id not in package.graphs:
            add("error", "missing_action_graph", f"Graph مربوط به Action «{action.id}» پیدا نشد.", item_id=action.id)

    used_turns = {turn_id for turn_id in package.phase_turns.values() if turn_id}
    for turn_id in package.turn_actions:
        if turn_id not in used_turns:
            add("warning", "unused_turn", f"Turn «{turn_id}» به هیچ Phase وصل نیست.", item_id=turn_id)

    # Phase reachability: initial is reachable; static set_phase config reveals edges.
    phase_edges: dict[str, set[str]] = defaultdict(set)
    for action in package.action_specs.values():
        source_turns = [turn for turn, actions in package.turn_actions.items() if action.id in actions]
        source_phases = [phase for phase, turn in package.phase_turns.items() if turn in source_turns]
        graph = package.graphs.get(action.graph_id)
        targets = []
        if graph:
            targets = [str(node.config.get("phase_id")) for node in graph.nodes if node.type_id == "state.set_phase" and node.config.get("phase_id")]
        for source in source_phases:
            phase_edges[source].update(targets)
    reachable_phases = set()
    queue = deque([package.initial_phase_id])
    while queue:
        phase = queue.popleft()
        if phase in reachable_phases:
            continue
        reachable_phases.add(phase)
        queue.extend(phase_edges.get(phase, []))
    for phase_id in package.phase_turns:
        if phase_id not in reachable_phases and phase_id != "ended":
            add("warning", "unreachable_phase", f"Phase «{phase_id}» از Phase شروع قابل دسترسی نیست.", item_id=phase_id)

    return problems
