from __future__ import annotations

from engine.graph import GraphTransition, make_graph_definition


def resolve_roll_flow(ctx, action, result) -> None:
    target_position = ctx.state.vars["target_position"]
    if ctx.player.vars["position"] >= target_position:
        ctx.player.vars["position"] = target_position
        ctx.end_game(
            winner_ids=[ctx.player.user_id],
            winner_text=f"🏆 {ctx.player.name} برنده شد!",
        )
        return
    ctx.next_turn()


def build_simple_race_graph(game_def):
    return make_graph_definition(
        game_def=game_def,
        title="Simple Race Hybrid Game Graph",
        version="1.0",
        phase_turns={"lobby": "lobby_turn", "race": "race_turn", "ended": None},
        turn_actions={
            "lobby_turn": ["join_game", "start_game"],
            "race_turn": ["roll_dice"],
        },
        transitions=[
            GraphTransition(
                id="start_race",
                from_phase_id="lobby",
                from_turn_id="lobby_turn",
                action_id="start_game",
                target_phase_id="race",
                label="شروع مسابقه",
            ),
            GraphTransition(
                id="resolve_race_roll",
                from_phase_id="race",
                from_turn_id="race_turn",
                action_id="roll_dice",
                handler_id="resolve_roll_flow",
                label="بررسی برد یا رفتن به نوبت بعد",
            ),
        ],
        handlers={"resolve_roll_flow": resolve_roll_flow},
        notes="جریان بازی در گراف است و تولید عدد تاس/حرکت مهره در Operation باقی می‌ماند.",
    )
