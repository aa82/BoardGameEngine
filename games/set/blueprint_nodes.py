from __future__ import annotations

from itertools import combinations
from math import ceil
from time import time
from uuid import uuid4

from engine.blueprint import NodeExecutionResult, NodeRegistry, NodeTypeDefinition, PinSpec

TABLE_ZONE_ID = "table_zone"
BOARD_ID = "table_board"
DECK_ID = "main_deck"
CLAIM_SECONDS = 5.0
CLAIM_PENALTY = 1
CARD_PIXEL_ASPECT = 2 / 3


def exec_pin(pin_id: str, label: str, direction: str) -> PinSpec:
    return PinSpec(pin_id, label, direction, data_type="exec", kind="exec")


def data_pin(pin_id: str, label: str, direction: str, data_type: str, *, required=False, default=None) -> PinSpec:
    return PinSpec(pin_id, label, direction, data_type=data_type, kind="data", required=required, default=default)


def register_set_nodes(registry: NodeRegistry) -> None:
    registry.register(NodeTypeDefinition(
        type_id="set.setup_table",
        label="Setup SET Table",
        category="SET",
        input_pins=[exec_pin("exec", "Exec", "input")],
        output_pins=[exec_pin("then", "Then", "output")],
        executor=setup_table,
        source="games/set/blueprint_nodes.py",
        description="Deals the initial 12 cards and initializes claim/vote state.",
    ))
    registry.register(NodeTypeDefinition(
        type_id="set.open_claim",
        label="Call SET",
        category="SET",
        input_pins=[exec_pin("exec", "Exec", "input")],
        output_pins=[
            exec_pin("then", "Then", "output"),
            data_pin("claim_token", "Claim Token", "output", "string"),
            data_pin("duration_seconds", "Duration", "output", "float"),
        ],
        executor=open_claim,
        source="games/set/blueprint_nodes.py",
        description="Atomically locks the SET claim for the first player for five seconds.",
    ))
    registry.register(NodeTypeDefinition(
        type_id="set.update_claim_selection",
        label="Share Claim Selection",
        category="SET",
        input_pins=[exec_pin("exec", "Exec", "input")],
        output_pins=[exec_pin("then", "Then", "output")],
        executor=update_claim_selection,
        source="games/set/blueprint_nodes.py",
        description="Stores the claimant's current selection and automatically validates it when the third card arrives.",
    ))
    registry.register(NodeTypeDefinition(
        type_id="set.submit_claim",
        label="Submit SET Selection",
        category="SET",
        input_pins=[
            exec_pin("exec", "Exec", "input"),
            data_pin("card_a", "Card A", "input", "string", required=True),
            data_pin("card_b", "Card B", "input", "string", required=True),
            data_pin("card_c", "Card C", "input", "string", required=True),
        ],
        output_pins=[
            exec_pin("then", "Then", "output"),
            data_pin("game_ended", "Game Ended", "output", "bool"),
            data_pin("winner_ids", "Winner IDs", "output", "list[player_id]"),
            data_pin("winner_text", "Winner Text", "output", "string"),
            data_pin("was_valid", "Was Valid", "output", "bool"),
        ],
        executor=submit_claim,
        source="games/set/blueprint_nodes.py",
        description="Checks the claimant's three cards, awards or removes one point, then releases the lock.",
    ))
    registry.register(NodeTypeDefinition(
        type_id="set.expire_claim",
        label="Expire SET Claim",
        category="SET",
        input_pins=[
            exec_pin("exec", "Exec", "input"),
            data_pin("claim_token", "Claim Token", "input", "string", required=True),
        ],
        output_pins=[exec_pin("then", "Then", "output"), data_pin("expired", "Expired", "output", "bool")],
        executor=expire_claim,
        source="games/set/blueprint_nodes.py",
        description="Applies the timeout penalty only if this timer still owns the active claim.",
    ))
    registry.register(NodeTypeDefinition(
        type_id="set.vote_deal_three",
        label="Vote For Three More Cards",
        category="SET",
        input_pins=[exec_pin("exec", "Exec", "input")],
        output_pins=[
            exec_pin("then", "Then", "output"),
            data_pin("dealt", "Cards Dealt", "output", "bool"),
            data_pin("game_ended", "Game Ended", "output", "bool"),
            data_pin("winner_ids", "Winner IDs", "output", "list[player_id]"),
            data_pin("winner_text", "Winner Text", "output", "string"),
        ],
        executor=vote_deal_three,
        source="games/set/blueprint_nodes.py",
        description="Records one player's approval, reports whether a SET existed, and deals three cards after unanimous approval.",
    ))


