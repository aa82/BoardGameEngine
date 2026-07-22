from dataclasses import dataclass
from copy import deepcopy
from threading import Event, RLock, Thread
from typing import Any

from engine.persistence import SQLiteGameStore
from engine.realtime import RealtimeEventBus

from engine.context import ActionContext
from engine.definitions import ActionControlView, ActionInputView, ActionView, InputRequest
from engine.state import GameState, MessageEvent


@dataclass
class EngineResult:
    ok: bool
    message: str
    state: GameState | None = None
    actions: list[ActionView] | None = None
    needs_input: bool = False
    input_request: InputRequest | None = None


@dataclass
class GameView:
    id: str
    name: str
    description: str


class GameRuntime:
    def __init__(
        self,
        debug: bool = False,
        *,
        store: SQLiteGameStore | None = None,
        realtime: RealtimeEventBus | None = None,
    ):
        self.games_by_chat: dict[int, GameState] = {}
        self.game_defs: dict[str, Any] = {}
        self.debug = debug
        self.store = store
        self.realtime = realtime
        self._runtime_lock = RLock()
        self._chat_locks: dict[int, RLock] = {}
        self._timer_stop = Event()
        self._timer_thread: Thread | None = None


    @staticmethod
    def _commit_snapshot_in_place(target: GameState, source: GameState) -> GameState:
        """Commit a detached action snapshot without invalidating old references.

        The transaction executes on ``source``.  After durable persistence has
        succeeded we reconcile it into the already-published ``target`` object.
        Older games and debugger code sometimes retain references to GameState,
        PlayerState or EntityState instances, so replacing the object outright
        would make those references stale even though the action succeeded.
        """

        def replace_container(dst: Any, src: Any) -> Any:
            if isinstance(dst, dict) and isinstance(src, dict):
                dst.clear()
                dst.update(deepcopy(src))
                return dst
            if isinstance(dst, list) and isinstance(src, list):
                dst[:] = deepcopy(src)
                return dst
            if isinstance(dst, set) and isinstance(src, set):
                dst.clear()
                dst.update(deepcopy(src))
                return dst
            return deepcopy(src)

        # Preserve PlayerState identities for callers that hold a player object.
        target_players = target.players
        for user_id in list(target_players):
            if user_id not in source.players:
                del target_players[user_id]
        for user_id, src_player in source.players.items():
            dst_player = target_players.get(user_id)
            if dst_player is None:
                target_players[user_id] = deepcopy(src_player)
                continue
            for name, value in src_player.__dict__.items():
                current = getattr(dst_player, name, None)
                setattr(dst_player, name, replace_container(current, value))

        # Preserve EntityState identities for renderers/debuggers that retain one.
        target_entities = target.entities
        for entity_id in list(target_entities):
            if entity_id not in source.entities:
                del target_entities[entity_id]
        for entity_id, src_entity in source.entities.items():
            dst_entity = target_entities.get(entity_id)
            if dst_entity is None:
                target_entities[entity_id] = deepcopy(src_entity)
                continue
            for name, value in src_entity.__dict__.items():
                current = getattr(dst_entity, name, None)
                setattr(dst_entity, name, replace_container(current, value))

        for name, value in source.__dict__.items():
            if name in {"players", "entities"}:
                continue
            current = getattr(target, name, None)
            setattr(target, name, replace_container(current, value))
        return target

    def _lock_for_chat(self, chat_id: int) -> RLock:
        """Return a stable per-game lock.

        Actions for different games can run concurrently, while every mutation
        of the same authoritative GameState remains serialized.
        """
        with self._runtime_lock:
            lock = self._chat_locks.get(chat_id)
            if lock is None:
                lock = RLock()
                self._chat_locks[chat_id] = lock
            return lock

    def restore_games(self) -> int:
        if self.store is None:
            return 0
        restored = 0
        for state in self.store.load_all():
            if state.game_type not in self.game_defs:
                continue
            game_def = self.game_defs[state.game_type]
            changed = bool(game_def.migrate_state(state))
            self.games_by_chat[state.chat_id] = state
            if changed:
                self.store.save_state(state)
            restored += 1
        return restored

    def find_active_chat_for_user(self, user_id: int) -> int | None:
        active = [
            state.chat_id
            for state in self.games_by_chat.values()
            if user_id in state.players and not state.ended
        ]
        if active:
            return active[-1]
        return self.store.find_active_chat_for_user(user_id) if self.store is not None else None

    def _commit(self, state: GameState, reason: str) -> None:
        if self.store is not None:
            self.store.save_state(state)
        if self.realtime is not None:
            self.realtime.publish(state.chat_id, reason, {"game_id": state.game_id})

    def set_debug(self, chat_id: int, enabled: bool = True) -> None:
        state = self.get_game(chat_id)
        if state is not None:
            state.debug_enabled = enabled
            self._commit(state, "debug_toggled")

    def get_debug_trace(self, chat_id: int) -> list[dict[str, Any]]:
        state = self.get_game(chat_id)
        return list(state.debug_events) if state is not None else []

    def clear_debug_trace(self, chat_id: int) -> None:
        state = self.get_game(chat_id)
        if state is not None:
            state.clear_debug_events()
            self._commit(state, "debug_cleared")

    def _trace(self, state: GameState | None, stage: str, function: str, data: dict[str, Any] | None = None) -> None:
        if state is not None:
            state.add_debug_event(stage, function, data or {})

    def register_game(self, game_def: Any) -> None:
        if getattr(game_def, "uses_blueprint_runtime", False):
            errors = game_def.validate_blueprints()
            if errors:
                raise ValueError(f"Invalid Blueprint game for {game_def.game_id}: {'; '.join(errors)}")
        else:
            graph = game_def.graph_definition()
            if graph is not None:
                errors = graph.validate(game_def)
                if errors:
                    raise ValueError(f"Invalid game graph for {game_def.game_id}: {'; '.join(errors)}")
        self.game_defs[game_def.game_id] = game_def

    def get_game_graph(self, game_type: str) -> dict[str, Any] | None:
        game_def = self.game_defs.get(game_type)
        if game_def is None:
            return None
        if getattr(game_def, "uses_blueprint_runtime", False):
            return game_def.blueprint_view()
        return game_def.graph_view()

    def get_blueprint_package(self, game_type: str) -> dict[str, Any] | None:
        game_def = self.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return None
        return game_def.blueprint_view()

    def get_blueprint_graph(self, game_type: str, graph_id: str) -> dict[str, Any] | None:
        game_def = self.game_defs.get(game_type)
        if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
            return None
        return game_def.blueprint_graph_view(graph_id)

    def list_game_graphs(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for game_def in self.game_defs.values():
            if getattr(game_def, "uses_blueprint_runtime", False):
                view = game_def.blueprint_view()
                items.append({
                    "game_id": game_def.game_id,
                    "title": view["title"],
                    "version": view["version"],
                    "node_count": sum(item["node_count"] for item in view["graphs"]),
                    "edge_count": sum(item["connection_count"] for item in view["graphs"]),
                    "validation_errors": list(view["validation_errors"]),
                    "mode": "blueprint",
                    "graph_count": len(view["graphs"]),
                })
                continue
            graph = game_def.graph_definition()
            if graph is None:
                continue
            view = graph.to_dict(game_def)
            items.append({
                "game_id": game_def.game_id,
                "title": graph.title,
                "version": graph.version,
                "node_count": len(view["nodes"]),
                "edge_count": len(view["edges"]),
                "validation_errors": list(view["validation_errors"]),
                "mode": "hybrid",
                "graph_count": 1,
            })
        return items

    def list_games(self) -> list[GameView]:
        return [GameView(id=g.game_id, name=g.name, description=g.description) for g in self.game_defs.values()]

    def get_game(self, chat_id: int) -> GameState | None:
        return self.games_by_chat.get(chat_id)

    def create_game(self, chat_id: int, game_type: str, creator_user_id: int, creator_name: str) -> EngineResult:
        with self._lock_for_chat(chat_id):
            return self._create_game_unlocked(chat_id, game_type, creator_user_id, creator_name)

    def _create_game_unlocked(self, chat_id: int, game_type: str, creator_user_id: int, creator_name: str) -> EngineResult:
        if game_type not in self.game_defs:
            return EngineResult(ok=False, message="این نوع بازی ثبت نشده است.")

        existing = self.games_by_chat.get(chat_id)
        if existing is not None and not existing.ended:
            existing_def = self.game_defs[existing.game_type]
            return EngineResult(
                ok=False,
                message=f"در این چت همین الان یک بازی فعال داریم: {existing_def.name}. اول /resetgame بزن.",
                state=existing,
                actions=self.get_actions_for_buttons(chat_id),
            )

        game_def = self.game_defs[game_type]
        state = GameState(
            game_id=f"{chat_id}:{game_type}",
            chat_id=chat_id,
            game_type=game_type,
            host_user_id=creator_user_id,
            host_name=creator_name,
        )
        state.debug_enabled = self.debug
        self._trace(state, "runtime", "GameRuntime.create_game.start", {"game_type": game_type, "creator_user_id": creator_user_id})

        ctx = ActionContext(state=state, game_def=game_def, actor_user_id=creator_user_id, actor_name=creator_name)
        ctx.trace("game", f"{game_def.__class__.__name__}.setup_game.start")
        game_def.setup_game(ctx)
        ctx.trace("game", f"{game_def.__class__.__name__}.setup_game.end")
        if getattr(game_def, "auto_join_host", True):
            ctx.add_player(creator_user_id, creator_name)
        ctx.set_phase(game_def.initial_phase_id)
        ctx.log("game_created", {"game_type": game_type, "host_user_id": creator_user_id})
        self.games_by_chat[chat_id] = state
        self._trace(state, "runtime", "GameRuntime.create_game.end", {"phase_id": state.phase_id, "turn_id": state.turn_id})
        self._commit(state, "game_created")

        host_joined = "\nهاست به‌صورت خودکار وارد بازی شد." if creator_user_id in state.players else ""
        return EngineResult(ok=True, message=f"بازی {game_def.name} ساخته شد.{host_joined}", state=state, actions=self.get_actions_for_buttons(chat_id))

    def reset_game(self, chat_id: int) -> EngineResult:
        with self._lock_for_chat(chat_id):
            return self._reset_game_unlocked(chat_id)

    def _reset_game_unlocked(self, chat_id: int) -> EngineResult:
        self.games_by_chat.pop(chat_id, None)
        if self.store is not None:
            self.store.delete_state(chat_id)
        if self.realtime is not None:
            self.realtime.publish(chat_id, "game_reset")
        return EngineResult(ok=True, message="بازی ریست شد.", state=None, actions=[])

    def render_public_state(self, chat_id: int) -> str:
        state = self.get_game(chat_id)
        if state is None:
            return "هنوز بازی‌ای ساخته نشده."
        return self.game_defs[state.game_type].render_public_state(state)

    def _ctx(self, state: GameState, actor_user_id: int | None = None, actor_name: str | None = None, payload: dict | None = None) -> ActionContext:
        return ActionContext(
            state=state,
            game_def=self.game_defs[state.game_type],
            actor_user_id=actor_user_id,
            actor_name=actor_name,
            payload=payload or {},
        )

    def _current_phase_and_turn(self, state: GameState):
        game_def = self.game_defs[state.game_type]
        phase = game_def.get_phase(state.phase_id)
        turn = game_def.get_turn(state.turn_id)
        return game_def, phase, turn

    def get_available_actions(self, chat_id: int, user_id: int) -> list[ActionView]:
        state = self.get_game(chat_id)
        if state is None:
            return []
        game_def, _, turn = self._current_phase_and_turn(state)
        if turn is None:
            return []
        ctx = self._ctx(state, actor_user_id=user_id)
        ctx.trace("runtime", "GameRuntime.get_available_actions", {"user_id": user_id, "turn_id": turn.id})
        return [
            ActionView(id=a.id, label=a.label, needs_input=bool(a.input_specs))
            for action_id in turn.action_ids_for(ctx, user_id)
            if (a := game_def.get_action(action_id)) is not None
        ]

    def get_actions_for_buttons(self, chat_id: int) -> list[ActionView]:
        state = self.get_game(chat_id)
        if state is None:
            return []
        game_def, _, turn = self._current_phase_and_turn(state)
        if turn is None:
            return []
        ctx = self._ctx(state)
        ctx.trace("runtime", "GameRuntime.get_actions_for_buttons", {"turn_id": turn.id})
        return [
            ActionView(id=a.id, label=a.label, needs_input=bool(a.input_specs))
            for action_id in turn.action_ids_for_buttons(ctx)
            if (a := game_def.get_action(action_id)) is not None
        ]

    def get_action_controls(
        self,
        chat_id: int,
        user_id: int,
        *,
        include_unavailable: bool = True,
    ) -> list[ActionControlView]:
        """Build adapter-neutral controls for graphical or chat interfaces.

        The current Turn decides which actions are relevant as buttons, while
        ``action_ids_for`` decides which of them the selected actor may run.
        Input metadata and options come directly from each Action definition.
        """
        state = self.get_game(chat_id)
        if state is None:
            return []

        game_def, _, turn = self._current_phase_and_turn(state)
        if turn is None:
            return []

        actor_ctx = self._ctx(state, actor_user_id=user_id)
        button_ids = turn.action_ids_for_buttons(actor_ctx)
        allowed_ids = set(turn.action_ids_for(actor_ctx, user_id))
        controls: list[ActionControlView] = []
        for action_id in button_ids:
            action = game_def.get_action(action_id)
            if action is None:
                continue

            allowed = action_id in allowed_ids
            if not allowed and not include_unavailable:
                continue

            inputs = [
                ActionInputView(
                    id=spec.id,
                    label=spec.label,
                    kind=spec.kind,
                    data_type=spec.data_type,
                    required=spec.required,
                    default=spec.default,
                    options=action.get_input_options(actor_ctx, spec) if allowed else [],
                )
                for spec in action.input_specs
            ]
            controls.append(
                ActionControlView(
                    id=action.id,
                    label=action.label,
                    allowed=allowed,
                    needs_input=bool(inputs),
                    inputs=inputs,
                    unavailable_reason="" if allowed else self._not_allowed_message(state, user_id, action.id),
                )
            )

        return controls

    def get_visible_messages(self, chat_id: int, user_id: int) -> list[MessageEvent]:
        """Return only messages this player is allowed to see."""
        state = self.get_game(chat_id)
        if state is None:
            return []
        return [
            item
            for item in state.outbox
            if not item.is_private or item.target_user_id == user_id
        ]


    def get_visible_presentation_events(self, chat_id: int, user_id: int) -> list[dict[str, Any]]:
        state = self.get_game(chat_id)
        if state is None:
            return []
        return [
            {
                "event_id": event.event_id,
                "type": event.type,
                "payload": dict(event.payload),
            }
            for event in state.presentation_events
            if event.target_user_id is None or event.target_user_id == user_id
        ]

    def get_player_view(
        self,
        chat_id: int,
        user_id: int,
        *,
        include_unavailable_actions: bool = True,
    ) -> dict[str, Any] | None:
        """Build the exact privacy-safe screen model for one player.

        This is the adapter boundary used by the local graphical tester and
        later by the Telegram Mini App. It must never expose another player's
        ``private_vars`` or private outbox messages.
        """
        state = self.get_game(chat_id)
        if state is None:
            return None
        game_def = self.game_defs[state.game_type]
        if getattr(game_def, "uses_blueprint_runtime", False):
            system_ctx = self._ctx(state)
            if game_def.resume_due_blueprints(system_ctx):
                self._commit(state, "blueprint_timer_resumed")
        controls = self.get_action_controls(
            chat_id,
            user_id,
            include_unavailable=include_unavailable_actions,
        )
        messages = self.get_visible_messages(chat_id, user_id)
        events = self.get_visible_presentation_events(chat_id, user_id)
        view = game_def.build_player_view(state, user_id, controls, messages, events)
        view.setdefault("meta", {})["state_version"] = int(state.vars.get("_state_version", 0))
        if getattr(game_def, "uses_blueprint_runtime", False) and state.entities:
            components = view.setdefault("components", [])
            if not any(item.get("type") == "component_scene" for item in components if isinstance(item, dict)):
                components.append(game_def.generic_component_scene(state, user_id))
        return view

    def _not_allowed_message(self, state: GameState, user_id: int, action_id: str) -> str:
        if state.ended:
            return "بازی تمام شده و اکشنی قابل انجام نیست."

        game_def = self.game_defs.get(state.game_type)
        if game_def is not None:
            custom_reason = game_def.unavailable_action_reason(state, user_id, action_id)
            if custom_reason:
                return custom_reason

        if state.started and user_id not in state.players:
            return "تو بازیکن این بازی نیستی؛ بعد از شروع بازی دیگر نمی‌توانی وارد شوی."

        current = state.current_player()
        if current is not None and user_id != current.user_id:
            return f"الان نوبت {current.name} است."

        if state.phase_id == "lobby" and action_id == "start_game" and user_id != state.host_user_id:
            return "فقط سازنده بازی می‌تواند Start Game را بزند."

        if state.phase_id == "lobby" and action_id == "start_game":
            return "هنوز شرایط شروع بازی کامل نیست؛ تعداد بازیکن‌ها را چک کن."

        return "الان اجازه انجام این اکشن را نداری."

    def _validate_action(self, state: GameState, user_id: int, action_id: str):
        game_def, phase, turn = self._current_phase_and_turn(state)
        if turn is None:
            return False, "در این مرحله اکشنی قابل انجام نیست.", None, None, None

        ctx = self._ctx(state, actor_user_id=user_id)
        ctx.trace("runtime", "GameRuntime._validate_action.start", {"user_id": user_id, "action_id": action_id, "phase_id": state.phase_id, "turn_id": state.turn_id})
        allowed_action_ids = turn.action_ids_for(ctx, user_id)
        ctx.trace("turn", f"{turn.__class__.__name__}.action_ids_for", {"user_id": user_id, "allowed_action_ids": allowed_action_ids})
        if action_id not in allowed_action_ids:
            message = self._not_allowed_message(state, user_id, action_id)
            ctx.trace("runtime", "GameRuntime._validate_action.denied", {"action_id": action_id, "message": message})
            return False, message, game_def, phase, turn

        action = game_def.get_action(action_id)
        if action is None:
            ctx.trace("runtime", "GameRuntime._validate_action.invalid_action", {"action_id": action_id})
            return False, "اکشن نامعتبر است.", game_def, phase, turn

        ctx.trace("runtime", "GameRuntime._validate_action.allowed", {"action_id": action_id})
        return True, "", game_def, phase, turn

    def request_input(self, chat_id: int, user_id: int, action_id: str) -> EngineResult:
        state = self.get_game(chat_id)
        if state is None:
            return EngineResult(ok=False, message="هنوز بازی‌ای ساخته نشده.")

        valid, message, game_def, _, _ = self._validate_action(state, user_id, action_id)
        if not valid:
            return EngineResult(ok=False, message=message, state=state, actions=self.get_actions_for_buttons(chat_id))

        action = game_def.get_action(action_id)
        if not action.input_specs:
            return EngineResult(ok=True, message="این اکشن ورودی لازم ندارد.", state=state, actions=self.get_actions_for_buttons(chat_id))

        input_spec = action.input_specs[0]
        ctx = self._ctx(state, actor_user_id=user_id)
        ctx.trace("runtime", "GameRuntime.request_input", {"action_id": action_id, "input_id": input_spec.id})
        return EngineResult(
            ok=False,
            message=input_spec.label,
            state=state,
            actions=self.get_actions_for_buttons(chat_id),
            needs_input=True,
            input_request=InputRequest(
                action_id=action_id,
                input_id=input_spec.id,
                prompt=input_spec.label,
                options=action.get_input_options(ctx, input_spec),
            ),
        )

    def perform_action(self, chat_id: int, user_id: int, user_name: str, action_id: str, payload: dict[str, Any] | None = None) -> EngineResult:
        with self._lock_for_chat(chat_id):
            return self._perform_action_unlocked(chat_id, user_id, user_name, action_id, payload)

    def _perform_action_unlocked(self, chat_id: int, user_id: int, user_name: str, action_id: str, payload: dict[str, Any] | None = None) -> EngineResult:
        payload = dict(payload or {})
        original_state = self.get_game(chat_id)
        self._trace(original_state, "runtime", "GameRuntime.perform_action.start", {"user_id": user_id, "user_name": user_name, "action_id": action_id, "payload": payload})
        if original_state is None:
            return EngineResult(ok=False, message="هنوز بازی‌ای ساخته نشده.")

        command_id = str(payload.pop("command_id", "") or "").strip()
        expected_raw = payload.pop("expected_state_version", None)
        current_version = int(original_state.vars.get("_state_version", 0))
        processed = original_state.vars.get("_processed_commands") or {}
        if command_id and command_id in processed:
            cached = processed[command_id]
            return EngineResult(
                ok=bool(cached.get("ok", True)),
                message=str(cached.get("message") or "این درخواست قبلاً انجام شده است."),
                state=original_state,
                actions=self.get_actions_for_buttons(chat_id),
            )
        if expected_raw not in (None, "") and int(expected_raw) != current_version:
            return EngineResult(
                ok=False,
                message="وضعیت بازی تغییر کرده است؛ صفحه تازه شد. اکشن را دوباره انجام بده.",
                state=original_state,
                actions=self.get_actions_for_buttons(chat_id),
            )

        valid, message, game_def, phase_before, turn_before = self._validate_action(original_state, user_id, action_id)
        if not valid:
            return EngineResult(ok=False, message=message, state=original_state, actions=self.get_actions_for_buttons(chat_id))

        action = game_def.get_action(action_id)
        payload = action.apply_input_defaults(payload)
        if action.get_missing_input(payload) is not None:
            return self.request_input(chat_id, user_id, action_id)

        # Every action runs on a detached snapshot. The live in-memory state is
        # replaced only after validation, graph execution and durable save all
        # succeed. This is the engine-wide transaction/rollback boundary.
        state = deepcopy(original_state)
        ctx = self._ctx(state, actor_user_id=user_id, actor_name=user_name, payload=payload)
        payload_error = action.validate_payload(ctx, payload)
        if payload_error:
            return EngineResult(ok=False, message=payload_error, state=original_state, actions=self.get_actions_for_buttons(chat_id))
        try:
            result = action.execute(ctx, payload)

            graph = game_def.graph_definition()
            if graph is not None:
                applied_transitions = graph.apply_after_action(
                    ctx, action, result, phase_before=phase_before, turn_before=turn_before,
                )
                ctx.trace("graph", "GameGraphDefinition.apply_after_action.end", {"game_id": game_def.game_id, "action_id": action.id, "transitions": applied_transitions})
                turn_before.after_action(ctx, action, result)
                phase_before.after_action(ctx, action, result)
            else:
                turn_before.after_action(ctx, action, result)
                phase_before.after_action(ctx, action, result)
            game_def.after_action(ctx, action, result)
        except ValueError as exc:
            message = str(exc) or "اجرای اکشن ممکن نبود."
            return EngineResult(ok=False, message=message, state=original_state, actions=self.get_actions_for_buttons(chat_id))
        except Exception as exc:
            return EngineResult(ok=False, message=f"اکشن Rollback شد: {exc}", state=original_state, actions=self.get_actions_for_buttons(chat_id))

        action_message = str(state.vars.pop("_action_message", "") or "")
        state.vars["_state_version"] = current_version + 1
        if command_id:
            history = dict(state.vars.get("_processed_commands") or {})
            history[command_id] = {"ok": True, "message": action_message or f"{action.label} انجام شد", "state_version": current_version + 1}
            # Preserve insertion order but cap persisted idempotency history.
            while len(history) > 200:
                history.pop(next(iter(history)))
            state.vars["_processed_commands"] = history
        self._trace(state, "runtime", "GameRuntime.perform_action.end", {"action_id": action_id, "phase_id": state.phase_id, "turn_id": state.turn_id})
        try:
            # Save before swapping the authoritative in-memory reference.
            if self.store is not None:
                self.store.save_state(state)
        except Exception as exc:
            return EngineResult(ok=False, message=f"ذخیره بازی شکست خورد و اکشن Rollback شد: {exc}", state=original_state, actions=self.get_actions_for_buttons(chat_id))
        committed_state = self._commit_snapshot_in_place(original_state, state)
        self.games_by_chat[chat_id] = committed_state
        if self.realtime is not None:
            self.realtime.publish(committed_state.chat_id, "action_performed", {"game_id": committed_state.game_id, "state_version": current_version + 1})
        return EngineResult(ok=True, message=action_message or f"{action.label} انجام شد", state=committed_state, actions=self.get_actions_for_buttons(chat_id))


    def process_due_blueprint_timers(self) -> int:
        """Resume every durable timer that is due across loaded Blueprint games."""
        resumed = 0
        for state in list(self.games_by_chat.values()):
            with self._lock_for_chat(state.chat_id):
                game_def = self.game_defs.get(state.game_type)
                if game_def is None or not getattr(game_def, "uses_blueprint_runtime", False):
                    continue
                reports = game_def.blueprint_executor.resume_due(self._ctx(state))
                if reports:
                    resumed += len(reports)
                    report_data = [report.to_dict() for report in reports]
                    state.vars["_last_blueprint_timer_reports"] = report_data
                    self._commit(state, "blueprint_timer_resumed")
        return resumed

    def start_blueprint_timer_service(self, interval_seconds: float = 0.5) -> None:
        """Start one in-process scheduler for durable Blueprint timer nodes.

        The service is deliberately idempotent. Production currently runs one
        web worker; a multi-worker deployment should replace this scheduler with
        a shared job backend.
        """
        if self._timer_thread is not None and self._timer_thread.is_alive():
            return
        self._timer_stop.clear()
        interval_seconds = max(0.05, float(interval_seconds))

        def run() -> None:
            while not self._timer_stop.wait(interval_seconds):
                try:
                    self.process_due_blueprint_timers()
                except Exception:
                    # A malformed user graph must not kill the scheduler thread.
                    continue

        self._timer_thread = Thread(target=run, name="blueprint-timer-service", daemon=True)
        self._timer_thread.start()

    def stop_blueprint_timer_service(self) -> None:
        self._timer_stop.set()
        thread = self._timer_thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.0)
        self._timer_thread = None

    def consume_outbox(self, chat_id: int) -> list[MessageEvent]:
        state = self.get_game(chat_id)
        if state is None:
            return []
        items = list(state.outbox)
        state.outbox.clear()
        self._commit(state, "outbox_consumed")
        return items
