import unittest

from engine.runtime import GameRuntime
from games.checkers.game import CheckersGame
from games.checkers.rules import BLACK, RED, initial_board, legal_moves, piece_count


CHAT_ID = 77001


class CheckersFlowTests(unittest.TestCase):
    def setUp(self):
        self.runtime = GameRuntime(debug=True)
        self.runtime.register_game(CheckersGame())
        self.runtime.create_game(CHAT_ID, "checkers", 1, "P1")
        self.runtime.perform_action(CHAT_ID, 2, "P2", "join_game")
        result = self.runtime.perform_action(CHAT_ID, 1, "P1", "start_game")
        self.assertTrue(result.ok)
        self.state = self.runtime.get_game(CHAT_ID)

    def test_initial_board_and_first_turn(self):
        self.assertEqual(12, piece_count(self.state.vars["board"], BLACK))
        self.assertEqual(12, piece_count(self.state.vars["board"], RED))
        self.assertEqual(1, self.state.current_player_id())
        moves = legal_moves(self.state.vars["board"], BLACK)
        self.assertEqual(7, len(moves))

    def test_player_view_contains_board_and_animation_events(self):
        view = self.runtime.get_player_view(CHAT_ID, 1)
        self.assertEqual("1.1", view["schema_version"])
        board = next(item for item in view["components"] if item["type"] == "checkers_board")
        self.assertEqual("black", board["viewer_color"])
        self.assertEqual(24, len(board["pieces"]))
        self.assertTrue(board["legal_moves"])
        self.assertTrue(any(event["type"] == "checkers_board_ready" for event in view["events"]))

    def test_capture_is_mandatory(self):
        self.state.vars["board"] = {
            "c5": {"id": "black_a", "color": BLACK, "king": False},
            "a7": {"id": "black_b", "color": BLACK, "king": False},
            "d4": {"id": "red_a", "color": RED, "king": False},
            "h6": {"id": "red_b", "color": RED, "king": False},
        }
        moves = legal_moves(self.state.vars["board"], BLACK)
        self.assertEqual(["c5>e3"], [move["id"] for move in moves])
        controls = self.runtime.get_action_controls(CHAT_ID, 1)
        move_control = next(control for control in controls if control.id == "move_piece")
        self.assertEqual(["c5>e3"], [option.value for option in move_control.inputs[0].options])

    def test_multi_jump_and_promotion_event(self):
        self.state.vars["board"] = {
            "c5": {"id": "black_a", "color": BLACK, "king": False},
            "d4": {"id": "red_a", "color": RED, "king": False},
            "f2": {"id": "red_b", "color": RED, "king": False},
            "h6": {"id": "red_c", "color": RED, "king": False},
        }
        first = self.runtime.perform_action(CHAT_ID, 1, "P1", "move_piece", {"move_id": "c5>e3"})
        self.assertTrue(first.ok)
        self.assertEqual(1, self.state.current_player_id())
        self.assertEqual("e3", self.state.vars["forced_piece"])

        second = self.runtime.perform_action(CHAT_ID, 1, "P1", "move_piece", {"move_id": "e3>g1"})
        self.assertTrue(second.ok)
        self.assertTrue(self.state.vars["board"]["g1"]["king"])
        self.assertIsNone(self.state.vars["forced_piece"])
        self.assertEqual(2, self.state.current_player_id())

        move_events = [event for event in self.state.presentation_events if event.type == "checkers_piece_moved"]
        self.assertEqual(2, len(move_events))
        self.assertFalse(move_events[0].payload["promoted"])
        self.assertTrue(move_events[1].payload["promoted"])
        private_events_p1 = self.runtime.get_visible_presentation_events(CHAT_ID, 1)
        private_events_p2 = self.runtime.get_visible_presentation_events(CHAT_ID, 2)
        self.assertTrue(any(event["type"] == "checkers_multi_jump_required" for event in private_events_p1))
        self.assertFalse(any(event["type"] == "checkers_multi_jump_required" for event in private_events_p2))

    def test_illegal_simple_move_is_rejected_when_capture_exists(self):
        self.state.vars["board"] = {
            "c5": {"id": "black_a", "color": BLACK, "king": False},
            "a7": {"id": "black_b", "color": BLACK, "king": False},
            "d4": {"id": "red_a", "color": RED, "king": False},
            "h6": {"id": "red_b", "color": RED, "king": False},
        }
        result = self.runtime.perform_action(CHAT_ID, 1, "P1", "move_piece", {"move_id": "a7>b6"})
        self.assertFalse(result.ok)
        self.assertIn("معتبر نیست", result.message)


class CheckersRuleHelpersTests(unittest.TestCase):
    def test_initial_board_has_twenty_four_unique_pieces(self):
        board = initial_board()
        self.assertEqual(24, len(board))
        self.assertEqual(24, len({piece["id"] for piece in board.values()}))


if __name__ == "__main__":
    unittest.main()