def table_card_ids(ctx) -> list[str]:
    ids = list(ctx.state.vars.get("table_card_ids") or [])
    return [
        card_id for card_id in ids
        if card_id in ctx.state.entities and ctx.state.entities[card_id].zone_id == TABLE_ZONE_ID
    ]


def deck(ctx):
    entity = ctx.state.entities.get(DECK_ID)
    if entity is None or entity.entity_type != "deck":
        raise ValueError("SET deck not found.")
    return entity


def card_entity(ctx, card_id: str):
    card = ctx.state.entities.get(card_id)
    if card is None or card.entity_type != "card":
        raise ValueError(f"Card not found: {card_id}")
    return card


def card_attrs(card) -> tuple:
    props = card.properties
    return (props.get("count"), props.get("shape"), props.get("shading"), props.get("color"))


def all_same_or_all_diff(values) -> bool:
    return len(set(values)) in {1, 3}


def is_set_cards(cards) -> bool:
    attrs = list(zip(*(card_attrs(card) for card in cards)))
    return all(all_same_or_all_diff(values) for values in attrs)


def first_available_set(ctx) -> list[str]:
    ids = table_card_ids(ctx)
    for combo in combinations(ids, 3):
        if is_set_cards([card_entity(ctx, card_id) for card_id in combo]):
            return list(combo)
    return []


def score_board(ctx) -> dict[int, int]:
    return {player.user_id: max(0, int(player.vars.get("score", 0))) for player in ctx.state.players.values()}


def table_revision(ctx) -> int:
    return int(ctx.state.vars.get("table_revision", 0))


def deal_votes(ctx) -> list[int]:
    current_revision = table_revision(ctx)
    if int(ctx.state.vars.get("deal_vote_revision", current_revision)) != current_revision:
        ctx.state.vars["deal_three_votes"] = []
        ctx.state.vars["deal_vote_revision"] = current_revision
    valid_players = set(ctx.state.players)
    votes: list[int] = []
    for raw in ctx.state.vars.get("deal_three_votes") or []:
        user_id = int(raw)
        if user_id in valid_players and user_id not in votes:
            votes.append(user_id)
    ctx.state.vars["deal_three_votes"] = votes
    return votes


def clear_deal_votes(ctx) -> None:
    ctx.state.vars["deal_three_votes"] = []
    ctx.state.vars["deal_vote_revision"] = table_revision(ctx)


def bump_table_revision(ctx) -> int:
    value = table_revision(ctx) + 1
    ctx.state.vars["table_revision"] = value
    ctx.state.vars["deal_three_votes"] = []
    ctx.state.vars["deal_vote_revision"] = value
    return value


def active_claim_user_id(ctx) -> int | None:
    value = ctx.state.vars.get("active_claim_user_id")
    return int(value) if value not in (None, "", 0, "0") else None


def claim_deadline(ctx) -> float:
    return float(ctx.state.vars.get("claim_deadline") or 0.0)


def selected_claim_card_ids(ctx) -> list[str]:
    table = set(table_card_ids(ctx))
    selected: list[str] = []
    for raw in ctx.state.vars.get("claim_selected_card_ids") or []:
        card_id = str(raw)
        if card_id in table and card_id not in selected:
            selected.append(card_id)
        if len(selected) == 3:
            break
    ctx.state.vars["claim_selected_card_ids"] = selected
    return selected


