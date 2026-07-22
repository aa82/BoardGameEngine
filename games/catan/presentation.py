from __future__ import annotations

from games.catan.constants import DEV_CARD_LABELS, RESOURCE_ICONS, RESOURCE_LABELS
from games.catan.rules import resources, total_points
from engine.presentation import build_base_player_view


def _resource_text(player) -> str:
    hand = resources(player)
    return " | ".join(f"{RESOURCE_ICONS[key]} {RESOURCE_LABELS[key]}: {hand[key]}" for key in RESOURCE_LABELS)


def _dev_cards(state, player) -> list[str]:
    labels = []
    for card_id in player.private_vars.get("development_cards") or []:
        entity = state.entities.get(card_id)
        if entity:
            labels.append(DEV_CARD_LABELS.get(entity.properties.get("development_type"), "کارت"))
    return labels


def _end_game_summary(state) -> dict:
    rows = []
    buildings = state.vars.get("buildings") or {}
    roads = state.vars.get("roads") or {}
    for player in state.players.values():
        settlements = sum(
            1 for item in buildings.values()
            if int(item.get("owner_id", 0)) == player.user_id and item.get("type") == "settlement"
        )
        cities = sum(
            1 for item in buildings.values()
            if int(item.get("owner_id", 0)) == player.user_id and item.get("type") == "city"
        )
        road_count = sum(1 for item in roads.values() if int(item.get("owner_id", 0)) == player.user_id)
        dev_labels = _dev_cards(state, player)
        rows.append({
            "name": player.name,
            "winner": player.user_id in set(state.winner_ids or []),
            "points": total_points(state, player.user_id),
            "settlements": settlements,
            "cities": cities,
            "roads": road_count,
            "knights": int(player.vars.get("played_knights", 0)),
            "longest_road": int(player.vars.get("longest_road_length", 0)),
            "has_longest_road": bool(player.vars.get("has_longest_road")),
            "has_largest_army": bool(player.vars.get("has_largest_army")),
            "development_cards": dev_labels,
        })
    rows.sort(key=lambda item: (-item["points"], item["name"]))
    text_lines = []
    for row in rows:
        titles = []
        if row["has_longest_road"]:
            titles.append("طولانی‌ترین جاده")
        if row["has_largest_army"]:
            titles.append("بزرگ‌ترین ارتش")
        dev_text = "، ".join(row["development_cards"]) or "بدون کارت"
        text_lines.append(
            f"{'🏆 ' if row['winner'] else ''}{row['name']}: {row['points']} امتیاز | "
            f"آبادی {row['settlements']} | شهر {row['cities']} | جاده {row['roads']} | "
            f"شوالیه {row['knights']} | طول مسیر {row['longest_road']} | "
            f"عناوین: {('، '.join(titles) or 'ندارد')} | کارت‌ها: {dev_text}"
        )
    return {
        "type": "notice",
        "tone": "success",
        "title": "🏁 نتیجه نهایی بازی",
        "text": "\n".join(text_lines),
    }


