from __future__ import annotations

import hashlib
import json
import keyword
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any


GAME_ID_RE = re.compile(r"^[a-z][a-z0-9_]{2,47}$")


@dataclass(frozen=True)
class CreatedGame:
    game_id: str
    title: str
    directory: Path
    files: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "game_id": self.game_id,
            "title": self.title,
            "directory": str(self.directory),
            "files": list(self.files),
        }


def normalize_game_id(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9_]+", "_", str(value or "").strip().lower())
    value = re.sub(r"_+", "_", value).strip("_")
    if value and value[0].isdigit():
        value = f"game_{value}"
    return value


def suggest_game_id(title: str) -> str:
    normalized = normalize_game_id(title)
    if GAME_ID_RE.fullmatch(normalized) and not keyword.iskeyword(normalized):
        return normalized
    digest = hashlib.sha1(str(title or "game").encode("utf-8")).hexdigest()[:8]
    return f"game_{digest}"


def class_name_from_game_id(game_id: str) -> str:
    return "".join(part.capitalize() for part in game_id.split("_")) + "Game"


def validate_creation_request(
    *,
    games_root: Path,
    title: str,
    game_id: str,
    min_players: int,
    max_players: int,
) -> tuple[str, str, int, int]:
    title = str(title or "").strip()
    game_id = normalize_game_id(game_id)
    if not title:
        raise ValueError("نام بازی را وارد کن.")
    if not GAME_ID_RE.fullmatch(game_id) or keyword.iskeyword(game_id):
        raise ValueError("شناسه بازی باید با حرف انگلیسی شروع شود و فقط حروف کوچک، عدد و زیرخط داشته باشد؛ حداقل ۳ کاراکتر.")
    min_players = int(min_players)
    max_players = int(max_players)
    if min_players < 1:
        raise ValueError("حداقل تعداد بازیکن باید ۱ یا بیشتر باشد.")
    if max_players < min_players:
        raise ValueError("حداکثر تعداد بازیکن نباید از حداقل کمتر باشد.")
    if max_players > 50:
        raise ValueError("حداکثر تعداد بازیکن فعلاً نمی‌تواند بیشتر از ۵۰ باشد.")
    if (games_root / game_id).exists():
        raise ValueError(f"بازی با شناسه {game_id} از قبل وجود دارد.")
    return title, game_id, min_players, max_players


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _join_graph() -> dict[str, Any]:
    return {
        "graph_id": "join_game",
        "title": "Lobby · Join Game",
        "kind": "procedure",
        "input_types": {},
        "output_types": {},
        "notes": "لابی اولیه: بازیکنی که هنوز عضو نیست با این Graph وارد بازی می‌شود.",
        "nodes": [
            {"id": "event", "type_id": "event.action", "title": "On Join Game", "position": {"x": 80, "y": 180}, "config": {"action_id": "join_game"}},
            {"id": "add_actor", "type_id": "player.add_actor", "title": "Add Actor To Lobby", "position": {"x": 390, "y": 180}, "config": {}},
            {"id": "done", "type_id": "graph.output", "title": "Joined", "position": {"x": 710, "y": 180}, "config": {}},
        ],
        "connections": [
            {"id": "e1", "kind": "exec", "source_node_id": "event", "source_pin_id": "then", "target_node_id": "add_actor", "target_pin_id": "exec"},
            {"id": "e2", "kind": "exec", "source_node_id": "add_actor", "source_pin_id": "then", "target_node_id": "done", "target_pin_id": "exec"},
        ],
    }


def _start_graph() -> dict[str, Any]:
    return {
        "graph_id": "start_game",
        "title": "Lobby · Start Game",
        "kind": "procedure",
        "input_types": {},
        "output_types": {},
        "notes": "شروع عمومی بازی: started را فعال می‌کند، ترتیب نوبت را می‌سازد و وارد فاز playing می‌شود.",
        "nodes": [
            {"id": "event", "type_id": "event.action", "title": "On Start Game", "position": {"x": 70, "y": 180}, "config": {"action_id": "start_game"}},
            {"id": "start", "type_id": "state.start_game", "title": "Initialize Turn Order", "position": {"x": 370, "y": 180}, "config": {}},
            {"id": "phase", "type_id": "state.set_phase", "title": "Enter Playing Phase", "position": {"x": 680, "y": 180}, "config": {"phase_id": "playing"}},
            {"id": "done", "type_id": "graph.output", "title": "Started", "position": {"x": 990, "y": 180}, "config": {}},
        ],
        "connections": [
            {"id": "e1", "kind": "exec", "source_node_id": "event", "source_pin_id": "then", "target_node_id": "start", "target_pin_id": "exec"},
            {"id": "e2", "kind": "exec", "source_node_id": "start", "source_pin_id": "then", "target_node_id": "phase", "target_pin_id": "exec"},
            {"id": "e3", "kind": "exec", "source_node_id": "phase", "source_pin_id": "then", "target_node_id": "done", "target_pin_id": "exec"},
        ],
    }


