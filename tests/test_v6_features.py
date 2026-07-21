from __future__ import annotations

import hashlib
import hmac
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.parse import urlencode

from engine.persistence import SQLiteGameStore
from engine.realtime import RealtimeEventBus
from engine.runtime import GameRuntime
from games.checkers.game import CheckersGame
from telegram_miniapp_auth import MiniAppAuthError, validate_init_data


class PersistenceTests(unittest.TestCase):
    def test_game_survives_runtime_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteGameStore(Path(tmp) / "games.sqlite3")
            runtime = GameRuntime(store=store)
            runtime.register_game(CheckersGame())
            runtime.create_game(101, "checkers", 11, "Black")
            runtime.perform_action(101, 22, "Red", "join_game")
            runtime.perform_action(101, 11, "Black", "start_game")
            move_id = runtime.get_action_controls(101, 11)[0].inputs[0].options[0].value
            runtime.perform_action(101, 11, "Black", "move_piece", {"move_id": move_id})
            runtime.get_game(101).private_vars["integer_key_map"] = {11: 22}
            runtime._commit(runtime.get_game(101), "test_integer_keys")

            restored = GameRuntime(store=store)
            restored.register_game(CheckersGame())
            self.assertEqual(1, restored.restore_games())
            state = restored.get_game(101)
            self.assertIsNotNone(state)
            self.assertEqual(1, state.vars["move_number"])
            self.assertEqual(22, state.current_player_id())
            self.assertEqual({11: 22}, state.private_vars["integer_key_map"])
            self.assertEqual(101, restored.find_active_chat_for_user(11))


class TelegramInitDataTests(unittest.TestCase):
    TOKEN = "123456789:TEST_TOKEN_VALUE"

    @classmethod
    def signed_init_data(cls, user_id: int = 77) -> str:
        values = {
            "auth_date": str(int(time.time())),
            "query_id": "AAExampleQuery",
            "user": json.dumps({"id": user_id, "first_name": "Kiara", "username": "kiara"}, separators=(",", ":")),
        }
        check = "\n".join(f"{key}={values[key]}" for key in sorted(values))
        secret = hmac.new(b"WebAppData", cls.TOKEN.encode(), hashlib.sha256).digest()
        values["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        return urlencode(values)

    def test_valid_signature_returns_identity(self):
        identity = validate_init_data(self.signed_init_data(), self.TOKEN)
        self.assertEqual(77, identity.user_id)
        self.assertEqual("Kiara", identity.display_name)

    def test_modified_data_is_rejected(self):
        tampered = self.signed_init_data().replace("%22id%22%3A77", "%22id%22%3A78")
        with self.assertRaises(MiniAppAuthError):
            validate_init_data(tampered, self.TOKEN)


class RealtimeTests(unittest.TestCase):
    def test_waiter_receives_new_revision(self):
        bus = RealtimeEventBus()
        received = {}

        def waiter():
            received.update(bus.wait(5, 0, timeout=1.0))

        thread = threading.Thread(target=waiter)
        thread.start()
        time.sleep(0.03)
        bus.publish(5, "action_performed", {"action_id": "move_piece"})
        thread.join(1.0)
        self.assertEqual("action_performed", received["type"])
        self.assertEqual(1, received["revision"])


class FrontendFeatureTests(unittest.TestCase):
    def test_miniapp_contains_drag_sound_replay_and_websocket(self):
        root = Path(__file__).resolve().parents[1]
        script = (root / "tools/gui_debugger/static/miniapp.js").read_text(encoding="utf-8")
        template = (root / "tools/gui_debugger/templates/miniapp.html").read_text(encoding="utf-8")
        self.assertIn("beginPieceDrag", script)
        self.assertIn("class SoundEngine", script)
        self.assertIn("renderAnimationTimeline", script)
        self.assertIn("new WebSocket", script)
        self.assertNotIn("setInterval(() =>", script)
        self.assertIn("replayLastMoveButton", template)
        self.assertIn("soundToggleButton", template)


if __name__ == "__main__":
    unittest.main()
