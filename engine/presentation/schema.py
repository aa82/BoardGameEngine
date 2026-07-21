from __future__ import annotations

from dataclasses import asdict
from typing import Any

from engine.definitions import ActionControlView
from engine.state import GameState, MessageEvent


PLAYER_VIEW_SCHEMA_VERSION = "1.1"


def action_control_to_dict(control: ActionControlView) -> dict[str, Any]:
    data = asdict(control)
    data["style"] = "primary" if control.allowed else "muted"
    return data


def message_event_to_dict(message: MessageEvent) -> dict[str, Any]:
    return {
        "text": message.text,
        "is_private": message.is_private,
        "target_user_id": message.target_user_id,
        "kind": "private" if message.is_private else "public",
    }


def build_base_player_view(
    *,
    state: GameState,
    game_id: str,
    game_name: str,
    viewer_user_id: int,
    phase_title: str,
    phase_subtitle: str,
    theme: dict[str, Any],
    controls: list[ActionControlView],
    messages: list[MessageEvent],
    events: list[dict[str, Any]] | None,
    components: list[dict[str, Any]],
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    viewer = state.players.get(viewer_user_id)
    return {
        "schema_version": PLAYER_VIEW_SCHEMA_VERSION,
        "game": {
            "id": game_id,
            "name": game_name,
        },
        "viewer": {
            "user_id": viewer_user_id,
            "name": viewer.name if viewer else f"User {viewer_user_id}",
            "joined": viewer is not None,
            "is_host": viewer_user_id == state.host_user_id,
            "alive": bool(viewer and viewer.vars.get("alive", True)),
        },
        "phase": {
            "id": state.phase_id,
            "turn_id": state.turn_id,
            "title": phase_title,
            "subtitle": phase_subtitle,
            "started": state.started,
            "ended": state.ended,
        },
        "theme": theme,
        "components": components,
        "actions": [action_control_to_dict(control) for control in controls],
        "messages": [message_event_to_dict(message) for message in messages],
        "events": list(events or []),
        "meta": {
            "game_id": state.game_id,
            "chat_id": state.chat_id,
            "winner_ids": list(state.winner_ids),
            "winner_text": state.winner_text,
            **(meta or {}),
        },
    }
