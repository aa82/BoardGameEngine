from __future__ import annotations

from copy import deepcopy
from typing import Any

from engine.entities import EntityState
from games.catan.board import NORMALIZED, TOPOLOGY
from games.catan.constants import (
    BANK_RESOURCE_COUNT,
    DEV_CARD_COUNTS,
    DEV_CARD_LABELS,
    PLAYER_COLORS,
    PORT_LABELS,
    RESOURCE_ICONS,
    RESOURCE_LABELS,
    TERRAIN_COLORS,
    TERRAIN_LABELS,
)

BOARD_ID = "catan_board"
ROBBER_ID = "catan_robber"
DICE_IDS = ("catan_die_1", "catan_die_2")


def _entity(entity_id: str, entity_type: str, **kwargs) -> EntityState:
    return EntityState(entity_id=entity_id, entity_type=entity_type, **kwargs)


def ensure_board_entities(state) -> None:
    board_data = state.vars.get("board") or {}
    hex_data = board_data.get("hexes") or {}
    if BOARD_ID not in state.entities:
        state.entities[BOARD_ID] = _entity(
            BOARD_ID,
            "board",
            properties={
                "label": "جزیره کاتان",
                "appearance": {
                    "background": "radial-gradient(circle at 50% 45%, #6bb4cc 0%, #2f7898 62%, #17495f 100%)",
                    "aspect_ratio": 1.16,
                },
                "placement": {},
                "renderable": True,
            },
            tags=["catan", "hex_board"],
        )

    for hex_id, data in hex_data.items():
        pos = NORMALIZED["hexes"][hex_id]
        terrain = data["terrain"]
        number = data.get("number")
        state.entities[hex_id] = _entity(
            hex_id,
            "tile",
            zone_id=BOARD_ID,
            properties={
                "label": TERRAIN_LABELS[terrain],
                "terrain": terrain,
                "resource": data.get("resource"),
                "number": number,
                "board_id": BOARD_ID,
                "renderable": True,
                "placement": {
                    "x": pos["x"] - pos["width"] / 2,
                    "y": pos["y"] - pos["height"] / 2,
                    "width": pos["width"],
                    "height": pos["height"],
                    "z_index": 2,
                },
                "appearance": {
                    "shape": "hex",
                    "background": TERRAIN_COLORS[terrain],
                    "image_url": f"/game-assets/catan/{terrain}.svg",
                    "color": "#172033",
                    "border_color": "rgba(255,255,255,.48)",
                    "icon": {
                        "forest": "🌲", "hills": "🧱", "pasture": "🐑",
                        "fields": "🌾", "mountains": "⛰️", "desert": "🏜️",
                    }[terrain],
                },
            },
            tags=["catan_hex", terrain],
        )

    for vertex_id, point in NORMALIZED["vertices"].items():
        state.entities[vertex_id] = _entity(
            vertex_id,
            "marker",
            zone_id=BOARD_ID,
            properties={
                "label": vertex_id,
                "board_id": BOARD_ID,
                "renderable": True,
                "placement": {"x": point["x"] - 1.2, "y": point["y"] - 1.2, "width": 2.4, "height": 2.4, "z_index": 12},
                "appearance": {"shape": "circle", "background": "rgba(255,255,255,.20)", "border_color": "rgba(255,255,255,.35)", "opacity": .8},
            },
            tags=["catan_vertex"],
        )

    for edge_id, point in NORMALIZED["edges"].items():
        state.entities[edge_id] = _entity(
            edge_id,
            "marker",
            zone_id=BOARD_ID,
            properties={
                "label": edge_id,
                "board_id": BOARD_ID,
                "renderable": True,
                "placement": {
                    "x": point["x"] - point["length"] / 2,
                    "y": point["y"] - .45,
                    "width": point["length"],
                    "height": .9,
                    "rotation": point["rotation"],
                    "z_index": 10,
                },
                "appearance": {"shape": "road_slot", "background": "rgba(255,255,255,.14)", "border_color": "rgba(255,255,255,.18)"},
            },
            tags=["catan_edge"],
        )

    for port in board_data.get("ports") or []:
        edge_pos = NORMALIZED["edges"][port["edge_id"]]
        px, py = edge_pos["x"], edge_pos["y"]
        # Move the port slightly away from board center.
        dx, dy = px - 50, py - 50
        length = max(1.0, (dx * dx + dy * dy) ** .5)
        px += dx / length * 5.2
        py += dy / length * 5.2
        state.entities[port["id"]] = _entity(
            port["id"],
            "token",
            zone_id=BOARD_ID,
            properties={
                "label": PORT_LABELS[port["type"]],
                "port_type": port["type"],
                "ratio": port["ratio"],
                "vertex_ids": list(port["vertex_ids"]),
                "board_id": BOARD_ID,
                "renderable": True,
                "placement": {"x": px - 2.8, "y": py - 2.0, "width": 5.6, "height": 4.0, "z_index": 5},
                "appearance": {"icon": "⚓", "background": "rgba(245,231,190,.92)", "color": "#503a20", "border_color": "#8b6e42"},
            },
            tags=["catan_port"],
        )

    robber_hex = str(state.vars.get("robber_hex_id") or board_data.get("robber_hex_id") or "")
    if robber_hex:
        pos = NORMALIZED["hexes"][robber_hex]
        state.entities[ROBBER_ID] = _entity(
            ROBBER_ID,
            "piece",
            zone_id=BOARD_ID,
            properties={
                "label": "راهزن",
                "hex_id": robber_hex,
                "board_id": BOARD_ID,
                "renderable": True,
                "placement": {"x": pos["x"] - 1.9, "y": pos["y"] - 2.8, "width": 3.8, "height": 5.6, "z_index": 30},
                "appearance": {"icon": "♟", "background": "#20242b", "color": "#fff", "border_color": "#050607"},
            },
            tags=["catan_robber"],
        )

    for index, die_id in enumerate(DICE_IDS):
        state.entities[die_id] = _entity(
            die_id,
            "dice",
            properties={
                "label": f"تاس {index + 1}",
                "faces": [{"value": value, "label": str(value)} for value in range(1, 7)],
                "last_face_index": None,
                "last_result": None,
                "renderable": True,
                "appearance": {"background": "#f5f1e7", "color": "#111"},
            },
            tags=["catan_dice"],
        )


