from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class EntityState:
    """Generic authoritative board-game entity.

    Concrete concepts such as boards, zones, pieces, cards, decks and tokens
    share this persisted shape. ``entity_type`` identifies the concrete kind;
    game-specific data lives in ``properties``.
    """

    entity_id: str
    entity_type: str
    owner_id: int | None = None
    zone_id: str | None = None
    properties: dict[str, Any] = field(default_factory=dict)
    private_to: list[int] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)

    def visible_to(self, user_id: int | None) -> bool:
        return not self.private_to or (user_id is not None and user_id in self.private_to)

    def to_public_dict(self, user_id: int | None = None) -> dict[str, Any] | None:
        if not self.visible_to(user_id):
            return None
        return {
            "id": self.entity_id,
            "type": self.entity_type,
            "owner_id": self.owner_id,
            "zone_id": self.zone_id,
            "properties": dict(self.properties),
            "tags": list(self.tags),
        }
