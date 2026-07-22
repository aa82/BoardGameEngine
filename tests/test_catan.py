import json
import tempfile
import unittest
from pathlib import Path

from engine.persistence import SQLiteGameStore
from engine.runtime import GameRuntime
from games.catan.board import TOPOLOGY, generate_board
from games.catan.constants import BUILD_COSTS, RESOURCES, TERRAIN_COUNTS
from games.catan.game import CatanGame
from games.catan.rules import (
    bank_trade,
    distribute_production,
    longest_road_length,
    required_discard_count,
    resources,
    recompute_awards_and_victory,
    total_points,
    update_public_counts,
    valid_road_edges,
    valid_settlement_vertices,
)


CHAT_ID = 91200


def make_runtime(*, players=3, debug=True, store=None, seed=12345):
    runtime = GameRuntime(debug=debug, store=store)
    runtime.register_game(CatanGame())
    assert runtime.create_game(CHAT_ID, "catan", 1, "A").ok
    for user_id, name in [(2, "B"), (3, "C"), (4, "D")][: players - 1]:
        assert runtime.perform_action(CHAT_ID, user_id, name, "join_game").ok
    assert runtime.perform_action(CHAT_ID, 1, "A", "start_game", {"board_seed": seed}).ok
    return runtime


def complete_setup(runtime):
    state = runtime.get_game(CHAT_ID)
    while state.phase_id == "setup":
        user_id = state.current_player_id()
        vertex_id = valid_settlement_vertices(state, user_id, setup=True)[0]
        result = runtime.perform_action(
            CHAT_ID, user_id, state.players[user_id].name,
            "place_initial_settlement", {"selected_ids": [vertex_id]},
        )
        assert result.ok, result.message
        edge_id = valid_road_edges(state, user_id, setup_anchor=vertex_id)[0]
        result = runtime.perform_action(
            CHAT_ID, user_id, state.players[user_id].name,
            "place_initial_road", {"selected_ids": [edge_id]},
        )
        assert result.ok, result.message
    return state


def find_simple_path_edges(length):
    def walk(vertex, used_vertices, edges):
        if len(edges) == length:
            return list(edges)
        for edge_id in TOPOLOGY.vertex_edges[vertex]:
            a, b = TOPOLOGY.edge_vertices[edge_id]
            other = b if a == vertex else a
            if other in used_vertices:
                continue
            found = walk(other, used_vertices | {other}, edges + [edge_id])
            if found:
                return found
        return None

    for vertex in TOPOLOGY.vertex_positions:
        found = walk(vertex, {vertex}, [])
        if found:
            return found
    raise AssertionError("No simple path found")


class CatanBoardTests(unittest.TestCase):
    def test_topology_has_standard_counts_and_stable_ids(self):
        self.assertEqual(19, len(TOPOLOGY.hex_coords))
        self.assertEqual(54, len(TOPOLOGY.vertex_positions))
        self.assertEqual(72, len(TOPOLOGY.edge_vertices))
        self.assertEqual(30, len(TOPOLOGY.boundary_edges))
        self.assertEqual("h00", sorted(TOPOLOGY.hex_coords)[0])
        self.assertEqual("v00", sorted(TOPOLOGY.vertex_positions)[0])
        self.assertEqual("e00", sorted(TOPOLOGY.edge_vertices)[0])

    def test_seeded_board_is_deterministic_and_valid(self):
        first = generate_board(20260721)
        second = generate_board(20260721)
        other = generate_board(20260722)
        self.assertEqual(first, second)
        self.assertNotEqual(first["hexes"], other["hexes"])
        counts = {}
        for data in first["hexes"].values():
            counts[data["terrain"]] = counts.get(data["terrain"], 0) + 1
        self.assertEqual(TERRAIN_COUNTS, counts)
        desert = [hex_id for hex_id, data in first["hexes"].items() if data["terrain"] == "desert"]
        self.assertEqual(1, len(desert))
        self.assertIsNone(first["hexes"][desert[0]]["number"])
        self.assertEqual(desert[0], first["robber_hex_id"])
        self.assertEqual(9, len(first["ports"]))

    def test_six_and_eight_are_never_adjacent(self):
        for seed in range(1, 80):
            board = generate_board(seed)
            red = {hex_id for hex_id, data in board["hexes"].items() if data["number"] in {6, 8}}
            for hex_id in red:
                self.assertFalse(red.intersection(TOPOLOGY.hex_neighbors[hex_id]))


