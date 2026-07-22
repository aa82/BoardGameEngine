from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from engine.blueprint.game import BlueprintGameDefinition
from engine.definitions import ActionInputOption
from games.catan.actions import BOARD_ACTION_IDS
from games.catan.blueprint_nodes import register_catan_nodes
from games.catan.components import BOARD_ID, ensure_board_entities, setup_card_entities
from games.catan.constants import GAME_DEFINITION_VERSION, RESOURCES, RESOURCE_LABELS, STATE_SCHEMA_VERSION
from games.catan.operations import setup_joined_player
from games.catan.presentation import build_catan_player_view
from games.catan.rules import (
    can_afford,
    valid_road_edges,
    valid_settlement_vertices,
    update_public_counts,
)
from games.catan.state import game_defaults, normalize_player


class CatanGame(BlueprintGameDefinition):
    game_id = "catan"
    name = "Catan Base"
    description = "کاتان پایه ۳ تا ۴ نفره با Board شش‌ضلعی Seedدار، ساخت‌وساز، تجارت، راهزن و Development Card."
    min_players = 3
    max_players = 4
    auto_join_host = True
    blueprint_package_path = Path(__file__).with_name("blueprints") / "package.json"

    def register_blueprint_nodes(self, registry) -> None:
        register_catan_nodes(registry)

    def setup_game(self, ctx) -> None:
        super().setup_game(ctx)
        for key, value in game_defaults().items():
            ctx.state.vars.setdefault(key, deepcopy(value))

    def setup_player(self, ctx, player) -> None:
        super().setup_player(ctx, player)
        setup_joined_player(ctx, player)

    @staticmethod
    def _has_playable_dev(state, user_id: int, card_type: str) -> bool:
        player = state.players.get(user_id)
        if not player or player.vars.get("has_played_dev_this_turn"):
            return False
        new_cards = set(player.private_vars.get("new_development_cards") or [])
        return any(
            card_id not in new_cards
            and card_id in state.entities
            and state.entities[card_id].properties.get("development_type") == card_type
            for card_id in player.private_vars.get("development_cards") or []
        )

    def custom_blueprint_guard(self, guard_id: str, ctx, user_id: int, action_id: str) -> bool:
        if guard_id != "catan_allowed":
            raise KeyError(f"Unknown Catan guard: {guard_id}")
        state = ctx.state
        if state.ended or user_id not in state.players:
            return False
        stage = str(state.vars.get("turn_stage") or "")
        current = state.current_player_id()
        is_current = current == user_id
        player = state.players[user_id]
        trade = state.vars.get("pending_trade")

        if action_id == "place_initial_settlement":
            return state.phase_id == "setup" and stage == "setup_settlement" and is_current
        if action_id == "place_initial_road":
            return state.phase_id == "setup" and stage == "setup_road" and is_current
        if action_id in {"debug_force_dice", "debug_give_resource"}:
            return bool(state.debug_enabled)
        if state.phase_id != "playing":
            return False
        if action_id == "roll_dice":
            return is_current and stage == "before_roll"
        if action_id == "discard_resources":
            return stage == "discard" and int(player.private_vars.get("discard_required", 0)) > 0
        if action_id == "move_robber":
            return is_current and stage == "move_robber"
        if action_id == "steal_resource":
            return is_current and stage == "steal" and bool(state.vars.get("pending_steal_candidates"))
        if action_id in {"begin_build_road", "begin_build_settlement", "begin_build_city"}:
            return is_current and stage == "action" and trade is None
        if action_id == "place_road":
            return is_current and stage == "build_road"
        if action_id == "place_settlement":
            return is_current and stage == "build_settlement"
        if action_id == "place_city":
            return is_current and stage == "build_city"
        if action_id == "cancel_build":
            return is_current and stage in {"build_road", "build_settlement", "build_city"} and int(state.vars.get("pending_free_roads", 0)) <= 0
        if action_id == "buy_development":
            return is_current and stage == "action" and trade is None and bool(state.vars.get("development_deck"))
        if action_id == "play_knight":
            return is_current and stage in {"before_roll", "action"} and trade is None and self._has_playable_dev(state, user_id, "knight")
        if action_id == "play_road_building":
            return is_current and stage in {"before_roll", "action"} and trade is None and self._has_playable_dev(state, user_id, "road_building") and player.vars.get("roads_left", 0) > 0
        if action_id == "play_year_of_plenty":
            return is_current and stage in {"before_roll", "action"} and trade is None and self._has_playable_dev(state, user_id, "year_of_plenty")
        if action_id == "play_monopoly":
            return is_current and stage in {"before_roll", "action"} and trade is None and self._has_playable_dev(state, user_id, "monopoly")
        if action_id in {"bank_trade", "create_trade_offer"}:
            return is_current and stage == "action" and trade is None
        if action_id in {"accept_trade", "reject_trade", "counter_trade"}:
            if stage != "action" or not trade or int(trade["creator_id"]) == user_id:
                return False
            target = int(trade.get("target_user_id") or 0)
            return target in {0, user_id}
        if action_id == "finalize_trade":
            return is_current and stage == "action" and bool(trade and trade.get("accepted_by"))
        if action_id == "cancel_trade":
            return stage == "action" and bool(trade) and user_id in {int(trade["creator_id"]), int(current or 0)}
        if action_id == "end_turn":
            return is_current and stage == "action"
        return False

    def custom_blueprint_input_options(self, provider_id: str, ctx, input_spec):
        state = ctx.state
        user_id = int(ctx.actor_user_id or 0)
        if provider_id == "resources":
            return [ActionInputOption(value=resource, label=RESOURCE_LABELS[resource]) for resource in RESOURCES]
        if provider_id == "all_players":
            return [ActionInputOption(value=str(player_id), label=player.name) for player_id, player in state.players.items()]
        if provider_id == "trade_targets":
            return [ActionInputOption(value="0", label="همه بازیکنان")] + [
                ActionInputOption(value=str(player_id), label=player.name)
                for player_id, player in state.players.items() if player_id != user_id
            ]
        if provider_id == "robber_victims":
            return [
                ActionInputOption(value=str(player_id), label=state.players[player_id].name)
                for player_id in state.vars.get("pending_steal_candidates") or [] if player_id in state.players
            ]
        if provider_id == "accepted_trade_partners":
            trade = state.vars.get("pending_trade") or {}
            creator_id = int(trade.get("creator_id") or 0)
            if creator_id == user_id:
                ids = [int(item) for item in trade.get("accepted_by") or []]
            elif user_id == state.current_player_id() and user_id in {int(item) for item in trade.get("accepted_by") or []}:
                ids = [creator_id]
            else:
                ids = []
            return [ActionInputOption(value=str(player_id), label=state.players[player_id].name) for player_id in ids if player_id in state.players]
        raise KeyError(f"Unknown Catan option provider: {provider_id}")

    def unavailable_action_reason(self, state, user_id: int, action_id: str) -> str | None:
        if action_id in BOARD_ACTION_IDS and state.current_player_id() != user_id:
            current = state.current_player()
            return f"الان نوبت {current.name if current else 'بازیکن دیگر'} است."
        stage = str(state.vars.get("turn_stage") or "")
        if action_id == "roll_dice" and stage != "before_roll":
            return "در این نوبت قبلاً تاس ریخته شده یا یک اکشن اجباری در جریان است."
        if action_id == "discard_resources":
            required = int(state.players.get(user_id).private_vars.get("discard_required", 0)) if user_id in state.players else 0
            return "نیازی به Discard نداری." if required <= 0 else f"باید دقیقاً {required} کارت دور بریزی."
        if action_id.startswith("begin_build") and stage != "action":
            return "ساخت‌وساز بعد از تاس و پایان اکشن‌های اجباری ممکن است."
        if action_id == "end_turn" and stage != "action":
            return "قبل از پایان نوبت باید اکشن اجباری فعلی کامل شود."
        if action_id.startswith("debug_") and not state.debug_enabled:
            return "این ابزار فقط در GUI Debugger و Debug Mode فعال است."
        return None

    def migrate_state(self, state) -> bool:
        changed = False
        for key, value in game_defaults().items():
            if key not in state.vars:
                state.vars[key] = deepcopy(value)
                changed = True
        for player in state.players.values():
            changed = normalize_player(player) or changed
        if state.started and state.vars.get("board"):
            setup_card_entities(state)
            ensure_board_entities(state)
            update_public_counts(state)
        if int(state.vars.get("state_schema_version", 0)) != STATE_SCHEMA_VERSION:
            state.vars["state_schema_version"] = STATE_SCHEMA_VERSION
            changed = True
        if state.vars.get("game_definition_version") != GAME_DEFINITION_VERSION:
            state.vars["game_definition_version"] = GAME_DEFINITION_VERSION
            changed = True
        return changed

    def build_player_view(self, state, viewer_user_id: int, controls, messages, events=None) -> dict:
        return build_catan_player_view(self, state, viewer_user_id, controls, messages, events or [])

    def _selection_interaction(self, *, action_id: str, title: str, help_text: str, selectable_tag: str, selectable_ids: list[str]) -> dict[str, Any]:
        return {
            "id": f"catan_{action_id}",
            "kind": "selection",
            "enabled": bool(selectable_ids),
            "action_id": action_id,
            "sync_action_id": action_id,
            "selection_payload_id": "selected_ids",
            "selected_ids": [],
            "selection_revision": 0,
            "title": title,
            "help": help_text,
            "input_ids": ["selected_id"],
            "selectable_tag": selectable_tag,
            "selectable_ids": selectable_ids,
            "min_selected": 1,
            "max_selected": 1,
            "auto_submit": True,
            "loading_label": "در حال ثبت روی Board…",
            "table_revision": int(self.blueprint_package.version.split(".")[0]),
            "claim_token": f"{action_id}:{len(selectable_ids)}",
            "selection_noun": "موقعیت",
        }

    def generic_component_scene(self, state, viewer_user_id: int | None) -> dict:
        scene = super().generic_component_scene(state, viewer_user_id)
        scene["title"] = "Board کاتان"
        scene["scene_variant"] = "catan"
        scene["client_build"] = GAME_DEFINITION_VERSION
        scene["allow_pan_zoom"] = True
        scene["visible_object_count"] = sum(
            1 for entity in scene.get("entities", [])
            if entity.get("render_self") is not False and entity.get("type") not in {"zone"}
        )
        scene["handled_action_ids"] = sorted(BOARD_ACTION_IDS)
        interactions: list[dict[str, Any]] = []
        if not state.started or state.ended or viewer_user_id not in state.players:
            scene["interactions"] = interactions
            return scene
        stage = str(state.vars.get("turn_stage") or "")
        current = state.current_player_id()
        if viewer_user_id == current:
            if stage == "setup_settlement":
                interactions.append(self._selection_interaction(
                    action_id="place_initial_settlement", title="آبادی اولیه را انتخاب کن",
                    help_text="فقط رأس‌هایی که قانون فاصله را رعایت می‌کنند قابل انتخاب‌اند.",
                    selectable_tag="catan_vertex", selectable_ids=valid_settlement_vertices(state, viewer_user_id, setup=True),
                ))
            elif stage == "setup_road":
                interactions.append(self._selection_interaction(
                    action_id="place_initial_road", title="جاده اولیه را انتخاب کن",
                    help_text="جاده باید به آبادی‌ای که همین حالا ساختی متصل باشد.",
                    selectable_tag="catan_edge", selectable_ids=valid_road_edges(state, viewer_user_id, setup_anchor=state.vars.get("setup_anchor_vertex_id")),
                ))
            elif stage == "move_robber":
                ids = [hex_id for hex_id in state.vars.get("board", {}).get("hexes", {}) if hex_id != state.vars.get("robber_hex_id")]
                interactions.append(self._selection_interaction(
                    action_id="move_robber", title="راهزن را منتقل کن",
                    help_text="یک Hex غیر از محل فعلی راهزن را انتخاب کن.", selectable_tag="catan_hex", selectable_ids=ids,
                ))
            elif stage == "build_road":
                interactions.append(self._selection_interaction(
                    action_id="place_road", title="محل جاده را انتخاب کن",
                    help_text="فقط یال‌های آزاد متصل به شبکه تو فعال‌اند.", selectable_tag="catan_edge", selectable_ids=valid_road_edges(state, viewer_user_id),
                ))
            elif stage == "build_settlement":
                interactions.append(self._selection_interaction(
                    action_id="place_settlement", title="محل آبادی را انتخاب کن",
                    help_text="قانون فاصله و اتصال به جاده بررسی می‌شود.", selectable_tag="catan_vertex", selectable_ids=valid_settlement_vertices(state, viewer_user_id),
                ))
            elif stage == "build_city":
                ids = [
                    vertex_id for vertex_id, building in (state.vars.get("buildings") or {}).items()
                    if int(building["owner_id"]) == viewer_user_id and building["type"] == "settlement"
                ]
                interactions.append(self._selection_interaction(
                    action_id="place_city", title="آبادی قابل ارتقا را انتخاب کن",
                    help_text="شهر جایگزین یکی از آبادی‌های خودت می‌شود.", selectable_tag="catan_vertex", selectable_ids=ids,
                ))
        # Mutate only the privacy-safe scene copy: dim slots that are not legal.
        selectable_union = {entity_id for interaction in interactions for entity_id in interaction.get("selectable_ids", [])}
        has_selection = bool(interactions)
        for entity in scene.get("entities", []):
            if not has_selection:
                continue
            if any(tag in {"catan_vertex", "catan_edge", "catan_hex"} for tag in entity.get("tags") or []):
                entity.setdefault("properties", {})["interaction_enabled"] = entity.get("id") in selectable_union
        scene["interactions"] = interactions
        return scene

    def render_public_state(self, state) -> str:
        current = state.current_player()
        lines = [
            "🏝 Catan Base",
            "━━━━━━━━━━━━━━",
            f"Phase: {state.phase_id} / {state.vars.get('turn_stage')}",
            f"بازیکن فعال: {current.name if current else '-'}",
            f"تاس آخر: {' + '.join(map(str, state.vars.get('last_dice') or [0, 0]))}",
            "",
        ]
        for player in state.players.values():
            lines.append(
                f"• {player.name} ({player.vars.get('color_label', '')}): "
                f"{player.vars.get('visible_victory_points', 0)} امتیاز | "
                f"{player.vars.get('resource_card_count', 0)} منبع | "
                f"جاده {player.vars.get('longest_road_length', 0)}"
            )
        lines += ["", state.winner_text if state.ended else str(state.vars.get("last_event_text") or "")]
        return "\n".join(lines)
