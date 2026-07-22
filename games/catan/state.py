from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any

from games.catan.constants import PIECE_LIMITS, RESOURCES, STATE_SCHEMA_VERSION, GAME_DEFINITION_VERSION


def empty_resources() -> dict[str, int]:
    return {resource: 0 for resource in RESOURCES}


def player_public_defaults() -> dict[str, Any]:
    return {
        "color_id": "",
        "color_label": "",
        "color_hex": "#cccccc",
        "roads_left": PIECE_LIMITS["roads"],
        "settlements_left": PIECE_LIMITS["settlements"],
        "cities_left": PIECE_LIMITS["cities"],
        "played_knights": 0,
        "has_longest_road": False,
        "has_largest_army": False,
        "longest_road_length": 0,
        "visible_victory_points": 0,
        "resource_card_count": 0,
        "development_card_count": 0,
        "has_played_dev_this_turn": False,
    }


def player_private_defaults() -> dict[str, Any]:
    return {
        "resources": empty_resources(),
        "development_cards": [],
        "new_development_cards": [],
        "last_stolen_resource": None,
        "discard_required": 0,
    }


def game_defaults() -> dict[str, Any]:
    return {
        "state_schema_version": STATE_SCHEMA_VERSION,
        "game_definition_version": GAME_DEFINITION_VERSION,
        "board_seed": 0,
        "rng_state": 1,
        "board": {},
        "normal_turn_order": [],
        "setup_order": [],
        "setup_index": 0,
        "setup_step": "settlement",
        "setup_anchor_vertex_id": None,
        "turn_number": 0,
        "turn_stage": "lobby",
        "last_dice": [0, 0],
        "last_roll_total": 0,
        "last_event_text": "برای شروع، بازیکنان وارد شوند و میزبان بازی را آغاز کند.",
        "robber_hex_id": None,
        "robber_previous_hex_id": None,
        "pending_steal_candidates": [],
        "pending_free_roads": 0,
        "pending_year_of_plenty": 0,
        "pending_trade": None,
        "trade_counter": 0,
        "bank_resources": empty_resources(),
        "development_deck": [],
        "development_discard": [],
        "longest_road_holder_id": None,
        "largest_army_holder_id": None,
        "winner_revealed_points": {},
        "action_revision": 0,
        "debug_force_dice": None,
    }


@dataclass(frozen=True)
class CatanSnapshot:
    state_schema_version: int
    game_definition_version: str
    board_seed: int
    turn_stage: str
    turn_number: int

    @classmethod
    def from_state(cls, state) -> "CatanSnapshot":
        return cls(
            state_schema_version=int(state.vars.get("state_schema_version", 0)),
            game_definition_version=str(state.vars.get("game_definition_version", "")),
            board_seed=int(state.vars.get("board_seed", 0)),
            turn_stage=str(state.vars.get("turn_stage", "")),
            turn_number=int(state.vars.get("turn_number", 0)),
        )


def normalize_player(player) -> bool:
    changed = False
    for key, value in player_public_defaults().items():
        if key not in player.vars:
            player.vars[key] = deepcopy(value)
            changed = True
    for key, value in player_private_defaults().items():
        if key not in player.private_vars:
            player.private_vars[key] = deepcopy(value)
            changed = True
    resources = player.private_vars.get("resources") or {}
    normalized = {resource: max(0, int(resources.get(resource, 0))) for resource in RESOURCES}
    if normalized != resources:
        player.private_vars["resources"] = normalized
        changed = True
    player.vars["resource_card_count"] = sum(normalized.values())
    player.vars["development_card_count"] = len(player.private_vars.get("development_cards") or [])
    return changed
