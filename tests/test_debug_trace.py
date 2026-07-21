import unittest
from unittest.mock import patch

from engine.runtime import GameRuntime
from games.simple_race.game import SimpleRaceGame


class DebugTraceTests(unittest.TestCase):
    def test_debug_trace_records_blueprint_nodes_and_turn_change(self):
        runtime = GameRuntime(debug=True)
        runtime.register_game(SimpleRaceGame())
        runtime.create_game(300, "simple_race", 1, "P1")
        runtime.perform_action(300, 2, "P2", "join_game")
        runtime.perform_action(300, 1, "P1", "start_game")

        with patch("engine.context.random.randint", return_value=4):
            result = runtime.perform_action(300, 1, "P1", "roll_dice")

        self.assertTrue(result.ok)
        trace_functions = [event["function"] for event in runtime.get_debug_trace(300)]
        self.assertIn("GameRuntime.perform_action.start", trace_functions)
        self.assertIn("GameRuntime._validate_action.allowed", trace_functions)
        self.assertIn("BlueprintExecutor.node.start", trace_functions)
        self.assertIn("BlueprintExecutor.node.end", trace_functions)
        self.assertIn("ActionContext.random_int", trace_functions)
        self.assertIn("ActionContext.next_turn", trace_functions)

        report = runtime.get_game(300).vars["_last_blueprint_execution"]
        self.assertEqual(report["graph_id"], "roll_dice")
        self.assertEqual(report["visited_nodes"], ["event", "roll", "branch", "next", "done_next"])


if __name__ == "__main__":
    unittest.main()
