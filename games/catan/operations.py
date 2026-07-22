from __future__ import annotations

from collections import Counter
from time import time
from typing import Any

from engine.entities import EntityState
from games.catan.board import generate_board, randbelow, shuffle_with_state
from games.catan.components import (
    DICE_IDS,
    assign_player_piece_stock,
    ensure_board_entities,
    setup_card_entities,
)
from games.catan.constants import (
    BANK_RESOURCE_COUNT,
    BUILD_COSTS,
    DEV_CARD_LABELS,
    GAME_DEFINITION_VERSION,
    PLAYER_COLORS,
    RESOURCES,
    RESOURCE_LABELS,
    STATE_SCHEMA_VERSION,
)
from games.catan.rules import (
    apply_discard,
    bank,
    bank_trade,
    build_city,
    build_road,
    build_settlement,
    can_afford,
    distribute_production,
    grant_second_settlement_resources,
    move_robber,
    parse_resource_bundle,
    pay_cost,
    recompute_awards_and_victory,
    required_discard_count,
    resources,
    steal_random_resource,
    transfer_bank_to_player,
    transfer_between_players,
    update_public_counts,
)
from games.catan.state import empty_resources


def _selected_id(payload: dict[str, Any]) -> str:
    values = payload.get("selected_ids") or payload.get("selected_card_ids") or []
    if isinstance(values, str):
        values = [values]
    if not values:
        for key in ("vertex_id", "edge_id", "hex_id"):
            if payload.get(key):
                return str(payload[key])
        raise ValueError("هیچ موقعیتی انتخاب نشده است.")
    return str(values[0])


def _set_message(ctx, text: str) -> None:
    ctx.state.vars["last_event_text"] = text
    ctx.state.vars["_action_message"] = text


def setup_joined_player(ctx, player) -> None:
    index = list(ctx.state.players).index(player.user_id) if player.user_id in ctx.state.players else len(ctx.state.players)
    color = PLAYER_COLORS[min(index, len(PLAYER_COLORS) - 1)]
    player.vars.update({
        "color_id": color["id"],
        "color_label": color["label"],
        "color_hex": color["hex"],
        "roads_left": 15,
        "settlements_left": 5,
        "cities_left": 4,
        "played_knights": 0,
        "has_longest_road": False,
        "has_largest_army": False,
        "longest_road_length": 0,
        "visible_victory_points": 0,
        "resource_card_count": 0,
        "development_card_count": 0,
        "has_played_dev_this_turn": False,
    })
    player.private_vars.setdefault("resources", empty_resources())
    player.private_vars.setdefault("development_cards", [])
    player.private_vars.setdefault("new_development_cards", [])
    player.private_vars.setdefault("victory_point_card_ids", [])
    player.private_vars.setdefault("discard_required", 0)
    assign_player_piece_stock(ctx.state, player.user_id, color["hex"])


