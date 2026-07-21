from __future__ import annotations

import json
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from engine.components import ComponentLibrary
from engine.blueprint.models import BlueprintGraph
from engine.blueprint.runtime import BlueprintExecutor, validate_graph
from engine.context import ActionContext
from engine.persistence import SQLiteGameStore
from engine.state import GameState, PlayerState
from tools.gui_debugger.app import create_app


class PhysicalComponentLibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.library_path = self.root / "components.json"
        self.library_path.write_text(json.dumps({
            "version": "1.0",
            "components": [
                {
                    "component_id": "main_board", "component_type": "board", "label": "Main Board",
                    "appearance": {"background": "#223344", "aspect_ratio": 1.5},
                },
                {
                    "component_id": "table_zone", "component_type": "zone", "label": "Table",
                    "board_id": "main_board", "placement": {"x": 5, "y": 5, "width": 90, "height": 90},
                },
                {
                    "component_id": "hero_piece", "component_type": "piece", "label": "Hero",
                    "zone_id": "table_zone", "board_id": "main_board", "quantity": 2,
                    "appearance": {"icon": "♟"},
                },
                {
                    "component_id": "treasure_card", "component_type": "card", "label": "Treasure",
                    "prototype_only": True, "spawn_on_start": False,
                    "properties": {"value": 2},
                },
                {
                    "component_id": "trap_card", "component_type": "card", "label": "Trap",
                    "prototype_only": True, "spawn_on_start": False,
                    "properties": {"value": -1},
                },
                {
                    "component_id": "event_deck", "component_type": "deck", "label": "Event Deck",
                    "deck_cards": [
                        {"card_id": "treasure_card", "quantity": 2},
                        {"card_id": "trap_card", "quantity": 1},
                    ],
                },
                {
                    "component_id": "custom_die", "component_type": "dice", "label": "Custom Die",
                    "faces": [
                        {"label": "Gold", "value": "gold", "icon": "🪙", "weight": 2},
                        {"label": "Trap", "value": "trap", "icon": "⚠", "weight": 1},
                    ],
                },
            ],
        }, ensure_ascii=False), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def make_state(self, chat_id: int) -> GameState:
        return GameState(
            game_id=f"game-{chat_id}", chat_id=chat_id, game_type="component_test",
            host_user_id=1, host_name="P1", players={1: PlayerState(1, "P1")},
        )

    def test_definitions_create_fresh_but_persistent_physical_instances(self):
        library = ComponentLibrary.load(self.library_path)
        self.assertEqual(library.validate(), [])

        first = self.make_state(1101)
        library.instantiate_all(first)
        self.assertIn("main_board", first.entities)
        self.assertIn("hero_piece_1", first.entities)
        self.assertIn("hero_piece_2", first.entities)
        deck = first.entities["event_deck"]
        original = list(deck.properties["card_ids"])
        self.assertEqual(len(original), 3)
        self.assertEqual(deck.properties["original_order"], original)
        self.assertTrue(all(first.entities[card_id].zone_id == "event_deck" for card_id in original))

        # Mutating one running game must mutate the physical object, not its definition.
        shuffled = list(reversed(original))
        expected_remaining = shuffled[1:]
        deck.properties["card_ids"] = list(shuffled)
        deck.properties["shuffle_count"] = 1
        drawn = deck.properties["card_ids"].pop(0)
        deck.properties["drawn_ids"].append(drawn)
        first.entities[drawn].zone_id = "table_zone"

        store = SQLiteGameStore(self.root / "games.sqlite3")
        store.save_state(first)
        restored = store.load_all()[0]
        restored_deck = restored.entities["event_deck"]
        self.assertEqual(restored_deck.properties["card_ids"], expected_remaining)
        self.assertEqual(restored_deck.properties["drawn_ids"], [drawn])
        self.assertEqual(restored.entities[drawn].zone_id, "table_zone")

        # A separate game receives a brand-new physical deck in original order.
        second = self.make_state(1102)
        library.instantiate_all(second)
        second_deck = second.entities["event_deck"]
        self.assertEqual(second_deck.properties["card_ids"], second_deck.properties["original_order"])
        self.assertEqual(second_deck.properties["drawn_ids"], [])
        self.assertIsNot(second_deck.properties["card_ids"], deck.properties["card_ids"])
        self.assertNotEqual(second_deck.properties["card_ids"], original)
        second_definitions = [second.entities[card_id].properties["definition_id"] for card_id in second_deck.properties["card_ids"]]
        self.assertEqual(second_definitions, ["treasure_card", "treasure_card", "trap_card"])
        # The template file is still unchanged.
        reloaded = ComponentLibrary.load(self.library_path)
        self.assertEqual(reloaded.definition("event_deck").deck_cards[0]["quantity"], 2)

    def test_shuffle_and_draw_nodes_reuse_the_same_physical_deck(self):
        from engine.runtime import GameRuntime
        from games.simple_race.game import SimpleRaceGame

        library = ComponentLibrary.load(self.library_path)
        game = SimpleRaceGame()
        game.blueprint_package.component_library = library
        game.blueprint_executor = BlueprintExecutor(game.blueprint_package, game.blueprint_registry)
        runtime = GameRuntime(debug=True)
        runtime.register_game(game)
        runtime.create_game(1151, game.game_id, 1, "P1")
        state = runtime.get_game(1151)
        ctx = ActionContext(state=state, game_def=game, actor_user_id=1, actor_name="P1")

        shuffle_graph = BlueprintGraph.from_dict({
            "graph_id": "physical_shuffle", "title": "Physical Shuffle", "kind": "procedure",
            "nodes": [
                {"id": "entry", "type_id": "graph.input"},
                {"id": "deck", "type_id": "component.ref", "config": {"component_id": "event_deck"}},
                {"id": "shuffle", "type_id": "deck.shuffle"},
                {"id": "done", "type_id": "graph.output"},
            ],
            "connections": [
                {"id": "x1", "kind": "exec", "source_node_id": "entry", "source_pin_id": "then", "target_node_id": "shuffle", "target_pin_id": "exec"},
                {"id": "d1", "kind": "data", "source_node_id": "deck", "source_pin_id": "entity_id", "target_node_id": "shuffle", "target_pin_id": "deck_id"},
                {"id": "x2", "kind": "exec", "source_node_id": "shuffle", "source_pin_id": "then", "target_node_id": "done", "target_pin_id": "exec"},
            ],
        })
        draw_graph = BlueprintGraph.from_dict({
            "graph_id": "physical_draw", "title": "Physical Draw", "kind": "procedure",
            "output_types": {"card_id": "optional[string]"},
            "nodes": [
                {"id": "entry", "type_id": "graph.input"},
                {"id": "deck", "type_id": "component.ref", "config": {"component_id": "event_deck"}},
                {"id": "draw", "type_id": "deck.draw"},
                {"id": "done", "type_id": "graph.output"},
            ],
            "connections": [
                {"id": "x1", "kind": "exec", "source_node_id": "entry", "source_pin_id": "then", "target_node_id": "draw", "target_pin_id": "exec"},
                {"id": "d1", "kind": "data", "source_node_id": "deck", "source_pin_id": "entity_id", "target_node_id": "draw", "target_pin_id": "deck_id"},
                {"id": "x2", "kind": "exec", "source_node_id": "draw", "source_pin_id": "then", "target_node_id": "done", "target_pin_id": "exec"},
                {"id": "d2", "kind": "data", "source_node_id": "draw", "source_pin_id": "card_id", "target_node_id": "done", "target_pin_id": "card_id"},
            ],
        })
        game.blueprint_package.graphs[shuffle_graph.graph_id] = shuffle_graph
        game.blueprint_package.graphs[draw_graph.graph_id] = draw_graph
        self.assertEqual(validate_graph(shuffle_graph, game.blueprint_registry, game.blueprint_package), [])
        self.assertEqual(validate_graph(draw_graph, game.blueprint_registry, game.blueprint_package), [])

        original = list(state.entities["event_deck"].properties["card_ids"])
        game.blueprint_executor.execute_graph(ctx, "physical_shuffle")
        shuffled = list(state.entities["event_deck"].properties["card_ids"])
        self.assertCountEqual(shuffled, original)
        self.assertEqual(state.entities["event_deck"].properties["shuffle_count"], 1)

        outputs, _ = game.blueprint_executor.execute_graph(ctx, "physical_draw")
        self.assertEqual(outputs["card_id"], shuffled[0])
        self.assertEqual(state.entities["event_deck"].properties["card_ids"], shuffled[1:])
        self.assertEqual(state.entities["event_deck"].properties["drawn_ids"], [shuffled[0]])

    def test_dice_faces_and_runtime_history_are_durable(self):
        library = ComponentLibrary.load(self.library_path)
        state = self.make_state(1201)
        library.instantiate_all(state)
        die = state.entities["custom_die"]
        faces = die.properties["faces"]
        self.assertEqual([face["value"] for face in faces], ["gold", "trap"])
        # Simulate a weighted physical roll and persist the result/history.
        random.seed(42)
        picked = random.choices(faces, weights=[face["weight"] for face in faces], k=1)[0]
        die.properties["last_face_index"] = faces.index(picked)
        die.properties["last_result"] = picked["value"]
        die.properties["roll_history"].append(picked["value"])
        store = SQLiteGameStore(self.root / "dice.sqlite3")
        store.save_state(state)
        restored_die = store.load_all()[0].entities["custom_die"]
        self.assertEqual(restored_die.properties["last_result"], picked["value"])
        self.assertEqual(restored_die.properties["roll_history"], [picked["value"]])

    def test_component_validation_rejects_wrong_board_and_zone_types(self):
        bad = self.root / "bad.json"
        bad.write_text(json.dumps({"components": [
            {"component_id": "card_a", "component_type": "card", "label": "A"},
            {"component_id": "piece_a", "component_type": "piece", "label": "P", "board_id": "card_a", "zone_id": "card_a"},
        ]}), encoding="utf-8")
        with self.assertRaises(ValueError):
            ComponentLibrary.load(bad)


class BoardgameIdeApiTests(unittest.TestCase):
    game_id = "test_v11_component_game"

    def setUp(self):
        from games.loader import GAMES_ROOT
        self.games_root = GAMES_ROOT
        self.target = GAMES_ROOT / self.game_id
        shutil.rmtree(self.target, ignore_errors=True)
        for key in list(sys.modules):
            if key.startswith(f"games.{self.game_id}"):
                sys.modules.pop(key, None)
        from tools.gui_debugger.session import GuiDebugSession
        self.session_tmp = tempfile.TemporaryDirectory()
        self.session = GuiDebugSession(database_path=Path(self.session_tmp.name) / "v11.sqlite3")
        self.app = create_app(self.session)
        self.app.testing = True
        self.client = self.app.test_client()

    def tearDown(self):
        shutil.rmtree(self.target, ignore_errors=True)
        for key in list(sys.modules):
            if key.startswith(f"games.{self.game_id}"):
                sys.modules.pop(key, None)
        self.session_tmp.cleanup()

    def create_game_definition(self):
        response = self.client.post("/api/blueprint-games", json={
            "title": "V11 Component Game", "game_id": self.game_id,
            "min_players": 2, "max_players": 4, "auto_join_host": True,
        })
        self.assertEqual(response.status_code, 201, response.get_json())

    def test_new_game_contains_component_library_and_workshop_can_save_it(self):
        self.create_game_definition()
        self.assertTrue((self.target / "blueprints" / "components.json").exists())
        payload = {
            "version": "1.0",
            "components": [
                {"component_id": "board", "component_type": "board", "label": "Board"},
                {"component_id": "die", "component_type": "dice", "label": "Die", "faces": [
                    {"label": "One", "value": 1, "icon": "1", "weight": 1},
                    {"label": "Two", "value": 2, "icon": "2", "weight": 1},
                ]},
                {"component_id": "secret_card", "component_type": "card", "label": "Secret", "prototype_only": True, "spawn_on_start": False},
                {"component_id": "deck", "component_type": "deck", "label": "Deck", "deck_cards": [{"card_id": "secret_card", "quantity": 2}]},
            ],
        }
        result = self.client.post(f"/api/blueprint/{self.game_id}/components", json=payload)
        self.assertEqual(result.status_code, 200, result.get_json())
        library = self.client.get(f"/api/blueprint/{self.game_id}/components").get_json()["library"]
        self.assertEqual({item["component_id"] for item in library["components"]}, {"board", "die", "secret_card", "deck"})

        runtime = self.session.runtime
        runtime.create_game(1911, self.game_id, 1, "P1")
        state = runtime.get_game(1911)
        self.assertIn("board", state.entities)
        self.assertIn("die", state.entities)
        self.assertIn("deck", state.entities)
        self.assertEqual(len(state.entities["deck"].properties["card_ids"]), 2)
        view = runtime.get_player_view(1911, 1)
        scene = next(item for item in view["components"] if item.get("type") == "component_scene")
        self.assertEqual({item["id"] for item in scene["entities"]}, {"board", "die", "deck"})
        public_deck = next(item for item in scene["entities"] if item["id"] == "deck")
        self.assertNotIn("card_ids", public_deck["properties"])
        self.assertNotIn("original_order", public_deck["properties"])
        self.assertEqual(public_deck["properties"]["card_count"], 2)

    def test_ide_page_exposes_full_layout_and_component_workshop(self):
        html = self.client.get("/graph").get_data(as_text=True)
        for marker in (
            "Boardgame Blueprint Studio", 'id="bpProjectTree"', 'id="bpInspector"',
            'id="bpProblems"', 'data-mode="design"', 'data-mode="components"',
            'data-mode="play"', 'data-mode="debug"', 'id="componentForm"',
            'id="componentAddRefNode"', 'id="componentAddSpawnNode"',
            'id="bpDebugStepInto"', 'id="bpDebugStepOver"', 'id="bpBreadcrumb"',
        ):
            self.assertIn(marker, html)

        script = self.client.get("/static/blueprint.js").get_data(as_text=True)
        for marker in (
            "autoLayout", "createCommentFromSelection", "syncActionFromEvent",
            "bp-favorite-nodes", "saveLocalDraft", "refactor", "diceFacesEditor",
            "deckCardsEditor", "component.ref", "component.spawn", "pollDebugStatus",
        ):
            self.assertIn(marker, script)

    def test_component_api_rejects_invalid_deck_reference(self):
        self.create_game_definition()
        response = self.client.post(f"/api/blueprint/{self.game_id}/components", json={
            "components": [{
                "component_id": "bad_deck", "component_type": "deck", "label": "Bad",
                "deck_cards": [{"card_id": "missing", "quantity": 1}],
            }]
        })
        self.assertEqual(response.status_code, 400)
        self.assertIn("card definition not found", response.get_json()["message"])


class BlueprintDebugTests(unittest.TestCase):
    def test_breakpoint_pauses_and_continue_resumes_authoritative_graph(self):
        from engine.runtime import GameRuntime
        from games.simple_race.game import SimpleRaceGame

        game = SimpleRaceGame()
        runtime = GameRuntime(debug=True)
        runtime.register_game(game)
        runtime.create_game(2201, game.game_id, 1, "P1")
        state = runtime.get_game(2201)
        state.private_vars["_blueprint_debug_control"] = {"enabled": True}
        start_graph = game.blueprint_package.graph("start_game")
        target = next(node for node in start_graph.nodes if node.id != "event")
        target.config["breakpoint"] = True

        result = runtime.perform_action(2201, 1, "P1", "start_game")
        self.assertTrue(result.ok)
        self.assertFalse(state.started)
        pause = state.private_vars.get("_blueprint_debug_pause")
        self.assertEqual(pause["node_id"], target.id)

        report = game.blueprint_executor.resume_debug(runtime._ctx(state), pause["suspension_id"], "continue")
        self.assertTrue(state.started)
        self.assertIn(target.id, report.visited_nodes)
        self.assertNotIn("_blueprint_debug_pause", state.private_vars)


if __name__ == "__main__":
    unittest.main()
