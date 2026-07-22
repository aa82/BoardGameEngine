from __future__ import annotations

import random
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import RLock
from typing import Any

from engine.persistence import SQLiteGameStore
from engine.realtime import RealtimeEventBus
from engine.runtime import EngineResult, GameRuntime
from games.loader import load_game, register_discovered_games

CHAT_ID = 900_001
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "gui_debugger.sqlite3"


@dataclass(frozen=True)
class TestPlayer:
    user_id: int
    name: str


LOG_LABELS = {
    "game_created": "بازی ساخته شد",
    "player_joined": "بازیکن وارد شد",
    "game_started": "مسابقه شروع شد",
    "dice_rolled": "تاس ریخته شد",
    "mafia_game_started": "مافیا شروع شد و نقش‌ها پخش شدند",
    "night_started": "شب شروع شد",
    "day_started": "روز شروع شد",
    "mafia_target_chosen": "هدف مافیا ثبت شد",
    "doctor_save_chosen": "محافظت دکتر ثبت شد",
    "detective_investigated": "کارآگاه یک بازیکن را بررسی کرد",
    "player_voted": "رأی یک بازیکن ثبت شد",
    "night_resolved": "نتیجه شب محاسبه شد",
    "vote_resolved": "نتیجه رأی‌گیری محاسبه شد",
    "game_ended": "بازی پایان یافت",
    "checkers_game_started": "چکرز شروع شد",
    "checkers_piece_moved": "مهره چکرز حرکت کرد",
    "checkers_multi_jump_required": "ادامه مهره‌گیری اجباری شد",
    "checkers_turn_changed": "نوبت چکرز تغییر کرد",
    "catan_action": "اکشن کاتان اجرا شد",
    "catan_game_finished": "بازی کاتان پایان یافت",
}


