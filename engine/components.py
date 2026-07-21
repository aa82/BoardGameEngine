from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4
import json

from engine.entities import EntityState


SUPPORTED_COMPONENT_TYPES = {
    "board", "zone", "piece", "card", "deck", "dice", "token", "counter", "marker", "tile"
}


@dataclass
class ComponentDefinition:
    """Editable physical component blueprint.

    A definition is immutable design-time data. Each running game receives its
    own authoritative EntityState instances, so shuffles, draws and movement do
    not modify the definition or leak into another game.
    """

    component_id: str
    component_type: str
    label: str
    quantity: int = 1
    spawn_on_start: bool = True
    prototype_only: bool = False
    owner: Any = None
    zone_id: str | None = None
    board_id: str | None = None
    placement: dict[str, Any] = field(default_factory=dict)
    appearance: dict[str, Any] = field(default_factory=dict)
    properties: dict[str, Any] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    private_to: list[int] = field(default_factory=list)
    faces: list[dict[str, Any]] = field(default_factory=list)
    deck_cards: list[dict[str, Any]] = field(default_factory=list)
    notes: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ComponentDefinition":
        component_type = str(data.get("component_type") or data.get("type") or "token")
        if component_type not in SUPPORTED_COMPONENT_TYPES:
            raise ValueError(f"Unsupported component type: {component_type}")
        component_id = str(data.get("component_id") or data.get("id") or "").strip()
        if not component_id:
            raise ValueError("component_id is required")
        return cls(
            component_id=component_id,
            component_type=component_type,
            label=str(data.get("label") or component_id),
            quantity=max(1, int(data.get("quantity") or 1)),
            spawn_on_start=bool(data.get("spawn_on_start", True)),
            prototype_only=bool(data.get("prototype_only", False)),
            owner=deepcopy(data.get("owner")),
            zone_id=(str(data["zone_id"]) if data.get("zone_id") not in (None, "") else None),
            board_id=(str(data["board_id"]) if data.get("board_id") not in (None, "") else None),
            placement=deepcopy(data.get("placement") or {}),
            appearance=deepcopy(data.get("appearance") or {}),
            properties=deepcopy(data.get("properties") or {}),
            tags=[str(item) for item in data.get("tags") or []],
            private_to=[int(item) for item in data.get("private_to") or []],
            faces=[deepcopy(item) for item in data.get("faces") or []],
            deck_cards=[deepcopy(item) for item in data.get("deck_cards") or []],
            notes=str(data.get("notes") or ""),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "component_id": self.component_id,
            "component_type": self.component_type,
            "label": self.label,
            "quantity": self.quantity,
            "spawn_on_start": self.spawn_on_start,
            "prototype_only": self.prototype_only,
            "owner": deepcopy(self.owner),
            "zone_id": self.zone_id,
            "board_id": self.board_id,
            "placement": deepcopy(self.placement),
            "appearance": deepcopy(self.appearance),
            "properties": deepcopy(self.properties),
            "tags": list(self.tags),
            "private_to": list(self.private_to),
            "faces": deepcopy(self.faces),
            "deck_cards": deepcopy(self.deck_cards),
            "notes": self.notes,
        }


