from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable

from games.catan.board import TOPOLOGY, randbelow
from games.catan.components import move_robber_entity, place_building_entity, place_road_entity, return_building_to_stock, sync_card_ownership
from games.catan.constants import BUILD_COSTS, RESOURCES, RESOURCE_LABELS, VICTORY_TARGET


def resources(player) -> dict[str, int]:
    values = player.private_vars.setdefault("resources", {resource: 0 for resource in RESOURCES})
    for resource in RESOURCES:
        values[resource] = max(0, int(values.get(resource, 0)))
    return values


def bank(state) -> dict[str, int]:
    values = state.vars.setdefault("bank_resources", {resource: 0 for resource in RESOURCES})
    for resource in RESOURCES:
        values[resource] = max(0, int(values.get(resource, 0)))
    return values


def update_public_counts(state) -> None:
    for player in state.players.values():
        player.vars["resource_card_count"] = sum(resources(player).values())
        player.vars["development_card_count"] = len(player.private_vars.get("development_cards") or [])
    sync_card_ownership(state)


def can_afford(player, cost: dict[str, int]) -> bool:
    hand = resources(player)
    return all(hand.get(resource, 0) >= amount for resource, amount in cost.items())


def pay_cost(state, player, cost: dict[str, int]) -> None:
    if not can_afford(player, cost):
        missing = [RESOURCE_LABELS[r] for r, amount in cost.items() if resources(player).get(r, 0) < amount]
        raise ValueError(f"منابع کافی نداری: {', '.join(missing)}")
    hand, supply = resources(player), bank(state)
    for resource, amount in cost.items():
        hand[resource] -= amount
        supply[resource] += amount
    update_public_counts(state)


def transfer_bank_to_player(state, player, resource: str, amount: int) -> None:
    amount = int(amount)
    if resource not in RESOURCES or amount < 0:
        raise ValueError("منبع نامعتبر است.")
    supply = bank(state)
    if supply[resource] < amount:
        raise ValueError(f"بانک {RESOURCE_LABELS[resource]} کافی ندارد.")
    supply[resource] -= amount
    resources(player)[resource] += amount
    update_public_counts(state)


def transfer_player_to_bank(state, player, resource: str, amount: int) -> None:
    amount = int(amount)
    if resources(player).get(resource, 0) < amount:
        raise ValueError(f"{RESOURCE_LABELS.get(resource, resource)} کافی نداری.")
    resources(player)[resource] -= amount
    bank(state)[resource] += amount
    update_public_counts(state)


def transfer_between_players(state, source, target, offered: dict[str, int]) -> None:
    if any(resources(source).get(resource, 0) < int(amount) for resource, amount in offered.items()):
        raise ValueError("موجودی پیشنهاددهنده تغییر کرده و معامله دیگر معتبر نیست.")
    for resource, amount in offered.items():
        amount = int(amount)
        resources(source)[resource] -= amount
        resources(target)[resource] += amount
    update_public_counts(state)


def building_at(state, vertex_id: str) -> dict[str, Any] | None:
    return (state.vars.get("buildings") or {}).get(vertex_id)


def road_at(state, edge_id: str) -> dict[str, Any] | None:
    return (state.vars.get("roads") or {}).get(edge_id)


def vertex_blocked_for_player(state, vertex_id: str, user_id: int) -> bool:
    building = building_at(state, vertex_id)
    return bool(building and int(building["owner_id"]) != int(user_id))


def valid_settlement_vertices(state, user_id: int, *, setup: bool = False) -> list[str]:
    buildings = state.vars.setdefault("buildings", {})
    roads = state.vars.setdefault("roads", {})
    valid: list[str] = []
    for vertex_id in TOPOLOGY.vertex_positions:
        if vertex_id in buildings:
            continue
        if any(neighbor in buildings for neighbor in TOPOLOGY.vertex_neighbors[vertex_id]):
            continue
        if not setup:
            connected = any(
                edge_id in roads and int(roads[edge_id]["owner_id"]) == int(user_id)
                for edge_id in TOPOLOGY.vertex_edges[vertex_id]
            )
            if not connected:
                continue
        valid.append(vertex_id)
    return sorted(valid)


