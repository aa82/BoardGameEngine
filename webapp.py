"""Production Flask app: Telegram webhook + authenticated Mini App + WebSocket."""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from pathlib import Path
from typing import Any

from aiogram import Dispatcher
from aiogram.types import Update
from flask import Flask, abort, jsonify, render_template, request, send_from_directory
from flask_sock import Sock

from adapters.telegram.bot import setup_handlers
from app_config import (
    BOT_TOKEN,
    DATABASE_PATH,
    DEV_MINIAPP_AUTH,
    MINIAPP_AUTH_MAX_AGE,
    PROXY_URL,
    TELEGRAM_SECRET_TOKEN,
    WEBHOOK_SECRET,
    WEBHOOK_SETUP_SECRET,
    normalized_domain,
    webhook_url,
)
from engine.persistence import SQLiteGameStore
from engine.realtime import RealtimeEventBus
from engine.runtime import GameRuntime
from games.loader import register_discovered_games
from telegram_client import create_bot
from telegram_miniapp_auth import MiniAppAuthError, TelegramMiniAppIdentity, validate_init_data

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parent

if not BOT_TOKEN and not DEV_MINIAPP_AUTH:
    raise RuntimeError("BOT_TOKEN is missing. Add it in environment variables.")

store = SQLiteGameStore(DATABASE_PATH)
realtime = RealtimeEventBus()


def create_runtime() -> GameRuntime:
    value = GameRuntime(store=store, realtime=realtime)
    register_discovered_games(value)
    value.restore_games()
    return value


runtime = create_runtime()
runtime.start_blueprint_timer_service()
dispatcher = Dispatcher()
setup_handlers(dispatcher, runtime)

_event_loop = asyncio.new_event_loop()
_event_loop_lock = threading.Lock()
bot = create_bot() if BOT_TOKEN else None

flask_app = Flask(
    __name__,
    template_folder=str(PROJECT_ROOT / "tools" / "gui_debugger" / "templates"),
    static_folder=str(PROJECT_ROOT / "tools" / "gui_debugger" / "static"),
    static_url_path="/miniapp-static",
)
flask_app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
application = flask_app
sock = Sock(flask_app)


def run_async(coroutine):
    with _event_loop_lock:
        return _event_loop.run_until_complete(coroutine)


async def feed_telegram_update(update_data: dict[str, Any]) -> None:
    if bot is None:
        raise RuntimeError("Telegram bot is not configured")
    update = Update.model_validate(update_data, context={"bot": bot})
    await dispatcher.feed_update(bot, update)


def _raw_init_data(payload: dict[str, Any] | None = None) -> str:
    return str(
        request.headers.get("X-Telegram-Init-Data")
        or (payload or {}).get("init_data")
        or request.args.get("init_data")
        or ""
    )


def _miniapp_identity(payload: dict[str, Any] | None = None) -> TelegramMiniAppIdentity:
    if DEV_MINIAPP_AUTH:
        dev_user_id = int(
            request.headers.get("X-Dev-User-Id")
            or (payload or {}).get("user_id")
            or request.args.get("user_id")
            or 1
        )
        return TelegramMiniAppIdentity(user_id=dev_user_id, first_name=f"P{dev_user_id}")
    try:
        return validate_init_data(
            _raw_init_data(payload),
            BOT_TOKEN,
            max_age_seconds=MINIAPP_AUTH_MAX_AGE,
        )
    except MiniAppAuthError as exc:
        abort(401, description=str(exc))


def _chat_for_identity(identity: TelegramMiniAppIdentity, payload: dict[str, Any] | None = None) -> int:
    requested_chat = request.args.get("chat_id") or (payload or {}).get("chat_id")
    if requested_chat not in (None, ""):
        chat_id = int(requested_chat)
        state = runtime.get_game(chat_id)
        if state is None or identity.user_id not in state.players:
            abort(403, description="You are not a player in this game.")
        return chat_id
    chat_id = runtime.find_active_chat_for_user(identity.user_id)
    if chat_id is None:
        abort(404, description="No active game was found for this Telegram user.")
    return chat_id


@flask_app.get("/")
def index():
    return jsonify({
        "ok": True,
        "service": "boardgame-engine-bot",
        "mode": "telegram-webhook+miniapp+websocket",
        "domain": normalized_domain(),
        "proxy_enabled": bool(PROXY_URL),
        "database": str(store.path),
        "restored_games": len(runtime.games_by_chat),
        "registered_games": [game.id for game in runtime.list_games()],
    })