def build_catan_player_view(game, state, viewer_user_id: int, controls, messages, events) -> dict:
    viewer = state.players.get(viewer_user_id)
    current = state.current_player()
    stage = str(state.vars.get("turn_stage") or state.phase_id)
    last_dice = state.vars.get("last_dice") or [0, 0]
    phase_title = "لابی کاتان" if state.phase_id == "lobby" else "پایان بازی" if state.ended else f"نوبت {current.name if current else '-'}"
    subtitle = state.winner_text if state.ended else str(state.vars.get("last_event_text") or "")

    players = []
    for player in state.players.values():
        badges = [
            f"{int(player.vars.get('visible_victory_points', 0))} امتیاز عمومی",
            f"{int(player.vars.get('resource_card_count', 0))} منبع",
            f"{int(player.vars.get('development_card_count', 0))} Development",
            f"Road: {int(player.vars.get('longest_road_length', 0))}",
        ]
        if player.vars.get("has_longest_road"):
            badges.append("🏆 طولانی‌ترین جاده")
        if player.vars.get("has_largest_army"):
            badges.append("⚔️ بزرگ‌ترین ارتش")
        if player.user_id == viewer_user_id:
            badges.append("تو")
        players.append({
            "id": player.user_id,
            "name": player.name,
            "status": "current" if current and current.user_id == player.user_id else "ready",
            "status_label": player.vars.get("color_label", ""),
            "badges": badges,
            "is_viewer": player.user_id == viewer_user_id,
            "is_host": player.user_id == state.host_user_id,
        })

    components = [
        {
            "type": "hero",
            "eyebrow": f"Catan Engine {game.blueprint_package.version} • Seed {state.vars.get('board_seed', 0)}",
            "title": phase_title,
            "subtitle": subtitle,
            "badges": [
                {"label": f"مرحله: {stage}", "tone": "info"},
                {"label": f"تاس: {last_dice[0]} + {last_dice[1]} = {state.vars.get('last_roll_total', 0)}", "tone": "warning"},
                {"label": f"Turn {state.vars.get('turn_number', 0)}", "tone": "neutral"},
            ],
        },
        {"type": "player_grid", "title": "بازیکن‌ها و امتیاز عمومی", "players": players},
    ]
    if state.ended:
        components.append(_end_game_summary(state))
    if viewer:
        dev_labels = _dev_cards(state, viewer)
        private_text = _resource_text(viewer)
        components.extend([
            {"type": "notice", "tone": "success", "title": "🔒 منابع خصوصی تو", "text": private_text},
            {
                "type": "notice",
                "tone": "info",
                "title": "🔒 Development Cardهای تو",
                "text": "، ".join(dev_labels) if dev_labels else "کارت Development نداری.",
            },
            {
                "type": "notice",
                "tone": "neutral",
                "title": "قطعات باقی‌مانده",
                "text": f"جاده {viewer.vars.get('roads_left', 0)} | آبادی {viewer.vars.get('settlements_left', 0)} | شهر {viewer.vars.get('cities_left', 0)} | امتیاز واقعی فعلی: {total_points(state, viewer_user_id)}",
            },
        ])
        required = int(viewer.private_vars.get("discard_required", 0))
        if required:
            components.append({"type": "notice", "tone": "warning", "title": "Discard اجباری", "text": f"باید دقیقاً {required} کارت منبع انتخاب و دور بریزی."})

    trade = state.vars.get("pending_trade")
    if trade:
        creator = state.players.get(int(trade["creator_id"]))
        offered = "، ".join(f"{amount} {RESOURCE_LABELS[r]}" for r, amount in trade["offered"].items() if amount)
        requested = "، ".join(f"{amount} {RESOURCE_LABELS[r]}" for r, amount in trade["requested"].items() if amount)
        accepted_names = [state.players[int(uid)].name for uid in trade.get("accepted_by") or [] if int(uid) in state.players]
        components.append({
            "type": "notice",
            "tone": "action",
            "title": f"پیشنهاد فعال از {creator.name if creator else '-'}",
            "text": f"می‌دهد: {offered} | می‌خواهد: {requested} | پذیرفته‌اند: {', '.join(accepted_names) or 'هیچ‌کس'}",
        })

    return build_base_player_view(
        state=state,
        game_id=game.game_id,
        game_name=game.name,
        viewer_user_id=viewer_user_id,
        phase_title=phase_title,
        phase_subtitle=subtitle,
        theme={"variant": "catan", "background": "ocean", "accent": "amber"},
        controls=controls,
        messages=messages,
        events=events,
        components=components,
        meta={
            "board_seed": state.vars.get("board_seed", 0),
            "turn_stage": stage,
            "current_player_id": state.current_player_id(),
            "state_schema_version": state.vars.get("state_schema_version", 0),
            "game_definition_version": state.vars.get("game_definition_version", ""),
        },
    )
