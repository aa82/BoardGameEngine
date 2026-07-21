from __future__ import annotations

from pathlib import Path

from engine.blueprint.game import BlueprintGameDefinition
from engine.definitions import ActionInputOption
from games.mafia_basic.blueprint_nodes import register_mafia_nodes
from games.mafia_basic.presentation import build_mafia_player_view
from games.mafia_basic.rules import (
    DOCTOR_CAN_SELF_SAVE,
    DOCTOR_CANNOT_REPEAT_TARGET,
    MAX_PLAYERS,
    MIN_PLAYERS,
    alive_players,
    public_role_name,
)


PHASE_LABELS = {
    "lobby": "لابی / آماده‌سازی",
    "night_mafia": "شب - رأی مافیا",
    "night_doctor": "شب - نوبت دکتر",
    "night_detective": "شب - نوبت کارآگاه",
    "day_vote": "روز - رأی‌گیری",
    "ended": "پایان بازی",
}


class MafiaBasicGame(BlueprintGameDefinition):
    game_id = "mafia_basic"
    name = "Mafia Basic Blueprint"
    description = "مافیای پایه Graph-first با نقش‌های مخفی و جمع‌آوری پاسخ چند بازیکن."
    min_players = MIN_PLAYERS
    max_players = MAX_PLAYERS
    initial_phase_id = "lobby"
    blueprint_package_path = Path(__file__).with_name("blueprints") / "package.json"

    def register_blueprint_nodes(self, registry) -> None:
        register_mafia_nodes(registry)

    def custom_blueprint_guard(self, guard_id: str, ctx, user_id: int, action_id: str) -> bool:
        if guard_id == "doctor_not_done":
            return "doctor_save_target" not in ctx.state.private_vars
        if guard_id == "detective_not_done":
            return not bool(ctx.state.private_vars.get("detective_done"))
        return False

    def custom_blueprint_input_options(self, provider_id: str, ctx, input_spec):
        if provider_id == "mafia_kill_targets":
            players = [p for p in alive_players(ctx.state) if p.private_vars.get("role") != "mafia"]
        elif provider_id == "mafia_save_targets":
            previous = ctx.state.private_vars.get("last_doctor_save_target")
            players = []
            for player in alive_players(ctx.state):
                if not DOCTOR_CAN_SELF_SAVE and player.user_id == ctx.actor_user_id:
                    continue
                if DOCTOR_CANNOT_REPEAT_TARGET and previous == player.user_id:
                    continue
                players.append(player)
        elif provider_id in {"mafia_investigate_targets", "mafia_vote_targets"}:
            players = [p for p in alive_players(ctx.state) if p.user_id != ctx.actor_user_id]
        else:
            return []
        return [ActionInputOption(value=str(player.user_id), label=player.name) for player in players]

    def unavailable_action_reason(self, state, user_id: int, action_id: str) -> str | None:
        player = state.players.get(user_id)
        if player and not player.vars.get("alive", True):
            return "بازیکن حذف‌شده نمی‌تواند اکشن انجام دهد."
        role = player.private_vars.get("role") if player else None
        if state.phase_id == "night_mafia" and role == "mafia" and user_id in state.private_vars.get("mafia_targets", {}):
            return "رأی شب تو قبلاً ثبت شده است."
        if state.phase_id == "night_doctor" and "doctor_save_target" in state.private_vars:
            return "انتخاب دکتر قبلاً ثبت شده است."
        if state.phase_id == "night_detective" and state.private_vars.get("detective_done"):
            return "بررسی کارآگاه قبلاً ثبت شده است."
        if state.phase_id == "day_vote" and player and player.vars.get("voted", False):
            return "رأی روز تو قبلاً ثبت شده است."
        phase_reasons = {
            "night_mafia": "این اکشن فقط برای اعضای زنده مافیا فعال است.",
            "night_doctor": "این اکشن فقط برای دکتر زنده فعال است.",
            "night_detective": "این اکشن فقط برای کارآگاه زنده فعال است.",
            "day_vote": "فقط بازیکن زنده‌ای که هنوز رأی نداده می‌تواند رأی ثبت کند.",
        }
        return phase_reasons.get(state.phase_id)

    def build_player_view(self, state, viewer_user_id: int, controls, messages, events=None) -> dict:
        return build_mafia_player_view(self, state, viewer_user_id, controls, messages, events or [])

    def render_public_state(self, state) -> str:
        lines = [
            "🎭 Mafia Basic Blueprint",
            "━━━━━━━━━━━━━━",
            f"وضعیت: {PHASE_LABELS.get(state.phase_id, state.phase_id)}",
            f"میزبان: {state.host_name or 'نامشخص'}",
            f"بازیکن‌ها: {len(state.players)}/{self.max_players}",
        ]
        if state.started or state.ended:
            lines += [
                f"روز: {state.vars.get('day', 0)} | شب: {state.vars.get('night', 0)}",
                f"زنده‌ها: {len(alive_players(state))}/{len(state.players)}",
            ]
        lines += ["", "👥 بازیکن‌ها"]
        for player in state.players.values():
            alive = player.vars.get("alive", True)
            role = ""
            if state.ended or not alive:
                role = f" — {public_role_name(player.private_vars.get('role', 'unknown'))}"
            lines.append(f"{'🟢' if alive else '🔴'} {player.name}{role}")
        if state.ended:
            lines += ["", state.winner_text]
        else:
            lines += ["", "🔷 جریان بازی از Blueprint Graph اجرا می‌شود."]
        return "\n".join(lines)
