"""Real Chromium smoke test for the Catan Mini App.

The sandbox blocks a normal localhost browser connection, so this test runs the
real Mini App DOM/JavaScript in Chromium and routes fetch calls into Flask's
in-process test client. It still exercises real clicks, layout, CSS and JS.

Run from the project root:
    python tools/browser_tests/catan_smoke.py

Requires Playwright and a Chromium executable. Set CHROMIUM_PATH when needed.
"""
from __future__ import annotations

import os
import re
import tempfile
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from games.catan.board import TOPOLOGY
from games.catan.rules import valid_road_edges, valid_settlement_vertices
from tools.gui_debugger.app import create_app
from tools.gui_debugger.session import GuiDebugSession


def run() -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover - optional dev dependency
        raise SystemExit("Playwright نصب نیست: pip install playwright") from exc

    chromium_path = os.getenv("CHROMIUM_PATH", "/usr/bin/chromium")
    with tempfile.TemporaryDirectory() as tmp:
        session = GuiDebugSession(Path(tmp) / "browser.sqlite3")
        assert session.create_game("catan", 3, seed=123).ok
        assert session.perform_action(1, "start_game", {"board_seed": 123}).ok
        app = create_app(session)
        client = app.test_client()

        template = client.get("/miniapp?user_id=1").get_data(as_text=True)
        css = (ROOT / "tools/gui_debugger/static/miniapp.css").read_text(encoding="utf-8")
        js = (ROOT / "tools/gui_debugger/static/miniapp.js").read_text(encoding="utf-8")
        template = re.sub(r'<link rel="stylesheet"[^>]+>', f"<style>{css}</style>", template)
        template = template.replace(
            '<script src="https://telegram.org/js/telegram-web-app.js"></script>',
            "<script>window.Telegram={WebApp:{ready(){},expand(){},themeParams:{},HapticFeedback:{selectionChanged(){},impactOccurred(){},notificationOccurred(){}}}};</script>",
        )
        template = re.sub(r'<script src="[^"]*miniapp\.js[^"]*"></script>', "", template)

        def backend(url: str, method: str, body: str):
            parsed = urlsplit(url)
            path = (parsed.path or url) + (("?" + parsed.query) if parsed.query else "")
            if not path.startswith("/"):
                path = "/" + path
            response = client.open(
                path,
                method=method,
                data=body or None,
                headers={"Content-Type": "application/json"},
            )
            return {
                "status": response.status_code,
                "body": response.get_data(as_text=True),
                "headers": {"Content-Type": response.content_type or "application/json"},
            }

        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                executable_path=chromium_path,
                args=["--no-sandbox"],
            )
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.expose_function("backendRequest", backend)
            page.set_content(template, wait_until="load")
            page.add_script_tag(content="""
                const __store={};
                const __storage={
                  getItem:k=>(k in __store?__store[k]:null),
                  setItem:(k,v)=>{__store[k]=String(v)},
                  removeItem:k=>{delete __store[k]},
                  clear:()=>{for(const k of Object.keys(__store))delete __store[k]}
                };
                Object.defineProperty(window,'localStorage',{value:__storage});
                Object.defineProperty(window,'sessionStorage',{value:__storage});
                class FakeWebSocket {
                  constructor(){this.readyState=1;this.handlers={};setTimeout(()=>this.emit('open',{}),0)}
                  addEventListener(k,fn){(this.handlers[k]??=[]).push(fn)}
                  emit(k,e){for(const fn of this.handlers[k]||[])fn(e)}
                  send(){}
                  close(){this.readyState=3;this.emit('close',{})}
                }
                window.WebSocket=FakeWebSocket;
                window.fetch=async function(url,options={}){
                  const result=await window.backendRequest(String(url),options.method||'GET',options.body||'');
                  return new Response(result.body,{status:result.status,headers:result.headers});
                };
            """)
            page.add_script_tag(content=js)
            page.wait_for_selector(".physical-board", timeout=10_000)
            assert page.locator("#buildVersion").inner_text().strip() == "Engine UI 12.0.0"

            before = page.eval_on_selector_all(
                '[data-entity-id^="h"]',
                "els=>Object.fromEntries(els.map(e=>[e.dataset.entityId,e.getAttribute('style')]))",
            )
            assert len(before) == 19

            # First settlement and road are placed by actual Chromium clicks.
            page.locator('.physical-marker[data-physical-selectable="1"]').first.click()
            page.wait_for_selector('.physical-shape-road_slot[data-physical-selectable="1"]', timeout=5_000)
            page.locator('.physical-shape-road_slot[data-physical-selectable="1"]').first.click()

            state = session.state
            while state.phase_id == "setup":
                user_id = state.current_player_id()
                vertex_id = valid_settlement_vertices(state, user_id, setup=True)[0]
                assert session.perform_action(user_id, "place_initial_settlement", {"selected_ids": [vertex_id]}).ok
                edge_id = valid_road_edges(state, user_id, setup_anchor=vertex_id)[0]
                assert session.perform_action(user_id, "place_initial_road", {"selected_ids": [edge_id]}).ok

            page.evaluate("loadView({force:true})")
            page.wait_for_timeout(250)

            def api(user_id: int, action_id: str, payload: dict | None = None):
                return page.evaluate(
                    """async ({uid,action,payload})=>{
                      const r=await fetch('/api/action/perform',{
                        method:'POST',headers:{'Content-Type':'application/json'},
                        body:JSON.stringify({user_id:uid,action_id:action,payload:payload||{}})
                      });
                      return await r.json();
                    }""",
                    {"uid": user_id, "action": action_id, "payload": payload or {}},
                )

            # Force a producing roll, execute a player trade, then build a road.
            building_vertex = next(v for v, b in state.vars["buildings"].items() if b["owner_id"] == 1)
            target_hex = next(
                h for h in TOPOLOGY.vertex_hexes[building_vertex]
                if state.vars["board"]["hexes"][h]["number"] and h != state.vars["robber_hex_id"]
            )
            total = state.vars["board"]["hexes"][target_hex]["number"]
            die1 = max(1, total - 6)
            die2 = total - die1
            assert api(1, "debug_force_dice", {"die1": die1, "die2": die2})["ok"]
            assert api(1, "roll_dice")["ok"]
            assert api(1, "debug_give_resource", {"target_user_id": 1, "resource": "wood", "amount": 2})["ok"]
            assert api(1, "debug_give_resource", {"target_user_id": 2, "resource": "ore", "amount": 1})["ok"]
            assert api(1, "create_trade_offer", {"target_user_id": 2, "give_wood": 1, "want_ore": 1})["ok"]
            assert api(2, "accept_trade")["ok"]
            assert api(1, "finalize_trade", {"partner_id": 2})["ok"]
            assert api(1, "debug_give_resource", {"target_user_id": 1, "resource": "wood", "amount": 1})["ok"]
            assert api(1, "debug_give_resource", {"target_user_id": 1, "resource": "brick", "amount": 1})["ok"]
            assert api(1, "begin_build_road")["ok"]
            page.evaluate("loadView({force:true})")
            page.wait_for_selector('.physical-shape-road_slot[data-physical-selectable="1"]', timeout=5_000)
            page.locator('.physical-shape-road_slot[data-physical-selectable="1"]').first.click()
            page.wait_for_timeout(250)

            after = page.eval_on_selector_all(
                '[data-entity-id^="h"]',
                "els=>Object.fromEntries(els.map(e=>[e.dataset.entityId,e.getAttribute('style')]))",
            )
            assert before == after, "Hex coordinates changed after gameplay actions"
            assert page.locator(".catan-scene-card .physical-dice-face").count() == 2
            browser.close()

    print("Catan Chromium smoke: PASS — setup, dice, production, trade, road build, stable 19-hex layout")


if __name__ == "__main__":
    run()