@flask_app.after_request
def disable_miniapp_asset_cache(response):
    if request.path.startswith("/miniapp-static/") or request.path.startswith("/game-assets/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


@flask_app.get("/health")
def health():
    return jsonify({
        "ok": True,
        "bot_token_is_set": bool(BOT_TOKEN),
        "webhook_secret_is_set": bool(WEBHOOK_SECRET),
        "telegram_header_secret_is_set": bool(TELEGRAM_SECRET_TOKEN),
        "setup_secret_is_set": bool(WEBHOOK_SETUP_SECRET),
        "database_ready": store.path.exists(),
        "miniapp_dev_auth": DEV_MINIAPP_AUTH,
    })


@flask_app.get("/miniapp")
def miniapp():
    return render_template("miniapp.html", api_mode="production")


@flask_app.get("/game-assets/<game_type>/<filename>")
def game_asset(game_type: str, filename: str):
    if game_type not in runtime.game_defs:
        abort(404)
    root = (PROJECT_ROOT / "games" / game_type / "assets").resolve()
    if not root.is_dir():
        abort(404)
    return send_from_directory(root, filename)


@flask_app.get("/api/miniapp/session")
def miniapp_session():
    identity = _miniapp_identity()
    chat_id = _chat_for_identity(identity)
    return jsonify({
        "ok": True,
        "user": {"id": identity.user_id, "name": identity.display_name, "username": identity.username},
        "chat_id": chat_id,
        "websocket": True,
    })


@flask_app.get("/api/miniapp/player-view")
def miniapp_player_view():
    identity = _miniapp_identity()
    chat_id = _chat_for_identity(identity)
    view = runtime.get_player_view(chat_id, identity.user_id, include_unavailable_actions=True)
    if view is None:
        return jsonify({"ok": False, "message": "بازی پیدا نشد."}), 404
    return jsonify({"ok": True, "view": view, "chat_id": chat_id})


@flask_app.post("/api/miniapp/action")
def miniapp_action():
    payload = request.get_json(silent=True) or {}
    identity = _miniapp_identity(payload)
    chat_id = _chat_for_identity(identity, payload)
    action_id = str(payload.get("action_id") or "")
    action_payload = payload.get("payload") or {}
    result = runtime.perform_action(chat_id, identity.user_id, identity.display_name, action_id, action_payload)
    return jsonify({"ok": result.ok, "message": result.message, "needs_input": result.needs_input})


@sock.route("/ws/game")
def game_socket(ws):
    try:
        hello = json.loads(ws.receive() or "{}")
        identity = _miniapp_identity(hello)
        chat_id = _chat_for_identity(identity, hello)
    except Exception:
        try:
            ws.close()
        except Exception:
            pass
        return

    revision = realtime.revision(chat_id)
    ws.send(json.dumps({"type": "connected", "chat_id": chat_id, "user_id": identity.user_id, "revision": revision}))
    while True:
        event = realtime.wait(chat_id, revision, timeout=22.0)
        revision = int(event.get("revision") or revision)
        try:
            ws.send(json.dumps(event, ensure_ascii=False))
        except Exception:
            break


@flask_app.route("/admin/setup-webhook/<secret>", methods=["GET", "POST"])
def setup_webhook(secret: str):
    if not WEBHOOK_SETUP_SECRET or secret != WEBHOOK_SETUP_SECRET:
        abort(403, description="Invalid webhook setup secret")
    if bot is None:
        abort(503, description="Telegram bot is not configured")
    url = webhook_url()
    try:
        result = run_async(bot.set_webhook(url=url, secret_token=TELEGRAM_SECRET_TOKEN or None, max_connections=1, drop_pending_updates=True))
        info = run_async(bot.get_webhook_info())
    except Exception:
        logger.exception("Failed to configure Telegram webhook")
        return jsonify({"ok": False, "error": "webhook_setup_failed"}), 500
    return jsonify({"ok": bool(result), "webhook_url": url, "telegram": info.model_dump(mode="json")})


@flask_app.get("/admin/webhook-info/<secret>")
def webhook_info(secret: str):
    if not WEBHOOK_SETUP_SECRET or secret != WEBHOOK_SETUP_SECRET:
        abort(403, description="Invalid webhook setup secret")
    if bot is None:
        abort(503, description="Telegram bot is not configured")
    try:
        info = run_async(bot.get_webhook_info())
    except Exception:
        logger.exception("Failed to read Telegram webhook info")
        return jsonify({"ok": False, "error": "webhook_info_failed"}), 500
    return jsonify({"ok": True, "telegram": info.model_dump(mode="json")})


@flask_app.post("/telegram/webhook/<secret>")
def telegram_webhook(secret: str):
    if secret != WEBHOOK_SECRET:
        abort(403, description="Invalid webhook path secret")
    if TELEGRAM_SECRET_TOKEN:
        received = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if received != TELEGRAM_SECRET_TOKEN:
            abort(403, description="Invalid Telegram secret token")
    update_data = request.get_json(silent=True)
    if not isinstance(update_data, dict):
        abort(400, description="Telegram update must be a JSON object")
    try:
        run_async(feed_telegram_update(update_data))
    except Exception:
        logger.exception("Failed to process Telegram update")
        return jsonify({"ok": False, "error": "update_processing_failed"}), 500
    return jsonify({"ok": True})