def _package(game_id: str, title: str) -> dict[str, Any]:
    return {
        "game_id": game_id,
        "title": title,
        "version": "1.0",
        "initial_phase_id": "lobby",
        "phase_turns": {"lobby": "lobby_turn", "playing": "play_turn", "ended": None},
        "turn_actions": {"lobby_turn": ["join_game", "start_game"], "play_turn": []},
        "game_defaults": {},
        "player_defaults": {},
        "variables": [],
        "actions": [
            {
                "id": "join_game",
                "label": "➕ ورود به بازی",
                "graph_id": "join_game",
                "guard_ids": ["game_not_started", "actor_not_joined", "capacity_available"],
            },
            {
                "id": "start_game",
                "label": "🚀 شروع بازی",
                "graph_id": "start_game",
                "guard_ids": ["game_not_started", "host_only", "actor_joined", "minimum_players"],
            },
        ],
        "graph_files": {"join_game": "join_game.json", "start_game": "start_game.json"},
        "component_file": "components.json",
    }


def _game_py(game_id: str, title: str, description: str, min_players: int, max_players: int, auto_join_host: bool) -> str:
    class_name = class_name_from_game_id(game_id)
    return f'''from pathlib import Path\n\nfrom engine.blueprint import BlueprintGameDefinition, NodeRegistry\nfrom games.{game_id}.blueprint_nodes import register_game_nodes\nfrom games.{game_id}.presentation import build_player_view\n\n\nclass {class_name}(BlueprintGameDefinition):\n    game_id = {game_id!r}\n    name = {title!r}\n    description = {description!r}\n    min_players = {min_players}\n    max_players = {max_players}\n    auto_join_host = {bool(auto_join_host)!r}\n    blueprint_package_path = Path(__file__).with_name("blueprints") / "package.json"\n\n    def register_blueprint_nodes(self, registry: NodeRegistry) -> None:\n        register_game_nodes(registry)\n\n    def build_player_view(self, state, viewer_user_id: int, controls, messages, events=None) -> dict:\n        return build_player_view(self, state, viewer_user_id, controls, messages, events or [])\n\n    def render_public_state(self, state) -> str:\n        players = ", ".join(player.name for player in state.players.values()) or "—"\n        return (\n            f"{{self.name}}\\n"\n            f"Phase: {{state.phase_id}}\\n"\n            f"Players: {{players}}\\n"\n            f"Current: {{state.current_player().name if state.current_player() else '—'}}"\n        )\n'''


