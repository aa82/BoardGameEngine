from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from math import atan2, cos, pi, sin, sqrt
from typing import Any, Iterable

from games.catan.constants import (
    NUMBER_TOKENS,
    PORT_TYPES,
    TERRAIN_COUNTS,
    TERRAIN_TO_RESOURCE,
)

AXIAL_DIRECTIONS = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]


@dataclass(frozen=True)
class BoardTopology:
    hex_coords: dict[str, tuple[int, int]]
    hex_vertices: dict[str, list[str]]
    hex_edges: dict[str, list[str]]
    vertex_positions: dict[str, tuple[float, float]]
    edge_vertices: dict[str, tuple[str, str]]
    edge_positions: dict[str, tuple[float, float, float, float]]
    vertex_neighbors: dict[str, list[str]]
    vertex_edges: dict[str, list[str]]
    vertex_hexes: dict[str, list[str]]
    edge_hexes: dict[str, list[str]]
    hex_neighbors: dict[str, list[str]]
    boundary_edges: list[str]


def axial_coords_radius_two() -> list[tuple[int, int]]:
    coords: list[tuple[int, int]] = []
    for q in range(-2, 3):
        for r in range(-2, 3):
            s = -q - r
            if max(abs(q), abs(r), abs(s)) <= 2:
                coords.append((q, r))
    return sorted(coords, key=lambda item: (item[1], item[0]))


def _center(q: int, r: int) -> tuple[float, float]:
    # Flat-top axial coordinates.
    return 1.5 * q, sqrt(3) * (r + q / 2)


def _corner(cx: float, cy: float, index: int) -> tuple[float, float]:
    angle = pi / 180 * (60 * index)
    return cx + cos(angle), cy + sin(angle)


def _point_key(x: float, y: float) -> tuple[int, int]:
    return round(x * 100000), round(y * 100000)


