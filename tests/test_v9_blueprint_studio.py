from __future__ import annotations

import json
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from engine.blueprint.models import BlueprintGraph, BlueprintVariableSpec
from engine.blueprint.runtime import BlueprintExecutor, effective_pins, types_compatible, validate_graph
from engine.context import ActionContext
from engine.definitions import ActionDefinition, ActionInputSpec
from engine.persistence import SQLiteGameStore
from engine.runtime import GameRuntime
from games.checkers.game import CheckersGame
from games.mafia_basic.game import MafiaBasicGame
from games.simple_race.game import SimpleRaceGame
from tools.gui_debugger.app import create_app
from tools.gui_debugger.session import GuiDebugSession


def graph(data: dict) -> BlueprintGraph:
    return BlueprintGraph.from_dict(data)


def exec_edge(edge_id: str, source: str, source_pin: str, target: str) -> dict:
    return {
        "id": edge_id,
        "kind": "exec",
        "source_node_id": source,
        "source_pin_id": source_pin,
        "target_node_id": target,
        "target_pin_id": "exec",
    }


def data_edge(edge_id: str, source: str, source_pin: str, target: str, target_pin: str) -> dict:
    return {
        "id": edge_id,
        "kind": "data",
        "source_node_id": source,
        "source_pin_id": source_pin,
        "target_node_id": target,
        "target_pin_id": target_pin,
    }


