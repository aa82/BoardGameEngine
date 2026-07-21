"""Interactive no-Telegram game runner with English terminal output.

Run examples:
  python tools/debug_play.py --game simple_race --players 3 --seed 7
  python tools/debug_play.py --game mafia_basic --players 5 --seed 1

Why English output?
  Many Windows terminals do not handle Persian/Arabic RTL shaping correctly.
  This runner avoids Persian text in the terminal and prints a neutral English
  debug view instead of the Telegram/Persian renderer.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Allow running from project root with: python tools/debug_play.py
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from engine.runtime import GameRuntime
from games.loader import discover_game_classes, register_discovered_games


CHAT_ID = -999_000
RTL_RE = re.compile(r"[\u0600-\u06FF]")


@dataclass(frozen=True)
class DebugPlayer:
    user_id: int
    name: str


AVAILABLE_GAMES = {cls.game_id: cls for cls in discover_game_classes()}


HELP_TEXT = """
Commands:
  help                         Show this help text
  state | board                 Show the current game state in English
  players                       Show test players
  actions <player_id|all>       Show allowed actions for one player or all players
  options <player_id> <action>  Show input options for an action
  do <player_id> <action> [key=value ...]
                               Perform an action as a specific test player
  joinall                       Join all test players
  start                         Shortcut for: do 1 start_game
  logs                          Show game logs
  outbox                        Show public/private messages created by the game
  roles                         Debug only: show private_vars for all players
  trace [n]                     Show the last n debug trace events; default: 50
  trace clear                   Clear debug trace
  autotrace on|off              Print new trace events automatically after actions
  seed <number>                 Set random seed
  exit | quit                   Exit

Simple Race example:
  joinall
  start
  actions all
  do 1 roll_dice
  do 2 roll_dice

Mafia example:
  joinall
  start
  roles
  actions all
  options 1 choose_kill_target
  do 1 choose_kill_target target_player=3

Checkers example:
  joinall
  start
  options 1 move_piece
  do 1 move_piece move_id=c7>b6