def setup_card_entities(state) -> None:
    # Authoritative physical cards exist in state but stay private/non-rendered.
    for resource in RESOURCE_LABELS:
        for index in range(BANK_RESOURCE_COUNT):
            card_id = f"resource_{resource}_{index + 1:02d}"
            if card_id not in state.entities:
                state.entities[card_id] = _entity(
                    card_id,
                    "card",
                    owner_id=None,
                    properties={
                        "label": RESOURCE_LABELS[resource],
                        "resource": resource,
                        "face_up": False,
                        "renderable": False,
                        "appearance": {"icon": RESOURCE_ICONS[resource]},
                    },
                    tags=["catan_resource", resource],
                )
    serial = 0
    for card_type, count in DEV_CARD_COUNTS.items():
        for _ in range(count):
            serial += 1
            card_id = f"development_{serial:02d}"
            if card_id not in state.entities:
                state.entities[card_id] = _entity(
                    card_id,
                    "card",
                    owner_id=None,
                    properties={
                        "label": DEV_CARD_LABELS[card_type],
                        "development_type": card_type,
                        "face_up": False,
                        "renderable": False,
                    },
                    tags=["catan_development", card_type],
                )


def assign_player_piece_stock(state, user_id: int, color_hex: str) -> None:
    definitions = (("road", 15), ("settlement", 5), ("city", 4))
    for piece_type, count in definitions:
        for index in range(1, count + 1):
            entity_id = f"stock_{user_id}_{piece_type}_{index:02d}"
            if entity_id in state.entities:
                continue
            state.entities[entity_id] = _entity(
                entity_id,
                "piece",
                owner_id=user_id,
                properties={
                    "label": piece_type,
                    "piece_type": piece_type,
                    "in_stock": True,
                    "renderable": False,
                    "appearance": {"background": color_hex, "color": color_hex},
                },
                tags=["catan_piece", piece_type],
            )


