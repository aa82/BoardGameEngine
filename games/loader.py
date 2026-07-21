from __future__ import annotations

import importlib
import inspect
import pkgutil
import sys
from pathlib import Path
from typing import Iterable

from engine.definitions.game import GameDefinition


GAMES_ROOT = Path(__file__).resolve().parent


class GameDiscoveryError(RuntimeError):
    pass


def _candidate_module_names() -> list[str]:
    names: list[str] = []
    for module_info in pkgutil.iter_modules([str(GAMES_ROOT)]):
        if not module_info.ispkg or module_info.name.startswith("_"):
            continue
        game_file = GAMES_ROOT / module_info.name / "game.py"
        if game_file.is_file():
            names.append(f"games.{module_info.name}.game")
    return sorted(names)


def _classes_from_module(module) -> list[type[GameDefinition]]:
    result: list[type[GameDefinition]] = []
    for _, value in inspect.getmembers(module, inspect.isclass):
        if value is GameDefinition or not issubclass(value, GameDefinition):
            continue
        if value.__module__ != module.__name__:
            continue
        if not getattr(value, "game_id", ""):
            continue
        result.append(value)
    return result


def discover_game_classes(*, reload_modules: bool = False) -> list[type[GameDefinition]]:
    importlib.invalidate_caches()
    classes: list[type[GameDefinition]] = []
    errors: list[str] = []
    for module_name in _candidate_module_names():
        try:
            if reload_modules and module_name in sys.modules:
                module = importlib.reload(sys.modules[module_name])
            else:
                module = importlib.import_module(module_name)
            module_classes = _classes_from_module(module)
            if not module_classes:
                errors.append(f"{module_name}: no GameDefinition subclass found")
                continue
            classes.extend(module_classes)
        except Exception as exc:  # discovery should report every broken game together
            errors.append(f"{module_name}: {exc}")
    if errors:
        raise GameDiscoveryError("\n".join(errors))
    by_id: dict[str, type[GameDefinition]] = {}
    for cls in classes:
        game_id = str(cls.game_id)
        if game_id in by_id:
            raise GameDiscoveryError(f"Duplicate game_id: {game_id}")
        by_id[game_id] = cls
    return [by_id[key] for key in sorted(by_id)]


def discover_games(*, reload_modules: bool = False) -> list[GameDefinition]:
    return [cls() for cls in discover_game_classes(reload_modules=reload_modules)]


def load_game(game_id: str, *, reload_module: bool = True) -> GameDefinition:
    module_name = f"games.{game_id}.game"
    importlib.invalidate_caches()
    try:
        if reload_module and module_name in sys.modules:
            module = importlib.reload(sys.modules[module_name])
        else:
            module = importlib.import_module(module_name)
    except Exception as exc:
        raise GameDiscoveryError(f"Could not import {module_name}: {exc}") from exc
    matches = [cls for cls in _classes_from_module(module) if cls.game_id == game_id]
    if len(matches) != 1:
        raise GameDiscoveryError(f"Expected one game class for {game_id}, found {len(matches)}")
    return matches[0]()


def register_discovered_games(runtime, *, reload_modules: bool = False) -> list[str]:
    registered: list[str] = []
    for game in discover_games(reload_modules=reload_modules):
        runtime.register_game(game)
        registered.append(game.game_id)
    return registered
