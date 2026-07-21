from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from engine.blueprint.models import PinSpec


NodeExecutor = Callable[[Any, Any, dict[str, Any]], Any]


@dataclass
class NodeExecutionResult:
    outputs: dict[str, Any] = field(default_factory=dict)
    exec_output: str | None = "then"
    exec_outputs: list[str] | None = None
    jump_to: str | None = None
    stop: bool = False
    suspend: dict[str, Any] | None = None


@dataclass
class NodeTypeDefinition:
    type_id: str
    label: str
    category: str
    executor: NodeExecutor
    input_pins: list[PinSpec] = field(default_factory=list)
    output_pins: list[PinSpec] = field(default_factory=list)
    pure: bool = False
    description: str = ""
    source: str = "builtin"
    config_schema: dict[str, Any] = field(default_factory=dict)

    def pin(self, pin_id: str, direction: str) -> PinSpec | None:
        items = self.input_pins if direction == "input" else self.output_pins
        return next((item for item in items if item.id == pin_id), None)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type_id": self.type_id,
            "label": self.label,
            "category": self.category,
            "pure": self.pure,
            "description": self.description,
            "source": self.source,
            "config_schema": dict(self.config_schema),
            "input_pins": [item.to_dict() for item in self.input_pins],
            "output_pins": [item.to_dict() for item in self.output_pins],
        }


class NodeRegistry:
    def __init__(self) -> None:
        self._definitions: dict[str, NodeTypeDefinition] = {}

    def register(self, definition: NodeTypeDefinition) -> None:
        if definition.type_id in self._definitions:
            raise ValueError(f"Blueprint node type already registered: {definition.type_id}")
        self._definitions[definition.type_id] = definition

    def replace(self, definition: NodeTypeDefinition) -> None:
        self._definitions[definition.type_id] = definition

    def get(self, type_id: str) -> NodeTypeDefinition:
        try:
            return self._definitions[type_id]
        except KeyError as exc:
            raise KeyError(f"Blueprint node type not registered: {type_id}") from exc

    def has(self, type_id: str) -> bool:
        return type_id in self._definitions

    def list(self) -> list[NodeTypeDefinition]:
        return sorted(self._definitions.values(), key=lambda item: (item.category, item.label))

    def clone(self) -> "NodeRegistry":
        cloned = NodeRegistry()
        cloned._definitions = dict(self._definitions)
        return cloned