def build_topology() -> BoardTopology:
    coords = axial_coords_radius_two()
    hex_ids = {coord: f"h{index:02d}" for index, coord in enumerate(coords)}
    raw_hex_vertices: dict[str, list[tuple[int, int]]] = {}
    point_values: dict[tuple[int, int], tuple[float, float]] = {}
    for coord in coords:
        hex_id = hex_ids[coord]
        cx, cy = _center(*coord)
        keys = []
        for index in range(6):
            x, y = _corner(cx, cy, index)
            key = _point_key(x, y)
            point_values.setdefault(key, (x, y))
            keys.append(key)
        raw_hex_vertices[hex_id] = keys

    sorted_points = sorted(point_values, key=lambda key: (point_values[key][1], point_values[key][0]))
    vertex_by_key = {key: f"v{index:02d}" for index, key in enumerate(sorted_points)}
    vertex_positions = {vertex_by_key[key]: point_values[key] for key in sorted_points}
    hex_vertices = {
        hex_id: [vertex_by_key[key] for key in keys]
        for hex_id, keys in raw_hex_vertices.items()
    }

    edge_key_set: set[tuple[str, str]] = set()
    for vertices in hex_vertices.values():
        for index, vertex_id in enumerate(vertices):
            edge_key_set.add(tuple(sorted((vertex_id, vertices[(index + 1) % 6]))))
    sorted_edges = sorted(edge_key_set)
    edge_by_key = {edge_key: f"e{index:02d}" for index, edge_key in enumerate(sorted_edges)}
    edge_vertices = {edge_by_key[key]: key for key in sorted_edges}

    hex_edges: dict[str, list[str]] = {}
    edge_hexes: dict[str, list[str]] = defaultdict(list)
    vertex_hexes: dict[str, list[str]] = defaultdict(list)
    for hex_id, vertices in hex_vertices.items():
        edges = []
        for index, vertex_id in enumerate(vertices):
            edge_id = edge_by_key[tuple(sorted((vertex_id, vertices[(index + 1) % 6])))]
            edges.append(edge_id)
            edge_hexes[edge_id].append(hex_id)
            vertex_hexes[vertex_id].append(hex_id)
        hex_edges[hex_id] = edges

    vertex_neighbors: dict[str, set[str]] = defaultdict(set)
    vertex_edges: dict[str, list[str]] = defaultdict(list)
    edge_positions: dict[str, tuple[float, float, float, float]] = {}
    for edge_id, (a, b) in edge_vertices.items():
        vertex_neighbors[a].add(b)
        vertex_neighbors[b].add(a)
        vertex_edges[a].append(edge_id)
        vertex_edges[b].append(edge_id)
        ax, ay = vertex_positions[a]
        bx, by = vertex_positions[b]
        mx, my = (ax + bx) / 2, (ay + by) / 2
        angle = atan2(by - ay, bx - ax) * 180 / pi
        length = sqrt((bx - ax) ** 2 + (by - ay) ** 2)
        edge_positions[edge_id] = (mx, my, angle, length)

    hex_neighbors: dict[str, list[str]] = {}
    for coord, hex_id in hex_ids.items():
        neighbors = []
        for dq, dr in AXIAL_DIRECTIONS:
            other = (coord[0] + dq, coord[1] + dr)
            if other in hex_ids:
                neighbors.append(hex_ids[other])
        hex_neighbors[hex_id] = neighbors

    boundary_edges = [edge_id for edge_id, hexes in edge_hexes.items() if len(hexes) == 1]
    boundary_edges.sort(key=lambda edge_id: atan2(edge_positions[edge_id][1], edge_positions[edge_id][0]))
    return BoardTopology(
        hex_coords={hex_id: coord for coord, hex_id in hex_ids.items()},
        hex_vertices=hex_vertices,
        hex_edges=hex_edges,
        vertex_positions=vertex_positions,
        edge_vertices=edge_vertices,
        edge_positions=edge_positions,
        vertex_neighbors={key: sorted(value) for key, value in vertex_neighbors.items()},
        vertex_edges={key: sorted(value) for key, value in vertex_edges.items()},
        vertex_hexes={key: sorted(value) for key, value in vertex_hexes.items()},
        edge_hexes={key: sorted(value) for key, value in edge_hexes.items()},
        hex_neighbors=hex_neighbors,
        boundary_edges=boundary_edges,
    )


TOPOLOGY = build_topology()


def lcg_next(state: int) -> tuple[int, int]:
    next_state = (1664525 * int(state) + 1013904223) & 0xFFFFFFFF
    return next_state, next_state


def randbelow(state: int, upper: int) -> tuple[int, int]:
    if upper <= 0:
        raise ValueError("upper must be positive")
    next_state, value = lcg_next(state)
    return next_state, value % upper


def shuffle_with_state(items: Iterable[Any], state: int) -> tuple[list[Any], int]:
    values = list(items)
    rng_state = int(state) & 0xFFFFFFFF
    for index in range(len(values) - 1, 0, -1):
        rng_state, selected = randbelow(rng_state, index + 1)
        values[index], values[selected] = values[selected], values[index]
    return values, rng_state


def _valid_number_assignment(hex_data: dict[str, dict[str, Any]]) -> bool:
    red_hexes = {hex_id for hex_id, data in hex_data.items() if data.get("number") in {6, 8}}
    return all(not (set(TOPOLOGY.hex_neighbors[hex_id]) & red_hexes) for hex_id in red_hexes)


def _ports() -> list[dict[str, Any]]:
    # Pick nine reasonably even boundary edges while keeping IDs deterministic.
    boundary = TOPOLOGY.boundary_edges
    selected_indices = [round(index * len(boundary) / 9) % len(boundary) for index in range(9)]
    selected_edges: list[str] = []
    for index in selected_indices:
        candidate = boundary[index]
        while candidate in selected_edges:
            index = (index + 1) % len(boundary)
            candidate = boundary[index]
        selected_edges.append(candidate)
    ports = []
    for index, (edge_id, port_type) in enumerate(zip(selected_edges, PORT_TYPES)):
        ports.append({
            "id": f"port_{index}",
            "edge_id": edge_id,
            "vertex_ids": list(TOPOLOGY.edge_vertices[edge_id]),
            "type": port_type,
            "ratio": 3 if port_type == "generic" else 2,
        })
    return ports


