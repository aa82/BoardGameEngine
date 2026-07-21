import unittest

from engine.runtime import GameRuntime
from games.mafia_basic.game import MafiaBasicGame
from games.mafia_basic.rules import public_role_name
from games.simple_race.game import SimpleRaceGame


class PlayerViewTests(unittest.TestCase):
    def build_mafia(self, count=5):
        runtime = GameRuntime(debug=True)
        runtime.register_game(MafiaBasicGame())
        runtime.create_game(700, "mafia_basic", 1, "P1")
        for user_id in range(2, count + 1):
            runtime.perform_action(700, user_id, f"P{user_id}", "join_game")
        self.assertTrue(runtime.perform_action(700, 1, "P1", "start_game").ok)
        return runtime, runtime.get_game(700)

    def test_each_player_receives_only_own_private_messages(self):
        runtime, state = self.build_mafia()
        p1_view = runtime.get_player_view(700, 1)
        p2_view = runtime.get_player_view(700, 2)

        p1_private = [item for item in p1_view["messages"] if item["is_private"]]
        p2_private = [item for item in p2_view["messages"] if item["is_private"]]
        self.assertTrue(p1_private)
        self.assertTrue(p2_private)
        self.assertTrue(all(item["target_user_id"] == 1 for item in p1_private))
        self.assertTrue(all(item["target_user_id"] == 2 for item in p2_private))

    def test_non_mafia_view_does_not_leak_mafia_targets_or_roles(self):
        runtime, state = self.build_mafia()
        town = next(player for player in state.players.values() if player.private_vars["role"] != "mafia")
        view = runtime.get_player_view(700, town.user_id)
        player_grid = next(item for item in view["components"] if item["type"] == "player_grid")
        visible_roles = [item["role"] for item in player_grid["players"] if item["role"]]
        self.assertEqual([], visible_roles)

        action = next(item for item in view["actions"] if item["id"] == "choose_kill_target")
        self.assertFalse(action["allowed"])
        self.assertEqual([], action["inputs"][0]["options"])

    def test_mafia_sees_teammates_but_not_town_roles(self):
        runtime, state = self.build_mafia(count=6)
        mafia = next(player for player in state.players.values() if player.private_vars["role"] == "mafia")
        view = runtime.get_player_view(700, mafia.user_id)
        grid = next(item for item in view["components"] if item["type"] == "player_grid")
        role_by_id = {item["id"]: item["role"] for item in grid["players"]}
        for player in state.players.values():
            if player.private_vars["role"] == "mafia":
                self.assertEqual("مافیا", role_by_id[player.user_id])
            else:
                self.assertIsNone(role_by_id[player.user_id])

    def test_detective_result_reveals_alignment_not_exact_role(self):
        runtime, state = self.build_mafia()
        mafia = next(player for player in state.players.values() if player.private_vars["role"] == "mafia")
        doctor = next(player for player in state.players.values() if player.private_vars["role"] == "doctor")
        detective = next(player for player in state.players.values() if player.private_vars["role"] == "detective")

        runtime.perform_action(700, mafia.user_id, mafia.name, "choose_kill_target", {"target_player": str(doctor.user_id)})
        runtime.perform_action(700, doctor.user_id, doctor.name, "choose_save_target", {"target_player": str(doctor.user_id)})
        result = runtime.perform_action(700, detective.user_id, detective.name, "investigate_target", {"target_player": str(doctor.user_id)})
        self.assertTrue(result.ok)
        history = detective.private_vars["investigations"]
        self.assertFalse(history[-1]["is_mafia"])
        self.assertEqual("مافیا نیست", history[-1]["verdict"])
        self.assertNotIn("role", history[-1])

    def test_invalid_hidden_target_is_rejected_by_runtime(self):
        runtime, state = self.build_mafia(count=6)
        mafia = next(player for player in state.players.values() if player.private_vars["role"] == "mafia")
        another_mafia = next(player for player in state.players.values() if player.private_vars["role"] == "mafia" and player.user_id != mafia.user_id)
        result = runtime.perform_action(700, mafia.user_id, mafia.name, "choose_kill_target", {"target_player": str(another_mafia.user_id)})
        self.assertFalse(result.ok)

    def test_split_mafia_vote_kills_nobody(self):
        runtime, state = self.build_mafia(count=6)
        mafias = [player for player in state.players.values() if player.private_vars["role"] == "mafia"]
        towns = [player for player in state.players.values() if player.private_vars["role"] != "mafia"]
        doctor = next(player for player in towns if player.private_vars["role"] == "doctor")
        detective = next(player for player in towns if player.private_vars["role"] == "detective")
        alive_before = len([player for player in state.players.values() if player.vars["alive"]])

        runtime.perform_action(700, mafias[0].user_id, mafias[0].name, "choose_kill_target", {"target_player": str(towns[0].user_id)})
        runtime.perform_action(700, mafias[1].user_id, mafias[1].name, "choose_kill_target", {"target_player": str(towns[1].user_id)})
        runtime.perform_action(700, doctor.user_id, doctor.name, "choose_save_target", {"target_player": str(doctor.user_id)})
        runtime.perform_action(700, detective.user_id, detective.name, "investigate_target", {"target_player": str(mafias[0].user_id)})

        alive_after = len([player for player in state.players.values() if player.vars["alive"]])
        self.assertEqual(alive_before, alive_after)
        self.assertEqual("day_vote", state.phase_id)
        self.assertEqual([towns[0].user_id, towns[1].user_id], state.logs[-2]["data"].get("mafia_tie"))

    def test_doctor_cannot_repeat_previous_night_target(self):
        runtime, state = self.build_mafia(count=5)
        mafia = next(player for player in state.players.values() if player.private_vars["role"] == "mafia")
        doctor = next(player for player in state.players.values() if player.private_vars["role"] == "doctor")
        detective = next(player for player in state.players.values() if player.private_vars["role"] == "detective")
        villagers = [player for player in state.players.values() if player.private_vars["role"] == "villager"]
        saved = doctor

        runtime.perform_action(700, mafia.user_id, mafia.name, "choose_kill_target", {"target_player": str(villagers[0].user_id)})
        runtime.perform_action(700, doctor.user_id, doctor.name, "choose_save_target", {"target_player": str(saved.user_id)})
        runtime.perform_action(700, detective.user_id, detective.name, "investigate_target", {"target_player": str(mafia.user_id)})

        alive = [player for player in state.players.values() if player.vars["alive"]]
        vote_targets = [alive[1].user_id, alive[0].user_id, alive[3].user_id, alive[2].user_id, alive[0].user_id]
        for voter, target_id in zip(alive, vote_targets):
            if voter.user_id == target_id:
                target_id = next(player.user_id for player in alive if player.user_id != voter.user_id)
            runtime.perform_action(700, voter.user_id, voter.name, "vote_player", {"target_player": str(target_id)})

        self.assertEqual("night_mafia", state.phase_id)
        victim = next(player for player in state.players.values() if player.private_vars["role"] != "mafia" and player.vars["alive"] and player.user_id != mafia.user_id)
        runtime.perform_action(700, mafia.user_id, mafia.name, "choose_kill_target", {"target_player": str(victim.user_id)})
        self.assertEqual("night_doctor", state.phase_id)
        control = runtime.get_action_controls(700, doctor.user_id)[0]
        option_ids = {int(option.value) for option in control.inputs[0].options}
        self.assertNotIn(saved.user_id, option_ids)

    def test_simple_race_has_miniapp_component_schema(self):
        runtime = GameRuntime()
        runtime.register_game(SimpleRaceGame())
        runtime.create_game(701, "simple_race", 1, "P1")
        view = runtime.get_player_view(701, 1)
        self.assertEqual("1.1", view["schema_version"])
        self.assertTrue(any(item["type"] == "race_track" for item in view["components"]))


class MafiaRuleTests(unittest.TestCase):
    def test_game_requires_five_players(self):
        runtime = GameRuntime()
        runtime.register_game(MafiaBasicGame())
        runtime.create_game(702, "mafia_basic", 1, "P1")
        for user_id in range(2, 5):
            runtime.perform_action(702, user_id, f"P{user_id}", "join_game")
        result = runtime.perform_action(702, 1, "P1", "start_game")
        self.assertFalse(result.ok)
        self.assertEqual("lobby", runtime.get_game(702).phase_id)


if __name__ == "__main__":
    unittest.main()
