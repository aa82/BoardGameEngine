from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable
import inspect


GraphHandler = Callable[[Any, Any, Any], None]
GraphGuard = Callable[[Any, Any, Any], bool]


@dataclass(frozen=True)
class SourceReference:
    file: str
    symbol: str
    line: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"file": self.file, "symbol": self.symbol, "line": self.line}


@dataclass(frozen=True)
class BaseGraphNode:
    id: str
    label: str
    source: SourceReference
    metadata: dict[str, Any] = field(default_factory=dict)
    kind: str = "node"

    @property
    def graph_id(self) -> str:
        return f"{self.kind}:{self.id}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.graph_id,
            "entity_id": self.id,
            "label": self.label,
            "kind": self.kind,
            "source": self.source.to_dict(),
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class PhaseGraphNode(BaseGraphNode):
    kind: str = "phase"


@dataclass(frozen=True)
class TurnGraphNode(BaseGraphNode):
    kind: str = "turn"


@dataclass(frozen=True)
class ActionGraphNode(BaseGraphNode):
    kind: str = "action"


@dataclass(frozen=True)
class OperationGraphNode(BaseGraphNode):
    kind: str = "operation"


@dataclass(frozen=True)
class GraphEdge:
    id: str
    source: str
    target: str
    kind: str
    label: str = ""
    trigger_action_id: str | None = None
    handler_id: str | None = None
    guard_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source": self.source,
            "target": self.target,
            "kind": self.kind,
            "label": self.label,
            "trigger_action_id": self.trigger_action_id,
            "handler_id": self.handler_id,
            "guard_id": self.guard_id,
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class GraphTransition:
    id: str
    action_id: str
    from_phase_id: str | None = None
    from_turn_id: str | None = None
    target_phase_id: str | None = None
    target_turn_id: str | None = None
    label: str = ""
    handler_id: str | None = None
    guard_id: str | None = None
    priority: int = 0

    def matches(self, phase_id: str, turn_id: str | None, action_id: str) -> bool:
        if self.action_id != action_id:
            return False
        if self.from_phase_id is not None and self.from_phase_id != phase_id:
            return False
        if self.from_turn_id is not None and self.from_turn_id != turn_id:
            return False
        return True


@dataclass
class GameGraphDefinition:
    game_id: str
    title: str
    initial_phase_id: str
    phase_turns: dict[str, str | None]
    turn_actions: dict[str, list[str]]
    transitions: list[GraphTransition] = field(default_factory=list)
    handlers: dict[str, GraphHandler] = field(default_factory=dict, repr=False)
    guards: dict[str, GraphGuard] = field(default_factory=dict, repr=False)
    notes: str = ""
    version: str = "1.0"

    def validate(self, game_def: Any) -> list[str]:
        errors: list[str] = []
        phase_ids = {phase.id for phase in game_def.phases()}
        turn_ids = {turn.id for turn in game_def.turns()}
        action_ids = {action.id for action in game_def.actions()}

        if self.initial_phase_id not in phase_ids:
            errors.append(f"initial phase not found: {self.initial_phase_id}")
        for phase_id, turn_id in self.phase_turns.items():
            if phase_id not in phase_ids:
                errors.append(f"phase not found: {phase_id}")
            if turn_id is not None and turn_id not in turn_ids:
                errors.append(f"turn not found: {turn_id}")
        for turn_id, listed_actions in self.turn_actions.items():
            if turn_id not in turn_ids:
                errors.append(f"turn not found: {turn_id}")
            for action_id in listed_actions:
                if action_id not in action_ids:
                    errors.append(f"action not found: {action_id}")
        for transition in self.transitions:
            if transition.action_id not in action_ids:
                errors.append(f"transition action not found: {transition.action_id}")
            if transition.from_phase_id and transition.from_phase_id not in phase_ids:
                errors.append(f"transition phase not found: {transition.from_phase_id}")
            if transition.from_turn_id and transition.from_turn_id not in turn_ids:
                errors.append(f"transition turn not found: {transition.from_turn_id}")
            if transition.target_phase_id and transition.target_phase_id not in phase_ids:
                errors.append(f"target phase not found: {transition.target_phase_id}")
            if transition.target_turn_id and transition.target_turn_id not in turn_ids:
                errors.append(f"target turn not found: {transition.target_turn_id}")
            if transition.handler_id and transition.handler_id not in self.handlers:
                errors.append(f"handler not found: {transition.handler_id}")
            if transition.guard_id and transition.guard_id not in self.guards:
                errors.append(f"guard not found: {transition.guard_id}")
        return errors

    def apply_after_action(
        self,
        ctx: Any,
        action: Any,
        result: Any,
        *,
        phase_before: Any,
        turn_before: Any,
    ) -> list[str]:
        applied: list[str] = []
        matches = sorted(
            (
                item
                for item in self.transitions
                if item.matches(phase_before.id, turn_before.id if turn_before else None, action.id)
            ),
            key=lambda item: item.priority,
            reverse=True,
        )
        for transition in matches:
            if transition.guard_id:
                guard = self.guards[transition.guard_id]
                if not guard(ctx, action, result):
                    continue
            if transition.handler_id:
                self.handlers[transition.handler_id](ctx, action, result)
            if transition.target_phase_id and not ctx.state.ended:
                ctx.set_phase(transition.target_phase_id)
            elif transition.target_turn_id and not ctx.state.ended:
                ctx.set_turn(transition.target_turn_id)
            applied.append(transition.id)
        return applied

    def to_dict(self, game_def: Any) -> dict[str, Any]:
        nodes = build_nodes(game_def)
        edges = build_edges(game_def, self)
        validation_errors = self.validate(game_def)
        return {
            "game_id": self.game_id,
            "title": self.title,
            "description": getattr(game_def, "description", ""),
            "version": self.version,
            "initial_phase_id": self.initial_phase_id,
            "notes": self.notes,
            "nodes": [node.to_dict() for node in nodes],
            "edges": [edge.to_dict() for edge in edges],
            "phase_turns": dict(self.phase_turns),
            "turn_actions": {key: list(value) for key, value in self.turn_actions.items()},
            "transitions": [
                {
                    "id": item.id,
                    "action_id": item.action_id,
                    "from_phase_id": item.from_phase_id,
                    "from_turn_id": item.from_turn_id,
                    "target_phase_id": item.target_phase_id,
                    "target_turn_id": item.target_turn_id,
                    "label": item.label,
                    "handler_id": item.handler_id,
                    "guard_id": item.guard_id,
                    "priority": item.priority,
                }
                for item in self.transitions
            ],
            "validation_errors": validation_errors,
        }


