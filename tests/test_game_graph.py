import tempfile
import unittest
from pathlib import Path

from engine.runtime import GameRuntime
from games.checkers.game import CheckersGame
from games.mafia_basic.game import MafiaBasicGame
from games.simple_race.game import SimpleRaceGame
from tools.gui_debugger.app import create_app
from tools.gui_debugger.session import GuiDebugSession


class BlueprintDefinitionTests(unittest.TestCase):
    def setUp(self):
        self.runtime = GameRuntime(debug=True)
        self.runtime.register_game(SimpleRaceGame())
        self.runtime.register_game(MafiaBasicGame())
        self.runtime.register_game(CheckersGame())

    def test_blueprint_and_legacy_graphs_are_valid(self):
        summaries = {item["game_id"]: item for item in self.runtime.list_game_graphs()}
        self.assertEqual(set(summaries), {"simple_race", "mafia_basic", "checkers"})
        self.assertEqual(summaries["simple_race"]["mode"], "blueprint")
        self.assertEqual(summaries["checkers"]["mode"], "blueprint")
        self.assertEqual(summaries["mafia_basic"]["mode"], "blueprint")
        for summary in summaries.values():
            self.assertEqual(summary["validation_errors"], [])
            self.assertGreater(summary["node_count"], 5)

    def test_checkers_blueprint_has_code_and_subgraph_nodes(self):
        package = self.runtime.get_blueprint_package("checkers")
        self.assertIsNotNone(package)
        self.assertEqual(package["validation_errors"], [])
        node_types = {item["type_id"]: item for item in package["node_types"]}
        self.assertIn("checkers.apply_move", node_types)
        self.assertTrue(node_types["checkers.apply_move"]["source"].startswith("games/checkers/"))
        move_graph = self.runtime.get_blueprint_graph("checkers", "move_piece")
        self.assertTrue(any(node["type_id"] == "blueprint.call_subgraph" for node in move_graph["nodes"]))
        self.assertTrue(any(node["type_id"] == "checkers.apply_move" for node in move_graph["nodes"]))

    def test_checkers_start_is_executed_by_blueprint(self):
        self.runtime.create_game(901, "checkers", 1, "P1")
        self.runtime.perform_action(901, 2, "P2", "join_game")
        result = self.runtime.perform_action(901, 1, "P1", "start_game")
        self.assertTrue(result.ok)
        state = self.runtime.get_game(901)
        self.assertEqual(state.phase_id, "playing")
        report = state.vars["_last_blueprint_execution"]
        self.assertEqual(report["graph_id"], "start_game")
        self.assertEqual(report["visited_nodes"], ["event", "init", "phase", "done"])

    def test_checkers_move_calls_resolve_subgraph(self):
        self.runtime.create_game(902, "checkers", 1, "P1")
        self.runtime.perform_action(902, 2, "P2", "join_game")
        self.runtime.perform_action(902, 1, "P1", "start_game")
        control = next(item for item in self.runtime.get_action_controls(902, 1) if item.id == "move_piece")
        move_id = control.inputs[0].options[0].value
        result = self.runtime.perform_action(902, 1, "P1", "move_piece", {"move_id": move_id})
        self.assertTrue(result.ok)
        report = self.runtime.get_game(902).vars["_last_blueprint_execution"]
        self.assertEqual(report["graph_id"], "move_piece")
        self.assertEqual(report["nested_reports"][0]["graph_id"], "resolve_move")
        self.assertIn("analyze", report["nested_reports"][0]["visited_nodes"])


class BlueprintApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        session = GuiDebugSession(database_path=Path(self.tmp.name) / "blueprint.sqlite3")
        app = create_app(session)
        app.testing = True
        self.client = app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def test_blueprint_page_and_api(self):
        page = self.client.get("/graph")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Boardgame Blueprint Studio", page.data)

        result = self.client.get("/api/blueprint/checkers")
        self.assertEqual(result.status_code, 200)
        blueprint = result.get_json()["blueprint"]
        self.assertEqual(blueprint["game_id"], "checkers")
        self.assertEqual(blueprint["validation_errors"], [])

        graph = self.client.get("/api/blueprint/checkers/graph/resolve_move")
        self.assertEqual(graph.status_code, 200)
        self.assertEqual(graph.get_json()["graph"]["graph_id"], "resolve_move")

    def test_blueprint_trace_endpoint(self):
        self.client.post("/api/game/create", json={"game_type": "simple_race", "player_count": 1})
        self.client.post("/api/action/perform", json={"user_id": 1, "action_id": "start_game", "payload": {}})
        result = self.client.get("/api/blueprint-trace")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.get_json()["trace"]["graph_id"], "start_game")


if __name__ == "__main__":
    unittest.main()