def _presentation_py() -> str:
    return '''from __future__ import annotations\n\nfrom engine.presentation import build_base_player_view\n\n\ndef build_player_view(game, state, viewer_user_id: int, controls, messages, events=None) -> dict:\n    viewer = state.players.get(viewer_user_id)\n    current = state.current_player()\n    if state.phase_id == "lobby":\n        title = "لابی بازی"\n        subtitle = "بازیکن‌ها وارد می‌شوند و میزبان بازی را شروع می‌کند."\n        tone = "info"\n    elif state.ended:\n        title = "بازی تمام شد"\n        subtitle = state.winner_text or "پایان بازی"\n        tone = "success" if viewer_user_id in state.winner_ids else "neutral"\n    else:\n        title = "بازی در حال اجرا"\n        subtitle = f"نوبت {current.name}" if current else "Graphهای بازی را از Blueprint Studio تکمیل کن."\n        tone = "action" if current and current.user_id == viewer_user_id else "info"\n\n    players = []\n    for player in state.players.values():\n        is_host = player.user_id == state.host_user_id\n        is_current = player.user_id == state.current_player_id()\n        players.append({\n            "id": player.user_id,\n            "name": player.name,\n            "status": "current" if is_current else "ready",\n            "status_label": "نوبت فعلی" if is_current else ("میزبان" if is_host else "آماده"),\n            "badges": [item for item in ["میزبان" if is_host else None, "تو" if player.user_id == viewer_user_id else None] if item],\n            "is_host": is_host,\n            "is_viewer": player.user_id == viewer_user_id,\n            "is_current": is_current,\n            "vars": dict(player.vars),\n        })\n\n    components = [\n        {\n            "type": "hero",\n            "eyebrow": f"Phase: {state.phase_id}",\n            "title": title,\n            "subtitle": subtitle,\n            "badges": [\n                {"label": f"{len(state.players)}/{game.max_players} بازیکن", "tone": "neutral"},\n                {"label": "Blueprint Starter", "tone": "info"},\n            ],\n        },\n        {"type": "notice", "tone": tone, "title": title, "text": subtitle},\n        {"type": "player_grid", "title": "بازیکن‌ها", "players": players},\n        game.generic_component_scene(state, viewer_user_id),\n    ]\n\n    if state.phase_id == "playing" and not controls:\n        components.append({\n            "type": "notice",\n            "tone": "warning",\n            "title": "هنوز Action بازی تعریف نشده",\n            "text": "از Blueprint Studio یک Graph و Action جدید بساز و آن را به play_turn وصل کن.",\n        })\n\n    return build_base_player_view(\n        state=state,\n        game_id=game.game_id,\n        game_name=game.name,\n        viewer_user_id=viewer_user_id,\n        phase_title=title,\n        phase_subtitle=subtitle,\n        theme={"variant": "starter", "background": "blueprint", "accent": "electric"},\n        controls=controls,\n        messages=messages,\n        events=events or [],\n        components=components,\n        meta={"starter_game": True, "current_player_id": state.current_player_id()},\n    )\n'''


def create_blueprint_game(
    *,
    games_root: str | Path,
    title: str,
    game_id: str,
    description: str = "",
    min_players: int = 2,
    max_players: int = 8,
    auto_join_host: bool = True,
) -> CreatedGame:
    games_root = Path(games_root).resolve()
    games_root.mkdir(parents=True, exist_ok=True)
    title, game_id, min_players, max_players = validate_creation_request(
        games_root=games_root,
        title=title,
        game_id=game_id,
        min_players=min_players,
        max_players=max_players,
    )
    description = str(description or "بازی ساخته‌شده با Blueprint Studio.").strip()
    staging_parent = Path(tempfile.mkdtemp(prefix=f".{game_id}_", dir=str(games_root)))
    staging = staging_parent / game_id
    try:
        blueprints = staging / "blueprints"
        blueprints.mkdir(parents=True)
        files: dict[str, str] = {
            "__init__.py": "",
            "game.py": _game_py(game_id, title, description, min_players, max_players, auto_join_host),
            "presentation.py": _presentation_py(),
            "blueprint_nodes.py": (
                "from engine.blueprint import NodeRegistry\n\n\n"
                "def register_game_nodes(registry: NodeRegistry) -> None:\n"
                "    # Custom Code Nodeهای این بازی را بعداً اینجا ثبت کن.\n"
                "    return None\n"
            ),
            "blueprints/package.json": _json(_package(game_id, title)),
            "blueprints/join_game.json": _json(_join_graph()),
            "blueprints/start_game.json": _json(_start_graph()),
            "blueprints/components.json": _json({"version": "1.0", "components": []}),
            "README_FA.md": (
                f"# {title}\n\n"
                "این بازی با New Game Creator ساخته شده است.\n\n"
                "- لابی آماده است.\n"
                "- میزبان خودکار وارد می‌شود.\n"
                "- بازیکنان دیگر از join_game وارد می‌شوند.\n"
                "- start_game فقط برای میزبان و پس از رسیدن حداقل بازیکن فعال است.\n"
                "- پس از شروع، بازی وارد phase=playing و turn=play_turn می‌شود.\n"
                "- Actionهای اصلی بازی را از Blueprint Studio به play_turn اضافه کن.\n"
            ),
        }
        for relative, content in files.items():
            target = staging / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        final_dir = games_root / game_id
        staging.rename(final_dir)
        return CreatedGame(game_id, title, final_dir, tuple(sorted(files)))
    except Exception:
        if (games_root / game_id).exists():
            shutil.rmtree(games_root / game_id, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(staging_parent, ignore_errors=True)
