from pathlib import Path

from tools.gui_debugger.app import create_app


ROOT = Path(__file__).resolve().parents[1]
CSS_PATH = ROOT / "tools" / "gui_debugger" / "static" / "blueprint.css"
JS_PATH = ROOT / "tools" / "gui_debugger" / "static" / "blueprint.js"


def test_blueprint_layout_has_explicit_hidden_and_column_workspace_rules():
    css = CSS_PATH.read_text(encoding="utf-8")
    assert "[hidden] { display: none !important; }" in css
    assert "#bpGraphWorkspace.workspace-pane.active" in css
    assert "flex-direction: column" in css
    assert ".ide-center" in css and "min-height: 0" in css
    assert ".ide-main" in css and "overflow: hidden" in css


def test_bottom_panel_collapse_updates_shell_grid_row():
    js = JS_PATH.read_text(encoding="utf-8")
    assert 'classList.toggle("bottom-collapsed",collapsed)' in js
    assert '$("bpCollapseBottom").textContent=collapsed?"⌃":"⌄"' in js


def test_blueprint_page_marks_debug_bar_hidden_in_design_initial_state():
    app = create_app()
    with app.test_client() as client:
        html = client.get("/graph").get_data(as_text=True)
    assert 'id="bpDebugBar" class="debug-bar" hidden' in html
    assert "V11.1 Layout Fixed" in html
