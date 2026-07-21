from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import json

from engine.components import ComponentLibrary


@dataclass(frozen=True)
class PinSpec:
    id: str
    label: str
    direction: str
    data_type: str = "any"
    kind: str = "data"
    required: bool = False
    default: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "direction": self.direction,
            "data_type": self.data_type,
            "kind": self.kind,
            "required": self.required,
            "default": self.default,
        }


@dataclass
class BlueprintNode:
    id: str
    type_id: str
    title: str = ""
    position: dict[str, float] = field(default_factory=lambda: {"x": 0.0, "y": 0.0})
    config: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BlueprintNode":
        return cls(
            id=str(data["id"]),
            type_id=str(data["type_id"]),
            title=str(data.get("title") or ""),
            position={
                "x": float((data.get("position") or {}).get("x", 0)),
                "y": float((data.get("position") or {}).get("y", 0)),
            },
            config=dict(data.get("config") or {}),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type_id": self.type_id,
            "title": self.title,
            "position": dict(self.position),
            "config": dict(self.config),
        }


@dataclass
class BlueprintConnection:
    id: str
    kind: str
    source_node_id: str
    source_pin_id: str
    target_node_id: str
    target_pin_id: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BlueprintConnection":
        return cls(
            id=str(data["id"]),
            kind=str(data["kind"]),
            source_node_id=str(data["source_node_id"]),
            source_pin_id=str(data["source_pin_id"]),
            target_node_id=str(data["target_node_id"]),
            target_pin_id=str(data["target_pin_id"]),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "source_node_id": self.source_node_id,
            "source_pin_id": self.source_pin_id,
            "target_node_id": self.target_node_id,
            "target_pin_id": self.target_pin_id,
        }


@dataclass
class BlueprintGraph:
    graph_id: str
    title: str
    kind: str
    nodes: list[BlueprintNode]
    connections: list[BlueprintConnection]
    input_types: dict[str, str] = field(default_factory=dict)
    output_types: dict[str, str] = field(default_factory=dict)
    notes: str = ""
    version: str = "1.0"
    source_file: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any], *, source_file: str = "") -> "BlueprintGraph":
        return cls(
            graph_id=str(data["graph_id"]),
            title=str(data.get("title") or data["graph_id"]),
            kind=str(data.get("kind") or "procedure"),
            nodes=[BlueprintNode.from_dict(item) for item in data.get("nodes") or []],
            connections=[BlueprintConnection.from_dict(item) for item in data.get("connections") or []],
            input_types={str(k): str(v) for k, v in (data.get("input_types") or {}).items()},
            output_types={str(k): str(v) for k, v in (data.get("output_types") or {}).items()},
            notes=str(data.get("notes") or ""),
            version=str(data.get("version") or "1.0"),
            source_file=source_file or str(data.get("source_file") or ""),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "graph_id": self.graph_id,
            "title": self.title,
            "kind": self.kind,
            "version": self.version,
            "input_types": dict(self.input_types),
            "output_types": dict(self.output_types),
            "notes": self.notes,
            "source_file": self.source_file,
            "nodes": [item.to_dict() for item in self.nodes],
            "connections": [item.to_dict() for item in self.connections],
        }

    def node_by_id(self, node_id: str) -> BlueprintNode:
        for node in self.nodes:
            if node.id == node_id:
                return node
        raise KeyError(f"Blueprint node not found: {self.graph_id}.{node_id}")

    def incoming(self, node_id: str, pin_id: str, kind: str) -> list[BlueprintConnection]:
        return [
            item for item in self.connections
            if item.kind == kind and item.target_node_id == node_id and item.target_pin_id == pin_id
        ]

    def outgoing(self, node_id: str, pin_id: str, kind: str) -> list[BlueprintConnection]:
        return [
            item for item in self.connections
            if item.kind == kind and item.source_node_id == node_id and item.source_pin_id == pin_id
        ]


