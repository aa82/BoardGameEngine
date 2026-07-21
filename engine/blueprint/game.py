from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any
import json
import re

from engine.blueprint.builtins import build_builtin_registry
from engine.blueprint.models import (
    BlueprintActionSpec,
    BlueprintGraph,
    BlueprintPackage,
)
from engine.blueprint.registry import NodeRegistry
from engine.blueprint.runtime import BlueprintExecutor, effective_pins, validate_graph
from engine.definitions import ActionDefinition, ActionInputOption, ActionInputSpec, PhaseDefinition, TurnDefinition
from engine.definitions.game import GameDefinition
from engine.components import ComponentLibrary
from engine.blueprint.history import BlueprintHistoryStore
from engine.blueprint.analysis import analyze_blueprint_package


class BlueprintActionDefinition(ActionDefinition):
    def __init__(self, owner: "BlueprintGameDefinition", spec: BlueprintActionSpec) -> None:
        self.owner = owner
        self.spec = spec
        self.id = spec.id
        self.label = spec.label
        self.operations = []
        self.input_specs = [
            ActionInputSpec(
                id=item.id,
                label=item.label,
                kind=item.kind,
                data_type=item.data_type,
                required=item.required,
                default=item.default,
            )
            for item in spec.input_specs
        ]

    def get_input_options(self, ctx, input_spec: ActionInputSpec) -> list[ActionInputOption]:
        blueprint_spec = next((item for item in self.spec.input_specs if item.id == input_spec.id), None)
        if blueprint_spec is None or not blueprint_spec.option_provider_id:
            return []
        return self.owner.blueprint_input_options(blueprint_spec.option_provider_id, ctx, input_spec)

    def execute(self, ctx, payload):
        ctx.payload = dict(payload)
        ctx.payload["_action_id"] = self.id
        return self.owner.blueprint_executor.execute_action(ctx, self.id, payload)


class BlueprintPhaseDefinition(PhaseDefinition):
    def __init__(self, owner: "BlueprintGameDefinition", phase_id: str) -> None:
        self.owner = owner
        self.id = phase_id
        self.name = phase_id

    def on_enter(self, ctx) -> None:
        ctx.set_turn(self.owner.blueprint_package.phase_turns.get(self.id))


class BlueprintTurnDefinition(TurnDefinition):
    def __init__(self, owner: "BlueprintGameDefinition", turn_id: str) -> None:
        self.owner = owner
        self.id = turn_id
        self.name = turn_id

    def action_ids_for_buttons(self, ctx) -> list[str]:
        return list(self.owner.blueprint_package.turn_actions.get(self.id, []))

    def action_ids_for(self, ctx, user_id: int) -> list[str]:
        return [
            action_id
            for action_id in self.owner.blueprint_package.turn_actions.get(self.id, [])
            if action_id in self.owner.blueprint_package.action_specs
            and self.owner.blueprint_action_allowed(action_id, ctx, user_id)
        ]


