from __future__ import annotations

from time import time

from engine.presentation import build_base_player_view


def build_set_player_view(game, state, viewer_user_id: int, controls, messages, events) -> dict:
    viewer = state.players.get(viewer_user_id)
    deck = state.entities.get("main_deck")
    table_count = len(state.vars.get("table_card_ids") or [])
    deck_count = len(deck.properties.get("card_ids") or []) if deck else 0
    claimant_raw = state.vars.get("active_claim_user_id")
    claimant_id = int(claimant_raw) if claimant_raw not in (None, "", 0, "0") else None
    claimant_name = str(state.vars.get("active_claim_name") or "")
    remaining = max(0.0, float(state.vars.get("claim_deadline") or 0.0) - time()) if claimant_id else 0.0
    votes = [int(item) for item in state.vars.get("deal_three_votes") or []]

    if state.phase_id == "lobby":
        title = "لابی SET"
        subtitle = "بازیکن‌ها وارد می‌شوند؛ سپس میزبان بازی را شروع می‌کند."
        tone = "info"
    elif state.ended:
        title = "SET تمام شد"
        subtitle = state.winner_text
        tone = "success" if viewer_user_id in state.winner_ids else "neutral"
    elif claimant_id == viewer_user_id:
        title = "تو SET گفتی!"
        subtitle = f"حدود {remaining:.1f} ثانیه فرصت داری سه کارت را انتخاب و ثبت کنی."
        tone = "action"
    elif claimant_id is not None:
        title = f"{claimant_name} گفت SET!"
        subtitle = f"حدود {remaining:.1f} ثانیه فرصت دارد سه کارت را ثبت کند."
        tone = "warning"
    else:
        title = "SET"
        subtitle = state.vars.get("last_event_text") or "اگر SET دیدی، اول دکمه SET! را بزن."
        tone = "action" if viewer else "info"

    ranking = sorted(state.players.values(), key=lambda player: (-int(player.vars.get("score", 0)), player.name.lower()))
    players = []
    for player in ranking:
        score = max(0, int(player.vars.get("score", 0)))
        players.append({
            "id": player.user_id,
            "name": player.name,
            "status": "current" if player.user_id == claimant_id else "ready",
            "status_label": "در حال انتخاب SET" if player.user_id == claimant_id else f"{score} امتیاز",
            "badges": [
                *(["تو"] if player.user_id == viewer_user_id else []),
                *(["میزبان"] if player.user_id == state.host_user_id else []),
                *(["SET گفت"] if player.user_id == claimant_id else []),
                *(["رأی ۳ کارت"] if player.user_id in votes else []),
                f"{score} امتیاز",
            ],
            "is_host": player.user_id == state.host_user_id,
            "is_viewer": player.user_id == viewer_user_id,
            "vars": {"score": score},
        })

    components = [
        {
            "type": "hero",
            "eyebrow": "Engine-native interactions • unanimous deal vote",
            "title": title,
            "subtitle": subtitle,
            "badges": [
                {"label": f"{table_count} کارت روی میز", "tone": "neutral"},
                {"label": f"{deck_count} کارت در Deck", "tone": "info"},
                {"label": f"رأی کارت بیشتر: {len(votes)}/{len(state.players)}", "tone": "success"},
                {"label": "اشتباه یا Timeout: امتیاز کم می‌شود، نه کمتر از صفر", "tone": "warning"},
            ],
        },
        {"type": "notice", "tone": tone, "title": title, "text": subtitle},
        {"type": "player_grid", "title": "امتیاز و رأی بازیکن‌ها", "players": players},
        {
            "type": "notice",
            "tone": "neutral",
            "title": "قانون بازی",
            "text": "اولین بازیکنی که SET! بزند ۵ ثانیه فرصت انتخاب دارد. انتخاب درست +۱؛ انتخاب غلط یا Timeout −۱. برای افزودن ۳ کارت، همه بازیکنان باید جداگانه موافقت کنند.",
        },
    ]

    return build_base_player_view(
        state=state,
        game_id=game.game_id,
        game_name=game.name,
        viewer_user_id=viewer_user_id,
        phase_title=title,
        phase_subtitle=subtitle,
        theme={"variant": "set", "background": "felt", "accent": "emerald"},
        controls=controls,
        messages=messages,
        events=events,
        components=components,
        meta={
            "table_count": table_count,
            "deck_count": deck_count,
            "active_claim_user_id": claimant_id,
            "claim_deadline": float(state.vars.get("claim_deadline") or 0.0),
            "deal_three_votes": votes,
            "last_event_text": state.vars.get("last_event_text", ""),
        },
    )