@dataclass
class BlueprintInputSpec:
    id: str
    label: str
    kind: str = "text"
    data_type: str = "string"
    option_provider_id: str | None = None
    required: bool = True
    default: Any = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BlueprintInputSpec":
        return cls(
            id=str(data["id"]),
            label=str(data.get("label") or data["id"]),
            kind=str(data.get("kind") or "text"),
            data_type=str(data.get("data_type") or "string"),
            option_provider_id=(str(data["option_provider_id"]) if data.get("option_provider_id") else None),
            required=bool(data.get("required", True)),
            default=data.get("default"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "kind": self.kind,
            "data_type": self.data_type,
            "option_provider_id": self.option_provider_id,
            "required": self.required,
            "default": self.default,
        }


@dataclass
class BlueprintActionSpec:
    id: str
    label: str
    graph_id: str
    input_specs: list[BlueprintInputSpec] = field(default_factory=list)
    guard_ids: list[str] = field(default_factory=list)
    description: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BlueprintActionSpec":
        return cls(
            id=str(data["id"]),
            label=str(data.get("label") or data["id"]),
            graph_id=str(data["graph_id"]),
            input_specs=[BlueprintInputSpec.from_dict(item) for item in data.get("input_specs") or []],
            guard_ids=[str(item) for item in data.get("guard_ids") or []],
            description=str(data.get("description") or ""),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "graph_id": self.graph_id,
            "guard_ids": list(self.guard_ids),
            "description": self.description,
            "input_specs": [item.to_dict() for item in self.input_specs],
        }


@dataclass
class BlueprintVariableSpec:
    id: str
    label: str
    data_type: str = "any"
    scope: str = "game"
    default: Any = None
    private: bool = False
    description: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BlueprintVariableSpec":
        return cls(
            id=str(data["id"]),
            label=str(data.get("label") or data["id"]),
            data_type=str(data.get("data_type") or "any"),
            scope=str(data.get("scope") or "game"),
            default=data.get("default"),
            private=bool(data.get("private", False)),
            description=str(data.get("description") or ""),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "data_type": self.data_type,
            "scope": self.scope,
            "default": self.default,
            "private": self.private,
            "description": self.description,
        }


@dataclass
class BlueprintPackage:
    game_id: str
    title: str
    version: str
    initial_phase_id: str
    phase_turns: dict[str, str | None]
    turn_actions: dict[str, list[str]]
    action_specs: dict[str, BlueprintActionSpec]
    graphs: dict[str, BlueprintGraph]
    variables: dict[str, BlueprintVariableSpec] = field(default_factory=dict)
    game_defaults: dict[str, Any] = field(default_factory=dict)
    player_defaults: dict[str, Any] = field(default_factory=dict)
    source_dir: Path | None = None
    package_path: Path | None = None
    graph_files: dict[str, str] = field(default_factory=dict)
    component_library: ComponentLibrary = field(default_factory=ComponentLibrary.empty)
    component_file: str = "components.json"

    @classmethod
    def load(cls, package_path: str | Path) -> "BlueprintPackage":
        package_path = Path(package_path).resolve()
        data = json.loads(package_path.read_text(encoding="utf-8"))
        source_dir = package_path.parent
        graph_files = {str(k): str(v) for k, v in (data.get("graph_files") or {}).items()}
        graphs: dict[str, BlueprintGraph] = {}
        for graph_id, relative_path in graph_files.items():
            graph_path = (source_dir / relative_path).resolve()
            graph_data = json.loads(graph_path.read_text(encoding="utf-8"))
            graph = BlueprintGraph.from_dict(graph_data, source_file=str(graph_path))
            if graph.graph_id != graph_id:
                raise ValueError(f"Graph id mismatch in {graph_path}: expected {graph_id}, got {graph.graph_id}")
            graphs[graph_id] = graph
        action_specs = {
            str(item["id"]): BlueprintActionSpec.from_dict(item)
            for item in data.get("actions") or []
        }
        variables = {
            str(item["id"]): BlueprintVariableSpec.from_dict(item)
            for item in data.get("variables") or []
        }
        component_file = str(data.get("component_file") or "components.json")
        component_library = ComponentLibrary.load(source_dir / component_file)
        return cls(
            game_id=str(data["game_id"]),
            title=str(data.get("title") or data["game_id"]),
            version=str(data.get("version") or "1.0"),
            initial_phase_id=str(data["initial_phase_id"]),
            phase_turns={str(k): (str(v) if v is not None else None) for k, v in (data.get("phase_turns") or {}).items()},
            turn_actions={str(k): [str(item) for item in v] for k, v in (data.get("turn_actions") or {}).items()},
            action_specs=action_specs,
            graphs=graphs,
            variables=variables,
            game_defaults=dict(data.get("game_defaults") or {}),
            player_defaults=dict(data.get("player_defaults") or {}),
            source_dir=source_dir,
            package_path=package_path,
            graph_files=graph_files,
            component_library=component_library,
            component_file=component_file,
        )

    def graph(self, graph_id: str) -> BlueprintGraph:
        try:
            return self.graphs[graph_id]
        except KeyError as exc:
            raise KeyError(f"Blueprint graph not found: {self.game_id}.{graph_id}") from exc

    def package_dict(self) -> dict[str, Any]:
        return {
            "game_id": self.game_id,
            "title": self.title,
            "version": self.version,
            "initial_phase_id": self.initial_phase_id,
            "phase_turns": dict(self.phase_turns),
            "turn_actions": {key: list(value) for key, value in self.turn_actions.items()},
            "variables": [item.to_dict() for item in self.variables.values()],
            "game_defaults": dict(self.game_defaults),
            "player_defaults": dict(self.player_defaults),
            "actions": [item.to_dict() for item in self.action_specs.values()],
            "graph_files": dict(self.graph_files),
            "component_file": self.component_file,
        }

    def save_package(self) -> None:
        if self.package_path is None:
            raise ValueError("Blueprint package has no package_path")
        self.package_path.write_text(
            json.dumps(self.package_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def to_dict(self) -> dict[str, Any]:
        data = self.package_dict()
        data["components"] = [item.to_dict() for item in self.component_library.components.values()]
        data["component_validation_errors"] = self.component_library.validate()
        data["graphs"] = [
            {
                "graph_id": graph.graph_id,
                "title": graph.title,
                "kind": graph.kind,
                "node_count": len(graph.nodes),
                "connection_count": len(graph.connections),
                "source_file": graph.source_file,
            }
            for graph in self.graphs.values()
        ]
        return data
