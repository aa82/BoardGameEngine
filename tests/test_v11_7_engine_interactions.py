import tempfile
import unittest
from pathlib import Path

from tools.gui_debugger.app import create_app
from tools.gui_debugger.session import GuiDebugSession


class EngineInteractionApiTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".sqlite3", delete=False)
        handle.close()
        self.db_path = Path(handle.name)
        self.session = GuiDebugSession(database_path=self.db_path)
        self.app = create_app(self.session)
        self.client = self.app.test_client()

    def tearDown(self):
        self.db_path.unlink(missing_ok=True)

    def test_all_ui_actions_share_working_api_route(self):
        created = self.client.post("/api/game/create", json={
            "game_type": "set", "player_count": 3, "auto_join": True, "seed": 2,
        }).get_json()
        self.assertTrue(created["ok"])
        started = self.client.post("/api/action/perform", json={
            "user_id": 1, "action_id": "start_game", "payload": {},
        }).get_json()
        self.assertTrue(started["ok"], started["message"])
        vote = self.client.post("/api/action/perform", json={
            "user_id": 1, "action_id": "vote_deal_three", "payload": {},
        }).get_json()
        self.assertTrue(vote["ok"], vote["message"])
        called = self.client.post("/api/action/perform", json={
            "user_id": 2, "action_id": "call_set", "payload": {},
        }).get_json()
        self.assertTrue(called["ok"], called["message"])

    def test_player_view_contains_only_authoritative_table_cards(self):
        self.client.post("/api/game/create", json={"game_type": "set", "player_count": 2, "auto_join": True, "seed": 2})
        self.client.post("/api/action/perform", json={"user_id": 1, "action_id": "start_game", "payload": {}})
        data = self.client.get("/api/player-view/1").get_json()
        scene = next(item for item in data["view"]["components"] if item.get("type") == "component_scene")
        state = self.session.state
        cards = [item for item in scene["entities"] if item["type"] == "card"]
        self.assertEqual({item["id"] for item in cards}, set(state.vars["table_card_ids"]))
        self.assertTrue(all(item.get("zone_id") == "table_zone" for item in cards))
        self.assertFalse(any(item["type"] == "zone" and item.get("render_self") for item in scene["entities"]))


if __name__ == "__main__":
    unittest.main()
