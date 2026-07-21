from pathlib import Path

from engine.blueprint import BlueprintGameDefinition, NodeRegistry
from games.simple_race.blueprint_nodes import register_simple_race_nodes
from games.simple_race.presentation import build_simple_race_player_view


PHASE_LABELS = {
    "lobby": "لابی / آماده‌سازی",
    "race": "مسابقه فعال",
    "ended": "پایان بازی",
}


def progress_bar(value: int, target: int, width: int = 10) -> str:
    if target <= 0:
        return "░" * width
    ratio = max(0, min(value, target)) / target
    filled = round(ratio * width)
    return "█" * filled + "░" * (width - filled)


def ordered_players(state):
    if state.turn_order:
        seen = set()
        players = []
        for user_id in state.turn_order:
            player = state.players.get(user_id)
            if player is not None:
                players.append(player)
                seen.add(user_id)
        for user_id, player in state.players.items():
            if user_id not in seen:
                players.append(player)
        return players
    return list(state.players.values())


class SimpleRaceGame(BlueprintGameDefinition):
    game_id = "simple_race"
    name = "Simple Race Blueprint"
    description = "بازی تستی ساده که Actionها و جریان آن مستقیماً توسط Blueprint Graph اجرا می‌شوند."
    min_players = 1
    max_players = 8
    auto_join_host = True
    blueprint_package_path = Path(__file__).with_name("blueprints") / "package.json"

    def register_blueprint_nodes(self, registry: NodeRegistry) -> None:
        register_simple_race_nodes(registry)

    def build_player_view(self, state, viewer_user_id: int, controls, messages, events=None) -> dict:
        return build_simple_race_player_view(self, state, viewer_user_id, controls, messages, events or [])

    def render_public_state(self, state) -> str:
        target = state.vars.get("target_position", 20)
        phase_label = PHASE_LABELS.get(state.phase_id, state.phase_id)
        lines = [
            "🎲 Simple Race Blueprint",
            "━━━━━━━━━━━━━━",
            f"وضعیت: {phase_label}",
            f"میزبان: {state.host_name or 'نامشخص'}",
            f"بازیکن‌ها: {len(state.players)}/{self.max_players}",
        ]
        if state.phase_id == "race" and state.current_player():
            lines += ["", f"🎯 هدف: رسیدن به خانه {target}", f"👉 نوبت فعلی: {state.current_player().name}"]
        if state.ended:
            lines += ["", state.winner_text]
        lines += ["", "🏁 وضعیت بازیکن‌ها"]
        for index, player in enumerate(ordered_players(state), start=1):
            position = player.vars.get("position", 0)
            pointer = "👉" if state.current_player_id() == player.user_id and state.phase_id == "race" and not state.ended else "▫️"
            lines.append(f"{pointer} {index}. {player.name}: {progress_bar(position, target)} {min(position, target)}/{target}")
        return "\n".join(lines)