def generate_board(seed: int) -> dict[str, Any]:
    rng_state = int(seed) & 0xFFFFFFFF or 1
    terrains: list[str] = []
    for terrain, count in TERRAIN_COUNTS.items():
        terrains.extend([terrain] * count)
    terrains, rng_state = shuffle_with_state(terrains, rng_state)

    hex_ids = sorted(TOPOLOGY.hex_coords)
    terrain_by_hex = dict(zip(hex_ids, terrains))
    non_desert_ids = [hex_id for hex_id in hex_ids if terrain_by_hex[hex_id] != "desert"]
    numbers = list(NUMBER_TOKENS)
    assigned: dict[str, dict[str, Any]] = {}
    for attempt in range(20000):
        shuffled, rng_state = shuffle_with_state(numbers, rng_state)
        assigned = {
            hex_id: {
                "terrain": terrain_by_hex[hex_id],
                "resource": TERRAIN_TO_RESOURCE[terrain_by_hex[hex_id]],
                "number": None,
            }
            for hex_id in hex_ids
        }
        for hex_id, number in zip(non_desert_ids, shuffled):
            assigned[hex_id]["number"] = number
        if _valid_number_assignment(assigned):
            break
    else:
        raise RuntimeError("Could not generate a valid Catan number layout")

    desert_id = next(hex_id for hex_id, item in assigned.items() if item["terrain"] == "desert")
    return {
        "hexes": assigned,
        "ports": _ports(),
        "robber_hex_id": desert_id,
        "topology_version": 1,
        "rng_state": rng_state,
    }


def normalized_positions() -> dict[str, dict[str, float]]:
    xs = [point[0] for point in TOPOLOGY.vertex_positions.values()]
    ys = [point[1] for point in TOPOLOGY.vertex_positions.values()]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    pad_x, pad_y = 8.0, 7.0
    scale_x = (100 - 2 * pad_x) / (max_x - min_x)
    scale_y = (100 - 2 * pad_y) / (max_y - min_y)
    scale = min(scale_x, scale_y)

    def norm(x: float, y: float) -> tuple[float, float]:
        width = (max_x - min_x) * scale
        height = (max_y - min_y) * scale
        offset_x = (100 - width) / 2
        offset_y = (100 - height) / 2
        return offset_x + (x - min_x) * scale, offset_y + (y - min_y) * scale

    vertices = {vertex_id: dict(zip(("x", "y"), norm(*point))) for vertex_id, point in TOPOLOGY.vertex_positions.items()}
    hexes: dict[str, dict[str, float]] = {}
    for hex_id, (q, r) in TOPOLOGY.hex_coords.items():
        cx, cy = _center(q, r)
        x, y = norm(cx, cy)
        # The normalized corner distance determines the tile footprint.
        corner_x, corner_y = norm(cx + 1, cy)
        radius_x = abs(corner_x - x)
        _, top_y = norm(cx, cy - sqrt(3) / 2)
        radius_y = abs(top_y - y)
        hexes[hex_id] = {"x": x, "y": y, "width": radius_x * 2, "height": radius_y * 2}
    edges: dict[str, dict[str, float]] = {}
    for edge_id, (a, b) in TOPOLOGY.edge_vertices.items():
        ax, ay = vertices[a]["x"], vertices[a]["y"]
        bx, by = vertices[b]["x"], vertices[b]["y"]
        mx, my = (ax + bx) / 2, (ay + by) / 2
        angle = atan2(by - ay, bx - ax) * 180 / pi
        length = sqrt((bx - ax) ** 2 + (by - ay) ** 2)
        edges[edge_id] = {"x": mx, "y": my, "length": length, "rotation": angle}
    return {"vertices": vertices, "hexes": hexes, "edges": edges}


NORMALIZED = normalized_positions()
