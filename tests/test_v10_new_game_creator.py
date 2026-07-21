from __future__ import annotations

import shutil
import sys
import unittest
from pathlib import Path

from engine.blueprint.scaffold import create_blueprint_game
from engine.runtime import GameRuntime
from games.loader import GAMES_ROOT, load_game


class NewGameCreatorTests(unittest.TestCase):
    game_id = "test_generated_lobby_game"

    def setUp(self):
        self.target = GAMES_ROOT / self.game_id
        shutil.rmtree(self.target, ignore_errors=True)
        for key in list(sys.modules):
            if key.startswith(f"games.{self.game_id}"):
                sys.modules.pop(key, None)

    def tearDown(self):
        shutil.rmtree(self.target, ignore_errors=True)
        for key in list(sys.modules):
            if key.startswith(f"games.{self.game_id}"):
                sys.modules.pop(key, None)

    def test_creator_builds_complete_lobby_and_playing_starter(self):
        created = create_blueprint_game(
            games_root=GAMES_ROOT,
            title="Generated Lobby Game",
            game_id=self.game_id,
            min_players=2,
            max_players=4,
            auto_join_host=True,
        )
        expected = {
            "game.py",
            "presentation.py",
            "blueprint_nodes.py",
            "blueprints/package.json",
            "blueprints/join_game.json",
            "blueprints/start_game.json",
        }
        self.assertTrue(expected.issubset(set(created.files)))

        game = load_game(self.game_id)
        self.assertEqual(game.validate_blueprints(), [])
        self.assertEqual(game.blueprint_package.phase_turns["lobby"], "lobby_turn")
        self.assertEqual(game.blueprint_package.turn_actions["lobby_turn"], ["join_game", "start_game"])
        self.assertEqual(game.blueprint_package.phase_turns["playing"], "play_turn")
        self.assertEqual(game.blueprint_package.turn_actions["play_turn"], [])

        runtime = GameRuntime(debug=True)
        runtime.register_game(game)
        self.assertTrue(runtime.create_game(101, self.game_id, 1, "P1").ok)
        state = runtime.get_game(101)
        self.assertEqual(state.phase_id, "lobby")
        self.assertEqual(state.turn_id, "lobby_turn")
        self.assertIn(1, state.players)

        self.assertTrue(runtime.perform_action(101, 2, "P2", "join_game").ok)
        self.assertTrue(runtime.perform_action(101, 1, "P1", "start_game").ok)
        state = runtime.get_game(101)
        self.assertTrue(state.started)
        self.assertEqual(state.phase_id, "playing")
        self.assertEqual(state.turn_id, "play_turn")
        self.assertEqual(state.turn_order, [1, 2])

    def test_creator_does_not_overwrite_existing_game(self):
        create_blueprint_game(games_root=GAMES_ROOT, title="First", game_id=self.game_id)
        with self.assertRaises(ValueError):
            create_blueprint_game(games_root=GAMES_ROOT, title="Second", game_id=self.game_id)


class NewGameCreatorApiTests(unittest.TestCase):
    game_id = "test_creator_api_game"

    def setUp(self):
        self.target = GAMES_ROOT / self.game_id
        shutil.rmtree(self.target, ignore_errors=True)
        for key in list(sys.modules):
            if key.startswith(f"games.{self.game_id}"):
                sys.modules.pop(key, None)
        from tools.gui_debugger.app import create_app
        self.app = create_app()
        self.client = self.app.test_client()

    def tearDown(self):
        shutil.rmtree(self.target, ignore_errors=True)
        for key in list(sys.modules):
            if key.startswith(f"games.{self.game_id}"):
                sys.modules.pop(key, None)

    def test_api_creates_and_hot_registers_lobby_game(self):
        response = self.client.post("/api/blueprint-games", json={
            "title": "API Creator Game",
            "game_id": self.game_id,
            "min_players": 2,
            "max_players": 5,
            "auto_join_host": True,
        })
        self.assertEqual(response.status_code, 201, response.get_json())
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["created"]["game_id"], self.game_id)
        self.assertIn("join_game", payload["blueprint"]["actions"][0]["id"])

        listing = self.client.get("/api/blueprints").get_json()["blueprints"]
        self.assertIn(self.game_id, {item["game_id"] for item in listing})
        graph = self.client.get(f"/api/blueprint/{self.game_id}/graph/start_game")
        self.assertEqual(graph.status_code, 200)
        node_types = {item["type_id"] for item in graph.get_json()["graph"]["node_types"]}
        self.assertIn("state.start_game", node_types)


    def test_api_can_generate_game_id_from_name_only(self):
        title = "نام فارسی بازی تست"
        from engine.blueprint.scaffold import suggest_game_id
        generated_id = suggest_game_id(title)
        generated_dir = GAMES_ROOT / generated_id
        shutil.rmtree(generated_dir, ignore_errors=True)
        try:
            response = self.client.post("/api/blueprint-games", json={
                "title": title,
                "min_players": 2,
                "max_players": 4,
            })
            self.assertEqual(response.status_code, 201, response.get_json())
            self.assertEqual(response.get_json()["created"]["game_id"], generated_id)
        finally:
            shutil.rmtree(generated_dir, ignore_errors=True)
            for key in list(sys.modules):
                if key.startswith(f"games.{generated_id}"):
                    sys.modules.pop(key, None)

    def test_studio_page_contains_new_game_and_lobby_preview(self):
        html = self.client.get("/graph").get_data(as_text=True)
        self.assertIn('id="bpNewGame"', html)
        self.assertIn('id="bpNewGameModal"', html)
        self.assertIn("Action: join_game", html)
        self.assertIn("Action: start_game", html)


if __name__ == "__main__":
    unittest.main()