def start_game(ctx, payload: dict[str, Any]) -> None:
    state = ctx.state
    if len(state.players) not in {3, 4}:
        raise ValueError("کاتان پایه فقط با ۳ یا ۴ بازیکن شروع می‌شود.")
    seed_raw = payload.get("board_seed")
    if seed_raw in (None, "", 0, "0"):
        seed_raw = abs(int(state.chat_id)) ^ sum(int(user_id) for user_id in state.players) ^ 0xCA7A
    seed = int(seed_raw) & 0xFFFFFFFF or 1
    board_data = generate_board(seed)
    state.vars.update({
        "state_schema_version": STATE_SCHEMA_VERSION,
        "game_definition_version": GAME_DEFINITION_VERSION,
        "board_seed": seed,
        "rng_state": int(board_data["rng_state"]),
        "board": board_data,
        "robber_hex_id": board_data["robber_hex_id"],
        "robber_previous_hex_id": None,
        "roads": {},
        "buildings": {},
        "bank_resources": {resource: BANK_RESOURCE_COUNT for resource in RESOURCES},
        "pending_trade": None,
        "trade_counter": 0,
        "turn_number": 0,
        "turn_stage": "setup_settlement",
        "setup_step": "settlement",
        "setup_index": 0,
        "setup_anchor_vertex_id": None,
        "last_dice": [0, 0],
        "last_roll_total": 0,
        "pending_steal_candidates": [],
        "pending_free_roads": 0,
        "pending_year_of_plenty": 0,
        "longest_road_holder_id": None,
        "largest_army_holder_id": None,
        "last_event_text": "چیدمان اولیه شروع شد؛ بازیکن اول یک آبادی انتخاب کند.",
    })
    normal_order = list(state.players)
    setup_order = normal_order + list(reversed(normal_order))
    state.vars["normal_turn_order"] = normal_order
    state.vars["setup_order"] = setup_order
    state.turn_order = setup_order
    state.current_turn_index = 0
    for player in state.players.values():
        setup_joined_player(ctx, player)
        player.private_vars["resources"] = empty_resources()
        player.private_vars["development_cards"] = []
        player.private_vars["new_development_cards"] = []
        player.private_vars["victory_point_card_ids"] = []
        player.private_vars["discard_required"] = 0
        player.vars["roads_left"] = 15
        player.vars["settlements_left"] = 5
        player.vars["cities_left"] = 4
        player.vars["played_knights"] = 0
        player.vars["has_longest_road"] = False
        player.vars["has_largest_army"] = False
        player.vars["visible_victory_points"] = 0
    setup_card_entities(state)
    dev_ids = sorted(
        entity.entity_id for entity in state.entities.values()
        if entity.properties.get("development_type")
    )
    shuffled, next_state = shuffle_with_state(dev_ids, int(state.vars["rng_state"]))
    state.vars["development_deck"] = shuffled
    state.vars["development_discard"] = []
    state.vars["rng_state"] = next_state
    ensure_board_entities(state)
    update_public_counts(state)
    _set_message(ctx, f"بازی با Seed {seed} شروع شد. {state.current_player().name} آبادی اول را انتخاب کند.")


def place_initial_settlement(ctx, payload: dict[str, Any]) -> None:
    state, user_id = ctx.state, int(ctx.actor_user_id)
    vertex_id = _selected_id(payload)
    build_settlement(state, user_id, vertex_id, free=True, setup=True)
    state.vars["setup_anchor_vertex_id"] = vertex_id
    state.vars["setup_step"] = "road"
    state.vars["turn_stage"] = "setup_road"
    _set_message(ctx, f"{state.players[user_id].name} آبادی را ساخت؛ حالا جاده متصل را انتخاب کند.")


def _finish_setup_if_needed(ctx) -> bool:
    state = ctx.state
    state.vars["setup_index"] = int(state.vars.get("setup_index", 0)) + 1
    if state.vars["setup_index"] < len(state.vars["setup_order"]):
        state.current_turn_index = state.vars["setup_index"]
        state.vars["setup_step"] = "settlement"
        state.vars["turn_stage"] = "setup_settlement"
        state.vars["setup_anchor_vertex_id"] = None
        _set_message(ctx, f"نوبت چیدمان {state.current_player().name}: یک آبادی انتخاب کند.")
        return False
    state.phase_id = "playing"
    state.turn_id = "main_turn"
    state.turn_order = list(state.vars["normal_turn_order"])
    state.current_turn_index = 0
    state.vars["setup_step"] = "complete"
    state.vars["turn_stage"] = "before_roll"
    state.vars["turn_number"] = 1
    for player in state.players.values():
        player.vars["has_played_dev_this_turn"] = False
    _set_message(ctx, f"چیدمان کامل شد. نوبت {state.current_player().name} است؛ تاس بریزد.")
    return True