""".strip()


class DebugPlayShell:
    def __init__(self, game_id: str, players_count: int, seed: int | None, debug: bool):
        if game_id not in AVAILABLE_GAMES:
            raise ValueError(f"Unknown game: {game_id}")

        if seed is not None:
            random.seed(seed)

        self.game_id = game_id
        self.players = [DebugPlayer(i, f"P{i}") for i in range(1, players_count + 1)]
        self.runtime = GameRuntime(debug=debug)
        register_discovered_games(self.runtime)
        self.autotrace = debug
        self._last_trace_n = 0

        host = self.players[0]
        result = self.runtime.create_game(CHAT_ID, game_id, host.user_id, host.name)
        print_result(result, fallback_action="create_game")
        self.print_board()
        self.print_new_trace()

    @property
    def state(self):
        return self.runtime.get_game(CHAT_ID)

    def player_by_id(self, user_id: int) -> DebugPlayer | None:
        return next((p for p in self.players if p.user_id == user_id), None)

    def run(self) -> None:
        print("\nType 'help' for commands.")
        while True:
            try:
                raw = input("debug> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                return

            if not raw:
                continue

            try:
                should_exit = self.handle_command(raw)
            except Exception as exc:  # debug shell should be forgiving
                print(f"ERROR: {exc}")
                continue

            if should_exit:
                return

    def handle_command(self, raw: str) -> bool:
        parts = shlex.split(raw)
        cmd = parts[0].lower()
        args = parts[1:]

        if cmd in {"exit", "quit"}:
            print("Exiting.")
            return True

        if cmd == "help":
            print(HELP_TEXT)
            return False

        if cmd in {"state", "board"}:
            self.print_board()
            return False

        if cmd == "players":
            self.print_players()
            return False

        if cmd == "actions":
            self.command_actions(args)
            return False

        if cmd == "options":
            self.command_options(args)
            return False

        if cmd == "do":
            self.command_do(args)
            return False

        if cmd == "joinall":
            self.command_joinall()
            return False

        if cmd == "start":
            self.perform_as(1, "start_game", {})
            return False

        if cmd == "logs":
            self.print_logs()
            return False

        if cmd == "outbox":
            self.print_outbox()
            return False

        if cmd == "roles":
            self.print_roles()
            return False

        if cmd == "trace":
            self.command_trace(args)
            return False

        if cmd == "autotrace":
            self.command_autotrace(args)
            return False

        if cmd == "seed":
            self.command_seed(args)
            return False

        print("Unknown command. Type 'help' for commands.")
        return False

    def command_actions(self, args: list[str]) -> None:
        if not args:
            print("Usage: actions <player_id|all>")
            return

        if args[0] == "all":
            for player in self.players:
                self.print_actions_for(player.user_id)
            return

        self.print_actions_for(parse_int(args[0], "player_id"))

    def command_options(self, args: list[str]) -> None:
        if len(args) < 2:
            print("Usage: options <player_id> <action_id>")
            return

        user_id = parse_int(args[0], "player_id")
        action_id = args[1]
        result = self.runtime.request_input(CHAT_ID, user_id, action_id)
        print_result(result, fallback_action=f"request_input:{action_id}")
        if result.input_request:
            print(f"Required input: {result.input_request.input_id}")
            if not result.input_request.options:
                print("  No options returned.")
            for option in result.input_request.options:
                print(f"  {option.value}: {safe_text(option.label)}")
        self.print_new_trace()

    def command_do(self, args: list[str]) -> None:
        if len(args) < 2:
            print("Usage: do <player_id> <action_id> [key=value ...]")
            return

        user_id = parse_int(args[0], "player_id")
        action_id = args[1]
        payload = parse_payload(args[2:])
        self.perform_as(user_id, action_id, payload)

    def command_joinall(self) -> None:
        for player in self.players:
            result = self.runtime.perform_action(CHAT_ID, player.user_id, player.name, "join_game")
            print(f"\n--- {player.name}: join_game ---")
            print_result(result, fallback_action="join_game")
        self.print_board()
        self.print_new_trace()

    def command_trace(self, args: list[str]) -> None:
        if args and args[0] == "clear":
            self.runtime.clear_debug_trace(CHAT_ID)
            self._last_trace_n = 0
            print("Trace cleared.")
            return

        limit = parse_int(args[0], "n") if args else 50
        self.print_trace(limit=limit)

    def command_autotrace(self, args: list[str]) -> None:
        if not args or args[0] not in {"on", "off"}:
            print("Usage: autotrace on|off")
            return
        self.autotrace = args[0] == "on"
        print(f"autotrace = {self.autotrace}")

    def command_seed(self, args: list[str]) -> None:
        if not args:
            print("Usage: seed <number>")
            return
        value = parse_int(args[0], "seed")
        random.seed(value)
        print(f"random seed = {value}")

    def perform_as(self, user_id: int, action_id: str, payload: dict[str, Any]) -> None:
        player = self.player_by_id(user_id)
        if player is None:
            print(f"No test player exists with id={user_id}.")
            return

        result = self.runtime.perform_action(CHAT_ID, player.user_id, player.name, action_id, payload)
        print_result(result, fallback_action=action_id)
        self.print_board()
        self.print_new_trace()

    def print_board(self) -> None:
        state = self.state
        print("\n" + "=" * 64)
        if state is None:
            print("No game exists.")
            print("=" * 64)
            return

        game_def = self.runtime.game_defs[state.game_type]
        current = state.current_player()
        print(f"Game: {game_def.name} ({state.game_type})")
        print(f"Phase: {state.phase_id} | Turn: {state.turn_id} | Started: {state.started} | Ended: {state.ended}")
        print(f"Host: {state.host_name} ({state.host_user_id})")
        print(f"Current player: {current.name if current else '-'}")
        if state.winner_ids or state.winner_text:
            print(f"Winner ids: {state.winner_ids} | Winner text: {safe_text(state.winner_text)}")

        print("\nPlayers:")
        if not state.players:
            print("  No joined players.")
        for player in state.players.values():
            marker = "*" if current and current.user_id == player.user_id else " "
            fields = []
            if "position" in player.vars:
                fields.append(f"position={player.vars['position']}")
            if "alive" in player.vars:
                fields.append(f"alive={player.vars['alive']}")
            if player.private_vars:
                # Debug runner only: private vars are useful for understanding the flow.
                fields.append(f"private={safe_json(player.private_vars)}")
            field_text = " | ".join(fields) if fields else "no vars"
            print(f" {marker} {player.user_id}: {player.name} | {field_text}")

        print("\nGame vars:")
        for key, value in sorted(state.vars.items()):
            if key in {"votes", "mafia_targets", "doctor_save", "detective_checks"}:
                print(f"  {key}: {safe_json(value)}")
            elif key in {"target_position", "board_size", "day", "night"}:
                print(f"  {key}: {value}")

        if state.logs:
            print("\nLast logs:")
            for item in state.logs[-5:]:
                print(f"  - {item['type']}: {safe_json(item.get('data') or {})}")
        print("=" * 64)

    def print_players(self) -> None:
        state = self.state
        print("Test players:")
        for player in self.players:
            joined = "joined" if state and player.user_id in state.players else "not joined"
            current = " <- current" if state and state.current_player_id() == player.user_id else ""
            print(f"  {player.user_id}: {player.name} - {joined}{current}")

    def print_actions_for(self, user_id: int) -> None:
        player = self.player_by_id(user_id)
        label = player.name if player else f"user {user_id}"
        actions = self.runtime.get_available_actions(CHAT_ID, user_id)
        if not actions:
            print(f"{label}: no allowed actions")
            return
        printable = ", ".join(f"{a.id}{' [input]' if a.needs_input else ''}" for a in actions)
        print(f"{label}: {printable}")

    def print_logs(self) -> None:
        state = self.state
        if not state or not state.logs:
            print("No logs.")
            return
        for index, item in enumerate(state.logs, start=1):
            print(f"{index}. {item['type']} {safe_json(item.get('data') or {})}")

    def print_outbox(self) -> None:
        state = self.state
        if not state or not state.outbox:
            print("Outbox is empty.")
            return
        for index, item in enumerate(state.outbox, start=1):
            kind = "private" if item.is_private else "public"
            target = f" -> {item.target_user_id}" if item.target_user_id else ""
            print(f"{index}. [{kind}{target}] {safe_text(item.text)}")

    def print_roles(self) -> None:
        state = self.state
        if not state:
            return
        print("Debug private vars:")
        for player in state.players.values():
            print(f"  {player.user_id} {player.name}: {safe_json(player.private_vars)}")

    def print_trace(self, limit: int = 50) -> None:
        events = self.runtime.get_debug_trace(CHAT_ID)
        if not events:
            print("Trace is empty. Run with debug enabled or turn autotrace on.")
            return
        for event in events[-limit:]:
            print(format_trace_event(event))

    def print_new_trace(self) -> None:
        events = self.runtime.get_debug_trace(CHAT_ID)
        if not self.autotrace:
            self._last_trace_n = events[-1]["n"] if events else self._last_trace_n
            return

        new_events = [event for event in events if event["n"] > self._last_trace_n]
        if new_events:
            print("\nNew trace:")
            for event in new_events:
                print(format_trace_event(event))
            self._last_trace_n = new_events[-1]["n"]


def parse_payload(tokens: list[str]) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for token in tokens:
        if "=" not in token:
            raise ValueError(f"payload must use key=value format, got: {token}")
        key, value = token.split("=", 1)
        payload[key] = value
    return payload


def parse_int(value: str, name: str) -> int:
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number: {value}") from exc


def contains_rtl(value: str) -> bool:
    return bool(RTL_RE.search(value))


def safe_text(value: Any) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        value = str(value)
    if contains_rtl(value):
        return "[RTL text hidden in English terminal mode]"
    return value


def sanitize(value: Any) -> Any:
    if isinstance(value, str):
        return safe_text(value)
    if isinstance(value, dict):
        clean: dict[str, Any] = {}
        for key, item in value.items():
            if key in {"message", "text", "winner_text"}:
                clean[key] = safe_text(item)
            else:
                clean[str(key)] = sanitize(item)
        return clean
    if isinstance(value, list):
        return [sanitize(item) for item in value]
    if isinstance(value, tuple):
        return [sanitize(item) for item in value]
    return value


def safe_json(data: Any) -> str:
    return json.dumps(sanitize(data), ensure_ascii=True, default=str)


def print_result(result, fallback_action: str = "action") -> None:
    status = "OK" if result.ok else "ERROR"
    # Runtime messages may be Persian because Telegram UI still uses Persian.
    # In this English terminal runner we hide RTL text to avoid reversed output.
    message = safe_text(getattr(result, "message", ""))
    if message:
        print(f"{status}: {fallback_action} | {message}")
    else:
        print(f"{status}: {fallback_action}")


def compact_data(data: dict[str, Any]) -> str:
    if not data:
        return ""
    return " " + safe_json(data)


def format_trace_event(event: dict[str, Any]) -> str:
    phase = event.get("phase_id")
    turn = event.get("turn_id")
    current = event.get("current_player_id")
    data = compact_data(event.get("data") or {})
    return f"#{event['n']:03d} [{event['stage']}] {event['function']} | phase={phase} turn={turn} current={current}{data}"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run a board game from the terminal without Telegram.")
    parser.add_argument("--game", choices=sorted(AVAILABLE_GAMES), default="simple_race")
    parser.add_argument("--players", type=int, default=3)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--no-debug", action="store_true", help="disable debug trace")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    shell = DebugPlayShell(
        game_id=args.game,
        players_count=args.players,
        seed=args.seed,
        debug=not args.no_debug,
    )
    shell.run()


if __name__ == "__main__":
    main()