class CatanSetupAndRulesTests(unittest.TestCase):
    def test_snake_setup_and_second_settlement_resources(self):
        runtime = make_runtime(players=4, seed=44)
        state = runtime.get_game(CHAT_ID)
        self.assertEqual([1, 2, 3, 4, 4, 3, 2, 1], state.vars["setup_order"])
        complete_setup(runtime)
        self.assertEqual("playing", state.phase_id)
        self.assertEqual([1, 2, 3, 4], state.turn_order)
        self.assertEqual(8, len(state.vars["buildings"]))
        self.assertEqual(8, len(state.vars["roads"]))
        self.assertEqual(1, state.current_player_id())
        self.assertEqual("before_roll", state.vars["turn_stage"])
        self.assertEqual(19 * 5 - sum(p.vars["resource_card_count"] for p in state.players.values()), sum(state.vars["bank_resources"].values()))

    def test_distance_rule_blocks_neighbor_vertex(self):
        runtime = make_runtime(players=3)
        state = runtime.get_game(CHAT_ID)
        user_id = state.current_player_id()
        vertex = valid_settlement_vertices(state, user_id, setup=True)[0]
        self.assertTrue(runtime.perform_action(CHAT_ID, user_id, "A", "place_initial_settlement", {"selected_ids": [vertex]}).ok)
        for neighbor in TOPOLOGY.vertex_neighbors[vertex]:
            self.assertNotIn(neighbor, valid_settlement_vertices(state, 2, setup=True))

    def test_longest_road_handles_path_cycle_branch_and_block(self):
        runtime = make_runtime(players=3)
        state = runtime.get_game(CHAT_ID)
        chain = find_simple_path_edges(6)
        state.vars["roads"] = {edge: {"owner_id": 1, "entity_id": f"r_{edge}"} for edge in chain}
        state.vars["buildings"] = {}
        self.assertEqual(6, longest_road_length(state, 1))

        # A single opponent building on an internal chain vertex cuts traversal.
        a, b = TOPOLOGY.edge_vertices[chain[2]]
        next_edge = chain[3]
        junction = a if a in TOPOLOGY.edge_vertices[next_edge] else b
        state.vars["buildings"][junction] = {"owner_id": 2, "type": "settlement", "entity_id": "opp"}
        self.assertLess(longest_road_length(state, 1), 6)

        cycle = list(TOPOLOGY.hex_edges["h09"])
        state.vars["roads"] = {edge: {"owner_id": 1, "entity_id": f"r_{edge}"} for edge in cycle}
        state.vars["buildings"] = {}
        self.assertEqual(6, longest_road_length(state, 1))

    def test_production_and_official_bank_shortage(self):
        runtime = make_runtime(players=3, seed=99)
        state = runtime.get_game(CHAT_ID)
        target_hex = next((hid for hid, data in state.vars["board"]["hexes"].items() if data["number"] not in {None, 7}), None)
        data = state.vars["board"]["hexes"][target_hex]
        number, resource = data["number"], data["resource"]
        vertex_a, vertex_b = TOPOLOGY.hex_vertices[target_hex][:2]
        state.vars["buildings"] = {
            vertex_a: {"owner_id": 1, "type": "settlement", "entity_id": "a"},
            vertex_b: {"owner_id": 2, "type": "city", "entity_id": "b"},
        }
        state.vars["robber_hex_id"] = next(h for h in state.vars["board"]["hexes"] if h != target_hex)
        for p in state.players.values():
            p.private_vars["resources"] = {r: 0 for r in RESOURCES}
        state.vars["bank_resources"][resource] = 3
        result = distribute_production(state, number)
        self.assertEqual(1, result[1][resource])
        self.assertEqual(2, result[2][resource])
        self.assertEqual(0, state.vars["bank_resources"][resource])

        for p in state.players.values():
            p.private_vars["resources"] = {r: 0 for r in RESOURCES}
        state.vars["bank_resources"][resource] = 2
        result = distribute_production(state, number)
        self.assertNotIn(1, result)
        self.assertNotIn(2, result)
        self.assertEqual(2, state.vars["bank_resources"][resource])

    def test_required_discard_is_half_rounded_down(self):
        runtime = make_runtime(players=3)
        player = runtime.get_game(CHAT_ID).players[1]
        player.private_vars["resources"] = {r: 0 for r in RESOURCES}
        player.private_vars["resources"]["wood"] = 9
        self.assertEqual(4, required_discard_count(player))
        player.private_vars["resources"]["wood"] = 7
        self.assertEqual(0, required_discard_count(player))

    def test_bank_trade_uses_default_ratio_and_updates_both_sides(self):
        runtime = make_runtime(players=3)
        state = runtime.get_game(CHAT_ID)
        player = state.players[1]
        player.private_vars["resources"] = {r: 0 for r in RESOURCES}
        player.private_vars["resources"]["wood"] = 4
        state.vars["bank_resources"] = {r: 19 for r in RESOURCES}
        ratio = bank_trade(state, 1, "wood", "ore")
        self.assertEqual(4, ratio)
        self.assertEqual(0, resources(player)["wood"])
        self.assertEqual(1, resources(player)["ore"])
        self.assertEqual(23, state.vars["bank_resources"]["wood"])
        self.assertEqual(18, state.vars["bank_resources"]["ore"])

    def test_build_costs_match_base_game(self):
        self.assertEqual({"wood": 1, "brick": 1}, BUILD_COSTS["road"])
        self.assertEqual({"wood": 1, "brick": 1, "wool": 1, "grain": 1}, BUILD_COSTS["settlement"])
        self.assertEqual({"ore": 3, "grain": 2}, BUILD_COSTS["city"])
        self.assertEqual({"wool": 1, "grain": 1, "ore": 1}, BUILD_COSTS["development"])