def clear_claim(ctx) -> None:
    ctx.state.vars["active_claim_user_id"] = None
    ctx.state.vars["active_claim_name"] = ""
    ctx.state.vars["claim_deadline"] = 0.0
    ctx.state.vars["claim_token"] = ""
    ctx.state.vars["claim_table_revision"] = None
    ctx.state.vars["claim_selected_card_ids"] = []
    ctx.state.vars["claim_selection_revision"] = 0


def apply_penalty(ctx, user_id: int, reason: str) -> None:
    player = ctx.state.players.get(user_id)
    if player is None:
        return
    previous = max(0, int(player.vars.get("score", 0)))
    updated = max(0, previous - CLAIM_PENALTY)
    player.vars["score"] = updated
    if previous > 0:
        text = f"❌ {player.name} {reason} و یک امتیاز از دست داد."
        action_text = f"{reason}؛ یک امتیاز کم شد."
    else:
        text = f"❌ {player.name} {reason}؛ امتیازش از صفر کمتر نشد."
        action_text = f"{reason}؛ امتیازت روی صفر باقی ماند."
    ctx.state.vars["last_event_text"] = text
    if ctx.actor_user_id == user_id:
        ctx.state.vars["_action_message"] = action_text
    ctx.log("set_claim_penalty", {"player_id": user_id, "reason": reason, "score": updated})
    ctx.emit_presentation_event("set_claim_penalty", {"player_id": user_id, "reason": reason, "score": updated})


def layout_table(ctx) -> None:
    ids = table_card_ids(ctx)
    count = len(ids)
    cols = 4 if count <= 12 else 5 if count <= 15 else 6
    rows = max(1, ceil(count / cols))
    margin_x, margin_y = 4.5, 5.0
    gap_x, gap_y = 2.0, 2.0
    card_w = (100 - margin_x * 2 - gap_x * (cols - 1)) / cols
    card_h = (100 - margin_y * 2 - gap_y * (rows - 1)) / rows
    board_ratio = CARD_PIXEL_ASPECT * card_h / card_w

    board = ctx.state.entities.get(BOARD_ID)
    if board is not None:
        board.properties["aspect_ratio"] = round(board_ratio, 4)
        appearance = board.properties.setdefault("appearance", {})
        appearance["aspect_ratio"] = round(board_ratio, 4)

    zone = ctx.state.entities.get(TABLE_ZONE_ID)
    if zone is not None:
        zone.properties["render_self"] = False

    for index, card_id in enumerate(ids):
        row, col = divmod(index, cols)
        row_count = min(cols, count - row * cols)
        total_w = row_count * card_w + max(0, row_count - 1) * gap_x
        row_start_x = (100 - total_w) / 2
        card = card_entity(ctx, card_id)
        card.zone_id = TABLE_ZONE_ID
        card.properties["board_id"] = BOARD_ID
        card.properties["renderable"] = True
        card.properties["render_as_loose"] = False
        card.properties["placement"] = {
            "x": round(row_start_x + col * (card_w + gap_x), 3),
            "y": round(margin_y + row * (card_h + gap_y), 3),
            "width": round(card_w, 3),
            "height": round(card_h, 3),
            "z_index": 2,
        }


def draw_one_to_table(ctx):
    deck_entity = deck(ctx)
    card_ids = deck_entity.properties.setdefault("card_ids", [])
    if not card_ids:
        return None
    card_id = card_ids.pop(0)
    deck_entity.properties.setdefault("drawn_ids", []).append(card_id)
    card = card_entity(ctx, card_id)
    card.zone_id = TABLE_ZONE_ID
    card.properties["board_id"] = BOARD_ID
    card.properties["face_up"] = True
    card.properties["renderable"] = True
    ids = list(ctx.state.vars.get("table_card_ids") or [])
    ids.append(card_id)
    ctx.state.vars["table_card_ids"] = ids
    return card_id


