import unittest

from tools.gui_debugger.app import create_app
from tools.gui_debugger.session import GuiDebugSession


class GuiDebuggerApiTests(unittest.TestCase):
    def setUp(self):
        self.session = GuiDebugSession()
        self.app = create_app(self.session)
        self.app.testing = True
        self.client = self.app.test_client()

    def test_create_game_snapshot_and_action(self):
        response = self.client.post(
            "/api/game/create",
            json={
                "game_type": "simple_race",
                "player_count": 2,
                "auto_join": True,
                "debug_enabled": True,
                "seed": 42,
            },
        )
        self.assertEqual(200, response.status_code)
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        snapshot = payload["snapshot"]
        self.assertEqual("simple_race", snapshot["state"]["game_type"])
        self.assertEqual(2, len(snapshot["test_players"]))

        response = self.client.post("/api/action/perform", json={"user_id": 1, "action_id": "start_game", "payload": {}})
        payload = response.get_json()
        self.assertTrue(payload["ok"])
        self.assertEqual("race", payload["snapshot"]["state"]["phase_id"])

    def test_debug_can_be_toggled_off(self):
        self.client.post(
            "/api/game/create",
            json={"game_type": "simple_race", "player_count": 1, "auto_join": True, "debug_enabled": True},
        )
        before = len(self.session.state.debug_events)
        self.client.post("/api/debug/toggle", json={"enabled": False})
        self.client.post("/api/action/perform", json={"user_id": 1, "action_id": "start_game", "payload": {}})
        after = len(self.session.state.debug_events)
        self.assertEqual(before, after)
        self.assertFalse(self.session.state.debug_enabled)

    def test_player_view_endpoint_is_miniapp_ready(self):
        self.client.post(
            "/api/game/create",
            json={"game_type": "mafia_basic", "player_count": 5, "auto_join": True, "debug_enabled": True, "seed": 12},
        )
        self.client.post("/api/action/perform", json={"user_id": 1, "action_id": "start_game", "payload": {}})
        response = self.client.get("/api/player-view/1")
        self.assertEqual(200, response.status_code)
        view = response.get_json()["view"]
        self.assertEqual("1.1", view["schema_version"])
        self.assertIn("components", view)
        self.assertIn("actions", view)

    def test_miniapp_page_loads(self):
        response = self.client.get("/miniapp?user_id=1")
        self.assertEqual(200, response.status_code)
        self.assertIn(b"Boardgame Mini App Preview", response.data)


if __name__ == "__main__":
    unittest.main()