def place_initial_road(ctx, payload: dict[str, Any]) -> None:
    state, user_id = ctx.state, int(ctx.actor_user_id)
    edge_id = _selected_id(payload)
    anchor = str(state.vars.get("setup_anchor_vertex_id") or "")
    build_road(state, user_id, edge_id, free=True, setup_anchor=anchor)
    setup_index = int(state.vars.get("setup_index", 0))
    second_round = setup_index >= len(state.vars.get("normal_turn_order") or [])
    if second_round:
        granted = grant_second_settlement_resources(state, user_id, anchor)
        grant_text = "، ".join(f"{amount} {RESOURCE_LABELS[resource]}" for resource, amount in granted.items()) or "هیچ منبعی"
        state.vars["last_event_text"] = f"{state.players[user_id].name} جاده دوم را ساخت و {grant_text} گرفت."
    _finish_setup_if_needed(ctx)


def _roll_die(state) -> int:
    rng_state, value = randbelow(int(state.vars.get("rng_state", 1)), 6)
    state.vars["rng_state"] = rng_state
    return value + 1


def roll_dice(ctx, payload: dict[str, Any]) -> None:
    state, user_id = ctx.state, int(ctx.actor_user_id)
    forced = state.vars.pop("debug_force_dice", None) if state.debug_enabled else None
    if forced:
        die1, die2 = int(forced[0]), int(forced[1])
    else:
        die1, die2 = _roll_die(state), _roll_die(state)
    state.vars["last_dice"] = [die1, die2]
    state.vars["last_roll_total"] = die1 + die2
    for die_id, value in zip(DICE_IDS, (die1, die2)):
        die = state.entities.get(die_id)
        if die:
            die.properties["last_result"] = value
            die.properties["last_face_index"] = value - 1
    total = die1 + die2
    if total == 7:
        waiting = []
        for player in state.players.values():
            required = required_discard_count(player)
            player.private_vars["discard_required"] = required
            if required:
                waiting.append(player.user_id)
        state.vars["turn_stage"] = "discard" if waiting else "move_robber"
        state.vars["robber_return_stage"] = "action"
        _set_message(ctx, "🎲 عدد ۷ آمد؛ بازیکنان دارای بیش از هفت کارت باید نصف کارت‌هایشان را دور بریزند." if waiting else "🎲 عدد ۷ آمد؛ راهزن را جابه‌جا کن.")
    else:
        distributed = distribute_production(state, total)
        state.vars["turn_stage"] = "action"
        summary = sum(sum(values.values()) for values in distributed.values())
        _set_message(ctx, f"🎲 {die1}+{die2}={total}. در مجموع {summary} کارت منبع تولید شد.")
    recompute_awards_and_victory(state, active_user_id=user_id)


def discard_resources(ctx, payload: dict[str, Any]) -> None:
    state = ctx.state
    player = state.players[int(ctx.actor_user_id)]
    selection = {resource: int(payload.get(resource, 0) or 0) for resource in RESOURCES}
    apply_discard(state, player, selection)
    remaining = [p.user_id for p in state.players.values() if int(p.private_vars.get("discard_required", 0)) > 0]
    if remaining:
        _set_message(ctx, f"کارت‌های {player.name} دور ریخته شد؛ منتظر {len(remaining)} بازیکن دیگر.")
    else:
        state.vars["turn_stage"] = "move_robber"
        _set_message(ctx, "همه Discardها کامل شد؛ بازیکن فعال راهزن را جابه‌جا کند.")


def move_robber_action(ctx, payload: dict[str, Any]) -> None:
    state, user_id = ctx.state, int(ctx.actor_user_id)
    hex_id = _selected_id(payload)
    candidates = move_robber(state, user_id, hex_id)
    if candidates:
        state.vars["turn_stage"] = "steal"
        _set_message(ctx, "راهزن منتقل شد؛ یک قربانی را انتخاب کن.")
    else:
        state.vars["turn_stage"] = str(state.vars.get("robber_return_stage") or "action")
        _set_message(ctx, "راهزن منتقل شد؛ بازیکن واجد شرایطی برای سرقت وجود نداشت.")


