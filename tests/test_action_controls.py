import unittest

from engine.runtime import GameRuntime
from games.mafia_basic.game import MafiaBasicGame
from games.simple_race.game import SimpleRaceGame


class ActionControlTests(unittest.TestCase):
    def test_lobby_controls_show_available_and_disabled_buttons(self):
        runtime = GameRuntime(debug=True)
        runtime.register_game(SimpleRaceGame())
        runtime.create_game(501, "simple_race", 1, "Host")

        controls = {item.id: item for item in runtime.get_action_controls(501, 2)}
        self.assertTrue(controls["join_game"].allowed)
        self.assertFalse(controls["start_game"].allowed)
        self.assertTrue(controls["start_game"].unavailable_reason)

    def test_race_control_changes_with_selected_actor(self):
        runtime = GameRuntime()
        runtime.register_game(SimpleRaceGame())
        runtime.create_game(502, "simple_race", 1, "P1")
        runtime.perform_action(502, 2, "P2", "join_game")
        runtime.perform_action(502, 1, "P1", "start_game")

        current_controls = runtime.get_action_controls(502, 1)
        waiting_controls = runtime.get_action_controls(502, 2)
        self.assertTrue(current_controls[0].allowed)
        self.assertFalse(waiting_controls[0].allowed)
        self.assertIn("نوبت", waiting_controls[0].unavailable_reason)

    def test_mafia_action_contains_dynamic_player_options(self):
        runtime = GameRuntime()
        runtime.register_game(MafiaBasicGame())
        runtime.create_game(503, "mafia_basic", 1, "P1")
        for user_id in range(2, 6):
            runtime.perform_action(503, user_id, f"P{user_id}", "join_game")
        runtime.perform_action(503, 1, "P1", "start_game")

        state = runtime.get_game(503)
        mafia = next(player for player in state.players.values() if player.private_vars["role"] == "mafia")
        control = runtime.get_action_controls(503, mafia.user_id)[0]

        self.assertEqual("choose_kill_target", control.id)
        self.assertTrue(control.allowed)
        self.assertTrue(control.needs_input)
        self.assertTrue(control.inputs[0].options)
        option_values = {option.value for option in control.inputs[0].options}
        self.assertNotIn(str(mafia.user_id), option_values)

    def test_debug_events_include_readable_description(self):
        runtime = GameRuntime(debug=True)
        runtime.register_game(SimpleRaceGame())
        runtime.create_game(504, "simple_race", 1, "P1")
        event = runtime.get_debug_trace(504)[0]
        self.assertTrue(event["description"])
        self.assertIn(event["level"], {"info", "success", "warning", "error"})


if __name__ == "__main__":
    unittest.main()