class BlueprintV9RuntimeTests(unittest.TestCase):
    def make_runtime(self, game=None, chat_id: int = 9901):
        game = game or SimpleRaceGame()
        runtime = GameRuntime(debug=True)
        runtime.register_game(game)
        runtime.create_game(chat_id, game.game_id, 1, "P1")
        state = runtime.get_game(chat_id)
        ctx = ActionContext(state=state, game_def=game, actor_user_id=1, actor_name="P1")
        return game, runtime, state, ctx

    def add_graph(self, game, data: dict):
        item = graph(data)
        game.blueprint_package.graphs[item.graph_id] = item
        game.blueprint_executor = BlueprintExecutor(game.blueprint_package, game.blueprint_registry)
        errors = validate_graph(item, game.blueprint_registry, game.blueprint_package)
        self.assertEqual(errors, [], errors)
        return item

    def test_all_demo_games_are_blueprint_first(self):
        runtime = GameRuntime(debug=True)
        for game in (SimpleRaceGame(), CheckersGame(), MafiaBasicGame()):
            runtime.register_game(game)
        summaries = {item["game_id"]: item for item in runtime.list_game_graphs()}
        self.assertEqual({item["mode"] for item in summaries.values()}, {"blueprint"})
        self.assertEqual(set(summaries), {"simple_race", "checkers", "mafia_basic"})

    def test_optional_action_inputs_and_defaults_are_preserved(self):
        action = ActionDefinition()
        action.input_specs = [
            ActionInputSpec("required", "Required", required=True),
            ActionInputSpec("optional", "Optional", required=False),
            ActionInputSpec("with_default", "With Default", data_type="int", required=False, default=4),
        ]
        payload = action.apply_input_defaults({"required": "ok"})
        self.assertEqual(payload, {"required": "ok", "with_default": 4})
        self.assertIsNone(action.get_missing_input(payload))
        self.assertIsNone(action.validate_payload(None, payload))
        self.assertEqual(action.get_missing_input({}).id, "required")

    def test_typed_constants_and_list_covariance(self):
        game = SimpleRaceGame()
        sample = graph({
            "graph_id": "constant_type",
            "title": "Constant Type",
            "kind": "procedure",
            "nodes": [
                {"id": "entry", "type_id": "graph.input"},
                {"id": "constant", "type_id": "data.constant", "config": {"value": 4, "data_type": "int"}},
                {"id": "done", "type_id": "graph.output"},
            ],
            "connections": [exec_edge("e", "entry", "then", "done")],
        })
        pin = effective_pins(sample, sample.node_by_id("constant"), game.blueprint_registry, game.blueprint_package, "output")[0]
        self.assertEqual(pin.data_type, "int")
        self.assertTrue(types_compatible("list[player_id]", "list[any]"))
        self.assertTrue(types_compatible("card", "entity"))
        self.assertFalse(types_compatible("string", "int"))

    def test_game_player_turn_and_local_variables(self):
        game, _, state, ctx = self.make_runtime()
        game.blueprint_package.variables["turn_score"] = BlueprintVariableSpec("turn_score", "Turn Score", "int", "turn", 0)
        game.blueprint_package.variables["local_score"] = BlueprintVariableSpec("local_score", "Local Score", "int", "local", 0)
        game.initialize_turn_variables(ctx)
        self.add_graph(game, {
            "graph_id": "variable_scopes",
            "title": "Variable Scopes",
            "kind": "procedure",
            "output_types": {"game": "int", "player": "int", "turn": "int", "local": "int"},
            "nodes": [
                {"id": "entry", "type_id": "graph.input"},
                {"id": "seven", "type_id": "data.constant", "config": {"value": 7, "data_type": "int"}},
                {"id": "three", "type_id": "data.constant", "config": {"value": 3, "data_type": "int"}},
                {"id": "nine", "type_id": "data.constant", "config": {"value": 9, "data_type": "int"}},
                {"id": "player", "type_id": "data.constant", "config": {"value": 1, "data_type": "player_id"}},
                {"id": "set_game", "type_id": "variable.set", "config": {"variable_id": "target_position"}},
                {"id": "set_player", "type_id": "variable.set", "config": {"variable_id": "position"}},
                {"id": "set_turn", "type_id": "variable.set", "config": {"variable_id": "turn_score"}},
                {"id": "set_local", "type_id": "variable.set", "config": {"variable_id": "local_score"}},
                {"id": "get_game", "type_id": "variable.get", "config": {"variable_id": "target_position"}},
                {"id": "get_player", "type_id": "variable.get", "config": {"variable_id": "position"}},
                {"id": "get_turn", "type_id": "variable.get", "config": {"variable_id": "turn_score"}},
                {"id": "get_local", "type_id": "variable.get", "config": {"variable_id": "local_score"}},
                {"id": "done", "type_id": "graph.output"},
            ],
            "connections": [
                exec_edge("x1", "entry", "then", "set_game"), exec_edge("x2", "set_game", "then", "set_player"),
                exec_edge("x3", "set_player", "then", "set_turn"), exec_edge("x4", "set_turn", "then", "set_local"),
                exec_edge("x5", "set_local", "then", "done"),
                data_edge("d1", "seven", "value", "set_game", "value"),
                data_edge("d2", "seven", "value", "set_player", "value"),
                data_edge("d3", "player", "value", "set_player", "player_id"),
                data_edge("d4", "three", "value", "set_turn", "value"),
                data_edge("d5", "nine", "value", "set_local", "value"),
                data_edge("d6", "get_game", "value", "done", "game"),
                data_edge("d7", "get_player", "value", "done", "player"),
                data_edge("d8", "player", "value", "get_player", "player_id"),
                data_edge("d9", "get_turn", "value", "done", "turn"),
                data_edge("d10", "get_local", "value", "done", "local"),
            ],
        })
        outputs, report = game.blueprint_executor.execute_graph(ctx, "variable_scopes")
        self.assertEqual(outputs, {"game": 7, "player": 7, "turn": 3, "local": 9})
        self.assertEqual(state.vars["target_position"], 7)
        self.assertEqual(state.players[1].vars["position"], 7)
        self.assertEqual(state.vars["_blueprint_turn_vars"]["turn_score"], 3)
        self.assertIn("set_local", report.visited_nodes)

    def test_sequence_and_for_each_execute_real_branches(self):
        game, _, state, ctx = self.make_runtime()
        self.add_graph(game, {
            "graph_id": "sequence_loop",
            "title": "Sequence and Loop",
            "kind": "procedure",
            "output_types": {"value": "int"},
            "nodes": [
                {"id": "entry", "type_id": "graph.input"},
                {"id": "seq", "type_id": "flow.sequence", "config": {"outputs": ["first", "second"]}},
                {"id": "one", "type_id": "data.constant", "config": {"value": 1, "data_type": "int"}},
                {"id": "inc_one", "type_id": "variable.increment", "config": {"variable_id": "target_position"}},
                {"id": "loop", "type_id": "flow.for_each", "config": {"items": [2, 3]}},
                {"id": "inc_loop", "type_id": "variable.increment", "config": {"variable_id": "target_position"}},
                {"id": "get", "type_id": "variable.get", "config": {"variable_id": "target_position"}},
                {"id": "done", "type_id": "graph.output"},
            ],
            "connections": [
                exec_edge("x1", "entry", "then", "seq"),
                exec_edge("x2", "seq", "first", "inc_one"), exec_edge("x3", "inc_one", "then", "done"),
                exec_edge("x4", "seq", "second", "loop"), exec_edge("x5", "loop", "loop", "inc_loop"),
                exec_edge("x6", "inc_loop", "then", "loop"), exec_edge("x7", "loop", "completed", "done"),
                data_edge("d1", "one", "value", "inc_one", "amount"),
                data_edge("d2", "loop", "item", "inc_loop", "amount"),
                data_edge("d3", "get", "value", "done", "value"),
            ],
        })
        outputs, report = game.blueprint_executor.execute_graph(ctx, "sequence_loop")
        self.assertEqual(state.vars["target_position"], 26)
        self.assertEqual(outputs["value"], 26)
        self.assertEqual(report.visited_nodes.count("loop"), 3)
        self.assertLess(report.visited_nodes.index("inc_one"), report.visited_nodes.index("inc_loop"))

    def test_switch_filter_any_and_all_nodes(self):
        game, _, state, ctx = self.make_runtime()
        self.add_graph(game, {
            "graph_id": "switch_collections", "title": "Switch and Collections", "kind": "procedure",
            "output_types": {"value": "int", "filtered": "list[any]", "any": "bool", "all": "bool"},
            "nodes": [
                {"id": "entry", "type_id": "graph.input"},
                {"id": "choice", "type_id": "data.constant", "config": {"value": "b", "data_type": "string"}},
                {"id": "items", "type_id": "data.constant", "config": {"value": [0, 1, 2], "data_type": "list[int]"}},
                {"id": "two", "type_id": "data.constant", "config": {"value": 2, "data_type": "int"}},
                {"id": "switch", "type_id": "flow.switch", "config": {"cases": ["a", "b"]}},
                {"id": "inc_b", "type_id": "variable.increment", "config": {"variable_id": "target_position", "amount": 5}},
                {"id": "inc_default", "type_id": "variable.increment", "config": {"variable_id": "target_position", "amount": 100}},
                {"id": "filter", "type_id": "collection.filter", "config": {"operator": "truthy"}},
                {"id": "any", "type_id": "collection.any", "config": {"operator": "equals"}},
                {"id": "all", "type_id": "collection.all", "config": {"operator": "truthy"}},
                {"id": "get", "type_id": "variable.get", "config": {"variable_id": "target_position"}},
                {"id": "done", "type_id": "graph.output"},
            ],
            "connections": [
                exec_edge("x1", "entry", "then", "switch"), exec_edge("x2", "switch", "case:b", "inc_b"),
                exec_edge("x3", "switch", "default", "inc_default"), exec_edge("x4", "inc_b", "then", "done"),
                exec_edge("x5", "inc_default", "then", "done"),
                data_edge("d1", "choice", "value", "switch", "value"),
                data_edge("d2", "items", "value", "filter", "items"), data_edge("d3", "items", "value", "any", "items"),
                data_edge("d4", "two", "value", "any", "value"), data_edge("d5", "items", "value", "all", "items"),
                data_edge("d6", "get", "value", "done", "value"), data_edge("d7", "filter", "items", "done", "filtered"),
                data_edge("d8", "any", "result", "done", "any"), data_edge("d9", "all", "result", "done", "all"),
            ],
        })
        outputs, report = game.blueprint_executor.execute_graph(ctx, "switch_collections")
        self.assertEqual(outputs, {"value": 25, "filtered": [1, 2], "any": True, "all": False})
        self.assertIn("inc_b", report.visited_nodes)
        self.assertNotIn("inc_default", report.visited_nodes)
        self.assertEqual(state.vars["target_position"], 25)

    def test_wait_action_wait_all_and_timer_resume(self):
        game, runtime, state, ctx = self.make_runtime()
        ctx.add_player(2, "P2")
        game.blueprint_package.variables["wait_count"] = BlueprintVariableSpec("wait_count", "Wait Count", "int", "game", 0)
        state.vars["wait_count"] = 0

        def wait_graph(graph_id: str, node_type: str, config: dict, actor_ids):
            return {
                "graph_id": graph_id, "title": graph_id, "kind": "action",
                "nodes": [
                    {"id": "entry", "type_id": "event.action"},
                    {"id": "wait", "type_id": node_type, "config": {**config, "actor_ids": actor_ids, "seconds": 0}},
                    {"id": "inc", "type_id": "variable.increment", "config": {"variable_id": "wait_count", "amount": 1}},
                    {"id": "done", "type_id": "graph.output"},
                ],
                "connections": [exec_edge("x1", "entry", "then", "wait"), exec_edge("x2", "wait", "then", "inc"), exec_edge("x3", "inc", "then", "done")],
            }

        self.add_graph(game, wait_graph("wait_action_test", "wait.action", {"action_id": "continue"}, [1]))
        _, report = game.blueprint_executor.execute_graph(ctx, "wait_action_test")
        self.assertTrue(report.suspended)
        resumed = game.blueprint_executor.resume_for_action(ctx, "continue", {})
        self.assertEqual(len(resumed), 1)
        self.assertEqual(state.vars["wait_count"], 1)

        self.add_graph(game, wait_graph("wait_all_test", "wait.all_players", {"action_id": "answer"}, [1, 2]))
        game.blueprint_executor.execute_graph(ctx, "wait_all_test")
        self.assertEqual(game.blueprint_executor.resume_for_action(ctx, "answer", {}), [])
        ctx2 = ActionContext(state=state, game_def=game, actor_user_id=2, actor_name="P2")
        resumed = game.blueprint_executor.resume_for_action(ctx2, "answer", {})
        self.assertEqual(len(resumed), 1)
        self.assertEqual(state.vars["wait_count"], 2)

        self.add_graph(game, wait_graph("timer_test", "wait.timer", {}, []))
        game.blueprint_executor.execute_graph(ctx, "timer_test")
        self.assertEqual(runtime.process_due_blueprint_timers(), 1)
        self.assertEqual(state.vars["wait_count"], 3)
        self.assertIn("_last_blueprint_timer_reports", state.vars)

    def test_generic_board_card_deck_nodes_and_sqlite_persistence(self):
        game, _, state, ctx = self.make_runtime()
        self.add_graph(game, {
            "graph_id": "entity_test", "title": "Entities", "kind": "procedure",
            "output_types": {"card_id": "optional[string]"},
            "nodes": [
                {"id": "entry", "type_id": "graph.input"},
                {"id": "board", "type_id": "board.create", "config": {"entity_id": "main_board", "properties": {"rows": 8, "columns": 8}}},
                {"id": "zone", "type_id": "zone.create", "config": {"entity_id": "hand", "properties": {"capacity": 5}}},
                {"id": "card1", "type_id": "card.create", "config": {"entity_id": "c1", "zone_id": "deck_zone", "properties": {"name": "One"}}},
                {"id": "card2", "type_id": "card.create", "config": {"entity_id": "c2", "zone_id": "deck_zone", "properties": {"name": "Two"}}},
                {"id": "deck", "type_id": "deck.create", "config": {"entity_id": "deck", "properties": {"card_ids": ["c1", "c2"]}}},
                {"id": "draw", "type_id": "deck.draw", "config": {"deck_id": "deck", "target_zone_id": "hand"}},
                {"id": "done", "type_id": "graph.output"},
            ],
            "connections": [
                exec_edge("x1", "entry", "then", "board"), exec_edge("x2", "board", "then", "zone"),
                exec_edge("x3", "zone", "then", "card1"), exec_edge("x4", "card1", "then", "card2"),
                exec_edge("x5", "card2", "then", "deck"), exec_edge("x6", "deck", "then", "draw"),
                exec_edge("x7", "draw", "then", "done"), data_edge("d1", "draw", "card_id", "done", "card_id"),
            ],
        })
        outputs, _ = game.blueprint_executor.execute_graph(ctx, "entity_test")
        self.assertEqual(outputs["card_id"], "c1")
        self.assertEqual(state.entities["main_board"].properties["rows"], 8)
        self.assertEqual(state.entities["c1"].zone_id, "hand")
        self.assertEqual(state.entities["deck"].properties["card_ids"], ["c2"])

        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteGameStore(Path(tmp) / "entities.sqlite3")
            store.save_state(state)
            restored = store.load_all()[0]
        self.assertEqual(restored.entities["c1"].entity_type, "card")
        self.assertEqual(restored.entities["c1"].zone_id, "hand")
        self.assertEqual(restored.entities["deck"].properties["card_ids"], ["c2"])


