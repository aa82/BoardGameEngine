import unittest
from copy import deepcopy

from engine.blueprint.models import BlueprintConnection, BlueprintGraph, BlueprintNode
from engine.blueprint.runtime import effective_pins, validate_graph
from engine.runtime import GameRuntime
from games.checkers.game import CheckersGame
from games.simple_race.game import SimpleRaceGame


class BlueprintRuntimeCoreTests(unittest.TestCase):
    def test_subgraph_node_uses_target_graph_signature(self):
        game = CheckersGame()
        graph = game.blueprint_package.graph("move_piece")
        node = graph.node_by_id("resolve")
        inputs = effective_pins(graph, node, game.blueprint_registry, game.blueprint_package, "input")
        self.assertEqual(
            [pin.id for pin in inputs],
            ["exec", "destination", "captured_piece_id", "promoted", "piece_id"],
        )
        self.assertEqual([pin.id for pin in effective_pins(graph, node, game.blueprint_registry, game.blueprint_package, "output")], ["then"])

    def test_validator_rejects_incompatible_data_connection(self):
        game = SimpleRaceGame()
        original = game.blueprint_package.graph("roll_dice")
        graph = BlueprintGraph.from_dict(original.to_dict())
        graph.nodes.append(BlueprintNode(id="payload", type_id="data.payload_get", config={"key": "x"}))
        graph.connections.append(
            BlueprintConnection(
                id="bad_type",
                kind="data",
                source_node_id="roll",
                source_pin_id="has_winner",
                target_node_id="end",
                target_pin_id="winner_text",
            )
        )
        errors = validate_graph(graph, game.blueprint_registry, game.blueprint_package)
        self.assertTrue(any("incompatible data pins" in item for item in errors))

    def test_simple_race_action_has_no_legacy_operations(self):
        game = SimpleRaceGame()
        action = game.get_action("roll_dice")
        self.assertEqual(action.operations, [])
        runtime = GameRuntime(debug=True)
        runtime.register_game(game)
        runtime.create_game(777, "simple_race", 1, "P1")
        runtime.perform_action(777, 1, "P1", "start_game")
        result = runtime.perform_action(777, 1, "P1", "roll_dice")
        self.assertTrue(result.ok)
        report = runtime.get_game(777).vars["_last_blueprint_execution"]
        self.assertEqual(report["graph_id"], "roll_dice")


if __name__ == "__main__":
    unittest.main()
