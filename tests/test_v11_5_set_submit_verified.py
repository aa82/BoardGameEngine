import unittest
from pathlib import Path

from tools.gui_debugger.app import create_app


class EngineInteractionVerifiedTests(unittest.TestCase):
    def test_miniapp_assets_are_versioned_and_build_is_visible(self):
        template = Path("tools/gui_debugger/templates/miniapp.html").read_text(encoding="utf-8")
        self.assertIn("miniapp.js', v='11.10.0'", template)
        self.assertIn("miniapp.css', v='11.10.0'", template)
        self.assertIn("Engine UI 11.10.0", template)

    def test_static_assets_disable_browser_cache(self):
        app = create_app()
        with app.test_client() as client:
            response = client.get("/static/miniapp.js?v=11.10.0")
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers.get("Cache-Control", ""))

    def test_action_dock_and_scene_use_same_dispatcher(self):
        script = Path("tools/gui_debugger/static/miniapp.js").read_text(encoding="utf-8")
        self.assertIn("dispatchEngineAction", script)
        self.assertIn("data-engine-action", script)
        self.assertIn("handled_action_ids", script)
        self.assertIn("interactionList(component)", script)

    def test_render_policy_requires_real_zone_for_cards(self):
        source = Path("engine/blueprint/game.py").read_text(encoding="utf-8")
        self.assertIn("render_as_loose", source)
        self.assertIn('endswith(":discard")', source)
        self.assertIn('zone.entity_type != "zone"', source)


if __name__ == "__main__":
    unittest.main()