def valid_road_edges(state, user_id: int, *, setup_anchor: str | None = None) -> list[str]:
    roads = state.vars.setdefault("roads", {})
    valid: list[str] = []
    for edge_id, (a, b) in TOPOLOGY.edge_vertices.items():
        if edge_id in roads:
            continue
        if setup_anchor is not None:
            if setup_anchor in (a, b):
                valid.append(edge_id)
            continue
        connected = False
        for vertex_id in (a, b):
            building = building_at(state, vertex_id)
            if building and int(building["owner_id"]) == int(user_id):
                connected = True
                break
            if building and int(building["owner_id"]) != int(user_id):
                continue
            for neighbor_edge in TOPOLOGY.vertex_edges[vertex_id]:
                road = roads.get(neighbor_edge)
                if road and int(road["owner_id"]) == int(user_id):
                    connected = True
                    break
            if connected:
                break
        if connected:
            valid.append(edge_id)
    return sorted(valid)


def build_settlement(state, user_id: int, vertex_id: str, *, free: bool = False, setup: bool = False) -> None:
    player = state.players[user_id]
    if vertex_id not in valid_settlement_vertices(state, user_id, setup=setup):
        raise ValueError("این رأس برای ساخت آبادی معتبر نیست.")
    if int(player.vars.get("settlements_left", 0)) <= 0:
        raise ValueError("آبادی باقی نمانده است.")
    if not free:
        pay_cost(state, player, BUILD_COSTS["settlement"])
    entity_id = place_building_entity(state, user_id, vertex_id, "settlement", player.vars["color_hex"])
    state.vars.setdefault("buildings", {})[vertex_id] = {"owner_id": user_id, "type": "settlement", "entity_id": entity_id}
    player.vars["settlements_left"] -= 1
    recompute_awards_and_victory(state, active_user_id=user_id)


def build_city(state, user_id: int, vertex_id: str) -> None:
    player = state.players[user_id]
    existing = building_at(state, vertex_id)
    if not existing or int(existing["owner_id"]) != int(user_id) or existing["type"] != "settlement":
        raise ValueError("فقط آبادی خودت را می‌توانی به شهر ارتقا بدهی.")
    if int(player.vars.get("cities_left", 0)) <= 0:
        raise ValueError("شهر باقی نمانده است.")
    pay_cost(state, player, BUILD_COSTS["city"])
    return_building_to_stock(state, existing["entity_id"])
    player.vars["settlements_left"] += 1
    entity_id = place_building_entity(state, user_id, vertex_id, "city", player.vars["color_hex"])
    state.vars["buildings"][vertex_id] = {"owner_id": user_id, "type": "city", "entity_id": entity_id}
    player.vars["cities_left"] -= 1
    recompute_awards_and_victory(state, active_user_id=user_id)


def build_road(state, user_id: int, edge_id: str, *, free: bool = False, setup_anchor: str | None = None) -> None:
    player = state.players[user_id]
    if edge_id not in valid_road_edges(state, user_id, setup_anchor=setup_anchor):
        raise ValueError("این یال برای ساخت جاده معتبر نیست.")
    if int(player.vars.get("roads_left", 0)) <= 0:
        raise ValueError("جاده باقی نمانده است.")
    if not free:
        pay_cost(state, player, BUILD_COSTS["road"])
    entity_id = place_road_entity(state, user_id, edge_id, player.vars["color_hex"])
    state.vars.setdefault("roads", {})[edge_id] = {"owner_id": user_id, "entity_id": entity_id}
    player.vars["roads_left"] -= 1
    recompute_awards_and_victory(state, active_user_id=user_id)


def grant_second_settlement_resources(state, user_id: int, vertex_id: str) -> dict[str, int]:
    player = state.players[user_id]
    board_hexes = state.vars["board"]["hexes"]
    granted: dict[str, int] = defaultdict(int)
    for hex_id in TOPOLOGY.vertex_hexes[vertex_id]:
        resource = board_hexes[hex_id].get("resource")
        if resource and bank(state)[resource] > 0:
            bank(state)[resource] -= 1
            resources(player)[resource] += 1
            granted[resource] += 1
    update_public_counts(state)
    return dict(granted)


def production_demands(state, number: int) -> dict[str, dict[int, int]]:
    demands: dict[str, dict[int, int]] = {resource: defaultdict(int) for resource in RESOURCES}
    board_hexes = state.vars["board"]["hexes"]
    robber = state.vars.get("robber_hex_id")
    for hex_id, data in board_hexes.items():
        if data.get("number") != number or hex_id == robber:
            continue
        resource = data.get("resource")
        if not resource:
            continue
        for vertex_id in TOPOLOGY.hex_vertices[hex_id]:
            building = building_at(state, vertex_id)
            if not building:
                continue
            amount = 2 if building["type"] == "city" else 1
            demands[resource][int(building["owner_id"])] += amount
    return {resource: dict(values) for resource, values in demands.items()}


