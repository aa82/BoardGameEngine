from __future__ import annotations

import os
import socket
import json
import webbrowser
from threading import Timer

from flask import Flask, Response, jsonify, render_template, request, send_from_directory
from werkzeug.utils import secure_filename
try:
    from flask_sock import Sock
except ImportError:  # Allows HTTP-only editor tests before optional websocket deps are installed.
    class Sock:
        def __init__(self, app=None):
            self.app = app

        def route(self, _rule):
            def decorator(func):
                return func
            return decorator

from engine.graph import generate_game_module
from engine.blueprint.scaffold import create_blueprint_game, normalize_game_id, suggest_game_id
from tools.gui_debugger.session import CHAT_ID, PROJECT_ROOT, GuiDebugSession


def create_app(session: GuiDebugSession | None = None) -> Flask:
    app = Flask(__name__)
    app.config["JSON_AS_ASCII"] = False
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
    debug_session = session or GuiDebugSession()
    app.extensions["gui_debug_session"] = debug_session
    sock = Sock(app)

    @app.after_request
    def disable_miniapp_static_cache(response):
        if request.path.startswith("/static/") or request.path.startswith("/game-assets/"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response


    @sock.route("/ws/game")
    def game_socket(ws):
        try:
            hello = json.loads(ws.receive() or "{}")
        except (TypeError, json.JSONDecodeError):
            hello = {}
        user_id = int(hello.get("user_id") or request.args.get("user_id") or debug_session.selected_actor_id)
        revision = debug_session.realtime.revision(CHAT_ID)
        ws.send(json.dumps({"type": "connected", "chat_id": CHAT_ID, "user_id": user_id, "revision": revision}))
        while True:
            event = debug_session.realtime.wait(CHAT_ID, revision, timeout=22.0)
            revision = int(event.get("revision") or revision)
            try:
                ws.send(json.dumps(event, ensure_ascii=False))
            except Exception:
                break

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/graph")
    @app.get("/blueprint")
    def graph_page():
        return render_template("blueprint.html")

    @app.get("/hybrid-graph")
    def hybrid_graph_page():
        return render_template("graph.html")


    @app.get("/api/blueprint-games/new/options")
    def new_blueprint_game_options():
        return jsonify({
            "ok": True,
            "templates": [
                {
                    "id": "lobby_starter",
                    "title": "Lobby Starter",
                    "description": "لابی کامل، ورود بازیکن، شروع توسط میزبان، فاز playing و play_turn خالی.",
                }
            ],
            "defaults": {
                "min_players": 2,
                "max_players": 8,
                "auto_join_host": True,
            },
        })

    @app.post("/api/blueprint-games")
    def create_new_blueprint_game():
        data = request.get_json(silent=True) or {}
        title = str(data.get("title") or "").strip()
        game_id = normalize_game_id(str(data.get("game_id") or "")) or suggest_game_id(title)
        description = str(data.get("description") or "").strip()
        try:
            created = create_blueprint_game(
                games_root=PROJECT_ROOT / "games",
                title=title,
                game_id=game_id,
                description=description,
                min_players=int(data.get("min_players") or 2),
                max_players=int(data.get("max_players") or 8),
                auto_join_host=bool(data.get("auto_join_host", True)),
            )
            try:
                debug_session.register_generated_game(created.game_id)
            except Exception:
                import shutil
                shutil.rmtree(created.directory, ignore_errors=True)
                raise
            view = debug_session.runtime.get_blueprint_package(created.game_id)
        except (ValueError, KeyError, TypeError, OSError, ImportError, RuntimeError) as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        return jsonify({
            "ok": True,
            "message": f"بازی {created.title} ساخته شد؛ لابی، join_game و start_game آماده‌اند.",
            "created": created.to_dict(),
            "blueprint": view,
        }), 201

    @app.get("/api/blueprints")
    def blueprints():
        items = []
        for game_def in debug_session.runtime.game_defs.values():
            if not getattr(game_def, "uses_blueprint_runtime", False):
                continue
            view = game_def.blueprint_view()
            items.append({
                "game_id": game_def.game_id,
                "title": view["title"],
                "version": view["version"],
                "graphs": view["graphs"],
                "validation_errors": view["validation_errors"],
            })
        return jsonify({"ok": True, "blueprints": items})

    @app.get("/api/blueprint/<game_type>")
    def blueprint_package(game_type: str):
        view = debug_session.runtime.get_blueprint_package(game_type)
        if view is None:
            return jsonify({"ok": False, "message": "این بازی Blueprint-first نیست."}), 404
        return jsonify({"ok": True, "blueprint": view})

    @app.get("/api/blueprint/<game_type>/graph/<graph_id>")
    def blueprint_graph(game_type: str, graph_id: str):
        try:
            view = debug_session.runtime.get_blueprint_graph(game_type, graph_id)
        except KeyError:
            view = None
        if view is None:
            return jsonify({"ok": False, "message": "گراف Blueprint پیدا نشد."}), 404
        return jsonify({"ok": True, "graph": view})

    @app.get("/api/blueprint/<game_type>/assets")
    def blueprint_assets(game_type: str):
        game_def = debug_session.runtime.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return jsonify({"ok": False, "message": "بازی Blueprint-first پیدا نشد."}), 404
        root = game_def.blueprint_package.source_dir.parent / "assets"
        root.mkdir(parents=True, exist_ok=True)
        assets = []
        for path in sorted(root.iterdir()):
            if path.is_file():
                assets.append({"name": path.name, "size": path.stat().st_size, "url": f"/game-assets/{game_type}/{path.name}"})
        return jsonify({"ok": True, "assets": assets})

    @app.post("/api/blueprint/<game_type>/assets")
    def upload_blueprint_asset(game_type: str):
        game_def = debug_session.runtime.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return jsonify({"ok": False, "message": "بازی Blueprint-first پیدا نشد."}), 404
        upload = request.files.get("file")
        if upload is None or not upload.filename:
            return jsonify({"ok": False, "message": "فایل انتخاب نشده است."}), 400
        filename = secure_filename(upload.filename)
        if not filename:
            return jsonify({"ok": False, "message": "نام فایل معتبر نیست."}), 400
        allowed = {".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif"}
        if os.path.splitext(filename)[1].lower() not in allowed:
            return jsonify({"ok": False, "message": "فقط فایل‌های تصویری مجازند."}), 400
        root = game_def.blueprint_package.source_dir.parent / "assets"
        root.mkdir(parents=True, exist_ok=True)
        target = root / filename
        upload.save(target)
        return jsonify({"ok": True, "asset": {"name": filename, "size": target.stat().st_size, "url": f"/game-assets/{game_type}/{filename}"}}), 201

    @app.delete("/api/blueprint/<game_type>/assets/<filename>")
    def delete_blueprint_asset(game_type: str, filename: str):
        game_def = debug_session.runtime.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return jsonify({"ok": False, "message": "بازی Blueprint-first پیدا نشد."}), 404
        root = (game_def.blueprint_package.source_dir.parent / "assets").resolve()
        target = (root / secure_filename(filename)).resolve()
        if target.parent != root:
            return jsonify({"ok": False, "message": "مسیر نامعتبر است."}), 400
        target.unlink(missing_ok=True)
        return jsonify({"ok": True, "message": "Asset حذف شد."})

    @app.get("/game-assets/<game_type>/<filename>")
    def serve_blueprint_asset(game_type: str, filename: str):
        game_def = debug_session.runtime.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return jsonify({"ok": False, "message": "بازی پیدا نشد."}), 404
        root = game_def.blueprint_package.source_dir.parent / "assets"
        return send_from_directory(root, filename)

    @app.get("/api/blueprint/<game_type>/components")
    def blueprint_components(game_type: str):
        game_def = debug_session.runtime.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return jsonify({"ok": False, "message": "بازی Blueprint-first پیدا نشد."}), 404
        return jsonify({"ok": True, "library": game_def.component_library_view()})

    @app.post("/api/blueprint/<game_type>/components")
    def save_blueprint_components(game_type: str):
        game_def = debug_session.runtime.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return jsonify({"ok": False, "message": "بازی Blueprint-first پیدا نشد."}), 404
        data = request.get_json(silent=True) or {}
        try:
            game_def.save_component_library(data)
        except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        return jsonify({"ok": True, "message": "کتابخانه المان‌ها ذخیره شد.", "library": game_def.component_library_view()})

    @app.get("/api/blueprint/<game_type>/problems")
    def blueprint_problems(game_type: str):
        game_def = debug_session.runtime.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return jsonify({"ok": False, "message": "بازی Blueprint-first پیدا نشد."}), 404
        return jsonify({"ok": True, "problems": game_def.blueprint_problems()})

    @app.get("/api/blueprint/<game_type>/history")
    def blueprint_history(game_type: str):
        game_def = debug_session.runtime.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return jsonify({"ok": False, "message": "بازی Blueprint-first پیدا نشد."}), 404
        return jsonify({"ok": True, "history": game_def.history_list(request.args.get("kind"), request.args.get("item_id"))})

    @app.get("/api/blueprint/<game_type>/history/<filename>")
    def blueprint_history_item(game_type: str, filename: str):
        game_def = debug_session.runtime.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return jsonify({"ok": False, "message": "بازی Blueprint-first پیدا نشد."}), 404
        try:
            record = game_def.blueprint_history.read(filename)
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        return jsonify({"ok": True, "record": record})

    @app.post("/api/blueprint/<game_type>/history/<filename>/restore")
    def restore_blueprint_history(game_type: str, filename: str):
        game_def = debug_session.runtime.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return jsonify({"ok": False, "message": "بازی Blueprint-first پیدا نشد."}), 404
        try:
            record = game_def.restore_history(filename)
        except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        return jsonify({"ok": True, "message": "نسخه انتخاب‌شده بازیابی شد.", "record": {k:v for k,v in record.items() if k != "data"}})

    @app.post("/api/blueprint/<game_type>/refactor")
    def blueprint_refactor(game_type: str):
        game_def = debug_session.runtime.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return jsonify({"ok": False, "message": "بازی Blueprint-first پیدا نشد."}), 404
        data = request.get_json(silent=True) or {}
        try:
            game_def.refactor_identifier(str(data.get("kind") or ""), str(data.get("old_id") or ""), str(data.get("new_id") or ""))
        except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        return jsonify({"ok": True, "message": "تغییر نام و تمام Referenceها اعمال شد.", "blueprint": game_def.blueprint_view()})

    @app.get("/api/blueprint-templates")
    def blueprint_templates():
        return jsonify({"ok": True, "templates": [
            {"id":"standard_lobby","title":"Standard Lobby","category":"Flow","description":"ورود، شروع توسط میزبان و انتقال به playing"},
            {"id":"turn_loop","title":"Turn-Based Loop","category":"Flow","description":"Action نوبتی، بررسی پایان و Next Turn"},
            {"id":"dice_action","title":"Roll Physical Dice","category":"Components","description":"Roll Dice، نمایش نتیجه و ادامه جریان"},
            {"id":"draw_card","title":"Draw From Persistent Deck","category":"Components","description":"Draw Card از Deck فیزیکی و انتقال به Zone"},
            {"id":"simultaneous_vote","title":"Wait For All Players","category":"Multiplayer","description":"دریافت پاسخ همه بازیکنان و حل نتیجه"},
        ]})

    @app.post("/api/blueprint/<game_type>/test-lab")
    def blueprint_test_lab(game_type: str):
        game_def = debug_session.runtime.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return jsonify({"ok": False, "message": "بازی Blueprint-first پیدا نشد."}), 404
        problems = game_def.blueprint_problems()
        errors = [item for item in problems if item.get("level") == "error"]
        return jsonify({
            "ok": not errors,
            "message": "Validation passed" if not errors else f"{len(errors)} خطای اجرایی پیدا شد.",
            "tests": [
                {"id":"package_validation","passed":not errors,"details":errors},
                {"id":"lobby_exists","passed":"lobby" in game_def.blueprint_package.phase_turns},
                {"id":"components_valid","passed":not game_def.blueprint_package.component_library.validate()},
            ],
        })

    @app.post("/api/blueprint/<game_type>/package")
    def save_blueprint_package(game_type: str):
        game_def = debug_session.runtime.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return jsonify({"ok": False, "message": "بازی Blueprint-first پیدا نشد."}), 404
        data = request.get_json(silent=True) or {}
        try:
            game_def.save_blueprint_package(data)
        except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        return jsonify({"ok": True, "message": "Package ذخیره و Runtime دوباره بارگذاری شد.", "blueprint": game_def.blueprint_view()})

    @app.post("/api/blueprint/<game_type>/graph")
    def create_blueprint_graph(game_type: str):
        game_def = debug_session.runtime.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return jsonify({"ok": False, "message": "بازی Blueprint-first پیدا نشد."}), 404
        data = request.get_json(silent=True) or {}
        try:
            game_def.create_blueprint_graph(str(data.get("graph_id") or ""), str(data.get("title") or ""), str(data.get("kind") or "procedure"))
        except (ValueError, KeyError, TypeError, OSError) as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        return jsonify({"ok": True, "message": "Graph جدید ساخته شد.", "blueprint": game_def.blueprint_view()})

    @app.delete("/api/blueprint/<game_type>/graph/<graph_id>")
    def delete_blueprint_graph(game_type: str, graph_id: str):
        game_def = debug_session.runtime.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return jsonify({"ok": False, "message": "بازی Blueprint-first پیدا نشد."}), 404
        try:
            game_def.delete_blueprint_graph(graph_id)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        return jsonify({"ok": True, "message": "Graph حذف شد.", "blueprint": game_def.blueprint_view()})

    @app.post("/api/blueprint/tick")
    def blueprint_tick():
        resumed = debug_session.runtime.process_due_blueprint_timers()
        return jsonify({"ok": True, "resumed": resumed})

    @app.post("/api/blueprint/<game_type>/graph/<graph_id>")
    def save_blueprint_graph(game_type: str, graph_id: str):
        game_def = debug_session.runtime.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return jsonify({"ok": False, "message": "بازی Blueprint-first پیدا نشد."}), 404
        data = request.get_json(silent=True) or {}
        try:
            game_def.save_blueprint_graph(graph_id, data)
            errors = game_def.validate_blueprints()
        except (ValueError, KeyError, TypeError, OSError) as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        return jsonify({"ok": True, "message": "گراف ذخیره و Runtime دوباره بارگذاری شد.", "validation_errors": errors})

    @app.post("/api/blueprint-debug/control")
    def blueprint_debug_control():
        state = debug_session.state
        if state is None:
            return jsonify({"ok": False, "message": "ابتدا یک بازی آزمایشی بساز."}), 400
        data = request.get_json(silent=True) or {}
        enabled = bool(data.get("enabled", True))
        state.private_vars["_blueprint_debug_control"] = {"enabled": enabled}
        resumed_reports = []
        if not enabled:
            game_def = debug_session.runtime.game_defs.get(state.game_type)
            debug_suspensions = [
                item
                for item in list(state.private_vars.get("_blueprint_suspensions", []))
                if (item.get("wait") or {}).get("type") == "debug"
            ]
            if game_def is not None and getattr(game_def, "uses_blueprint_runtime", False):
                for suspension in debug_suspensions:
                    try:
                        report = game_def.blueprint_executor.resume_debug(
                            debug_session.runtime._ctx(state),
                            str(suspension.get("id") or ""),
                            "continue",
                        )
                        resumed_reports.append(report.to_dict())
                        state.vars["_last_blueprint_execution"] = report.to_dict()
                    except (ValueError, KeyError, TypeError):
                        # A stale debug suspension should not keep the game locked forever.
                        state.private_vars["_blueprint_suspensions"] = [
                            item
                            for item in state.private_vars.get("_blueprint_suspensions", [])
                            if item.get("id") != suspension.get("id")
                        ]
            state.private_vars.pop("_blueprint_debug_pause", None)
        debug_session.runtime._commit(state, "blueprint_debug_control")
        return jsonify({
            "ok": True,
            "control": state.private_vars["_blueprint_debug_control"],
            "resumed_reports": resumed_reports,
        })

    @app.get("/api/blueprint-debug/status")
    def blueprint_debug_status():
        state = debug_session.state
        if state is None:
            return jsonify({"ok": True, "enabled": False, "pause": None})
        return jsonify({
            "ok": True,
            "enabled": bool((state.private_vars.get("_blueprint_debug_control") or {}).get("enabled")),
            "pause": state.private_vars.get("_blueprint_debug_pause"),
            "suspensions": [
                {"id": item.get("id"), "graph_id": item.get("graph_id"), "wait": item.get("wait"), "created_at": item.get("created_at")}
                for item in state.private_vars.get("_blueprint_suspensions", [])
            ],
        })

    @app.post("/api/blueprint-debug/resume")
    def blueprint_debug_resume():
        state = debug_session.state
        if state is None:
            return jsonify({"ok": False, "message": "بازی آزمایشی وجود ندارد."}), 400
        data = request.get_json(silent=True) or {}
        pause = state.private_vars.get("_blueprint_debug_pause") or {}
        suspension_id = str(data.get("suspension_id") or pause.get("suspension_id") or "")
        game_def = debug_session.runtime.game_defs.get(state.game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return jsonify({"ok": False, "message": "بازی فعلی Blueprint-first نیست."}), 400
        try:
            report = game_def.blueprint_executor.resume_debug(debug_session.runtime._ctx(state), suspension_id, str(data.get("mode") or "continue"))
            state.vars["_last_blueprint_execution"] = report.to_dict()
            debug_session.runtime._commit(state, "blueprint_debug_resumed")
        except (ValueError, KeyError, TypeError) as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
        return jsonify({"ok": True, "report": report.to_dict(), "pause": state.private_vars.get("_blueprint_debug_pause")})

    @app.get("/api/blueprint-trace")
    def blueprint_trace():
        state = debug_session.state
        report = dict(state.vars.get("_last_blueprint_execution") or {}) if state else {}
        return jsonify({"ok": True, "trace": report})

    @app.get("/api/game-graphs")
    def game_graphs():
        return jsonify({"ok": True, "graphs": debug_session.runtime.list_game_graphs()})

    @app.get("/api/game-graph/<game_type>")
    def game_graph(game_type: str):
        graph = debug_session.runtime.get_game_graph(game_type)
        if graph is None:
            return jsonify({"ok": False, "message": "برای این بازی Graph تعریف نشده است."}), 404
        return jsonify({"ok": True, "graph": graph})

    @app.post("/api/game-graph/export")
    def export_game_graph():
        data = request.get_json(silent=True) or {}
        try:
            filename, code = generate_game_module(data)
            compile(code, filename, "exec")
        except (TypeError, ValueError, SyntaxError) as exc:
            return jsonify({"ok": False, "message": f"تعریف گراف معتبر نیست: {exc}"}), 400
        return Response(
            code,
            mimetype="text/x-python; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.get("/api/snapshot")
    def snapshot():
        return jsonify({"ok": True, "snapshot": debug_session.snapshot()})

    @app.get("/miniapp")
    def miniapp():
        return render_template("miniapp.html", api_mode="local")

    @app.get("/api/player-view/<int:user_id>")
    def player_view(user_id: int):
        view = debug_session.runtime.get_player_view(CHAT_ID, user_id, include_unavailable_actions=True)
        if view is None:
            return jsonify({"ok": False, "message": "هنوز بازی‌ای ساخته نشده."}), 404
        return jsonify({"ok": True, "view": view})

    @app.post("/api/game/create")
    def create_game():
        data = request.get_json(silent=True) or {}
        game_type = str(data.get("game_type") or "simple_race")
        player_count = int(data.get("player_count") or 1)
        auto_join = bool(data.get("auto_join", True))
        debug_enabled = bool(data.get("debug_enabled", True))
        seed_value = data.get("seed")
        seed = int(seed_value) if seed_value not in (None, "") else None

        result = debug_session.create_game(
            game_type,
            player_count,
            auto_join=auto_join,
            debug_enabled=debug_enabled,
            seed=seed,
        )
        return jsonify(
            {
                "ok": result.ok,
                "message": result.message,
                "snapshot": debug_session.snapshot(),
            }
        )

    @app.post("/api/game/reset")
    def reset_game():
        result = debug_session.reset()
        return jsonify({"ok": result.ok, "message": result.message, "snapshot": debug_session.snapshot()})

    @app.post("/api/actor/select")
    def select_actor():
        data = request.get_json(silent=True) or {}
        debug_session.select_actor(int(data.get("user_id") or 1))
        return jsonify({"ok": True, "snapshot": debug_session.snapshot()})

    @app.post("/api/action/perform")
    def perform_action():
        data = request.get_json(silent=True) or {}
        user_id = int(data.get("user_id") or debug_session.selected_actor_id)
        action_id = str(data.get("action_id") or "")
        payload = data.get("payload") or {}
        result = debug_session.perform_action(user_id, action_id, payload)
        return jsonify(
            {
                "ok": result.ok,
                "message": result.message,
                "needs_input": result.needs_input,
                "snapshot": debug_session.snapshot(),
            }
        )

    @app.post("/api/debug/toggle")
    def toggle_debug():
        data = request.get_json(silent=True) or {}
        debug_session.set_debug(bool(data.get("enabled", False)))
        return jsonify({"ok": True, "snapshot": debug_session.snapshot()})

    @app.post("/api/debug/clear")
    def clear_debug():
        debug_session.clear_debug()
        return jsonify({"ok": True, "snapshot": debug_session.snapshot()})

    @app.post("/api/outbox/clear")
    def clear_outbox():
        debug_session.clear_outbox()
        return jsonify({"ok": True, "snapshot": debug_session.snapshot()})

    @app.post("/api/random/seed")
    def set_seed():
        data = request.get_json(silent=True) or {}
        debug_session.set_seed(int(data.get("seed") or 0))
        return jsonify({"ok": True, "message": "Seed تصادفی تنظیم شد.", "snapshot": debug_session.snapshot()})

    return app


def _available_port(host: str, preferred: int, attempts: int = 20) -> int:
    bind_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    for port in range(preferred, preferred + attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind((bind_host, port))
            except OSError:
                continue
            return port
    raise RuntimeError(f"No available GUI debugger port in {preferred}..{preferred + attempts - 1}")


def run() -> None:
    host = os.getenv("GUI_DEBUG_HOST", "127.0.0.1")
    preferred_port = int(os.getenv("GUI_DEBUG_PORT", "5001"))
    port = _available_port(host, preferred_port)
    should_open_browser = os.getenv("GUI_DEBUG_OPEN_BROWSER", "1") != "0"
    app = create_app()

    if should_open_browser:
        Timer(0.8, lambda: webbrowser.open(f"http://{host}:{port}")).start()

    print("\nBoardgame Engine - Graphical Debugger")
    if port != preferred_port:
        print(f"Port {preferred_port} was busy; this build started on port {port} instead.")
    print(f"Open: http://{host}:{port}")
    print("Expected Mini App badge: Engine UI 11.9.0")
    print("Stop: Ctrl+C\n")
    app.run(host=host, port=port, debug=False, threaded=True, use_reloader=False)
