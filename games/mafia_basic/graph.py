from __future__ import annotations

from engine.graph import GraphTransition, make_graph_definition
from games.mafia_basic.rules import alive_mafia, alive_player_ids, players_with_role


def after_mafia_vote(ctx, action, result) -> None:
    mafia_ids = [player.user_id for player in alive_mafia(ctx.state)]
    submitted = ctx.state.private_vars.get("mafia_targets", {})
    if not mafia_ids or not all(user_id in submitted for user_id in mafia_ids):
        return
    if players_with_role(ctx.state, "doctor"):
        ctx.set_phase("night_doctor")
    elif players_with_role(ctx.state, "detective"):
        ctx.set_phase("night_detective")
    else:
        ctx.game_def.resolve_night(ctx)


def after_doctor_choice(ctx, action, result) -> None:
    if players_with_role(ctx.state, "detective"):
        ctx.set_phase("night_detective")
    else:
        ctx.game_def.resolve_night(ctx)


def after_detective_choice(ctx, action, result) -> None:
    ctx.state.private_vars["detective_done"] = True
    ctx.game_def.resolve_night(ctx)


def after_public_vote(ctx, action, result) -> None:
    voters = alive_player_ids(ctx.state)
    votes = ctx.state.vars.get("votes", {})
    if voters and all(voter_id in votes for voter_id in voters):
        ctx.game_def.resolve_vote(ctx)


def build_mafia_graph(game_def):
    return make_graph_definition(
        game_def=game_def,
        title="Mafia Basic Hybrid Game Graph",
        version="1.0",
        phase_turns={
            "lobby": "lobby_turn",
            "night_mafia": "mafia_kill_turn",
            "night_doctor": "doctor_turn",
            "night_detective": "detective_turn",
            "day_vote": "vote_turn",
            "ended": None,
        },
        turn_actions={
            "lobby_turn": ["join_game", "start_game"],
            "mafia_kill_turn": ["choose_kill_target"],
            "doctor_turn": ["choose_save_target"],
            "detective_turn": ["investigate_target"],
            "vote_turn": ["vote_player"],
        },
        transitions=[
            GraphTransition(
                id="start_mafia_night",
                from_phase_id="lobby",
                from_turn_id="lobby_turn",
                action_id="start_game",
                target_phase_id="night_mafia",
                label="پخش نقش‌ها → شب مافیا",
            ),
            GraphTransition(
                id="collect_mafia_votes",
                from_phase_id="night_mafia",
                from_turn_id="mafia_kill_turn",
                action_id="choose_kill_target",
                handler_id="after_mafia_vote",
                label="انتظار برای همه مافیاها؛ سپس دکتر/کارآگاه/حل شب",
            ),
            GraphTransition(
                id="doctor_to_detective_or_resolve",
                from_phase_id="night_doctor",
                from_turn_id="doctor_turn",
                action_id="choose_save_target",
                handler_id="after_doctor_choice",
                label="کارآگاه یا حل شب",
            ),
            GraphTransition(
                id="detective_resolves_night",
                from_phase_id="night_detective",
                from_turn_id="detective_turn",
                action_id="investigate_target",
                handler_id="after_detective_choice",
                label="ثبت نتیجه کارآگاه و حل شب",
            ),
            GraphTransition(
                id="collect_day_votes",
                from_phase_id="day_vote",
                from_turn_id="vote_turn",
                action_id="vote_player",
                handler_id="after_public_vote",
                label="انتظار برای همه رأی‌ها و حل روز",
            ),
        ],
        handlers={
            "after_mafia_vote": after_mafia_vote,
            "after_doctor_choice": after_doctor_choice,
            "after_detective_choice": after_detective_choice,
            "after_public_vote": after_public_vote,
        },
        notes=(
            "ترتیب فازها و انتقال‌ها در گراف است. قوانین نقش‌ها، محاسبه رأی مساوی، "
            "حل شب و تشخیص برنده همچنان در Python باقی مانده‌اند."
        ),
    )
