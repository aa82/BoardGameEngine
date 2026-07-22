import random
import threading
import unittest
from itertools import combinations
from pathlib import Path

from engine.runtime import GameRuntime
from games.set.game import SetGame
from games.set.blueprint_nodes import first_available_set, is_set_cards


class DummyCtx:
    def __init__(self, state):
        self.state = state


class SetGameTests(unittest.TestCase):
    def make_runtime(self, seed: int, *, player_count: int = 1):
        random.seed(seed)
        runtime = GameRuntime(debug=True)
        runtime.register_game(SetGame())
        runtime.create_game(4242, "set", 1, "P1")
        for user_id in range(2, player_count + 1):
            join = runtime.perform_action(4242, user_id, f"P{user_id}", "join_game")
            self.assertTrue(join.ok, msg=join.message)
        start = runtime.perform_action(4242, 1, "P1", "start_game")
        self.assertTrue(start.ok, msg=start.message)
        return runtime

    @staticmethod
    def invalid_combo(state):
        for combo in combinations(list(state.vars["table_card_ids"]), 3):
            if not is_set_cards([state.entities[card_id] for card_id in combo]):
                return list(combo)
        raise AssertionError("Expected an invalid three-card combination")

    def call_set(self, runtime, user_id=1):
        result = runtime.perform_action(4242, user_id, f"P{user_id}", "call_set")
        self.assertTrue(result.ok, msg=result.message)
        return runtime.get_game(4242)

    def submit(self, runtime, cards, user_id=1):
        state = runtime.get_game(4242)
        return runtime.perform_action(4242, user_id, f"P{user_id}", "submit_set", {
            "card_a": cards[0],
            "card_b": cards[1],
            "card_c": cards[2],
            "table_revision": state.vars["table_revision"],
            "claim_token": state.vars["claim_token"],
        })

    def scene(self, runtime, user_id=1):
        view = runtime.get_player_view(4242, user_id)
        return next(item for item in view["components"] if item.get("type") == "component_scene")

    def test_generates_81_svg_assets(self):
        self.assertEqual(len(list(Path("games/set/assets").glob("*.svg"))), 81)

    def test_start_game_deals_12_cards_and_has_two_engine_interactions(self):
        runtime = self.make_runtime(seed=2, player_count=3)
        state = runtime.get_game(4242)
        self.assertEqual(len(state.vars["table_card_ids"]), 12)
        self.assertEqual(len(state.entities["main_deck"].properties["card_ids"]), 69)
        scene = self.scene(runtime)
        kinds = {item["kind"] for item in scene["interactions"]}
        self.assertEqual(kinds, {"action", "vote"})
        self.assertEqual(scene["handled_action_ids"], ["call_set", "update_claim_selection", "submit_set", "vote_deal_three"])

    def test_first_player_to_call_set_owns_five_second_lock(self):
        runtime = self.make_runtime(seed=2, player_count=2)
        barrier = threading.Barrier(3)
        results = []
        result_lock = threading.Lock()

        def call(user_id):
            barrier.wait()
            result = runtime.perform_action(4242, user_id, f"P{user_id}", "call_set")
            with result_lock:
                results.append((user_id, result))

        threads = [threading.Thread(target=call, args=(1,)), threading.Thread(target=call, args=(2,))]
        for thread in threads:
            thread.start()
        barrier.wait()
        for thread in threads:
            thread.join(timeout=3)

        self.assertEqual(sum(result.ok for _, result in results), 1)
        winner_id = next(user_id for user_id, result in results if result.ok)
        state = runtime.get_game(4242)
        self.assertEqual(state.vars["active_claim_user_id"], winner_id)
        owner_interactions = self.scene(runtime, winner_id)["interactions"]
        other_interactions = self.scene(runtime, 1 if winner_id == 2 else 2)["interactions"]
        self.assertEqual([item["kind"] for item in owner_interactions], ["vote", "selection"])
        self.assertEqual([item["kind"] for item in other_interactions], ["vote", "status"])

    def test_valid_selection_scores_and_only_table_cards_render(self):
        runtime = self.make_runtime(seed=2)
        state = self.call_set(runtime)
        combo = first_available_set(DummyCtx(state))
        result = self.submit(runtime, combo)
        self.assertTrue(result.ok, msg=result.message)
        self.assertIn("یک امتیاز گرفتی", result.message)
        state = runtime.get_game(4242)
        self.assertEqual(state.players[1].vars["score"], 1)
        scene = self.scene(runtime)
        visible_cards = [item for item in scene["entities"] if item["type"] == "card"]
        self.assertEqual({item["id"] for item in visible_cards}, set(state.vars["table_card_ids"]))
        self.assertEqual(len(visible_cards), 12)
        self.assertTrue(set(combo).isdisjoint({item["id"] for item in visible_cards}))

    def test_invalid_selection_costs_one_point(self):
        runtime = self.make_runtime(seed=2)
        self.call_set(runtime)
        result = self.submit(runtime, self.invalid_combo(runtime.get_game(4242)))
        self.assertTrue(result.ok, msg=result.message)
        self.assertIn("صفر", result.message)
        self.assertEqual(runtime.get_game(4242).players[1].vars["score"], 0)

    def test_timeout_costs_one_point(self):
        runtime = self.make_runtime(seed=2)
        self.call_set(runtime)
        state = runtime.get_game(4242)
        state.vars["claim_deadline"] = 0.0
        for suspension in state.private_vars.get("_blueprint_suspensions", []):
            if (suspension.get("wait") or {}).get("type") == "timer":
                suspension["wait"]["resume_at"] = 0.0
        self.assertGreaterEqual(runtime.process_due_blueprint_timers(), 1)
        self.assertEqual(runtime.get_game(4242).players[1].vars["score"], 0)

    def test_three_more_cards_require_unanimous_votes(self):
        runtime = self.make_runtime(seed=2, player_count=3)
        before_revision = runtime.get_game(4242).vars["table_revision"]
        self.assertTrue(runtime.perform_action(4242, 1, "P1", "vote_deal_three").ok)
        self.assertTrue(runtime.perform_action(4242, 2, "P2", "vote_deal_three").ok)
        self.assertEqual(len(runtime.get_game(4242).vars["table_card_ids"]), 12)
        view = self.scene(runtime, 3)
        vote = next(item for item in view["interactions"] if item["kind"] == "vote")
        self.assertEqual(vote["votes"], 2)
        self.assertEqual(vote["required"], 3)
        final = runtime.perform_action(4242, 3, "P3", "vote_deal_three")
        self.assertTrue(final.ok, msg=final.message)
        state = runtime.get_game(4242)
        self.assertEqual(len(state.vars["table_card_ids"]), 15)
        self.assertEqual(state.vars["deal_three_votes"], [])
        self.assertGreater(state.vars["table_revision"], before_revision)


    def test_claim_selection_is_shared_with_every_player(self):
        runtime = self.make_runtime(seed=2, player_count=2)
        state = self.call_set(runtime, user_id=1)
        cards = list(state.vars["table_card_ids"][:2])
        synced = runtime.perform_action(4242, 1, "P1", "update_claim_selection", {
            "selected_card_ids": cards,
            "table_revision": state.vars["table_revision"],
            "claim_token": state.vars["claim_token"],
        })
        self.assertTrue(synced.ok, msg=synced.message)
        owner_scene = self.scene(runtime, 1)
        other_scene = self.scene(runtime, 2)
        self.assertEqual(owner_scene["shared_selected_ids"], cards)
        self.assertEqual(other_scene["shared_selected_ids"], cards)
        selection = next(item for item in owner_scene["interactions"] if item["kind"] == "selection")
        self.assertEqual(selection["selected_ids"], cards)
        status = next(item for item in other_scene["interactions"] if item["kind"] == "status")
        self.assertIn("2/3", status["help"])

    def test_last_successful_set_is_exposed_below_board(self):
        runtime = self.make_runtime(seed=2)
        state = self.call_set(runtime)
        combo = first_available_set(DummyCtx(state))
        result = self.submit(runtime, combo)
        self.assertTrue(result.ok, msg=result.message)
        scene = self.scene(runtime)
        self.assertEqual(scene["last_set"]["player_name"], "P1")
        self.assertEqual([item["id"] for item in scene["last_set"]["cards"]], combo)

    def test_unanimous_vote_reports_if_set_existed_before_deal(self):
        runtime = self.make_runtime(seed=2, player_count=2)
        state = runtime.get_game(4242)
        expected = bool(first_available_set(DummyCtx(state)))
        self.assertTrue(runtime.perform_action(4242, 1, "P1", "vote_deal_three").ok)
        final = runtime.perform_action(4242, 2, "P2", "vote_deal_three")
        self.assertTrue(final.ok, msg=final.message)
        state = runtime.get_game(4242)
        self.assertEqual(state.vars["last_vote_had_set"], expected)
        self.assertIn("وجود داشت" if expected else "وجود نداشت", state.vars["last_vote_result_text"])

    def test_card_layout_preserves_portrait_ratio(self):
        runtime = self.make_runtime(seed=2)
        state = runtime.get_game(4242)
        board = state.entities["table_board"]
        board_ratio = float(board.properties["appearance"]["aspect_ratio"])
        card = state.entities[state.vars["table_card_ids"][0]]
        placement = card.properties["placement"]
        pixel_ratio = (float(placement["width"]) / float(placement["height"])) * board_ratio
        self.assertAlmostEqual(pixel_ratio, 2 / 3, delta=0.03)

    def test_duplicate_vote_is_rejected(self):
        runtime = self.make_runtime(seed=2, player_count=2)
        self.assertTrue(runtime.perform_action(4242, 1, "P1", "vote_deal_three").ok)
        duplicate = runtime.perform_action(4242, 1, "P1", "vote_deal_three")
        self.assertFalse(duplicate.ok)
        self.assertIn("قبلاً", duplicate.message)

    def test_migration_removes_stale_floating_card(self):
        runtime = self.make_runtime(seed=2)
        state = runtime.get_game(4242)
        stale_id = next(card_id for card_id in state.entities if "__card_" in card_id and card_id not in state.vars["table_card_ids"])
        stale = state.entities[stale_id]
        stale.zone_id = None
        stale.properties["board_id"] = "table_board"
        stale.properties["placement"] = {"x": 0, "y": 0, "width": 18, "height": 26}
        stale.properties["renderable"] = True
        changed = runtime.game_defs["set"].migrate_state(state)
        self.assertTrue(changed)
        self.assertFalse(stale.properties["renderable"])
        self.assertEqual(stale.properties["placement"], {})
        scene = self.scene(runtime)
        self.assertNotIn(stale_id, {item["id"] for item in scene["entities"]})


    def test_selection_revision_prevents_stale_overwrite(self):
        runtime = self.make_runtime(seed=2, player_count=2)
        state = self.call_set(runtime, user_id=1)
        cards = list(state.vars["table_card_ids"][:2])
        newest = runtime.perform_action(4242, 1, "P1", "update_claim_selection", {
            "selected_card_ids": cards,
            "table_revision": state.vars["table_revision"],
            "claim_token": state.vars["claim_token"],
            "selection_revision": 3,
        })
        self.assertTrue(newest.ok, msg=newest.message)
        stale = runtime.perform_action(4242, 1, "P1", "update_claim_selection", {
            "selected_card_ids": cards[:1],
            "table_revision": state.vars["table_revision"],
            "claim_token": state.vars["claim_token"],
            "selection_revision": 2,
        })
        self.assertTrue(stale.ok, msg=stale.message)
        current = runtime.get_game(4242)
        self.assertEqual(current.vars["claim_selected_card_ids"], cards)
        self.assertEqual(current.vars["claim_selection_revision"], 3)

    def test_call_set_and_partial_vote_do_not_move_cards(self):
        runtime = self.make_runtime(seed=2, player_count=2)
        state = runtime.get_game(4242)
        before_ids = list(state.vars["table_card_ids"])
        before = {card_id: dict(state.entities[card_id].properties["placement"]) for card_id in before_ids}
        self.assertTrue(runtime.perform_action(4242, 1, "P1", "vote_deal_three").ok)
        after_vote = runtime.get_game(4242)
        self.assertEqual(after_vote.vars["table_card_ids"], before_ids)
        self.assertEqual({card_id: after_vote.entities[card_id].properties["placement"] for card_id in before_ids}, before)
        self.assertTrue(runtime.perform_action(4242, 1, "P1", "call_set").ok)
        after_call = runtime.get_game(4242)
        self.assertEqual(after_call.vars["table_card_ids"], before_ids)
        self.assertEqual({card_id: after_call.entities[card_id].properties["placement"] for card_id in before_ids}, before)


    def test_third_shared_selection_is_validated_automatically(self):
        runtime = self.make_runtime(seed=2)
        state = self.call_set(runtime)
        combo = first_available_set(DummyCtx(state))
        result = runtime.perform_action(4242, 1, "P1", "update_claim_selection", {
            "selected_card_ids": combo,
            "table_revision": state.vars["table_revision"],
            "claim_token": state.vars["claim_token"],
            "selection_revision": 3,
        })
        self.assertTrue(result.ok, msg=result.message)
        self.assertIn("یک امتیاز گرفتی", result.message)
        current = runtime.get_game(4242)
        self.assertIsNone(current.vars["active_claim_user_id"])
        self.assertEqual(current.players[1].vars["score"], 1)
        self.assertEqual(current.vars["last_set_card_ids"], combo)
        self.assertTrue(set(combo).isdisjoint(set(current.vars["table_card_ids"])))

    def test_third_invalid_selection_is_penalized_automatically(self):
        runtime = self.make_runtime(seed=2)
        state = self.call_set(runtime)
        combo = self.invalid_combo(state)
        result = runtime.perform_action(4242, 1, "P1", "update_claim_selection", {
            "selected_card_ids": combo,
            "table_revision": state.vars["table_revision"],
            "claim_token": state.vars["claim_token"],
            "selection_revision": 3,
        })
        self.assertTrue(result.ok, msg=result.message)
        self.assertIn("صفر", result.message)
        current = runtime.get_game(4242)
        self.assertIsNone(current.vars["active_claim_user_id"])
        self.assertEqual(current.players[1].vars["score"], 0)

    def test_set_scene_uses_auto_submit_without_confirmation_button(self):
        runtime = self.make_runtime(seed=2)
        self.call_set(runtime)
        selection = next(item for item in self.scene(runtime)["interactions"] if item["kind"] == "selection")
        self.assertTrue(selection["auto_submit"])
        self.assertNotIn("submit_label", selection)
        js = Path("tools/gui_debugger/static/miniapp.js").read_text(encoding="utf-8")
        self.assertIn('data-auto-submit="${autoSubmit ? "1" : "0"}"', js)
        self.assertIn('snapshot.autoSubmit', js)
        self.assertIn('immediate:autoSubmit', js)

    def test_frontend_coalesces_rapid_taps_and_keeps_cards_stationary(self):
        js = Path("tools/gui_debugger/static/miniapp.js").read_text(encoding="utf-8")
        css = Path("tools/gui_debugger/static/miniapp.css").read_text(encoding="utf-8")
        self.assertIn("selectionSyncPending", js)
        self.assertIn("selectionClientRevision", js)
        self.assertIn("setTimeout(() => { void flushPhysicalSelectionSync(); }, 70)", js)
        self.assertIn("deferredRealtimeRefresh", js)
        self.assertIn("capturePhysicalBoardAnchor", js)
        self.assertIn("versionedAssetUrl", js)
        self.assertIn('component.client_build && entity.type === "deck"', js)
        self.assertIn("transform:none!important", css)
        self.assertIn(".set-scene-card .engine-interactions", css)

    def test_squiggle_assets_use_clean_non_self_intersecting_path(self):
        assets = list(Path("games/set/assets").glob("card_*_squiggle_*.svg"))
        self.assertEqual(len(assets), 27)
        for asset in assets:
            svg = asset.read_text(encoding="utf-8")
            self.assertIn('id="shape"', svg)
            self.assertIn('M 52 18 C 66 4', svg)
            self.assertNotIn('M 72.80 79.20 C 58.64 62.40', svg)

    def test_frontend_uses_engine_dispatcher_not_set_specific_listener(self):
        js = Path("tools/gui_debugger/static/miniapp.js").read_text(encoding="utf-8")
        css = Path("tools/gui_debugger/static/miniapp.css").read_text(encoding="utf-8")
        self.assertIn("handleEngineInteractionClick", js)
        self.assertIn('document.addEventListener("click", handleEngineInteractionClick, true)', js)
        self.assertIn("data-engine-action", js)
        self.assertIn("engine-vote-interaction", js)
        self.assertNotIn("function callSet(button)", js)
        self.assertIn("pointer-events:auto", css)


if __name__ == "__main__":
    unittest.main()
