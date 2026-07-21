from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from threading import RLock
from time import time
from typing import Any

from engine.entities import EntityState
from engine.state import GameState, MessageEvent, PlayerState, PresentationEvent



def _encode_json_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {"__boardgame_dict__": [[_encode_json_value(key), _encode_json_value(item)] for key, item in value.items()]}
    if isinstance(value, list):
        return [_encode_json_value(item) for item in value]
    if isinstance(value, tuple):
        return {"__boardgame_tuple__": [_encode_json_value(item) for item in value]}
    return value


def _decode_json_value(value: Any) -> Any:
    if isinstance(value, list):
        return [_decode_json_value(item) for item in value]
    if isinstance(value, dict):
        if set(value) == {"__boardgame_dict__"}:
            return {_decode_json_value(key): _decode_json_value(item) for key, item in value["__boardgame_dict__"]}
        if set(value) == {"__boardgame_tuple__"}:
            return tuple(_decode_json_value(item) for item in value["__boardgame_tuple__"])
        return {key: _decode_json_value(item) for key, item in value.items()}
    return value

def game_state_to_dict(state: GameState) -> dict[str, Any]:
    return asdict(state)


def game_state_from_dict(data: dict[str, Any]) -> GameState:
    players = {
        int(user_id): PlayerState(
            user_id=int(player["user_id"]),
            name=str(player["name"]),
            vars=dict(player.get("vars") or {}),
            private_vars=dict(player.get("private_vars") or {}),
        )
        for user_id, player in (data.get("players") or {}).items()
    }
    entities = {
        str(entity_id): EntityState(
            entity_id=str(entity.get("entity_id") or entity_id),
            entity_type=str(entity.get("entity_type") or "entity"),
            owner_id=(int(entity["owner_id"]) if entity.get("owner_id") is not None else None),
            zone_id=(str(entity["zone_id"]) if entity.get("zone_id") is not None else None),
            properties=dict(entity.get("properties") or {}),
            private_to=[int(item) for item in entity.get("private_to") or []],
            tags=[str(item) for item in entity.get("tags") or []],
        )
        for entity_id, entity in (data.get("entities") or {}).items()
    }
    return GameState(
        game_id=str(data["game_id"]),
        chat_id=int(data["chat_id"]),
        game_type=str(data["game_type"]),
        host_user_id=int(data["host_user_id"]) if data.get("host_user_id") is not None else None,
        host_name=data.get("host_name"),
        players=players,
        vars=dict(data.get("vars") or {}),
        private_vars=dict(data.get("private_vars") or {}),
        entities=entities,
        phase_id=str(data.get("phase_id") or "lobby"),
        turn_id=data.get("turn_id"),
        started=bool(data.get("started", False)),
        ended=bool(data.get("ended", False)),
        winner_ids=[int(item) for item in data.get("winner_ids") or []],
        winner_text=str(data.get("winner_text") or ""),
        turn_order=[int(item) for item in data.get("turn_order") or []],
        current_turn_index=int(data.get("current_turn_index") or 0),
        logs=list(data.get("logs") or []),
        outbox=[MessageEvent(**item) for item in data.get("outbox") or []],
        debug_enabled=bool(data.get("debug_enabled", False)),
        debug_events=list(data.get("debug_events") or []),
        debug_counter=int(data.get("debug_counter") or 0),
        presentation_events=[PresentationEvent(**item) for item in data.get("presentation_events") or []],
        presentation_event_counter=int(data.get("presentation_event_counter") or 0),
    )


class SQLiteGameStore:
    """Small durable store for GameState snapshots and player memberships."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection, connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS games (
                    chat_id INTEGER PRIMARY KEY,
                    game_id TEXT NOT NULL,
                    game_type TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS game_memberships (
                    user_id INTEGER NOT NULL,
                    chat_id INTEGER NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    updated_at REAL NOT NULL,
                    PRIMARY KEY (user_id, chat_id),
                    FOREIGN KEY (chat_id) REFERENCES games(chat_id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_membership_user_active
                ON game_memberships(user_id, active, updated_at DESC);
                """
            )

    def save_state(self, state: GameState) -> None:
        payload = json.dumps(_encode_json_value(game_state_to_dict(state)), ensure_ascii=False, separators=(",", ":"))
        now = time()
        active = 0 if state.ended else 1
        with self._lock, closing(self._connect()) as connection, connection:
            connection.execute(
                """
                INSERT INTO games(chat_id, game_id, game_type, state_json, active, updated_at)
                VALUES(?, ?, ?, ?, ?, ?)
                ON CONFLICT(chat_id) DO UPDATE SET
                    game_id=excluded.game_id,
                    game_type=excluded.game_type,
                    state_json=excluded.state_json,
                    active=excluded.active,
                    updated_at=excluded.updated_at
                """,
                (state.chat_id, state.game_id, state.game_type, payload, active, now),
            )
            connection.execute("DELETE FROM game_memberships WHERE chat_id=?", (state.chat_id,))
            connection.executemany(
                "INSERT INTO game_memberships(user_id, chat_id, active, updated_at) VALUES(?, ?, ?, ?)",
                [(user_id, state.chat_id, active, now) for user_id in state.players],
            )

    def delete_state(self, chat_id: int) -> None:
        with self._lock, closing(self._connect()) as connection, connection:
            connection.execute("DELETE FROM games WHERE chat_id=?", (chat_id,))

    def load_all(self) -> list[GameState]:
        with self._lock, closing(self._connect()) as connection, connection:
            rows = connection.execute("SELECT state_json FROM games ORDER BY updated_at ASC").fetchall()
        states: list[GameState] = []
        for row in rows:
            try:
                states.append(game_state_from_dict(_decode_json_value(json.loads(row["state_json"]))))
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                continue
        return states

    def find_active_chat_for_user(self, user_id: int) -> int | None:
        with self._lock, closing(self._connect()) as connection, connection:
            row = connection.execute(
                """
                SELECT m.chat_id
                FROM game_memberships m
                JOIN games g ON g.chat_id=m.chat_id
                WHERE m.user_id=? AND m.active=1 AND g.active=1
                ORDER BY g.updated_at DESC
                LIMIT 1
                """,
                (user_id,),
            ).fetchone()
        return int(row["chat_id"]) if row else None