def draw_to_target(ctx, target_count: int) -> None:
    while len(table_card_ids(ctx)) < target_count and deck(ctx).properties.setdefault("card_ids", []):
        draw_one_to_table(ctx)
    layout_table(ctx)


def evaluate_end(ctx):
    if deck(ctx).properties.setdefault("card_ids", []):
        return False, [], ""
    if first_available_set(ctx):
        return False, [], ""
    scores = score_board(ctx)
    if not scores:
        return True, [], "بازی بدون بازیکن پایان یافت."
    best = max(scores.values())
    winners = [user_id for user_id, score in scores.items() if score == best]
    names = [ctx.state.players[user_id].name for user_id in winners]
    if len(winners) == 1:
        return True, winners, f"🏆 {names[0]} با {best} امتیاز برنده شد."
    return True, winners, f"🤝 مساوی بین {'، '.join(names)} با {best} امتیاز."


def setup_table(ctx, node, inputs):
    ctx.state.vars["table_card_ids"] = []
    ctx.state.vars["table_revision"] = 0
    ctx.state.vars["last_set_card_ids"] = []
    ctx.state.vars["last_set_player_id"] = None
    ctx.state.vars["last_set_player_name"] = ""
    ctx.state.vars["last_vote_had_set"] = None
    ctx.state.vars["last_vote_result_text"] = ""
    clear_claim(ctx)
    clear_deal_votes(ctx)
    draw_to_target(ctx, 12)
    bump_table_revision(ctx)
    ctx.state.vars["engine_state_version"] = 4
    ctx.state.vars["last_event_text"] = "بازی شروع شد؛ هر کس SET دید اول دکمه SET! را بزند."
    ctx.log("set_game_started", {"table_count": len(table_card_ids(ctx)), "available_example": first_available_set(ctx)})
    return NodeExecutionResult(exec_output="then")


def open_claim(ctx, node, inputs):
    if ctx.player is None:
        raise ValueError("بازیکن عضو بازی نیست.")
    if active_claim_user_id(ctx) is not None:
        raise ValueError("یک بازیکن دیگر زودتر SET گفته است.")
    token = uuid4().hex
    deadline = time() + CLAIM_SECONDS
    ctx.state.vars["active_claim_user_id"] = ctx.player.user_id
    ctx.state.vars["active_claim_name"] = ctx.player.name
    ctx.state.vars["claim_deadline"] = deadline
    ctx.state.vars["claim_token"] = token
    ctx.state.vars["claim_table_revision"] = table_revision(ctx)
    ctx.state.vars["claim_selected_card_ids"] = []
    ctx.state.vars["claim_selection_revision"] = 0
    ctx.state.vars["last_event_text"] = f"📣 {ctx.player.name} گفت SET! پنج ثانیه فرصت دارد سه کارت را انتخاب کند."
    ctx.state.vars["_action_message"] = "SET برای تو قفل شد؛ ۵ ثانیه وقت داری."
    ctx.log("set_called", {"player_id": ctx.player.user_id, "claim_token": token, "deadline": deadline})
    ctx.emit_presentation_event("set_called", {"player_id": ctx.player.user_id, "player_name": ctx.player.name, "deadline": deadline})
    return NodeExecutionResult(outputs={"claim_token": token, "duration_seconds": CLAIM_SECONDS}, exec_output="then")


