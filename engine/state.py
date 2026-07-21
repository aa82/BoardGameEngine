from dataclasses import dataclass, field
from typing import Any

from engine.entities import EntityState


@dataclass
class MessageEvent:
    text: str
    target_user_id: int | None = None
    is_private: bool = False


@dataclass
class PresentationEvent:
    event_id: int
    type: str
    payload: dict[str, Any] = field(default_factory=dict)
    target_user_id: int | None = None


@dataclass
class PlayerState:
    user_id: int
    name: str
    vars: dict[str, Any] = field(default_factory=dict)
    private_vars: dict[str, Any] = field(default_factory=dict)


@dataclass
class GameState:
    game_id: str
    chat_id: int
    game_type: str
    host_user_id: int | None = None
    host_name: str | None = None

    players: dict[int, PlayerState] = field(default_factory=dict)
    vars: dict[str, Any] = field(default_factory=dict)
    private_vars: dict[str, Any] = field(default_factory=dict)
    entities: dict[str, EntityState] = field(default_factory=dict)

    phase_id: str = "lobby"
    turn_id: str | None = None

    started: bool = False
    ended: bool = False
    winner_ids: list[int] = field(default_factory=list)
    winner_text: str = ""

    turn_order: list[int] = field(default_factory=list)
    current_turn_index: int = 0

    logs: list[dict[str, Any]] = field(default_factory=list)
    outbox: list[MessageEvent] = field(default_factory=list)

    debug_enabled: bool = False
    debug_events: list[dict[str, Any]] = field(default_factory=list)
    debug_counter: int = 0

    presentation_events: list[PresentationEvent] = field(default_factory=list)
    presentation_event_counter: int = 0

    def add_presentation_event(
        self,
        event_type: str,
        payload: dict[str, Any] | None = None,
        target_user_id: int | None = None,
    ) -> PresentationEvent:
        self.presentation_event_counter += 1
        event = PresentationEvent(
            event_id=self.presentation_event_counter,
            type=event_type,
            payload=payload or {},
            target_user_id=target_user_id,
        )
        self.presentation_events.append(event)
        if len(self.presentation_events) > 250:
            self.presentation_events = self.presentation_events[-250:]
        return event

    def add_debug_event(self, stage: str, function: str, data: dict[str, Any] | None = None) -> None:
        if not self.debug_enabled:
            return

        self.debug_counter += 1
        event_data = data or {}
        from engine.debugging import describe_debug_event

        description, level = describe_debug_event(
            stage,
            function,
            event_data,
            phase_id=self.phase_id,
            turn_id=self.turn_id,
            current_player_id=self.current_player_id(),
        )
        self.debug_events.append(
            {
                "n": self.debug_counter,
                "stage": stage,
                "function": function,
                "description": description,
                "level": level,
                "phase_id": self.phase_id,
                "turn_id": self.turn_id,
                "current_player_id": self.current_player_id(),
                "data": event_data,
            }
        )

    def clear_debug_events(self) -> None:
        self.debug_events.clear()
        self.debug_counter = 0

    def current_player_id(self) -> int | None:
        if not self.turn_order:
            return None
        return self.turn_order[self.current_turn_index % len(self.turn_order)]

    def current_player(self) -> PlayerState | None:
        current_id = self.current_player_id()
        if current_id is None:
            return None
        return self.players.get(current_id)

    def add_log(self, event_type: str, data: dict[str, Any] | None = None) -> None:
        self.logs.append({"type": event_type, "data": data or {}})