@dataclass
class ComponentLibrary:
    components: dict[str, ComponentDefinition] = field(default_factory=dict)
    version: str = "1.0"
    source_file: Path | None = None

    @classmethod
    def empty(cls, source_file: str | Path | None = None) -> "ComponentLibrary":
        return cls(source_file=Path(source_file).resolve() if source_file else None)

    @classmethod
    def load(cls, path: str | Path) -> "ComponentLibrary":
        path = Path(path).resolve()
        if not path.exists():
            return cls.empty(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        items = [ComponentDefinition.from_dict(item) for item in data.get("components") or []]
        ids = [item.component_id for item in items]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate component_id in component library")
        library = cls(
            components={item.component_id: item for item in items},
            version=str(data.get("version") or "1.0"),
            source_file=path,
        )
        errors = library.validate()
        if errors:
            raise ValueError("; ".join(errors))
        return library

    def save(self) -> None:
        if self.source_file is None:
            raise ValueError("Component library has no source_file")
        self.source_file.parent.mkdir(parents=True, exist_ok=True)
        self.source_file.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "components": [item.to_dict() for item in self.components.values()],
        }

    def validate(self) -> list[str]:
        errors: list[str] = []
        for item in self.components.values():
            if item.zone_id:
                zone = self.components.get(item.zone_id)
                if zone is None:
                    errors.append(f"{item.component_id}: zone not found: {item.zone_id}")
                elif zone.component_type not in {"zone", "deck"}:
                    errors.append(f"{item.component_id}: {item.zone_id} is not a zone or deck")
            if item.board_id:
                board = self.components.get(item.board_id)
                if board is None:
                    errors.append(f"{item.component_id}: board not found: {item.board_id}")
                elif board.component_type != "board":
                    errors.append(f"{item.component_id}: {item.board_id} is not a board")
            if item.component_type == "dice" and not item.faces:
                errors.append(f"{item.component_id}: dice requires at least one face")
            if item.component_type == "deck":
                for entry in item.deck_cards:
                    card_id = str(entry.get("card_id") or "")
                    card = self.components.get(card_id)
                    if card is None:
                        errors.append(f"{item.component_id}: card definition not found: {card_id}")
                    elif card.component_type != "card":
                        errors.append(f"{item.component_id}: {card_id} is not a card")
        return errors

    def definition(self, component_id: str) -> ComponentDefinition:
        try:
            return self.components[component_id]
        except KeyError as exc:
            raise KeyError(f"Component definition not found: {component_id}") from exc

    def instantiate_all(self, state: Any) -> None:
        """Create a fresh physical set for one GameState.

        Existing entities are never replaced. This makes restoring old games
        safe and ensures a shuffled/drawn deck remains in that exact state.
        """
        # Ordinary objects first. Card prototypes referenced by a deck are not
        # independently spawned unless the designer explicitly asked for it.
        for definition in self.components.values():
            if not definition.spawn_on_start or definition.prototype_only or definition.component_type == "deck":
                continue
            for index in range(definition.quantity):
                entity_id = definition.component_id if definition.quantity == 1 else f"{definition.component_id}_{index + 1}"
                if entity_id not in state.entities:
                    state.entities[entity_id] = self.instantiate(definition.component_id, entity_id=entity_id, state=state)
        # Decks own concrete card instances and their mutable order.
        for definition in self.components.values():
            if definition.component_type != "deck" or not definition.spawn_on_start:
                continue
            for deck_index in range(definition.quantity):
                deck_id = definition.component_id if definition.quantity == 1 else f"{definition.component_id}_{deck_index + 1}"
                if deck_id in state.entities:
                    continue
                deck = self.instantiate(definition.component_id, entity_id=deck_id, state=state, include_deck_cards=True)
                state.entities[deck_id] = deck

    def instantiate(
        self,
        component_id: str,
        *,
        entity_id: str | None = None,
        state: Any | None = None,
        include_deck_cards: bool = False,
    ) -> EntityState:
        definition = self.definition(component_id)
        entity_id = entity_id or f"{component_id}_{uuid4().hex[:8]}"
        props = deepcopy(definition.properties)
        props.update({
            "definition_id": definition.component_id,
            "label": definition.label,
            "appearance": deepcopy(definition.appearance),
            "placement": deepcopy(definition.placement),
            "board_id": definition.board_id,
        })
        if definition.component_type == "dice":
            props["faces"] = deepcopy(definition.faces)
            props.setdefault("last_face_index", None)
            props.setdefault("last_result", None)
            props.setdefault("roll_history", [])
        if definition.component_type == "counter":
            props.setdefault("value", 0)
        if definition.component_type == "deck":
            props.setdefault("card_ids", [])
            props.setdefault("discard_ids", [])
            props.setdefault("drawn_ids", [])
            props.setdefault("original_order", [])
        resolved_owner = self._resolve_owner(definition.owner, state)
        props.setdefault("definition_private_to", list(definition.private_to))
        props.setdefault("definition_owner_id", resolved_owner)
        resolved_private = list(definition.private_to)
        visibility = str(props.get("visibility") or "").lower()
        if visibility == "owner" and resolved_owner is not None:
            resolved_private = [resolved_owner]
        elif visibility == "host" and state is not None and state.host_user_id is not None:
            resolved_private = [state.host_user_id]
        elif visibility == "public":
            resolved_private = []
        entity = EntityState(
            entity_id=entity_id,
            entity_type=definition.component_type,
            owner_id=resolved_owner,
            zone_id=definition.zone_id,
            properties=props,
            private_to=resolved_private,
            tags=list(definition.tags),
        )
        if definition.component_type == "deck" and include_deck_cards:
            if state is None:
                raise ValueError("Deck instantiation requires a GameState")
            card_ids: list[str] = []
            pending_cards: dict[str, EntityState] = {}
            for entry in definition.deck_cards:
                card_definition_id = str(entry.get("card_id") or "")
                quantity = max(1, int(entry.get("quantity") or 1))
                for _ in range(quantity):
                    suffix = len(card_ids) + 1
                    card_entity_id = f"{entity_id}__card_{suffix}_{uuid4().hex[:8]}"
                    if card_entity_id in state.entities or card_entity_id in pending_cards:
                        raise ValueError(f"Entity already exists: {card_entity_id}")
                    card = self.instantiate(card_definition_id, entity_id=card_entity_id, state=state)
                    card.zone_id = entity_id
                    card.properties["deck_id"] = entity_id
                    if card.owner_id is None:
                        card.owner_id = entity.owner_id
                    card.private_to = sorted(set(card.private_to) | set(entity.private_to))
                    pending_cards[card_entity_id] = card
                    card_ids.append(card_entity_id)
            state.entities.update(pending_cards)
            entity.properties["card_ids"] = list(card_ids)
            entity.properties["original_order"] = list(card_ids)
        return entity

    @staticmethod
    def _resolve_owner(owner: Any, state: Any | None) -> int | None:
        if owner in (None, "", "none"):
            return None
        if isinstance(owner, int):
            return owner
        if state is None:
            return None
        if owner == "host":
            return state.host_user_id
        if owner == "current_player":
            return state.current_player_id()
        return None