def update_claim_selection(ctx, node, inputs):
    claimant_id = active_claim_user_id(ctx)
    if claimant_id is None or claimant_id != ctx.actor_user_id:
        raise ValueError("فقط بازیکنی که SET گفته می‌تواند انتخاب را تغییر دهد.")
    if time() > claim_deadline(ctx):
        raise ValueError("زمان انتخاب تمام شده است.")
    submitted_token = str(ctx.payload.get("claim_token") or "")
    if submitted_token != str(ctx.state.vars.get("claim_token") or ""):
        raise ValueError("این انتخاب مربوط به Claim فعلی نیست.")
    submitted_revision = ctx.payload.get("table_revision")
    if submitted_revision in (None, "") or int(submitted_revision) != int(ctx.state.vars.get("claim_table_revision") or -1):
        raise ValueError("میز تغییر کرده است؛ دوباره انتخاب کن.")
    raw_selected = ctx.payload.get("selected_card_ids") or []
    if not isinstance(raw_selected, list):
        raise ValueError("فهرست کارت‌های انتخابی نامعتبر است.")
    table = set(table_card_ids(ctx))
    selected: list[str] = []
    for raw in raw_selected:
        card_id = str(raw)
        if card_id not in table:
            raise ValueError("یکی از کارت‌های انتخابی دیگر روی میز نیست.")
        if card_id not in selected:
            selected.append(card_id)
        if len(selected) > 3:
            raise ValueError("حداکثر سه کارت قابل انتخاب است.")

    current_revision = int(ctx.state.vars.get("claim_selection_revision", 0))
    incoming_revision = int(ctx.payload.get("selection_revision") or (current_revision + 1))
    if incoming_revision < current_revision:
        ctx.state.vars["_action_message"] = "انتخاب قدیمی نادیده گرفته شد."
        return NodeExecutionResult(outputs={"ignored": True}, exec_output="then")
    if incoming_revision == current_revision and selected == selected_claim_card_ids(ctx):
        ctx.state.vars["_action_message"] = "انتخاب قبلاً همگام شده بود."
        return NodeExecutionResult(outputs={"ignored": False}, exec_output="then")

    ctx.state.vars["claim_selected_card_ids"] = selected
    ctx.state.vars["claim_selection_revision"] = incoming_revision
    ctx.state.vars["_action_message"] = "انتخاب برای بقیه بازیکنان هم به‌روزرسانی شد."
    ctx.log("set_claim_selection_updated", {"player_id": claimant_id, "selected": selected, "selection_revision": incoming_revision})
    ctx.emit_presentation_event("set_claim_selection_updated", {"player_id": claimant_id, "selected": selected, "selection_revision": incoming_revision})

    # The server is authoritative: the third unique card immediately resolves
    # the claim.  There is no second confirmation action for the player.
    if len(selected) == 3:
        result = submit_claim(ctx, node, {
            "card_a": selected[0],
            "card_b": selected[1],
            "card_c": selected[2],
        })
        outputs = dict(result.outputs or {})
        outputs["auto_submitted"] = True
        if outputs.get("game_ended"):
            ctx.end_game(outputs.get("winner_ids") or [], str(outputs.get("winner_text") or ""))
        return NodeExecutionResult(outputs=outputs, exec_output="then")

    return NodeExecutionResult(outputs={"ignored": False, "auto_submitted": False}, exec_output="then")


def _finish_failed_claim(ctx, user_id: int, reason: str):
    apply_penalty(ctx, user_id, reason)
    clear_claim(ctx)
    return evaluate_end(ctx)