def steal_resource_action(ctx, payload: dict[str, Any]) -> None:
    state, thief_id = ctx.state, int(ctx.actor_user_id)
    victim_id = int(payload.get("victim_id"))
    resource = steal_random_resource(state, thief_id, victim_id)
    state.vars["turn_stage"] = str(state.vars.get("robber_return_stage") or "action")
    # Use context helpers instead of exposing the resource publicly.
    ctx.send_private(thief_id, f"از {state.players[victim_id].name} یک کارت {RESOURCE_LABELS[resource]} دزدیدی.")
    ctx.send_private(victim_id, f"{state.players[thief_id].name} یک کارت {RESOURCE_LABELS[resource]} از تو دزدید.")
    _set_message(ctx, f"{state.players[thief_id].name} یک کارت تصادفی از {state.players[victim_id].name} دزدید.")


def begin_build(ctx, piece_type: str) -> None:
    state, user_id = ctx.state, int(ctx.actor_user_id)
    player = state.players[user_id]
    if piece_type == "road":
        if player.vars.get("roads_left", 0) <= 0 or not can_afford(player, BUILD_COSTS["road"]):
            raise ValueError("برای ساخت جاده، قطعه یا منابع کافی نداری.")
    elif piece_type == "settlement":
        if player.vars.get("settlements_left", 0) <= 0 or not can_afford(player, BUILD_COSTS["settlement"]):
            raise ValueError("برای ساخت آبادی، قطعه یا منابع کافی نداری.")
    elif piece_type == "city":
        if player.vars.get("cities_left", 0) <= 0 or not can_afford(player, BUILD_COSTS["city"]):
            raise ValueError("برای ساخت شهر، قطعه یا منابع کافی نداری.")
    state.vars["turn_stage"] = f"build_{piece_type}"
    _set_message(ctx, f"محل ساخت {'جاده' if piece_type == 'road' else 'آبادی' if piece_type == 'settlement' else 'شهر'} را روی Board انتخاب کن.")


def cancel_build(ctx) -> None:
    ctx.state.vars["turn_stage"] = "action"
    _set_message(ctx, "انتخاب محل ساخت لغو شد.")


def place_road_action(ctx, payload: dict[str, Any]) -> None:
    state, user_id = ctx.state, int(ctx.actor_user_id)
    edge_id = _selected_id(payload)
    free = int(state.vars.get("pending_free_roads", 0)) > 0
    build_road(state, user_id, edge_id, free=free)
    if free:
        state.vars["pending_free_roads"] -= 1
        if state.vars["pending_free_roads"] > 0 and state.players[user_id].vars.get("roads_left", 0) > 0:
            state.vars["turn_stage"] = "build_road"
            _set_message(ctx, "جاده رایگان اول ساخته شد؛ جاده رایگان دوم را انتخاب کن.")
            return
    state.vars["pending_free_roads"] = 0
    state.vars["turn_stage"] = str(state.vars.pop("pending_build_return_stage", "action"))
    _set_message(ctx, f"{state.players[user_id].name} یک جاده ساخت.")


def place_settlement_action(ctx, payload: dict[str, Any]) -> None:
    state, user_id = ctx.state, int(ctx.actor_user_id)
    build_settlement(state, user_id, _selected_id(payload))
    state.vars["turn_stage"] = "action"
    _set_message(ctx, f"{state.players[user_id].name} یک آبادی ساخت.")


def place_city_action(ctx, payload: dict[str, Any]) -> None:
    state, user_id = ctx.state, int(ctx.actor_user_id)
    build_city(state, user_id, _selected_id(payload))
    state.vars["turn_stage"] = "action"
    _set_message(ctx, f"{state.players[user_id].name} یک شهر ساخت.")


def buy_development(ctx, payload: dict[str, Any]) -> None:
    state, user_id = ctx.state, int(ctx.actor_user_id)
    deck = state.vars.get("development_deck") or []
    if not deck:
        raise ValueError("کارت Development باقی نمانده است.")
    player = state.players[user_id]
    pay_cost(state, player, BUILD_COSTS["development"])
    card_id = deck.pop(0)
    card_type = state.entities[card_id].properties["development_type"]
    player.private_vars.setdefault("development_cards", []).append(card_id)
    player.private_vars.setdefault("new_development_cards", []).append(card_id)
    if card_type == "victory_point":
        player.private_vars.setdefault("victory_point_card_ids", []).append(card_id)
    update_public_counts(state)
    recompute_awards_and_victory(state, active_user_id=user_id)
    ctx.send_private(user_id, f"کارت Development خریدی: {DEV_CARD_LABELS[card_type]}")
    _set_message(ctx, f"{player.name} یک کارت Development خرید.")