def distribute_production(state, number: int) -> dict[int, dict[str, int]]:
    demands = production_demands(state, number)
    distributed: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    supply = bank(state)
    for resource, player_demands in demands.items():
        total = sum(player_demands.values())
        # Official shortage rule: if the bank cannot satisfy every entitlement
        # for one resource, nobody receives that resource.
        if total <= 0 or supply[resource] < total:
            continue
        supply[resource] -= total
        for user_id, amount in player_demands.items():
            resources(state.players[user_id])[resource] += amount
            distributed[user_id][resource] += amount
    update_public_counts(state)
    return {user_id: dict(values) for user_id, values in distributed.items()}


def required_discard_count(player) -> int:
    count = sum(resources(player).values())
    return count // 2 if count > 7 else 0


def apply_discard(state, player, selection: dict[str, int]) -> None:
    required = int(player.private_vars.get("discard_required", 0))
    normalized = {resource: max(0, int(selection.get(resource, 0))) for resource in RESOURCES}
    if sum(normalized.values()) != required:
        raise ValueError(f"باید دقیقاً {required} کارت دور بریزی.")
    if any(resources(player)[resource] < amount for resource, amount in normalized.items()):
        raise ValueError("تعداد کارت انتخابی از موجودی تو بیشتر است.")
    for resource, amount in normalized.items():
        resources(player)[resource] -= amount
        bank(state)[resource] += amount
    player.private_vars["discard_required"] = 0
    update_public_counts(state)


def robber_victims(state, active_user_id: int, hex_id: str) -> list[int]:
    candidates: set[int] = set()
    for vertex_id in TOPOLOGY.hex_vertices[hex_id]:
        building = building_at(state, vertex_id)
        if not building:
            continue
        owner_id = int(building["owner_id"])
        if owner_id != active_user_id and sum(resources(state.players[owner_id]).values()) > 0:
            candidates.add(owner_id)
    return sorted(candidates)


def move_robber(state, active_user_id: int, hex_id: str) -> list[int]:
    if hex_id not in state.vars["board"]["hexes"]:
        raise ValueError("Hex نامعتبر است.")
    if hex_id == state.vars.get("robber_hex_id"):
        raise ValueError("راهزن باید به Hex دیگری منتقل شود.")
    state.vars["robber_previous_hex_id"] = state.vars.get("robber_hex_id")
    state.vars["robber_hex_id"] = hex_id
    move_robber_entity(state, hex_id)
    candidates = robber_victims(state, active_user_id, hex_id)
    state.vars["pending_steal_candidates"] = candidates
    return candidates


def steal_random_resource(state, thief_id: int, victim_id: int) -> str:
    candidates = list(state.vars.get("pending_steal_candidates") or [])
    if victim_id not in candidates:
        raise ValueError("این بازیکن قربانی معتبر نیست.")
    victim_hand = resources(state.players[victim_id])
    pool = [resource for resource, amount in victim_hand.items() for _ in range(amount)]
    if not pool:
        raise ValueError("قربانی کارت منبعی ندارد.")
    rng_state, index = randbelow(int(state.vars.get("rng_state", 1)), len(pool))
    state.vars["rng_state"] = rng_state
    resource = pool[index]
    victim_hand[resource] -= 1
    resources(state.players[thief_id])[resource] += 1
    state.players[thief_id].private_vars["last_stolen_resource"] = resource
    state.players[victim_id].private_vars["last_stolen_resource"] = resource
    state.vars["pending_steal_candidates"] = []
    update_public_counts(state)
    return resource


def player_ports(state, user_id: int) -> set[str]:
    owned_vertices = {
        vertex_id for vertex_id, building in (state.vars.get("buildings") or {}).items()
        if int(building["owner_id"]) == int(user_id)
    }
    result: set[str] = set()
    for port in state.vars["board"].get("ports") or []:
        if owned_vertices.intersection(port["vertex_ids"]):
            result.add(port["type"])
    return result


def best_bank_trade_ratio(state, user_id: int, resource: str) -> int:
    ports = player_ports(state, user_id)
    if resource in ports:
        return 2
    if "generic" in ports:
        return 3
    return 4