class BlueprintGameDefinition(GameDefinition):
    uses_blueprint_runtime = True
    blueprint_package_path: str | Path

    def __init__(self) -> None:
        self._load_blueprints()

    def _load_blueprints(self) -> None:
        package = BlueprintPackage.load(self.blueprint_package_path)
        if package.game_id != self.game_id:
            raise ValueError(f"Blueprint package game id mismatch: {package.game_id} != {self.game_id}")
        self.blueprint_package = package
        self.initial_phase_id = package.initial_phase_id
        registry = build_builtin_registry()
        self.register_blueprint_nodes(registry)
        self.blueprint_registry = registry
        self.blueprint_executor = BlueprintExecutor(package, registry)
        self.blueprint_history = BlueprintHistoryStore(package.source_dir)
        self._phase_defs = [BlueprintPhaseDefinition(self, phase_id) for phase_id in package.phase_turns]
        self._turn_defs = [BlueprintTurnDefinition(self, turn_id) for turn_id in package.turn_actions]
        self._action_defs = [BlueprintActionDefinition(self, item) for item in package.action_specs.values()]

    def reload_blueprints(self) -> None:
        self._load_blueprints()

    def register_blueprint_nodes(self, registry: NodeRegistry) -> None:
        pass

    def phases(self):
        return list(self._phase_defs)

    def turns(self):
        return list(self._turn_defs)

    def actions(self):
        return list(self._action_defs)

    def setup_game(self, ctx) -> None:
        ctx.state.vars.update(deepcopy(self.blueprint_package.game_defaults))
        # Component definitions are design-time blueprints. Each GameState gets
        # fresh authoritative physical instances; later shuffle/draw/move
        # operations mutate only these persisted instances.
        self.blueprint_package.component_library.instantiate_all(ctx.state)
        for entity in ctx.state.entities.values():
            if entity.entity_type == "deck" and bool(entity.properties.get("auto_shuffle")):
                ctx.shuffle(entity.properties.setdefault("card_ids", []))
                entity.properties["shuffle_count"] = int(entity.properties.get("shuffle_count") or 0) + 1
        turn_store = ctx.state.vars.setdefault("_blueprint_turn_vars", {})
        for variable in self.blueprint_package.variables.values():
            if variable.scope == "game":
                target = ctx.state.private_vars if variable.private else ctx.state.vars
                target.setdefault(variable.id, deepcopy(variable.default))
            elif variable.scope == "turn":
                turn_store.setdefault(variable.id, deepcopy(variable.default))

    def setup_player(self, ctx, player) -> None:
        player.vars.update(deepcopy(self.blueprint_package.player_defaults))
        for variable in self.blueprint_package.variables.values():
            if variable.scope != "player":
                continue
            target = player.private_vars if variable.private else player.vars
            target.setdefault(variable.id, deepcopy(variable.default))

    def initialize_turn_variables(self, ctx) -> None:
        public_values: dict[str, Any] = {}
        private_values: dict[str, Any] = {}
        for variable in self.blueprint_package.variables.values():
            if variable.scope != "turn":
                continue
            (private_values if variable.private else public_values)[variable.id] = deepcopy(variable.default)
        ctx.state.vars["_blueprint_turn_vars"] = public_values
        if private_values:
            ctx.state.private_vars["_blueprint_turn_vars"] = private_values
        else:
            ctx.state.private_vars.pop("_blueprint_turn_vars", None)

    def graph_definition(self):
        return None

    def blueprint_action_allowed(self, action_id: str, ctx, user_id: int) -> bool:
        action = self.blueprint_package.action_specs[action_id]
        return all(self.blueprint_guard(guard_id, ctx, user_id, action_id) for guard_id in action.guard_ids)

    def blueprint_guard(self, guard_id: str, ctx, user_id: int, action_id: str) -> bool:
        state = ctx.state
        player = state.players.get(user_id)
        if guard_id == "game_not_started":
            return not state.started and not state.ended
        if guard_id == "actor_not_joined":
            return user_id not in state.players
        if guard_id == "capacity_available":
            return len(state.players) < self.max_players
        if guard_id == "host_only":
            return user_id == state.host_user_id
        if guard_id == "actor_joined":
            return user_id in state.players
        if guard_id == "minimum_players":
            return len(state.players) >= self.min_players
        if guard_id == "exact_players":
            return len(state.players) == self.max_players
        if guard_id == "current_player":
            return state.current_player_id() == user_id
        if guard_id == "alive":
            return bool(player and player.vars.get("alive", True))
        if guard_id.startswith("role:"):
            return bool(player and player.private_vars.get("role") == guard_id.split(":", 1)[1])
        if guard_id.startswith("phase:"):
            return state.phase_id == guard_id.split(":", 1)[1]
        if guard_id.startswith("not_in_private_map:"):
            key = guard_id.split(":", 1)[1]
            return user_id not in (state.private_vars.get(key) or {})
        if guard_id.startswith("player_flag_false:"):
            key = guard_id.split(":", 1)[1]
            return bool(player and not player.vars.get(key, False))
        return self.custom_blueprint_guard(guard_id, ctx, user_id, action_id)

    def custom_blueprint_guard(self, guard_id: str, ctx, user_id: int, action_id: str) -> bool:
        raise KeyError(f"Unknown Blueprint guard: {guard_id}")

    def blueprint_input_options(self, provider_id: str, ctx, input_spec) -> list[ActionInputOption]:
        return self.custom_blueprint_input_options(provider_id, ctx, input_spec)

    def custom_blueprint_input_options(self, provider_id: str, ctx, input_spec) -> list[ActionInputOption]:
        raise KeyError(f"Unknown Blueprint option provider: {provider_id}")

    def resume_due_blueprints(self, ctx) -> bool:
        return bool(self.blueprint_executor.resume_due(ctx))

    def validate_blueprints(self) -> list[str]:
        errors: list[str] = []
        if self.blueprint_package.initial_phase_id not in self.blueprint_package.phase_turns:
            errors.append(f"initial phase not found: {self.blueprint_package.initial_phase_id}")
        for phase_id, turn_id in self.blueprint_package.phase_turns.items():
            if turn_id is not None and turn_id not in self.blueprint_package.turn_actions:
                errors.append(f"phase turn not found: {phase_id} -> {turn_id}")
        for turn_id, action_ids in self.blueprint_package.turn_actions.items():
            for action_id in action_ids:
                if action_id not in self.blueprint_package.action_specs:
                    errors.append(f"turn action not found: {turn_id} -> {action_id}")
        for action in self.blueprint_package.action_specs.values():
            if action.graph_id not in self.blueprint_package.graphs:
                errors.append(f"action graph not found: {action.id} -> {action.graph_id}")
        for graph in self.blueprint_package.graphs.values():
            errors.extend(f"{graph.graph_id}: {item}" for item in validate_graph(graph, self.blueprint_registry, self.blueprint_package))
        errors.extend(f"components: {item}" for item in self.blueprint_package.component_library.validate())
        return errors

    def blueprint_view(self) -> dict[str, Any]:
        data = self.blueprint_package.to_dict()
        data["validation_errors"] = self.validate_blueprints()
        data["node_types"] = [item.to_dict() for item in self.blueprint_registry.list()]
        data["component_library"] = self.blueprint_package.component_library.to_dict()
        data["problems"] = analyze_blueprint_package(self.blueprint_package, self.blueprint_registry)
        return data

    def component_library_view(self) -> dict[str, Any]:
        library = self.blueprint_package.component_library
        return {
            **library.to_dict(),
            "validation_errors": library.validate(),
            "supported_types": ["board", "zone", "piece", "card", "deck", "dice", "token", "counter", "marker", "tile"],
        }

    def save_component_library(self, data: dict[str, Any]) -> None:
        source = self.blueprint_package.source_dir / self.blueprint_package.component_file
        self.blueprint_history.snapshot("components", self.game_id, self.blueprint_package.component_library.to_dict(), str(data.get("save_message") or "Before component save"))
        candidate_data = {
            "version": str(data.get("version") or "1.0"),
            "components": list(data.get("components") or []),
        }
        temp = source.with_suffix(".validate.json")
        temp.write_text(json.dumps(candidate_data, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            candidate = ComponentLibrary.load(temp)
            errors = candidate.validate()
            if errors:
                raise ValueError("; ".join(errors))
        finally:
            temp.unlink(missing_ok=True)
        source.write_text(json.dumps(candidate_data, ensure_ascii=False, indent=2), encoding="utf-8")
        self.reload_blueprints()

    def generic_component_scene(self, state, viewer_user_id: int | None) -> dict[str, Any]:
        """Build a privacy-safe scene using a strict physical render policy.

        A board reference alone is not enough to render an entity. Cards must
        either live in a real visible zone or opt in as a loose object. This
        prevents stale/discarded cards from reappearing at (0, 0) after older
        saves are restored. Zones can stay in the scene as layout anchors while
        opting out of drawing themselves with ``render_self = false``.
        """
        items: list[dict[str, Any]] = []
        entities = state.entities
        for entity in entities.values():
            raw_props = entity.properties or {}
            if raw_props.get("hidden") is True or raw_props.get("renderable") is False:
                continue
            zone = entities.get(entity.zone_id) if entity.zone_id else None
            if entity.entity_type == "card":
                if zone is not None and zone.entity_type == "deck":
                    continue
                if str(entity.zone_id or "").endswith(":discard"):
                    continue
                if zone is None and not bool(raw_props.get("render_as_loose", False)):
                    continue
                if zone is not None and zone.entity_type != "zone" and not bool(raw_props.get("render_as_loose", False)):
                    continue
            public = entity.to_public_dict(viewer_user_id)
            if public is None:
                continue
            props = deepcopy(public.get("properties") or {})
            appearance = deepcopy(props.get("appearance") or {})
            if entity.entity_type == "deck":
                card_ids = list(props.pop("card_ids", []) or [])
                discard_ids = list(props.pop("discard_ids", []) or [])
                drawn_ids = list(props.pop("drawn_ids", []) or [])
                props.pop("original_order", None)
                props["card_count"] = len(card_ids)
                props["discard_count"] = len(discard_ids)
                props["drawn_count"] = len(drawn_ids)
            if entity.entity_type == "card" and not bool(props.get("face_up", False)) and not entity.private_to:
                props = {
                    "label": "Face-down card",
                    "face_up": False,
                    "appearance": deepcopy(props.get("back_appearance") or appearance),
                    "placement": deepcopy(props.get("placement") or {}),
                    "render_self": bool(props.get("render_self", True)),
                }
                appearance = deepcopy(props["appearance"])
            public["properties"] = props
            public["appearance"] = appearance
            public["placement"] = deepcopy(props.get("placement") or {})
            public["definition_id"] = props.get("definition_id")
            public["render_self"] = bool(props.get("render_self", True))
            items.append(public)
        return {"type": "component_scene", "title": "میز بازی", "entities": items, "interactions": []}

    def save_blueprint_graph(self, graph_id: str, graph_data: dict[str, Any]) -> None:
        if graph_id not in self.blueprint_package.graph_files:
            raise KeyError(f"Blueprint graph file is not declared: {graph_id}")
        candidate = BlueprintGraph.from_dict(graph_data)
        old_serializable = self.blueprint_package.graphs[graph_id].to_dict()
        old_serializable.pop("source_file", None)
        self.blueprint_history.snapshot("graph", graph_id, old_serializable, str(graph_data.get("save_message") or "Before graph save"))
        if candidate.graph_id != graph_id:
            raise ValueError("graph_id cannot be changed while saving")
        package = self.blueprint_package
        old_graph = package.graphs[graph_id]
        package.graphs[graph_id] = candidate
        try:
            errors = validate_graph(candidate, self.blueprint_registry, package)
            if errors:
                raise ValueError("; ".join(errors))
            target = (package.source_dir / package.graph_files[graph_id]).resolve()
            serializable = candidate.to_dict()
            serializable.pop("source_file", None)
            target.write_text(json.dumps(serializable, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            package.graphs[graph_id] = old_graph
            raise
        self.reload_blueprints()

    def save_blueprint_package(self, data: dict[str, Any]) -> None:
        if str(data.get("game_id") or self.game_id) != self.game_id:
            raise ValueError("game_id cannot be changed")
        package_data = self.blueprint_package.package_dict()
        self.blueprint_history.snapshot("package", self.game_id, package_data, str(data.get("save_message") or "Before package save"))
        for key in (
            "title", "version", "initial_phase_id", "phase_turns", "turn_actions",
            "actions", "variables", "game_defaults", "player_defaults",
        ):
            if key in data:
                package_data[key] = data[key]
        # Parse in-memory with existing graph files before writing.
        package_data["game_id"] = self.game_id
        package_data["graph_files"] = dict(self.blueprint_package.graph_files)
        temp = self.blueprint_package.package_path.with_suffix(".validate.json")
        temp.write_text(json.dumps(package_data, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            candidate = BlueprintPackage.load(temp)
            candidate.graph_files = dict(self.blueprint_package.graph_files)
            candidate.graphs = dict(self.blueprint_package.graphs)
            candidate.source_dir = self.blueprint_package.source_dir
            candidate.package_path = self.blueprint_package.package_path
            old = self.blueprint_package
            self.blueprint_package = candidate
            try:
                errors = self.validate_blueprints()
                if errors:
                    raise ValueError("; ".join(errors))
            finally:
                self.blueprint_package = old
        finally:
            temp.unlink(missing_ok=True)
        self.blueprint_package.package_path.write_text(json.dumps(package_data, ensure_ascii=False, indent=2), encoding="utf-8")
        self.reload_blueprints()

    def create_blueprint_graph(self, graph_id: str, title: str, kind: str = "procedure") -> None:
        graph_id = re.sub(r"[^a-zA-Z0-9_]+", "_", graph_id.strip()).strip("_")
        if not graph_id:
            raise ValueError("graph_id is required")
        if graph_id in self.blueprint_package.graphs:
            raise ValueError(f"Graph already exists: {graph_id}")
        filename = f"{graph_id}.json"
        entry_type = "event.action" if kind == "action" else "graph.input"
        graph = BlueprintGraph.from_dict({
            "graph_id": graph_id,
            "title": title or graph_id,
            "kind": kind,
            "input_types": {},
            "output_types": {},
            "nodes": [
                {"id": "entry", "type_id": entry_type, "title": "Entry", "position": {"x": 80, "y": 180}, "config": {}},
                {"id": "done", "type_id": "graph.output", "title": "Done", "position": {"x": 450, "y": 180}, "config": {}},
            ],
            "connections": [
                {"id": "e1", "kind": "exec", "source_node_id": "entry", "source_pin_id": "then", "target_node_id": "done", "target_pin_id": "exec"}
            ],
        })
        errors = validate_graph(graph, self.blueprint_registry, self.blueprint_package)
        if errors:
            raise ValueError("; ".join(errors))
        target = (self.blueprint_package.source_dir / filename).resolve()
        serializable = graph.to_dict(); serializable.pop("source_file", None)
        target.write_text(json.dumps(serializable, ensure_ascii=False, indent=2), encoding="utf-8")
        package_data = self.blueprint_package.package_dict()
        package_data["graph_files"][graph_id] = filename
        self.blueprint_package.package_path.write_text(json.dumps(package_data, ensure_ascii=False, indent=2), encoding="utf-8")
        self.reload_blueprints()

    def delete_blueprint_graph(self, graph_id: str) -> None:
        for action in self.blueprint_package.action_specs.values():
            if action.graph_id == graph_id:
                raise ValueError(f"Graph is used by action: {action.id}")
        for graph in self.blueprint_package.graphs.values():
            for node in graph.nodes:
                if node.type_id == "blueprint.call_subgraph" and node.config.get("graph_id") == graph_id:
                    raise ValueError(f"Graph is used as subgraph by {graph.graph_id}.{node.id}")
        filename = self.blueprint_package.graph_files.get(graph_id)
        if filename is None:
            raise KeyError(graph_id)
        package_data = self.blueprint_package.package_dict()
        package_data["graph_files"].pop(graph_id, None)
        self.blueprint_package.package_path.write_text(json.dumps(package_data, ensure_ascii=False, indent=2), encoding="utf-8")
        (self.blueprint_package.source_dir / filename).unlink(missing_ok=True)
        self.reload_blueprints()

    def blueprint_problems(self) -> list[dict[str, Any]]:
        return analyze_blueprint_package(self.blueprint_package, self.blueprint_registry)

    def history_list(self, kind: str | None = None, item_id: str | None = None) -> list[dict[str, Any]]:
        return self.blueprint_history.list(kind, item_id)

    def restore_history(self, filename: str) -> dict[str, Any]:
        record = self.blueprint_history.read(filename)
        kind = str(record.get("kind") or "")
        data = dict(record.get("data") or {})
        item_id = str(record.get("item_id") or "")
        if kind == "graph":
            self.save_blueprint_graph(item_id, data)
        elif kind == "package":
            self.save_blueprint_package(data)
        elif kind == "components":
            self.save_component_library(data)
        else:
            raise ValueError(f"Unsupported history kind: {kind}")
        return record

    def refactor_identifier(self, kind: str, old_id: str, new_id: str) -> None:
        new_id = re.sub(r"[^a-zA-Z0-9_]+", "_", new_id.strip()).strip("_")
        if not new_id:
            raise ValueError("new id is required")
        package_data = self.blueprint_package.package_dict()
        graph_payloads: dict[str, dict[str, Any]] = {}
        for graph_id, graph in self.blueprint_package.graphs.items():
            payload = graph.to_dict(); payload.pop("source_file", None)
            graph_payloads[graph_id] = payload
        components = self.blueprint_package.component_library.to_dict()
        graph_rename: tuple[str, str] | None = None

        if kind == "variable":
            if not any(item.get("id") == old_id for item in package_data.get("variables") or []): raise KeyError(old_id)
            for item in package_data.get("variables") or []:
                if item.get("id") == old_id: item["id"] = new_id
            for graph in graph_payloads.values():
                for node in graph.get("nodes") or []:
                    if node.get("config", {}).get("variable_id") == old_id: node["config"]["variable_id"] = new_id
        elif kind == "action":
            if not any(item.get("id") == old_id for item in package_data.get("actions") or []): raise KeyError(old_id)
            for item in package_data.get("actions") or []:
                if item.get("id") == old_id: item["id"] = new_id
            for turn_id, action_ids in package_data.get("turn_actions", {}).items():
                package_data["turn_actions"][turn_id] = [new_id if item == old_id else item for item in action_ids]
            for graph in graph_payloads.values():
                for node in graph.get("nodes") or []:
                    if node.get("config", {}).get("action_id") == old_id: node["config"]["action_id"] = new_id
        elif kind == "phase":
            phase_turns = package_data.get("phase_turns") or {}
            if old_id not in phase_turns: raise KeyError(old_id)
            phase_turns[new_id] = phase_turns.pop(old_id)
            if package_data.get("initial_phase_id") == old_id: package_data["initial_phase_id"] = new_id
            for graph in graph_payloads.values():
                for node in graph.get("nodes") or []:
                    if node.get("config", {}).get("phase_id") == old_id: node["config"]["phase_id"] = new_id
        elif kind == "turn":
            turn_actions = package_data.get("turn_actions") or {}
            if old_id not in turn_actions: raise KeyError(old_id)
            turn_actions[new_id] = turn_actions.pop(old_id)
            for phase_id, turn_id in list((package_data.get("phase_turns") or {}).items()):
                if turn_id == old_id: package_data["phase_turns"][phase_id] = new_id
        elif kind == "graph":
            if old_id not in graph_payloads: raise KeyError(old_id)
            if new_id in graph_payloads: raise ValueError(f"Graph already exists: {new_id}")
            payload = graph_payloads.pop(old_id); payload["graph_id"] = new_id; graph_payloads[new_id] = payload
            old_filename = package_data["graph_files"].pop(old_id)
            new_filename = f"{new_id}.json"
            package_data["graph_files"][new_id] = new_filename
            for action in package_data.get("actions") or []:
                if action.get("graph_id") == old_id: action["graph_id"] = new_id
            for graph in graph_payloads.values():
                for node in graph.get("nodes") or []:
                    if node.get("config", {}).get("graph_id") == old_id: node["config"]["graph_id"] = new_id
            graph_rename = (str(old_filename), new_filename)
        elif kind == "component":
            found = False
            for item in components.get("components") or []:
                if item.get("component_id") == old_id: item["component_id"] = new_id; found = True
                if item.get("zone_id") == old_id: item["zone_id"] = new_id
                if item.get("board_id") == old_id: item["board_id"] = new_id
                for entry in item.get("deck_cards") or []:
                    if entry.get("card_id") == old_id: entry["card_id"] = new_id
            if not found: raise KeyError(old_id)
            for graph in graph_payloads.values():
                for node in graph.get("nodes") or []:
                    if node.get("config", {}).get("component_id") == old_id: node["config"]["component_id"] = new_id
        else:
            raise ValueError(f"Unsupported refactor kind: {kind}")

        paths: dict[Path, str | None] = {}
        package_path = self.blueprint_package.package_path
        component_path = self.blueprint_package.source_dir / self.blueprint_package.component_file
        paths[package_path] = package_path.read_text(encoding="utf-8")
        paths[component_path] = component_path.read_text(encoding="utf-8") if component_path.exists() else None
        for graph_id, filename in self.blueprint_package.graph_files.items():
            path = self.blueprint_package.source_dir / filename
            paths[path] = path.read_text(encoding="utf-8") if path.exists() else None
        try:
            package_path.write_text(json.dumps(package_data, ensure_ascii=False, indent=2), encoding="utf-8")
            component_path.write_text(json.dumps(components, ensure_ascii=False, indent=2), encoding="utf-8")
            if graph_rename:
                old_path = self.blueprint_package.source_dir / graph_rename[0]
                old_path.unlink(missing_ok=True)
            for graph_id, payload in graph_payloads.items():
                filename = package_data["graph_files"][graph_id]
                (self.blueprint_package.source_dir / filename).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            self.reload_blueprints()
            errors = self.validate_blueprints()
            if errors: raise ValueError("; ".join(errors))
        except Exception:
            # Remove newly created graph file before restoring known paths.
            if graph_rename:
                (self.blueprint_package.source_dir / graph_rename[1]).unlink(missing_ok=True)
            for path, content in paths.items():
                if content is None: path.unlink(missing_ok=True)
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(content, encoding="utf-8")
            self.reload_blueprints()
            raise

    def blueprint_graph_view(self, graph_id: str) -> dict[str, Any]:
        graph = self.blueprint_package.graph(graph_id)
        data = graph.to_dict()
        for node_data, node in zip(data["nodes"], graph.nodes):
            node_data["resolved_input_pins"] = [pin.to_dict() for pin in effective_pins(graph, node, self.blueprint_registry, self.blueprint_package, "input")]
            node_data["resolved_output_pins"] = [pin.to_dict() for pin in effective_pins(graph, node, self.blueprint_registry, self.blueprint_package, "output")]
        data["validation_errors"] = validate_graph(graph, self.blueprint_registry, self.blueprint_package)
        data["node_types"] = [item.to_dict() for item in self.blueprint_registry.list()]
        data["package_meta"] = {
            "variables": [item.to_dict() for item in self.blueprint_package.variables.values()],
            "phases": list(self.blueprint_package.phase_turns),
            "turns": list(self.blueprint_package.turn_actions),
            "actions": list(self.blueprint_package.action_specs),
            "graphs": list(self.blueprint_package.graphs),
            "components": [item.to_dict() for item in self.blueprint_package.component_library.components.values()],
        }
        return data