def _playable_dev_card(state, user_id: int, card_type: str) -> str:
    player = state.players[user_id]
    if player.vars.get("has_played_dev_this_turn"):
        raise ValueError("در هر Turn فقط یک Development Card اکشن‌دار می‌توانی بازی کنی.")
    new_cards = set(player.private_vars.get("new_development_cards") or [])
    for card_id in player.private_vars.get("development_cards") or []:
        if card_id in new_cards:
            continue
        if state.entities[card_id].properties.get("development_type") == card_type:
            return card_id
    raise ValueError(f"کارت قابل‌بازی {DEV_CARD_LABELS[card_type]} نداری.")


def _consume_dev_card(state, user_id: int, card_type: str) -> str:
    card_id = _playable_dev_card(state, user_id, card_type)
    player = state.players[user_id]
    player.private_vars["development_cards"].remove(card_id)
    player.vars["has_played_dev_this_turn"] = True
    state.vars.setdefault("development_discard", []).append(card_id)
    update_public_counts(state)
    return card_id


def play_knight(ctx, payload: dict[str, Any]) -> None:
    state, user_id = ctx.state, int(ctx.actor_user_id)
    _consume_dev_card(state, user_id, "knight")
    player = state.players[user_id]
    player.vars["played_knights"] = int(player.vars.get("played_knights", 0)) + 1
    state.vars["robber_return_stage"] = state.vars.get("turn_stage", "action")
    state.vars["turn_stage"] = "move_robber"
    recompute_awards_and_victory(state, active_user_id=user_id)
    _set_message(ctx, f"{player.name} شوالیه بازی کرد؛ راهزن را منتقل کند.")


def play_road_building(ctx, payload: dict[str, Any]) -> None:
    state, user_id = ctx.state, int(ctx.actor_user_id)
    count = min(2, int(state.players[user_id].vars.get("roads_left", 0)))
    if count <= 0:
        raise ValueError("جاده‌ای در انبارت نمانده است.")
    return_stage = str(state.vars.get("turn_stage") or "action")
    _consume_dev_card(state, user_id, "road_building")
    state.vars["pending_free_roads"] = count
    state.vars["pending_build_return_stage"] = return_stage
    state.vars["turn_stage"] = "build_road"
    _set_message(ctx, f"{state.players[user_id].name} کارت راه‌سازی بازی کرد؛ {count} جاده رایگان بسازد.")


def play_year_of_plenty(ctx, payload: dict[str, Any]) -> None:
    state, user_id = ctx.state, int(ctx.actor_user_id)
    first, second = str(payload.get("resource_a")), str(payload.get("resource_b"))
    if first not in RESOURCES or second not in RESOURCES:
        raise ValueError("دو منبع معتبر انتخاب کن.")
    needs = Counter([first, second])
    if any(bank(state)[resource] < amount for resource, amount in needs.items()):
        raise ValueError("بانک منابع انتخابی کافی ندارد.")
    _consume_dev_card(state, user_id, "year_of_plenty")
    for resource in (first, second):
        transfer_bank_to_player(state, state.players[user_id], resource, 1)
    _set_message(ctx, f"{state.players[user_id].name} سال فراوانی بازی کرد و دو منبع گرفت.")


def play_monopoly(ctx, payload: dict[str, Any]) -> None:
    state, user_id = ctx.state, int(ctx.actor_user_id)
    resource = str(payload.get("resource"))
    if resource not in RESOURCES:
        raise ValueError("منبع معتبر انتخاب کن.")
    _consume_dev_card(state, user_id, "monopoly")
    total = 0
    target = state.players[user_id]
    for other_id, other in state.players.items():
        if other_id == user_id:
            continue
        amount = resources(other)[resource]
        if amount:
            resources(other)[resource] = 0
            resources(target)[resource] += amount
            total += amount
    update_public_counts(state)
    _set_message(ctx, f"{target.name} انحصار {RESOURCE_LABELS[resource]} بازی کرد و {total} کارت گرفت.")


