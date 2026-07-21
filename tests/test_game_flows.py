import unittest
from unittest.mock import patch

from engine.runtime import GameRuntime
from games.mafia_basic.game import MafiaBasicGame
from games.simple_race.game import SimpleRaceGame


class SimpleRaceFlowTests(unittest.TestCase):
    def setUp(self):
        self.runtime = GameRuntime()
        self.runtime.register_game(SimpleRaceGame())
        self.runtime.create_game(100, "simple_race", 1, "Host")

    def test_lobby_start_and_roll(self):
        self.assertTrue(self.runtime.perform_action(100, 1, "Host", "start_game").ok)

        state = self.runtime.get_game(100)
        self.assertEqual("race", state.phase_id)
        self.assertEqual("race_turn", state.turn_id)

        with patch("engine.context.random.randint", return_value=6):
            self.assertTrue(self.runtime.perform_action(100, 1, "Host", "roll_dice").ok)

        self.assertEqual(6, state.players[1].vars["position"])


class MafiaBasicFlowTests(unittest.TestCase):
    def setUp(self):
        self.runtime = GameRuntime()
        self.runtime.register_game(MafiaBasicGame())
        self.runtime.create_game(200, "mafia_basic", 1, "A")
        for user_id, name in [(2, "B"), (3, "C"), (4, "D"), (5, "E")]:
            self.assertTrue(self.runtime.perform_action(200, user_id, name, "join_game").ok)
        self.assertTrue(self.runtime.perform_action(200, 1, "A", "start_game").ok)

    def player_with_role(self, role):
        state = self.runtime.get_game(200)
        return next(player for player in state.players.values() if player.private_vars["role"] == role)

    def test_complete_night_and_town_vote_win(self):
        state = self.runtime.get_game(200)
        mafia = self.player_with_role("mafia")
        doctor = self.player_with_role("doctor")
        detective = self.player_with_role("detective")
        villager = self.player_with_role("villager")

        self.assertTrue(
            self.runtime.perform_action(
                200,
                mafia.user_id,
                mafia.name,
                "choose_kill_target",
                {"target_player": str(villager.user_id)},
            ).ok
        )
        self.assertEqual("night_doctor", state.phase_id)

        self.assertTrue(
            self.runtime.perform_action(
                200,
                doctor.user_id,
                doctor.name,
                "choose_save_target",
                {"target_player": str(villager.user_id)},
            ).ok
        )
        self.assertEqual("night_detective", state.phase_id)

        self.assertTrue(
            self.runtime.perform_action(
                200,
                detective.user_id,
                detective.name,
                "investigate_target",
                {"target_player": str(mafia.user_id)},
            ).ok
        )
        self.assertEqual("day_vote", state.phase_id)
        self.assertTrue(villager.vars["alive"])

        non_mafia_target = next(player for player in state.players.values() if player.user_id != mafia.user_id)
        for voter in list(state.players.values()):
            target_id = mafia.user_id if voter.user_id != mafia.user_id else non_mafia_target.user_id
            self.assertTrue(
                self.runtime.perform_action(
                    200,
                    voter.user_id,
                    voter.name,
                    "vote_player",
                    {"target_player": str(target_id)},
                ).ok
            )

        self.assertTrue(state.ended)
        self.assertIn("شهروندها", state.winner_text)


if __name__ == "__main__":
    unittest.main()