def submit_claim(ctx, node, inputs):
    claimant_id = active_claim_user_id(ctx)
    if claimant_id is None:
        raise ValueError("اول باید دکمه SET! را بزنی.")
    if ctx.actor_user_id != claimant_id:
        raise ValueError("فقط بازیکنی که SET گفته می‌تواند کارت‌ها را ثبت کند.")

    submitted_token = str(ctx.payload.get("claim_token") or "")
    current_token = str(ctx.state.vars.get("claim_token") or "")
    if not submitted_token or submitted_token != current_token:
        ended, winners, text = _finish_failed_claim(ctx, claimant_id, "انتخاب قدیمی یا نامعتبر فرستاد")
        return NodeExecutionResult(outputs={"game_ended": ended, "winner_ids": winners, "winner_text": text, "was_valid": False}, exec_output="then")
    if time() > claim_deadline(ctx):
        ended, winners, text = _finish_failed_claim(ctx, claimant_id, "در پنج ثانیه کارت‌ها را ثبت نکرد")
        return NodeExecutionResult(outputs={"game_ended": ended, "winner_ids": winners, "winner_text": text, "was_valid": False}, exec_output="then")
    submitted_revision = ctx.payload.get("table_revision")
    if submitted_revision in (None, "") or int(submitted_revision) != int(ctx.state.vars.get("claim_table_revision") or -1):
        ended, winners, text = _finish_failed_claim(ctx, claimant_id, "انتخاب مربوط به میز قدیمی فرستاد")
        return NodeExecutionResult(outputs={"game_ended": ended, "winner_ids": winners, "winner_text": text, "was_valid": False}, exec_output="then")

    chosen = [str(inputs.get("card_a") or ""), str(inputs.get("card_b") or ""), str(inputs.get("card_c") or "")]
    if len(set(chosen)) != 3 or any(not card_id for card_id in chosen):
        ended, winners, text = _finish_failed_claim(ctx, claimant_id, "سه کارت متفاوت انتخاب نکرد")
        return NodeExecutionResult(outputs={"game_ended": ended, "winner_ids": winners, "winner_text": text, "was_valid": False}, exec_output="then")
    if not all(card_id in set(table_card_ids(ctx)) for card_id in chosen):
        ended, winners, text = _finish_failed_claim(ctx, claimant_id, "کارت‌های نامعتبر انتخاب کرد")
        return NodeExecutionResult(outputs={"game_ended": ended, "winner_ids": winners, "winner_text": text, "was_valid": False}, exec_output="then")
    if not is_set_cards([card_entity(ctx, card_id) for card_id in chosen]):
        ended, winners, text = _finish_failed_claim(ctx, claimant_id, "SET اشتباه ثبت کرد")
        return NodeExecutionResult(outputs={"game_ended": ended, "winner_ids": winners, "winner_text": text, "was_valid": False}, exec_output="then")

    ctx.player.vars["score"] = max(0, int(ctx.player.vars.get("score", 0))) + 1
    ctx.state.vars["last_set_card_ids"] = list(chosen)
    ctx.state.vars["last_set_player_id"] = ctx.player.user_id
    ctx.state.vars["last_set_player_name"] = ctx.player.name
    ids = list(ctx.state.vars.get("table_card_ids") or [])
    deck_entity = deck(ctx)
    for card_id in chosen:
        ids.remove(card_id)
        card = card_entity(ctx, card_id)
        card.zone_id = f"{DECK_ID}:discard"
        card.properties["board_id"] = None
        card.properties["placement"] = {}
        card.properties["renderable"] = False
        deck_entity.properties.setdefault("discard_ids", []).append(card_id)
    ctx.state.vars["table_card_ids"] = ids
    clear_claim(ctx)
    if len(ids) < 12:
        draw_to_target(ctx, 12)
    else:
        layout_table(ctx)
    ctx.state.vars["move_number"] = int(ctx.state.vars.get("move_number", 0)) + 1
    bump_table_revision(ctx)
    ctx.state.vars["last_event_text"] = f"✅ {ctx.player.name} یک SET درست پیدا کرد و امتیازش شد {ctx.player.vars['score']}."
    ctx.state.vars["_action_message"] = "SET درست بود؛ یک امتیاز گرفتی."
    ctx.log("set_claim_valid", {"player_id": ctx.actor_user_id, "chosen": chosen, "score": ctx.player.vars["score"]})
    ctx.emit_presentation_event("set_claim_valid", {"player_id": ctx.actor_user_id, "chosen": chosen, "score": ctx.player.vars["score"]})
    ended, winners, text = evaluate_end(ctx)
    return NodeExecutionResult(outputs={"game_ended": ended, "winner_ids": winners, "winner_text": text, "was_valid": True}, exec_output="then")