def perform_bank_trade(ctx, payload: dict[str, Any]) -> None:
    ratio = bank_trade(ctx.state, int(ctx.actor_user_id), str(payload.get("give_resource")), str(payload.get("receive_resource")))
    _set_message(ctx, f"معامله بانکی با نرخ {ratio}:1 انجام شد.")


def create_trade_offer(ctx, payload: dict[str, Any], *, counter: bool = False) -> None:
    state, actor_id = ctx.state, int(ctx.actor_user_id)
    offered = parse_resource_bundle(payload, "give")
    requested = parse_resource_bundle(payload, "want")
    if sum(offered.values()) <= 0 or sum(requested.values()) <= 0:
        raise ValueError("پیشنهاد و درخواست معامله باید حداقل یک کارت داشته باشند.")
    if any(resources(state.players[actor_id])[resource] < amount for resource, amount in offered.items()):
        raise ValueError("منابع پیشنهادی را در دستت نداری.")
    target_id = int(payload.get("target_user_id") or 0)
    if counter:
        active_id = state.current_player_id()
        if actor_id == active_id:
            raise ValueError("بازیکن فعال نمی‌تواند Counter Offer برای خودش بسازد.")
        target_id = int(active_id)
    elif actor_id != state.current_player_id():
        raise ValueError("فقط بازیکن فعال پیشنهاد اصلی را می‌سازد.")
    if target_id and (target_id not in state.players or target_id == actor_id):
        raise ValueError("طرف معامله نامعتبر است.")
    state.vars["trade_counter"] = int(state.vars.get("trade_counter", 0)) + 1
    state.vars["pending_trade"] = {
        "id": f"trade_{state.vars['trade_counter']}",
        "creator_id": actor_id,
        "target_user_id": target_id,
        "offered": offered,
        "requested": requested,
        "accepted_by": [],
        "rejected_by": [],
        "counter": counter,
        "created_at": time(),
    }
    _set_message(ctx, f"{state.players[actor_id].name} یک {'Counter Offer' if counter else 'پیشنهاد معامله'} ثبت کرد.")


def respond_trade(ctx, accept: bool) -> None:
    state, actor_id = ctx.state, int(ctx.actor_user_id)
    trade = state.vars.get("pending_trade")
    if not trade:
        raise ValueError("پیشنهاد فعالی وجود ندارد.")
    if actor_id == int(trade["creator_id"]):
        raise ValueError("سازنده پیشنهاد نمی‌تواند به پیشنهاد خودش پاسخ دهد.")
    if int(trade.get("target_user_id") or 0) not in {0, actor_id}:
        raise ValueError("این پیشنهاد برای تو نیست.")
    key = "accepted_by" if accept else "rejected_by"
    other_key = "rejected_by" if accept else "accepted_by"
    values = [int(item) for item in trade.get(key) or [] if int(item) in state.players]
    if actor_id not in values:
        values.append(actor_id)
    trade[key] = values
    trade[other_key] = [int(item) for item in trade.get(other_key) or [] if int(item) != actor_id]
    _set_message(ctx, f"{state.players[actor_id].name} پیشنهاد را {'پذیرفت' if accept else 'رد کرد'}.")