class CatanRuntimePersistenceAndPrivacyTests(unittest.TestCase):
    def test_command_id_is_idempotent_and_stale_version_is_rejected(self):
        runtime = make_runtime(players=3)
        state = runtime.get_game(CHAT_ID)
        user_id = state.current_player_id()
        vertex = valid_settlement_vertices(state, user_id, setup=True)[0]
        payload = {"selected_ids": [vertex], "command_id": "same-command", "expected_state_version": state.vars.get("_state_version", 0)}
        first = runtime.perform_action(CHAT_ID, user_id, "A", "place_initial_settlement", payload)
        second = runtime.perform_action(CHAT_ID, user_id, "A", "place_initial_settlement", payload)
        self.assertTrue(first.ok)
        self.assertTrue(second.ok)
        self.assertEqual(1, len(state.vars["buildings"]))

        edge = valid_road_edges(state, user_id, setup_anchor=vertex)[0]
        stale = runtime.perform_action(
            CHAT_ID, user_id, "A", "place_initial_road",
            {"selected_ids": [edge], "command_id": "new-command", "expected_state_version": 0},
        )
        self.assertFalse(stale.ok)
        self.assertIn("تغییر کرده", stale.message)

    def test_private_resource_and_development_data_never_leak(self):
        runtime = make_runtime(players=3)
        state = runtime.get_game(CHAT_ID)
        secret = "PRIVATE_CARDS_MUST_NOT_LEAK_9f27"
        state.players[1].private_vars["secret_marker"] = secret
        state.players[1].private_vars["resources"]["ore"] = 7
        dev_id = state.vars["development_deck"][0]
        state.players[1].private_vars["development_cards"].append(dev_id)
        view_other = runtime.get_player_view(CHAT_ID, 2)
        encoded = json.dumps(view_other, ensure_ascii=False)
        self.assertNotIn(secret, encoded)
        self.assertNotIn(dev_id, encoded)
        self.assertNotIn('"resources"', encoded)

    def test_board_coordinates_stay_identical_after_action(self):
        runtime = make_runtime(players=3, debug=True)
        state = complete_setup(runtime)
        before = {
            entity_id: dict(entity.properties.get("placement") or {})
            for entity_id, entity in state.entities.items()
            if entity_id.startswith(("h", "v", "e"))
        }
        force = runtime.perform_action(CHAT_ID, 1, "A", "debug_force_dice", {"die1": 2, "die2": 2})
        self.assertTrue(force.ok)
        roll = runtime.perform_action(CHAT_ID, 1, "A", "roll_dice")
        self.assertTrue(roll.ok)
        after = {
            entity_id: dict(entity.properties.get("placement") or {})
            for entity_id, entity in state.entities.items()
            if entity_id.startswith(("h", "v", "e"))
        }
        self.assertEqual(before, after)

    def test_sqlite_reload_preserves_seed_board_and_stage(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "games.sqlite3"
            store = SQLiteGameStore(path)
            runtime = make_runtime(players=3, store=store, seed=314159)
            state = runtime.get_game(CHAT_ID)
            first_board = json.dumps(state.vars["board"], ensure_ascii=False, sort_keys=True)
            first_stage = state.vars["turn_stage"]

            restored = GameRuntime(store=SQLiteGameStore(path))
            restored.register_game(CatanGame())
            self.assertEqual(1, restored.restore_games())
            loaded = restored.get_game(CHAT_ID)
            self.assertEqual(314159, loaded.vars["board_seed"])
            self.assertEqual(first_stage, loaded.vars["turn_stage"])
            self.assertEqual(first_board, json.dumps(loaded.vars["board"], ensure_ascii=False, sort_keys=True))


class CatanRobberTradeAndDevelopmentTests(unittest.TestCase):
    def test_seven_requires_private_discard_then_robber_move_and_theft(self):
        runtime = make_runtime(players=3, debug=True, seed=777)
        state = complete_setup(runtime)
        for player in state.players.values():
            player.private_vars["resources"] = {resource: 0 for resource in RESOURCES}
        state.players[1].private_vars["resources"]["wood"] = 9
        state.players[2].private_vars["resources"]["brick"] = 8
        state.players[3].private_vars["resources"]["ore"] = 1
        update_public_counts(state)

        self.assertTrue(runtime.perform_action(CHAT_ID, 1, "A", "debug_force_dice", {"die1": 3, "die2": 4}).ok)
        self.assertTrue(runtime.perform_action(CHAT_ID, 1, "A", "roll_dice").ok)
        self.assertEqual("discard", state.vars["turn_stage"])
        self.assertEqual(4, state.players[1].private_vars["discard_required"])
        self.assertEqual(4, state.players[2].private_vars["discard_required"])
        self.assertEqual(0, state.players[3].private_vars["discard_required"])

        self.assertTrue(runtime.perform_action(CHAT_ID, 1, "A", "discard_resources", {"wood": 4}).ok)
        self.assertEqual("discard", state.vars["turn_stage"])
        self.assertTrue(runtime.perform_action(CHAT_ID, 2, "B", "discard_resources", {"brick": 4}).ok)
        self.assertEqual("move_robber", state.vars["turn_stage"])

        # Put player B beside a target hex and guarantee one card to steal.
        target_hex = next(h for h in state.vars["board"]["hexes"] if h != state.vars["robber_hex_id"])
        target_vertex = TOPOLOGY.hex_vertices[target_hex][0]
        state.vars["buildings"][target_vertex] = {"owner_id": 2, "type": "settlement", "entity_id": "victim_building"}
        before_thief = sum(resources(state.players[1]).values())
        before_victim = sum(resources(state.players[2]).values())
        moved = runtime.perform_action(CHAT_ID, 1, "A", "move_robber", {"selected_ids": [target_hex]})
        self.assertTrue(moved.ok, moved.message)
        self.assertEqual("steal", state.vars["turn_stage"])
        stolen = runtime.perform_action(CHAT_ID, 1, "A", "steal_resource", {"victim_id": 2})
        self.assertTrue(stolen.ok, stolen.message)
        self.assertEqual(before_thief + 1, sum(resources(state.players[1]).values()))
        self.assertEqual(before_victim - 1, sum(resources(state.players[2]).values()))
        self.assertEqual("action", state.vars["turn_stage"])
        public_text = state.vars["last_event_text"]
        self.assertNotIn("آجر", public_text)
        self.assertNotIn("چوب", public_text)
        private_1 = [m.text for m in runtime.get_visible_messages(CHAT_ID, 1) if m.is_private]
        self.assertTrue(any("دزدیدی" in text for text in private_1))

    def test_player_trade_is_revalidated_and_atomic(self):
        runtime = make_runtime(players=3)
        state = complete_setup(runtime)
        state.vars["turn_stage"] = "action"
        for player in state.players.values():
            player.private_vars["resources"] = {resource: 0 for resource in RESOURCES}
        state.players[1].private_vars["resources"]["wood"] = 1
        state.players[2].private_vars["resources"]["ore"] = 1
        update_public_counts(state)

        offer = runtime.perform_action(CHAT_ID, 1, "A", "create_trade_offer", {
            "target_user_id": 2, "give_wood": 1, "want_ore": 1,
        })
        self.assertTrue(offer.ok, offer.message)
        self.assertTrue(runtime.perform_action(CHAT_ID, 2, "B", "accept_trade").ok)
        final = runtime.perform_action(CHAT_ID, 1, "A", "finalize_trade", {"partner_id": 2})
        self.assertTrue(final.ok, final.message)
        self.assertEqual(1, resources(state.players[1])["ore"])
        self.assertEqual(1, resources(state.players[2])["wood"])
        self.assertIsNone(state.vars["pending_trade"])

        # A second offer becomes invalid if the partner spends the requested card.
        state.players[1].private_vars["resources"]["wood"] = 1
        state.players[2].private_vars["resources"]["ore"] = 1
        self.assertTrue(runtime.perform_action(CHAT_ID, 1, "A", "create_trade_offer", {
            "target_user_id": 2, "give_wood": 1, "want_ore": 1,
        }).ok)
        self.assertTrue(runtime.perform_action(CHAT_ID, 2, "B", "accept_trade").ok)
        state.players[2].private_vars["resources"]["ore"] = 0
        before = dict(resources(state.players[1]))
        rejected = runtime.perform_action(CHAT_ID, 1, "A", "finalize_trade", {"partner_id": 2})
        self.assertFalse(rejected.ok)
        self.assertEqual(before, resources(state.players[1]))

    def _give_dev_card(self, state, user_id, card_type, *, new=False):
        card_id = next(
            entity.entity_id for entity in state.entities.values()
            if entity.properties.get("development_type") == card_type
            and entity.entity_id not in {cid for p in state.players.values() for cid in p.private_vars.get("development_cards", [])}
        )
        state.players[user_id].private_vars["development_cards"].append(card_id)
        if new:
            state.players[user_id].private_vars["new_development_cards"].append(card_id)
        update_public_counts(state)
        return card_id

    def test_new_development_card_cannot_be_played_same_turn(self):
        runtime = make_runtime(players=3)
        state = complete_setup(runtime)
        state.vars["turn_stage"] = "action"
        self._give_dev_card(state, 1, "knight", new=True)
        denied = runtime.perform_action(CHAT_ID, 1, "A", "play_knight")
        self.assertFalse(denied.ok)
        state.players[1].private_vars["new_development_cards"] = []
        allowed = runtime.perform_action(CHAT_ID, 1, "A", "play_knight")
        self.assertTrue(allowed.ok, allowed.message)
        self.assertEqual("move_robber", state.vars["turn_stage"])
        self.assertEqual(1, state.players[1].vars["played_knights"])

    def test_year_of_plenty_monopoly_and_road_building(self):
        runtime = make_runtime(players=3)
        state = complete_setup(runtime)
        state.vars["turn_stage"] = "action"
        self._give_dev_card(state, 1, "year_of_plenty")
        ore_before = resources(state.players[1])["ore"]
        grain_before = resources(state.players[1])["grain"]
        year = runtime.perform_action(CHAT_ID, 1, "A", "play_year_of_plenty", {"resource_a": "ore", "resource_b": "grain"})
        self.assertTrue(year.ok, year.message)
        self.assertEqual(ore_before + 1, resources(state.players[1])["ore"])
        self.assertEqual(grain_before + 1, resources(state.players[1])["grain"])

        # New turn for testing another action card.
        state.players[1].vars["has_played_dev_this_turn"] = False
        self._give_dev_card(state, 1, "monopoly")
        resources(state.players[1])["wool"] = 0
        resources(state.players[2])["wool"] = 3
        resources(state.players[3])["wool"] = 2
        mono = runtime.perform_action(CHAT_ID, 1, "A", "play_monopoly", {"resource": "wool"})
        self.assertTrue(mono.ok, mono.message)
        self.assertEqual(5, resources(state.players[1])["wool"])
        self.assertEqual(0, resources(state.players[2])["wool"])
        self.assertEqual(0, resources(state.players[3])["wool"])

        state.players[1].vars["has_played_dev_this_turn"] = False
        self._give_dev_card(state, 1, "road_building")
        road_card = runtime.perform_action(CHAT_ID, 1, "A", "play_road_building")
        self.assertTrue(road_card.ok, road_card.message)
        self.assertEqual("build_road", state.vars["turn_stage"])
        first_edge = valid_road_edges(state, 1)[0]
        self.assertTrue(runtime.perform_action(CHAT_ID, 1, "A", "place_road", {"selected_ids": [first_edge]}).ok)
        second_edge = valid_road_edges(state, 1)[0]
        self.assertTrue(runtime.perform_action(CHAT_ID, 1, "A", "place_road", {"selected_ids": [second_edge]}).ok)
        self.assertEqual("action", state.vars["turn_stage"])

    def test_largest_army_tie_retention_and_hidden_victory_points(self):
        runtime = make_runtime(players=3)
        state = complete_setup(runtime)
        state.players[1].vars["played_knights"] = 3
        recompute_awards_and_victory(state)
        self.assertEqual(1, state.vars["largest_army_holder_id"])
        state.players[2].vars["played_knights"] = 3
        recompute_awards_and_victory(state)
        self.assertEqual(1, state.vars["largest_army_holder_id"])
        state.players[2].vars["played_knights"] = 4
        recompute_awards_and_victory(state)
        self.assertEqual(2, state.vars["largest_army_holder_id"])

        vp_id = self._give_dev_card(state, 1, "victory_point")
        state.players[1].private_vars.setdefault("victory_point_card_ids", []).append(vp_id)
        visible = state.players[1].vars["visible_victory_points"]
        self.assertEqual(visible + 1, total_points(state, 1))


class CatanTransactionTests(unittest.TestCase):
    def test_store_failure_rolls_back_live_state(self):
        runtime = make_runtime(players=3)
        state = runtime.get_game(CHAT_ID)
        user_id = state.current_player_id()
        vertex = valid_settlement_vertices(state, user_id, setup=True)[0]

        class FailingStore:
            def save_state(self, _state):
                raise OSError("simulated disk failure")

        runtime.store = FailingStore()
        result = runtime.perform_action(CHAT_ID, user_id, "A", "place_initial_settlement", {"selected_ids": [vertex]})
        self.assertFalse(result.ok)
        self.assertEqual({}, state.vars["buildings"])
        self.assertEqual("setup_settlement", state.vars["turn_stage"])
        self.assertIn("Rollback", result.message)


if __name__ == "__main__":
    unittest.main()

class CatanEndGamePresentationAndAssetTests(unittest.TestCase):
    def test_victory_at_ten_points_and_end_screen_reveals_summary(self):
        runtime = make_runtime(players=3, seed=9090)
        state = complete_setup(runtime)
        player = state.players[1]
        # Four cities (8 VP) plus Largest Army (2 VP) reach the official target.
        vertices = list(TOPOLOGY.vertex_positions)[:4]
        state.vars["buildings"] = {
            vertex_id: {"owner_id": 1, "type": "city", "entity_id": f"city_{index}"}
            for index, vertex_id in enumerate(vertices)
        }
        player.vars["played_knights"] = 3
        recompute_awards_and_victory(state, active_user_id=1)
        self.assertTrue(state.ended)
        self.assertEqual([1], state.winner_ids)
        self.assertGreaterEqual(total_points(state, 1), 10)

        view = runtime.get_player_view(CHAT_ID, 1, include_unavailable_actions=True)
        encoded = json.dumps(view, ensure_ascii=False)
        self.assertIn("نتیجه نهایی بازی", encoded)
        self.assertIn("شوالیه", encoded)
        self.assertIn("بزرگ‌ترین ارتش", encoded)

    def test_catan_actions_are_recorded_with_readable_public_log(self):
        runtime = make_runtime(players=3, seed=8181)
        state = runtime.get_game(CHAT_ID)
        action_logs = [item for item in state.logs if item.get("type") == "catan_action"]
        self.assertTrue(action_logs)
        latest = action_logs[-1]["data"]
        self.assertEqual("start_game", latest["action_id"])
        self.assertEqual(1, latest["actor_user_id"])
        self.assertIn("revision", latest)

    def test_catan_svg_asset_is_served_without_cache(self):
        from tools.gui_debugger.app import create_app
        from tools.gui_debugger.session import GuiDebugSession

        with tempfile.TemporaryDirectory() as tmp:
            session = GuiDebugSession(Path(tmp) / "debug.sqlite3")
            app = create_app(session)
            response = app.test_client().get("/game-assets/catan/forest.svg")
            self.assertEqual(200, response.status_code)
            self.assertIn("image/svg", response.content_type)
            self.assertIn("no-store", response.headers.get("Cache-Control", ""))