def bank_trade(state, user_id: int, give_resource: str, receive_resource: str) -> int:
    if give_resource == receive_resource or give_resource not in RESOURCES or receive_resource not in RESOURCES:
        raise ValueError("منابع معامله نامعتبرند.")
    ratio = best_bank_trade_ratio(state, user_id, give_resource)
    player = state.players[user_id]
    if resources(player)[give_resource] < ratio:
        raise ValueError(f"برای این معامله به {ratio} کارت {RESOURCE_LABELS[give_resource]} نیاز داری.")
    if bank(state)[receive_resource] < 1:
        raise ValueError("منبع درخواستی در بانک موجود نیست.")
    resources(player)[give_resource] -= ratio
    bank(state)[give_resource] += ratio
    bank(state)[receive_resource] -= 1
    resources(player)[receive_resource] += 1
    update_public_counts(state)
    return ratio


def _blocked_vertices(state, user_id: int) -> set[str]:
    return {
        vertex_id for vertex_id, building in (state.vars.get("buildings") or {}).items()
        if int(building["owner_id"]) != int(user_id)
    }


def longest_road_length(state, user_id: int) -> int:
    player_edges = {
        edge_id for edge_id, road in (state.vars.get("roads") or {}).items()
        if int(road["owner_id"]) == int(user_id)
    }
    if not player_edges:
        return 0
    blocked = _blocked_vertices(state, user_id)

    def walk(vertex_id: str, used: frozenset[str]) -> int:
        if used and vertex_id in blocked:
            return 0
        best = 0
        for edge_id in TOPOLOGY.vertex_edges[vertex_id]:
            if edge_id not in player_edges or edge_id in used:
                continue
            a, b = TOPOLOGY.edge_vertices[edge_id]
            other = b if a == vertex_id else a
            best = max(best, 1 + walk(other, used | {edge_id}))
        return best

    vertices = {vertex for edge_id in player_edges for vertex in TOPOLOGY.edge_vertices[edge_id]}
    return max(walk(vertex_id, frozenset()) for vertex_id in vertices)


def _update_title_holder(state, *, metric: str, minimum: int, holder_key: str, flag_key: str) -> int | None:
    current = state.vars.get(holder_key)
    scores = {user_id: int(getattr(player, "vars").get(metric, 0)) for user_id, player in state.players.items()}
    best = max(scores.values(), default=0)
    contenders = [user_id for user_id, value in scores.items() if value == best and value >= minimum]
    if current in contenders:
        holder = int(current)
    elif len(contenders) == 1:
        holder = contenders[0]
    else:
        holder = None
    state.vars[holder_key] = holder
    for user_id, player in state.players.items():
        player.vars[flag_key] = user_id == holder
    return holder


def visible_points(state, user_id: int) -> int:
    player = state.players[user_id]
    buildings = state.vars.get("buildings") or {}
    points = sum(
        2 if building["type"] == "city" else 1
        for building in buildings.values() if int(building["owner_id"]) == int(user_id)
    )
    points += 2 if player.vars.get("has_longest_road") else 0
    points += 2 if player.vars.get("has_largest_army") else 0
    return points


def hidden_victory_points(player) -> int:
    cards = player.private_vars.get("development_cards") or []
    return sum(1 for card_id in cards if str(card_id).endswith(":victory_point") or card_id in set(player.private_vars.get("victory_point_card_ids") or []))


def total_points(state, user_id: int) -> int:
    return visible_points(state, user_id) + hidden_victory_points(state.players[user_id])


def recompute_awards_and_victory(state, *, active_user_id: int | None = None) -> None:
    for user_id, player in state.players.items():
        player.vars["longest_road_length"] = longest_road_length(state, user_id)
    _update_title_holder(state, metric="longest_road_length", minimum=5, holder_key="longest_road_holder_id", flag_key="has_longest_road")
    _update_title_holder(state, metric="played_knights", minimum=3, holder_key="largest_army_holder_id", flag_key="has_largest_army")
    for user_id, player in state.players.items():
        player.vars["visible_victory_points"] = visible_points(state, user_id)
    if active_user_id is not None and state.phase_id == "playing" and total_points(state, active_user_id) >= VICTORY_TARGET:
        state.ended = True
        state.phase_id = "ended"
        state.turn_id = None
        state.winner_ids = [active_user_id]
        state.winner_text = f"🏆 {state.players[active_user_id].name} با {total_points(state, active_user_id)} امتیاز برنده شد."
        state.vars["turn_stage"] = "ended"


def parse_resource_bundle(payload: dict[str, Any], prefix: str) -> dict[str, int]:
    return {resource: max(0, int(payload.get(f"{prefix}_{resource}", 0) or 0)) for resource in RESOURCES}