def finalize_trade(ctx, payload: dict[str, Any]) -> None:
    state, active_id = ctx.state, int(ctx.actor_user_id)
    trade = state.vars.get("pending_trade")
    if not trade:
        raise ValueError("پیشنهاد فعالی وجود ندارد.")
    partner_id = int(payload.get("partner_id") or 0)
    creator_id = int(trade["creator_id"])
    accepted = [int(item) for item in trade.get("accepted_by") or []]
    if active_id == creator_id:
        if partner_id not in accepted:
            raise ValueError("این بازیکن پیشنهاد را نپذیرفته است.")
        source, target = state.players[creator_id], state.players[partner_id]
        offered, requested = trade["offered"], trade["requested"]
    else:
        # Counter offer: active player is target and the counter creator is the partner.
        if active_id != state.current_player_id() or creator_id != partner_id or active_id not in accepted:
            raise ValueError("Counter Offer قابل نهایی‌سازی نیست.")
        source, target = state.players[creator_id], state.players[active_id]
        offered, requested = trade["offered"], trade["requested"]
    if any(resources(target).get(resource, 0) < amount for resource, amount in requested.items()):
        raise ValueError("موجودی طرف دوم برای تکمیل معامله کافی نیست.")
    transfer_between_players(state, source, target, offered)
    transfer_between_players(state, target, source, requested)
    state.vars["pending_trade"] = None
    _set_message(ctx, f"معامله بین {source.name} و {target.name} نهایی شد.")


def cancel_trade(ctx) -> None:
    trade = ctx.state.vars.get("pending_trade")
    if not trade:
        raise ValueError("پیشنهاد فعالی وجود ندارد.")
    actor_id = int(ctx.actor_user_id)
    if actor_id not in {int(trade["creator_id"]), int(ctx.state.current_player_id())}:
        raise ValueError("اجازه لغو این پیشنهاد را نداری.")
    ctx.state.vars["pending_trade"] = None
    _set_message(ctx, "پیشنهاد معامله لغو شد.")


def end_turn(ctx, payload: dict[str, Any]) -> None:
    state, user_id = ctx.state, int(ctx.actor_user_id)
    player = state.players[user_id]
    player.private_vars["new_development_cards"] = []
    player.vars["has_played_dev_this_turn"] = False
    state.vars["pending_trade"] = None
    state.current_turn_index = (state.current_turn_index + 1) % len(state.turn_order)
    state.vars["turn_number"] = int(state.vars.get("turn_number", 0)) + 1
    next_player = state.current_player()
    next_player.vars["has_played_dev_this_turn"] = False
    state.vars["turn_stage"] = "before_roll"
    state.vars["last_roll_total"] = 0
    state.vars["last_dice"] = [0, 0]
    recompute_awards_and_victory(state, active_user_id=user_id)
    if not state.ended:
        _set_message(ctx, f"نوبت {next_player.name} است؛ تاس بریزد.")


def debug_force_dice(ctx, payload: dict[str, Any]) -> None:
    if not ctx.state.debug_enabled:
        raise ValueError("این اکشن فقط در Debug Mode فعال است.")
    die1, die2 = int(payload.get("die1", 0)), int(payload.get("die2", 0))
    if die1 not in range(1, 7) or die2 not in range(1, 7):
        raise ValueError("مقدار هر تاس باید بین ۱ تا ۶ باشد.")
    ctx.state.vars["debug_force_dice"] = [die1, die2]
    _set_message(ctx, f"تاس بعدی برای تست روی {die1}+{die2} تنظیم شد.")


def debug_give_resource(ctx, payload: dict[str, Any]) -> None:
    if not ctx.state.debug_enabled:
        raise ValueError("این اکشن فقط در Debug Mode فعال است.")
    target_id = int(payload.get("target_user_id"))
    resource = str(payload.get("resource"))
    amount = int(payload.get("amount", 1))
    if target_id not in ctx.state.players or resource not in RESOURCES or amount <= 0:
        raise ValueError("ورودی Debug نامعتبر است.")
    transfer_bank_to_player(ctx.state, ctx.state.players[target_id], resource, amount)
    _set_message(ctx, f"برای تست، {amount} کارت {RESOURCE_LABELS[resource]} به {ctx.state.players[target_id].name} داده شد.")


