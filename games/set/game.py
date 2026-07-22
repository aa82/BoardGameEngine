from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from time import time

from engine.blueprint.game import BlueprintGameDefinition
from engine.definitions import ActionInputOption
from games.set.blueprint_nodes import (
    BOARD_ID,
    DECK_ID,
    TABLE_ZONE_ID,
    active_claim_user_id,
    card_entity,
    claim_deadline,
    deal_votes,
    deck,
    layout_table,
    register_set_nodes,
    selected_claim_card_ids,
    table_card_ids,
)
from games.set.presentation import build_set_player_view


class _StateContext:
    def __init__(self, state):
        self.state = state


class SetGame(BlueprintGameDefinition):
    game_id = "set"
    name = "SET Blueprint"
    description = "SET with shared live selection, automatic validation on the third card, a five-second claim window, non-negative scoring, and unanimous voting for three more cards."
    min_players = 1
    max_players = 6
    auto_join_host = True
    blueprint_package_path = Path(__file__).with_name("blueprints") / "package.json"

    def register_blueprint_nodes(self, registry) -> None:
        register_set_nodes(registry)

    def custom_blueprint_guard(self, guard_id: str, ctx, user_id: int, action_id: str) -> bool:
        claimant_id = active_claim_user_id(ctx)
        if guard_id == "set_claim_available":
            return claimant_id is None
        if guard_id == "set_claim_owner":
            return claimant_id == user_id and claim_deadline(ctx) > time()
        if guard_id == "set_can_vote_deal":
            return (
                claimant_id is None
                and bool(deck(ctx).properties.get("card_ids"))
                and user_id not in deal_votes(ctx)
            )
        return False

    def custom_blueprint_input_options(self, provider_id: str, ctx, input_spec):
        if provider_id != "set_table_cards":
            return []
        options = []
        for index, card_id in enumerate(table_card_ids(ctx), start=1):
            card = card_entity(ctx, card_id)
            props = card.properties
            label = f"{index}. {props.get('count')}× {props.get('shading')} {props.get('color')} {props.get('shape')}"
            options.append(ActionInputOption(value=card_id, label=label))
        return options

    def unavailable_action_reason(self, state, user_id: int, action_id: str) -> str | None:
        claimant = state.vars.get("active_claim_user_id")
        claimant_name = state.vars.get("active_claim_name") or "بازیکن دیگر"
        if action_id == "call_set" and claimant:
            return f"{claimant_name} زودتر SET گفته و هنوز فرصت دارد."
        if action_id in {"submit_set", "update_claim_selection"}:
            if not claimant:
                return "اول باید دکمه SET! را بزنی."
            if int(claimant) != int(user_id):
                return f"فقط {claimant_name} می‌تواند کارت‌ها را انتخاب کند."
            return "فرصت پنج‌ثانیه‌ای تمام شده است."
        if action_id == "vote_deal_three":
            if claimant:
                return f"تا پایان فرصت {claimant_name} رأی‌گیری متوقف است."
            if user_id in {int(item) for item in state.vars.get('deal_three_votes') or []}:
                return "رأی تو برای این چیدمان قبلاً ثبت شده است."
            deck_entity = state.entities.get(DECK_ID)
            if not deck_entity or not deck_entity.properties.get("card_ids"):
                return "کارتی در Deck نمانده است."
            return "الان امکان ثبت رأی وجود ندارد."
        return None

    def migrate_state(self, state) -> bool:
        """Repair old SET saves, remove floating entities, and upgrade to V11.8 state."""
        changed = False
        defaults = {
            "table_card_ids": [],
            "table_revision": 0,
            "active_claim_user_id": None,
            "active_claim_name": "",
            "claim_deadline": 0.0,
            "claim_token": "",
            "claim_table_revision": None,
            "claim_selected_card_ids": [],
            "claim_selection_revision": 0,
            "last_set_card_ids": [],
            "last_set_player_id": None,
            "last_set_player_name": "",
            "deal_three_votes": [],
            "deal_vote_revision": int(state.vars.get("table_revision", 0)),
            "last_vote_had_set": None,
            "last_vote_result_text": "",
            "engine_state_version": 4,
        }
        for key, value in defaults.items():
            if key not in state.vars:
                state.vars[key] = deepcopy(value)
                changed = True

        for player in state.players.values():
            score = max(0, int(player.vars.get("score", 0)))
            if player.vars.get("score") != score:
                player.vars["score"] = score
                changed = True

        raw_table = list(state.vars.get("table_card_ids") or [])
        table_ids: list[str] = []
        for card_id in raw_table:
            if card_id in state.entities and state.entities[card_id].entity_type == "card" and card_id not in table_ids:
                table_ids.append(card_id)
        if table_ids != raw_table:
            state.vars["table_card_ids"] = table_ids
            changed = True

        deck_entity = state.entities.get(DECK_ID)
        deck_ids = set(deck_entity.properties.get("card_ids") or []) if deck_entity else set()
        discard_ids = set(deck_entity.properties.get("discard_ids") or []) if deck_entity else set()
        table_set = set(table_ids)
        for entity in state.entities.values():
            if entity.entity_type != "card":
                continue
            props = entity.properties
            if entity.entity_id in table_set:
                desired_zone, desired_board, renderable = TABLE_ZONE_ID, BOARD_ID, True
            elif entity.entity_id in deck_ids:
                desired_zone, desired_board, renderable = DECK_ID, None, False
            elif entity.entity_id in discard_ids or str(entity.zone_id or "").endswith(":discard"):
                desired_zone, desired_board, renderable = f"{DECK_ID}:discard", None, False
            else:
                desired_zone, desired_board, renderable = None, None, False
            if entity.zone_id != desired_zone:
                entity.zone_id = desired_zone
                changed = True
            if props.get("board_id") != desired_board:
                props["board_id"] = desired_board
                changed = True
            if bool(props.get("renderable", True)) != renderable:
                props["renderable"] = renderable
                changed = True
            if not renderable and props.get("placement"):
                props["placement"] = {}
                changed = True

        zone = state.entities.get(TABLE_ZONE_ID)
        if zone is not None and zone.properties.get("render_self") is not False:
            zone.properties["render_self"] = False
            changed = True

        context = _StateContext(state)
        selected_before = list(state.vars.get("claim_selected_card_ids") or [])
        selected_after = selected_claim_card_ids(context)
        if selected_before != selected_after:
            changed = True

        valid_players = set(state.players)
        votes: list[int] = []
        for raw in state.vars.get("deal_three_votes") or []:
            user_id = int(raw)
            if user_id in valid_players and user_id not in votes:
                votes.append(user_id)
        if votes != list(state.vars.get("deal_three_votes") or []):
            state.vars["deal_three_votes"] = votes
            changed = True

        valid_last_set = [
            str(card_id) for card_id in state.vars.get("last_set_card_ids") or []
            if str(card_id) in state.entities and state.entities[str(card_id)].entity_type == "card"
        ][:3]
        if valid_last_set != list(state.vars.get("last_set_card_ids") or []):
            state.vars["last_set_card_ids"] = valid_last_set
            changed = True

        layout_table(context)
        if int(state.vars.get("engine_state_version", 0)) != 4:
            state.vars["engine_state_version"] = 4
            changed = True
        return changed

    def build_player_view(self, state, viewer_user_id: int, controls, messages, events=None) -> dict:
        return build_set_player_view(self, state, viewer_user_id, controls, messages, events or [])

    @staticmethod
    def _history_card(state, card_id: str, viewer_user_id: int | None) -> dict | None:
        entity = state.entities.get(card_id)
        if entity is None or entity.entity_type != "card":
            return None
        public = entity.to_public_dict(viewer_user_id)
        if public is None:
            return None
        props = deepcopy(public.get("properties") or {})
        return {
            "id": entity.entity_id,
            "type": "card",
            "properties": props,
            "appearance": deepcopy(props.get("appearance") or {}),
            "label": props.get("label") or entity.entity_id,
        }

    def generic_component_scene(self, state, viewer_user_id: int | None) -> dict:
        scene = super().generic_component_scene(state, viewer_user_id)
        scene["title"] = "میز SET"

        allowed_card_ids = set(state.vars.get("table_card_ids") or [])
        scene["entities"] = [
            entity for entity in scene["entities"]
            if entity.get("type") != "card" or entity.get("id") in allowed_card_ids
        ]

        claimant_raw = state.vars.get("active_claim_user_id")
        claimant_id = int(claimant_raw) if claimant_raw not in (None, "", 0, "0") else None
        claimant_name = str(state.vars.get("active_claim_name") or "")
        deadline = float(state.vars.get("claim_deadline") or 0.0)
        viewer_joined = viewer_user_id in state.players
        revision = int(state.vars.get("table_revision", 0))
        context = _StateContext(state)
        shared_selected = selected_claim_card_ids(context) if claimant_id is not None else []
        interactions: list[dict] = []

        if state.phase_id == "playing" and not state.ended and viewer_joined:
            # Voting deliberately appears before the SET claim controls.
            votes = deal_votes(context)
            voter_names = [state.players[user_id].name for user_id in votes if user_id in state.players]
            viewer_voted = viewer_user_id in votes
            interactions.append({
                "id": "deal_three_vote",
                "kind": "vote",
                "enabled": claimant_id is None and not viewer_voted and bool(state.entities.get(DECK_ID) and state.entities[DECK_ID].properties.get("card_ids")),
                "action_id": "vote_deal_three",
                "label": "موافقم ۳ کارت اضافه شود",
                "loading_label": "در حال ثبت رأی…",
                "title": "افزودن سه کارت با توافق همه",
                "help": "پس از رأی همه، بازی اعلام می‌کند که آیا پیش از اضافه‌شدن کارت‌ها SET روی میز وجود داشته است یا نه.",
                "votes": len(votes),
                "required": len(state.players),
                "viewer_voted": viewer_voted,
                "voter_names": voter_names,
                "result_text": str(state.vars.get("last_vote_result_text") or ""),
                "disabled_reason": (
                    ""
                    if claimant_id is None and not viewer_voted and bool(state.entities.get(DECK_ID) and state.entities[DECK_ID].properties.get("card_ids"))
                    else "تا پایان Claim فعال صبر کن."
                    if claimant_id is not None
                    else "رأی تو ثبت شده است."
                    if viewer_voted
                    else "کارتی در Deck نمانده است."
                ),
            })

            if claimant_id is None:
                interactions.append({
                    "id": "set_call",
                    "kind": "action",
                    "enabled": True,
                    "action_id": "call_set",
                    "label": "SET!",
                    "title": "یک SET دیدی؟",
                    "help": "اول دکمه SET را بزن؛ سپس ۵ ثانیه فرصت انتخاب سه کارت داری.",
                    "loading_label": "در حال ثبت SET…",
                    "tone": "danger",
                })
            elif claimant_id == viewer_user_id:
                interactions.append({
                    "id": "set_selection",
                    "kind": "selection",
                    "enabled": True,
                    "action_id": "submit_set",
                    "sync_action_id": "update_claim_selection",
                    "selected_ids": shared_selected,
                    "selection_revision": int(state.vars.get("claim_selection_revision", 0)),
                    "title": "سه کارت SET را انتخاب کن",
                    "help": "انتخاب‌هایت برای همه نمایش داده می‌شود و با انتخاب کارت سوم، نتیجه خودکار بررسی می‌شود.",
                    "input_ids": ["card_a", "card_b", "card_c"],
                    "selectable_type": "card",
                    "selectable_zone_id": TABLE_ZONE_ID,
                    "min_selected": 3,
                    "max_selected": 3,
                    "auto_submit": True,
                    "loading_label": "در حال بررسی خودکار…",
                    "table_revision": revision,
                    "claim_token": str(state.vars.get("claim_token") or ""),
                    "deadline_epoch": deadline,
                })
            else:
                interactions.append({
                    "id": "set_locked",
                    "kind": "status",
                    "enabled": False,
                    "title": f"{claimant_name or 'بازیکن دیگر'} گفت SET!",
                    "help": f"تا این لحظه {len(shared_selected)}/3 کارت انتخاب کرده است؛ انتخاب‌ها روی میز مشخص‌اند.",
                    "deadline_epoch": deadline,
                    "tone": "warning",
                })

        last_set_cards = [
            card for card_id in state.vars.get("last_set_card_ids") or []
            if (card := self._history_card(state, str(card_id), viewer_user_id)) is not None
        ]
        scene["shared_selected_ids"] = shared_selected
        scene["shared_selected_player_name"] = claimant_name
        scene["last_set"] = {
            "player_name": str(state.vars.get("last_set_player_name") or ""),
            "cards": last_set_cards,
        } if last_set_cards else None
        scene["interactions"] = interactions
        scene["handled_action_ids"] = ["call_set", "update_claim_selection", "submit_set", "vote_deal_three"]
        scene["scene_variant"] = "set"
        scene["visible_object_count"] = len(allowed_card_ids)
        scene["client_build"] = "11.10.0"
        return scene

    def render_public_state(self, state) -> str:
        lines = [
            "🃏 SET Blueprint",
            "━━━━━━━━━━━━━━",
            f"وضعیت: {state.phase_id}",
            f"بازیکن‌ها: {len(state.players)}/{self.max_players}",
            f"کارت‌های روی میز: {len(state.vars.get('table_card_ids') or [])}",
        ]
        deck_entity = state.entities.get(DECK_ID)
        if deck_entity is not None:
            lines.append(f"کارت‌های باقی‌مانده در Deck: {len(deck_entity.properties.get('card_ids') or [])}")
        claimant = state.vars.get("active_claim_name")
        if claimant:
            remaining = max(0.0, float(state.vars.get("claim_deadline") or 0.0) - time())
            lines.append(f"SET فعال: {claimant} — {remaining:.1f} ثانیه")
            lines.append(f"انتخاب‌شده: {len(state.vars.get('claim_selected_card_ids') or [])}/3")
        votes = [int(item) for item in state.vars.get("deal_three_votes") or []]
        lines.append(f"رأی افزودن کارت: {len(votes)}/{len(state.players)}")
        if state.vars.get("last_vote_result_text"):
            lines.append(str(state.vars["last_vote_result_text"]))
        lines += ["", "امتیازها:"]
        for player in state.players.values():
            lines.append(f"• {player.name}: {max(0, int(player.vars.get('score', 0)))}")
        lines += ["", state.winner_text if state.ended else str(state.vars.get("last_event_text") or "")]
        return "\n".join(lines)