class GuiDebugSession:
    """Owns the local graphical test game with durable SQLite snapshots."""

    def __init__(self, database_path: str | Path | None = None) -> None:
        self.lock = RLock()
        self.store = SQLiteGameStore(database_path or DEFAULT_DB_PATH)
        self.realtime = RealtimeEventBus()
        self.runtime = self._new_runtime(debug=True, restore=True)
        state = self.runtime.get_game(CHAT_ID)
        if state and state.players:
            self.test_players = [TestPlayer(player.user_id, player.name) for player in state.players.values()]
            self.selected_actor_id = state.host_user_id or self.test_players[0].user_id
        else:
            self.test_players = [TestPlayer(1, "P1")]
            self.selected_actor_id = 1
        self.last_result: dict[str, Any] | None = None

    def _new_runtime(self, debug: bool, *, restore: bool = False) -> GameRuntime:
        runtime = GameRuntime(debug=debug, store=self.store, realtime=self.realtime)
        register_discovered_games(runtime)
        if restore:
            runtime.restore_games()
        return runtime

    @property
    def state(self):
        return self.runtime.get_game(CHAT_ID)

    def register_generated_game(self, game_id: str) -> None:
        """Hot-register one newly generated game without resetting the active debug session."""
        with self.lock:
            game_def = load_game(game_id, reload_module=True)
            self.runtime.register_game(game_def)

    def reload_discovered_games(self) -> list[str]:
        """Reload all game modules while preserving the current runtime and game state."""
        registered: list[str] = []
        with self.lock:
            from games.loader import discover_games
            for game_def in discover_games(reload_modules=True):
                self.runtime.register_game(game_def)
                registered.append(game_def.game_id)
        return registered

    def create_game(self, game_type: str, player_count: int, *, auto_join: bool = True, debug_enabled: bool = True, seed: int | None = None) -> EngineResult:
        with self.lock:
            if seed is not None:
                random.seed(seed)
            self.runtime.reset_game(CHAT_ID)
            self.runtime = self._new_runtime(debug=debug_enabled)
            game_def = self.runtime.game_defs.get(game_type)
            max_players = game_def.max_players if game_def is not None else 12
            player_count = max(1, min(int(player_count), max_players))
            self.test_players = [TestPlayer(index, f"P{index}") for index in range(1, player_count + 1)]
            self.selected_actor_id = 1

            host = self.test_players[0]
            result = self.runtime.create_game(CHAT_ID, game_type, host.user_id, host.name)
            self.last_result = self._result_dict(result)
            if not result.ok or not auto_join:
                return result
            for player in self.test_players[1:]:
                join_result = self.runtime.perform_action(CHAT_ID, player.user_id, player.name, "join_game")
                self.last_result = self._result_dict(join_result)
                if not join_result.ok:
                    return join_result
            return result

    def reset(self) -> EngineResult:
        with self.lock:
            result = self.runtime.reset_game(CHAT_ID)
            self.last_result = self._result_dict(result)
            return result

    def select_actor(self, user_id: int) -> None:
        with self.lock:
            if any(player.user_id == user_id for player in self.test_players):
                self.selected_actor_id = user_id

    def perform_action(self, user_id: int, action_id: str, payload: dict[str, Any] | None = None) -> EngineResult:
        with self.lock:
            player = next((item for item in self.test_players if item.user_id == user_id), None)
            if player is None:
                result = EngineResult(ok=False, message="بازیکن تستی انتخاب‌شده وجود ندارد.")
                self.last_result = self._result_dict(result)
                return result
            result = self.runtime.perform_action(CHAT_ID, player.user_id, player.name, action_id, payload or {})
            self.last_result = self._result_dict(result)
            return result

    def set_debug(self, enabled: bool) -> None:
        with self.lock:
            if self.state is None:
                self.runtime.debug = enabled
            else:
                self.runtime.set_debug(CHAT_ID, enabled)

    def clear_debug(self) -> None:
        with self.lock:
            self.runtime.clear_debug_trace(CHAT_ID)

    def clear_outbox(self) -> None:
        with self.lock:
            state = self.state
            if state is not None:
                state.outbox.clear()
                self.runtime._commit(state, "outbox_cleared")

    def set_seed(self, seed: int) -> None:
        with self.lock:
            random.seed(seed)

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            games = [asdict(game) for game in self.runtime.list_games()]
            state = self.state
            if state is None:
                return {
                    "games": games,
                    "test_players": [asdict(player) for player in self.test_players],
                    "selected_actor_id": self.selected_actor_id,
                    "state": None,
                    "player_view": None,
                    "actions": [],
                    "debug_enabled": self.runtime.debug,
                    "debug_events": [],
                    "database_path": str(self.store.path),
                    "last_result": self.last_result,
                }

            game_def = self.runtime.game_defs[state.game_type]
            controls = self.runtime.get_action_controls(CHAT_ID, self.selected_actor_id, include_unavailable=True)
            current_player = state.current_player()
            known_ids = list(dict.fromkeys([player.user_id for player in self.test_players] + list(state.players)))
            self.test_players = [TestPlayer(user_id, state.players[user_id].name if user_id in state.players else f"P{user_id}") for user_id in known_ids]
            joined_players = []
            for test_player in self.test_players:
                player_state = state.players.get(test_player.user_id)
                joined_players.append({
                    "user_id": test_player.user_id,
                    "name": test_player.name,
                    "joined": player_state is not None,
                    "is_host": test_player.user_id == state.host_user_id,
                    "is_current": test_player.user_id == state.current_player_id(),
                    "vars": dict(player_state.vars) if player_state else {},
                })

            player_view = self.runtime.get_player_view(CHAT_ID, self.selected_actor_id, include_unavailable_actions=True)
            return {
                "games": games,
                "test_players": joined_players,
                "selected_actor_id": self.selected_actor_id,
                "player_view": player_view,
                "state": {
                    "game_id": state.game_id,
                    "game_type": state.game_type,
                    "game_name": game_def.name,
                    "public_state": self.runtime.render_public_state(CHAT_ID),
                    "phase_id": state.phase_id,
                    "turn_id": state.turn_id,
                    "started": state.started,
                    "ended": state.ended,
                    "host_user_id": state.host_user_id,
                    "host_name": state.host_name,
                    "current_player_id": state.current_player_id(),
                    "current_player_name": current_player.name if current_player else None,
                    "winner_ids": list(state.winner_ids),
                    "winner_text": state.winner_text,
                    "vars": dict(state.vars),
                    "private_vars": dict(state.private_vars),
                    "logs": [{"type": item["type"], "label": LOG_LABELS.get(item["type"], item["type"]), "data": dict(item.get("data") or {})} for item in state.logs],
                    "outbox": [asdict(item) for item in state.outbox],
                },
                "actions": [asdict(control) for control in controls],
                "debug_enabled": state.debug_enabled,
                "debug_events": list(state.debug_events),
                "database_path": str(self.store.path),
                "last_result": self.last_result,
            }

    @staticmethod
    def _result_dict(result: EngineResult) -> dict[str, Any]:
        return {
            "ok": result.ok,
            "message": result.message,
            "needs_input": result.needs_input,
            "input_request": asdict(result.input_request) if result.input_request else None,
        }