HANDLERS = {
    "start_game": start_game,
    "place_initial_settlement": place_initial_settlement,
    "place_initial_road": place_initial_road,
    "roll_dice": roll_dice,
    "discard_resources": discard_resources,
    "move_robber": move_robber_action,
    "steal_resource": steal_resource_action,
    "begin_build_road": lambda ctx, payload: begin_build(ctx, "road"),
    "begin_build_settlement": lambda ctx, payload: begin_build(ctx, "settlement"),
    "begin_build_city": lambda ctx, payload: begin_build(ctx, "city"),
    "cancel_build": lambda ctx, payload: cancel_build(ctx),
    "place_road": place_road_action,
    "place_settlement": place_settlement_action,
    "place_city": place_city_action,
    "buy_development": buy_development,
    "play_knight": play_knight,
    "play_road_building": play_road_building,
    "play_year_of_plenty": play_year_of_plenty,
    "play_monopoly": play_monopoly,
    "bank_trade": perform_bank_trade,
    "create_trade_offer": create_trade_offer,
    "counter_trade": lambda ctx, payload: create_trade_offer(ctx, payload, counter=True),
    "accept_trade": lambda ctx, payload: respond_trade(ctx, True),
    "reject_trade": lambda ctx, payload: respond_trade(ctx, False),
    "finalize_trade": finalize_trade,
    "cancel_trade": lambda ctx, payload: cancel_trade(ctx),
    "end_turn": end_turn,
    "debug_force_dice": debug_force_dice,
    "debug_give_resource": debug_give_resource,
}


def dispatch_action(ctx, action_id: str, payload: dict[str, Any]) -> None:
    try:
        handler = HANDLERS[action_id]
    except KeyError as exc:
        raise ValueError(f"اکشن کاتان پیاده‌سازی نشده است: {action_id}") from exc

    state = ctx.state
    before_roads = set((state.vars.get("roads") or {}).keys())
    before_buildings = {
        vertex_id: (int(data.get("owner_id", 0)), str(data.get("type", "")))
        for vertex_id, data in (state.vars.get("buildings") or {}).items()
    }
    before_robber = state.vars.get("robber_hex_id")
    before_dice = tuple(state.vars.get("last_dice") or [0, 0])
    was_ended = bool(state.ended)

    handler(ctx, payload)
    state.vars["action_revision"] = int(state.vars.get("action_revision", 0)) + 1

    public_event = {
        "action_id": action_id,
        "actor_user_id": int(ctx.actor_user_id or 0),
        "turn_stage": str(state.vars.get("turn_stage") or state.phase_id),
        "revision": int(state.vars["action_revision"]),
    }
    ctx.log("catan_action", public_event)
    ctx.emit_presentation_event("catan_action", public_event)

    current_dice = tuple(state.vars.get("last_dice") or [0, 0])
    if action_id == "roll_dice" and current_dice != before_dice:
        ctx.emit_presentation_event("catan_dice_rolled", {
            "die1": int(current_dice[0]),
            "die2": int(current_dice[1]),
            "total": int(state.vars.get("last_roll_total", 0)),
        })

    new_roads = sorted(set((state.vars.get("roads") or {}).keys()) - before_roads)
    for edge_id in new_roads:
        road = state.vars["roads"][edge_id]
        ctx.emit_presentation_event("catan_piece_placed", {
            "piece_type": "road",
            "position_id": edge_id,
            "owner_id": int(road["owner_id"]),
        })

    after_buildings = {
        vertex_id: (int(data.get("owner_id", 0)), str(data.get("type", "")))
        for vertex_id, data in (state.vars.get("buildings") or {}).items()
    }
    for vertex_id, value in after_buildings.items():
        if before_buildings.get(vertex_id) != value:
            ctx.emit_presentation_event("catan_piece_placed", {
                "piece_type": value[1],
                "position_id": vertex_id,
                "owner_id": value[0],
            })

    if state.vars.get("robber_hex_id") != before_robber:
        ctx.emit_presentation_event("catan_robber_moved", {
            "from_hex_id": before_robber,
            "to_hex_id": state.vars.get("robber_hex_id"),
        })

    if state.ended and not was_ended:
        ctx.log("catan_game_finished", {
            "winner_ids": list(state.winner_ids),
            "winner_text": state.winner_text,
        })
        ctx.emit_presentation_event("catan_game_finished", {
            "winner_ids": list(state.winner_ids),
            "winner_text": state.winner_text,
        })