def _take_stock_piece(state, user_id: int, piece_type: str) -> EntityState:
    for entity in state.entities.values():
        if entity.owner_id == user_id and entity.properties.get("piece_type") == piece_type and entity.properties.get("in_stock"):
            entity.properties["in_stock"] = False
            return entity
    raise ValueError(f"قطعه {piece_type} باقی نمانده است.")


def place_road_entity(state, user_id: int, edge_id: str, color_hex: str) -> str:
    stock = _take_stock_piece(state, user_id, "road")
    pos = NORMALIZED["edges"][edge_id]
    stock.zone_id = BOARD_ID
    stock.properties.update({
        "label": "جاده",
        "edge_id": edge_id,
        "board_id": BOARD_ID,
        "renderable": True,
        "placement": {
            "x": pos["x"] - pos["length"] / 2,
            "y": pos["y"] - .9,
            "width": pos["length"],
            "height": 1.8,
            "rotation": pos["rotation"],
            "z_index": 18,
        },
        "appearance": {"shape": "road", "background": color_hex, "border_color": "rgba(0,0,0,.58)"},
    })
    stock.tags = ["catan_piece", "road", edge_id]
    return stock.entity_id


def place_building_entity(state, user_id: int, vertex_id: str, piece_type: str, color_hex: str) -> str:
    stock = _take_stock_piece(state, user_id, piece_type)
    pos = NORMALIZED["vertices"][vertex_id]
    stock.zone_id = BOARD_ID
    stock.properties.update({
        "label": "شهر" if piece_type == "city" else "آبادی",
        "vertex_id": vertex_id,
        "board_id": BOARD_ID,
        "renderable": True,
        "placement": {
            "x": pos["x"] - (2.0 if piece_type == "city" else 1.55),
            "y": pos["y"] - (2.0 if piece_type == "city" else 1.55),
            "width": 4.0 if piece_type == "city" else 3.1,
            "height": 4.0 if piece_type == "city" else 3.1,
            "z_index": 25,
        },
        "appearance": {"shape": piece_type, "background": color_hex, "border_color": "rgba(0,0,0,.7)"},
    })
    stock.tags = ["catan_piece", piece_type, vertex_id]
    return stock.entity_id


def return_building_to_stock(state, entity_id: str) -> None:
    entity = state.entities[entity_id]
    entity.zone_id = None
    entity.properties.update({"in_stock": True, "renderable": False, "board_id": None, "vertex_id": None})


def move_robber_entity(state, hex_id: str) -> None:
    robber = state.entities[ROBBER_ID]
    pos = NORMALIZED["hexes"][hex_id]
    robber.properties["hex_id"] = hex_id
    robber.properties["placement"] = {"x": pos["x"] - 1.9, "y": pos["y"] - 2.8, "width": 3.8, "height": 5.6, "z_index": 30}


def sync_card_ownership(state) -> None:
    # Make entity ownership match private resource/development lists. Hidden
    # cards never leak through PlayerView; this is for physical state integrity.
    resource_cards = {
        resource: sorted([
            entity for entity in state.entities.values()
            if entity.entity_type == "card" and entity.properties.get("resource") == resource
        ], key=lambda item: item.entity_id)
        for resource in RESOURCE_LABELS
    }
    for cards in resource_cards.values():
        for card in cards:
            card.owner_id = None
            card.private_to = []
    for user_id, player in state.players.items():
        for resource, amount in (player.private_vars.get("resources") or {}).items():
            available = [card for card in resource_cards[resource] if card.owner_id is None]
            for card in available[: int(amount)]:
                card.owner_id = user_id
                card.private_to = [user_id]

    dev_entities = {
        entity.entity_id: entity for entity in state.entities.values()
        if entity.entity_type == "card" and entity.properties.get("development_type")
    }
    for entity in dev_entities.values():
        entity.owner_id = None
        entity.private_to = []
    for user_id, player in state.players.items():
        for card_id in player.private_vars.get("development_cards") or []:
            if card_id in dev_entities:
                dev_entities[card_id].owner_id = user_id
                dev_entities[card_id].private_to = [user_id]