def source_reference(obj: Any) -> SourceReference:
    symbol = getattr(obj, "__name__", obj.__class__.__name__)
    target = obj if inspect.isclass(obj) or inspect.isfunction(obj) else obj.__class__
    try:
        file_path = Path(inspect.getsourcefile(target) or "unknown").resolve()
        project_root = Path(__file__).resolve().parents[2]
        try:
            display_path = str(file_path.relative_to(project_root)).replace("\\", "/")
        except ValueError:
            display_path = str(file_path).replace("\\", "/")
        _, line = inspect.getsourcelines(target)
    except (OSError, TypeError):
        display_path = "unknown"
        line = None
    return SourceReference(file=display_path, symbol=symbol, line=line)


def build_nodes(game_def: Any) -> list[BaseGraphNode]:
    nodes: list[BaseGraphNode] = []
    for phase in game_def.phases():
        nodes.append(
            PhaseGraphNode(
                id=phase.id,
                label=phase.name or phase.id,
                source=source_reference(phase),
                metadata={"entry": phase.id == game_def.initial_phase_id},
            )
        )
    for turn in game_def.turns():
        nodes.append(
            TurnGraphNode(
                id=turn.id,
                label=turn.name or turn.id,
                source=source_reference(turn),
            )
        )
    operation_seen: set[str] = set()
    for action in game_def.actions():
        nodes.append(
            ActionGraphNode(
                id=action.id,
                label=action.label or action.id,
                source=source_reference(action),
                metadata={
                    "input_ids": [item.id for item in action.input_specs],
                    "needs_input": bool(action.input_specs),
                },
            )
        )
        for operation in action.operations:
            operation_id = operation.name
            if operation_id in operation_seen:
                continue
            operation_seen.add(operation_id)
            nodes.append(
                OperationGraphNode(
                    id=operation_id,
                    label=operation.name,
                    source=source_reference(operation),
                )
            )
    return nodes


def build_edges(game_def: Any, graph: GameGraphDefinition) -> list[GraphEdge]:
    edges: list[GraphEdge] = []
    for phase_id, turn_id in graph.phase_turns.items():
        if turn_id is None:
            continue
        edges.append(
            GraphEdge(
                id=f"phase-turn:{phase_id}:{turn_id}",
                source=f"phase:{phase_id}",
                target=f"turn:{turn_id}",
                kind="enters",
                label="ورود به نوبت",
            )
        )
    for turn_id, action_ids in graph.turn_actions.items():
        for action_id in action_ids:
            edges.append(
                GraphEdge(
                    id=f"turn-action:{turn_id}:{action_id}",
                    source=f"turn:{turn_id}",
                    target=f"action:{action_id}",
                    kind="allows",
                    label="اکشن مجاز",
                )
            )
    for action in game_def.actions():
        for index, operation in enumerate(action.operations):
            edges.append(
                GraphEdge(
                    id=f"action-operation:{action.id}:{operation.name}:{index}",
                    source=f"action:{action.id}",
                    target=f"operation:{operation.name}",
                    kind="executes",
                    label="اجرا",
                )
            )
    for transition in graph.transitions:
        source = f"action:{transition.action_id}"
        if transition.target_phase_id:
            target = f"phase:{transition.target_phase_id}"
        elif transition.target_turn_id:
            target = f"turn:{transition.target_turn_id}"
        elif transition.from_turn_id:
            target = f"turn:{transition.from_turn_id}"
        elif transition.from_phase_id:
            target = f"phase:{transition.from_phase_id}"
        else:
            target = source
        edges.append(
            GraphEdge(
                id=f"transition:{transition.id}",
                source=source,
                target=target,
                kind="transition",
                label=transition.label or transition.id,
                trigger_action_id=transition.action_id,
                handler_id=transition.handler_id,
                guard_id=transition.guard_id,
                metadata={
                    "from_phase_id": transition.from_phase_id,
                    "from_turn_id": transition.from_turn_id,
                },
            )
        )
    return edges


def make_graph_definition(
    *,
    game_def: Any,
    title: str,
    phase_turns: dict[str, str | None],
    turn_actions: dict[str, Iterable[str]],
    transitions: list[GraphTransition],
    handlers: dict[str, GraphHandler] | None = None,
    guards: dict[str, GraphGuard] | None = None,
    notes: str = "",
    version: str = "1.0",
) -> GameGraphDefinition:
    return GameGraphDefinition(
        game_id=game_def.game_id,
        title=title,
        initial_phase_id=game_def.initial_phase_id,
        phase_turns=dict(phase_turns),
        turn_actions={key: list(value) for key, value in turn_actions.items()},
        transitions=list(transitions),
        handlers=dict(handlers or {}),
        guards=dict(guards or {}),
        notes=notes,
        version=version,
    )