class BlueprintV9StudioTests(unittest.TestCase):
    def test_studio_exposes_editing_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            session = GuiDebugSession(database_path=Path(tmp) / "studio.sqlite3")
            app = create_app(session)
            app.testing = True
            page = app.test_client().get("/graph")
        self.assertEqual(page.status_code, 200)
        for marker in (b"bpUndo", b"bpRedo", b"bpCopy", b"bpPaste", b"bpNewGraph", b"bpTogglePackage", b"bpSavePackage"):
            self.assertIn(marker, page.data)

    def test_package_and_graph_files_can_be_created_and_deleted_safely(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path("games/simple_race/blueprints")
            target = Path(tmp) / "blueprints"
            shutil.copytree(source, target)
            game = SimpleRaceGame.__new__(SimpleRaceGame)
            game.blueprint_package_path = target / "package.json"
            SimpleRaceGame.__init__(game)

            game.create_blueprint_graph("bonus_step", "Bonus Step", "action")
            self.assertIn("bonus_step", game.blueprint_package.graphs)
            self.assertTrue((target / "bonus_step.json").exists())

            package = game.blueprint_package.package_dict()
            package["variables"].append({"id": "bonus", "label": "Bonus", "data_type": "int", "scope": "game", "default": 0})
            package["phase_turns"]["bonus_phase"] = "bonus_turn"
            package["turn_actions"]["bonus_turn"] = ["bonus_action"]
            package["actions"].append({"id": "bonus_action", "label": "Bonus Action", "graph_id": "bonus_step", "guard_ids": ["actor_joined"], "input_specs": []})
            package["version"] = "9.0-test"
            game.save_blueprint_package(package)
            self.assertEqual(game.blueprint_package.version, "9.0-test")
            self.assertIn("bonus", game.blueprint_package.variables)
            self.assertEqual(game.blueprint_package.phase_turns["bonus_phase"], "bonus_turn")
            self.assertEqual(game.blueprint_package.turn_actions["bonus_turn"], ["bonus_action"])
            self.assertEqual(game.blueprint_package.action_specs["bonus_action"].graph_id, "bonus_step")

            # A graph referenced by an Action cannot be deleted. Remove the
            # Action/Turn/Phase first, exactly as the Studio requires.
            package = game.blueprint_package.package_dict()
            package["actions"] = [item for item in package["actions"] if item["id"] != "bonus_action"]
            package["turn_actions"].pop("bonus_turn")
            package["phase_turns"].pop("bonus_phase")
            game.save_blueprint_package(package)
            game.delete_blueprint_graph("bonus_step")
            self.assertNotIn("bonus_step", game.blueprint_package.graphs)
            self.assertFalse((target / "bonus_step.json").exists())


if __name__ == "__main__":
    unittest.main()