def expire_claim(ctx, node, inputs):
    token = str(inputs.get("claim_token") or "")
    current_token = str(ctx.state.vars.get("claim_token") or "")
    claimant_id = active_claim_user_id(ctx)
    if not token or token != current_token or claimant_id is None:
        return NodeExecutionResult(outputs={"expired": False}, exec_output="then")
    if time() + 0.01 < claim_deadline(ctx):
        return NodeExecutionResult(outputs={"expired": False}, exec_output="then")
    apply_penalty(ctx, claimant_id, "در پنج ثانیه کارت‌ها را ثبت نکرد")
    clear_claim(ctx)
    return NodeExecutionResult(outputs={"expired": True}, exec_output="then")


def vote_deal_three(ctx, node, inputs):
    if ctx.player is None:
        raise ValueError("بازیکن عضو بازی نیست.")
    if active_claim_user_id(ctx) is not None:
        raise ValueError("تا پایان فرصت SET نمی‌توان رأی افزودن کارت ثبت کرد.")
    if not deck(ctx).properties.setdefault("card_ids", []):
        raise ValueError("کارتی در Deck نمانده است.")

    votes = deal_votes(ctx)
    if ctx.player.user_id in votes:
        raise ValueError("رأی تو قبلاً ثبت شده است.")
    votes.append(ctx.player.user_id)
    ctx.state.vars["deal_three_votes"] = votes
    required_ids = list(ctx.state.players)
    all_approved = bool(required_ids) and all(user_id in votes for user_id in required_ids)
    dealt_ids: list[str] = []
    if all_approved:
        existing_set = first_available_set(ctx)
        had_set = bool(existing_set)
        if had_set:
            result_text = "🔍 نتیجه رأی: پیش از اضافه‌شدن کارت‌ها، حداقل یک SET روی میز وجود داشت."
        else:
            result_text = "🔍 نتیجه رأی: پیش از اضافه‌شدن کارت‌ها، هیچ SETی روی میز وجود نداشت."
        ctx.state.vars["last_vote_had_set"] = had_set
        ctx.state.vars["last_vote_result_text"] = result_text
        for _ in range(3):
            card_id = draw_one_to_table(ctx)
            if card_id is None:
                break
            dealt_ids.append(card_id)
        layout_table(ctx)
        ctx.state.vars["move_number"] = int(ctx.state.vars.get("move_number", 0)) + 1
        if dealt_ids:
            bump_table_revision(ctx)
        else:
            clear_deal_votes(ctx)
        final_text = f"{result_text} با توافق همه، {len(dealt_ids)} کارت جدید اضافه شد."
        ctx.state.vars["last_event_text"] = final_text
        ctx.state.vars["_action_message"] = final_text
        ctx.log("set_deal_vote_completed", {"voters": votes, "dealt": dealt_ids, "had_set": had_set, "existing_set": existing_set})
        ctx.emit_presentation_event("set_deal_vote_completed", {"voters": votes, "dealt": dealt_ids, "had_set": had_set})
    else:
        remaining = len(required_ids) - len(votes)
        ctx.state.vars["last_event_text"] = f"🗳 رأی {ctx.player.name} ثبت شد؛ {remaining} رأی دیگر لازم است."
        ctx.state.vars["_action_message"] = f"رأی تو ثبت شد؛ {remaining} نفر دیگر باید موافقت کنند."
        ctx.log("set_deal_vote_cast", {"player_id": ctx.player.user_id, "votes": votes, "required": required_ids})

    ended, winners, text = evaluate_end(ctx)
    return NodeExecutionResult(
        outputs={"dealt": bool(dealt_ids), "game_ended": ended, "winner_ids": winners, "winner_text": text},
        exec_output="then",
    )
