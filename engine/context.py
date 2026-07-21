import random
from dataclasses import dataclass, field
from typing import Any

from engine.state import GameState, PlayerState, MessageEvent


@dataclass
class ActionContext:
    state: GameState
    game_def: Any
    actor_user_id: int | None = None
    actor_name: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)

    def trace(self, stage: str, function: str, data: dict[str, Any] | None = None) -> None:
        payload = dict(data or {})
        if self.actor_user_id is not None:
            payload.setdefault("actor_user_id", self.actor_user_id)
        if self.actor_name is not None:
            payload.setdefault("actor_name", self.actor_name)
        self.state.add_debug_event(stage, function, payload)

    @property
    def player(self) -> PlayerState | None:
        if self.actor_user_id is None:
            return None
        return self.state.players.get(self.actor_user_id)

    @property
    def current_player(self) -> PlayerState | None:
        return self.state.current_player()

    def is_player_joined(self, user_id: int | None = None) -> bool:
        uid = self.actor_user_id if user_id is None else user_id
        return uid in self.state.players if uid is not None else False

    def add_player(self, user_id: int, name: str) -> PlayerState:
        self.trace("context", "ActionContext.add_player", {"user_id": user_id, "name": name})
        if user_id in self.state.players:
            self.trace("context", "ActionContext.add_player.already_joined", {"user_id": user_id})
            return self.state.players[user_id]
        player = PlayerState(user_id=user_id, name=name)
        self.game_def.setup_player(self, player)
        self.state.players[user_id] = player
        self.log("player_joined", {"user_id": user_id, "name": name})
        return player

    def set_phase(self, phase_id: str) -> None:
        old_phase = self.state.phase_id
        self.trace("context", "ActionContext.set_phase", {"from": old_phase, "to": phase_id})
        self.state.phase_id = phase_id
        phase = self.game_def.get_phase(phase_id)
        self.trace("phase", f"{phase.__class__.__name__}.on_enter.start", {"phase_id": phase_id})
        phase.on_enter(self)
        self.trace("phase", f"{phase.__class__.__name__}.on_enter.end", {"phase_id": phase_id})

    def set_turn(self, turn_id: str | None) -> None:
        old_turn = self.state.turn_id
        self.state.turn_id = turn_id
        if turn_id is not None and hasattr(self.game_def, "initialize_turn_variables"):
            self.game_def.initialize_turn_variables(self)
        self.trace("context", "ActionContext.set_turn", {"from": old_turn, "to": turn_id})

    def setup_turn_order(self, player_ids: list[int] | None = None) -> None:
        self.state.turn_order = player_ids or list(self.state.players.keys())
        self.state.current_turn_index = 0
        self.trace("context", "ActionContext.setup_turn_order", {"turn_order": list(self.state.turn_order)})

    def current_player_id(self) -> int | None:
        return self.state.current_player_id()

    def is_current_player(self, user_id: int | None = None) -> bool:
        uid = self.actor_user_id if user_id is None else user_id
        return uid is not None and self.current_player_id() == uid

    def next_turn(self) -> None:
        old_player_id = self.state.current_player_id()
        if self.state.turn_order:
            self.state.current_turn_index = (
                self.state.current_turn_index + 1
            ) % len(self.state.turn_order)
        if hasattr(self.game_def, "initialize_turn_variables"):
            self.game_def.initialize_turn_variables(self)
        self.trace(
            "context",
            "ActionContext.next_turn",
            {"from_player_id": old_player_id, "to_player_id": self.state.current_player_id()},
        )

    def end_game(self, winner_ids: list[int] | None = None, winner_text: str = "") -> None:
        self.trace("context", "ActionContext.end_game", {"winner_ids": winner_ids or [], "winner_text": winner_text})
        self.state.ended = True
        self.state.started = False
        self.state.winner_ids = winner_ids or []
        self.state.winner_text = winner_text
        try:
            self.game_def.get_phase("ended")
        except (KeyError, AttributeError):
            self.state.phase_id = "ended"
            self.state.turn_id = None
        else:
            self.set_phase("ended")
        self.log("game_ended", {"winner_ids": self.state.winner_ids, "winner_text": winner_text})

    def random_int(self, min_value: int, max_value: int) -> int:
        value = random.randint(min_value, max_value)
        self.trace("context", "ActionContext.random_int", {"min": min_value, "max": max_value, "value": value})
        return value

    def shuffle(self, items: list[Any]) -> None:
        before = list(items)
        random.shuffle(items)
        self.trace("context", "ActionContext.shuffle", {"before": before, "after": list(items)})

    def log(self, event_type: str, data: dict[str, Any] | None = None) -> None:
        self.trace("context", "ActionContext.log", {"event_type": event_type, "data": data or {}})
        self.state.add_log(event_type, data or {})

    def emit_presentation_event(
        self,
        event_type: str,
        payload: dict[str, Any] | None = None,
        target_user_id: int | None = None,
    ):
        self.trace(
            "context",
            "ActionContext.emit_presentation_event",
            {
                "event_type": event_type,
                "target_user_id": target_user_id,
                "payload": payload or {},
            },
        )
        return self.state.add_presentation_event(
            event_type,
            payload or {},
            target_user_id=target_user_id,
        )

    def send_public(self, text: str) -> None:
        self.trace("context", "ActionContext.send_public", {"text": text})
        self.state.outbox.append(MessageEvent(text=text, target_user_id=None, is_private=False))

    def send_private(self, user_id: int, text: str) -> None:
        self.trace("context", "ActionContext.send_private", {"target_user_id": user_id, "text": text})
        self.state.outbox.append(MessageEvent(text=text, target_user_id=user_id, is_private=True))
