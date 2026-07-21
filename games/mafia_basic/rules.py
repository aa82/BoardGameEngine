from __future__ import annotations

from collections import Counter


MIN_PLAYERS = 5
MAX_PLAYERS = 12
REVEAL_ROLE_ON_DEATH = True
DOCTOR_CAN_SELF_SAVE = True
DOCTOR_CANNOT_REPEAT_TARGET = True


ROLE_LABELS = {
    "mafia": "مافیا",
    "doctor": "دکتر",
    "detective": "کارآگاه",
    "villager": "شهروند",
}

ROLE_DESCRIPTIONS = {
    "mafia": "شب‌ها همراه تیم مافیا برای حذف یک شهروند رأی می‌دهی. وقتی تعداد مافیا با شهر برابر شود، مافیا برنده است.",
    "doctor": "هر شب یک بازیکن زنده را نجات می‌دهی. نمی‌توانی دو شب پیاپی یک نفر را انتخاب کنی.",
    "detective": "هر شب یک بازیکن را بررسی می‌کنی و فقط می‌فهمی عضو مافیاست یا نه.",
    "villager": "توانایی شبانه نداری. با بحث و رأی‌گیری باید اعضای مافیا را پیدا کنی.",
}


def alive_players(state):
    return [player for player in state.players.values() if player.vars.get("alive", True)]


def alive_player_ids(state):
    return [player.user_id for player in alive_players(state)]


def all_players_with_role(state, role: str):
    return [player for player in state.players.values() if player.private_vars.get("role") == role]


def players_with_role(state, role: str):
    return [player for player in alive_players(state) if player.private_vars.get("role") == role]


def alive_mafia(state):
    return players_with_role(state, "mafia")


def alive_town(state):
    return [player for player in alive_players(state) if player.private_vars.get("role") != "mafia"]


def public_role_name(role: str) -> str:
    return ROLE_LABELS.get(role, role)


def role_description(role: str) -> str:
    return ROLE_DESCRIPTIONS.get(role, "")


def mafia_count_for_players(player_count: int) -> int:
    """Balanced role table for the 5–12 player Basic variant."""
    if player_count < MIN_PLAYERS:
        raise ValueError(f"Mafia Basic needs at least {MIN_PLAYERS} players.")
    if player_count <= 5:
        return 1
    if player_count <= 8:
        return 2
    if player_count <= 11:
        return 3
    return 4


def build_role_deck(player_count: int) -> list[str]:
    mafia_count = mafia_count_for_players(player_count)
    roles = ["mafia"] * mafia_count + ["doctor", "detective"]
    roles.extend(["villager"] * (player_count - len(roles)))
    return roles


def resolve_plurality(votes: dict[int, int]) -> tuple[int | None, list[int]]:
    """Return the unique top target; a tie deliberately resolves to no target."""
    if not votes:
        return None, []
    counts = Counter(votes.values())
    highest = max(counts.values())
    leaders = sorted(target_id for target_id, count in counts.items() if count == highest)
    if len(leaders) != 1:
        return None, leaders
    return leaders[0], leaders


def role_reveal_text(player) -> str:
    if not REVEAL_ROLE_ON_DEATH:
        return ""
    return f" نقش او {public_role_name(player.private_vars.get('role', 'unknown'))} بود."
