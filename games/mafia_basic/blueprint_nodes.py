from __future__ import annotations

from engine.blueprint.models import PinSpec
from engine.blueprint.registry import NodeExecutionResult, NodeRegistry, NodeTypeDefinition
from engine.definitions import ActionResult
from games.mafia_basic.operations import (
    ChooseKillTargetOperation,
    ChooseSaveTargetOperation,
    InvestigateTargetOperation,
    StartMafiaGameOperation,
    VotePlayerOperation,
)
from games.mafia_basic.rules import (
    alive_mafia,
    alive_player_ids,
    alive_players,
    alive_town,
    all_players_with_role,
    players_with_role,
    resolve_plurality,
    role_reveal_text,
)


def _exec(pin_id: str, label: str, direction: str) -> PinSpec:
    return PinSpec(pin_id, label, direction, data_type="exec", kind="exec")


def _data(pin_id: str, label: str, direction: str, data_type: str = "any", *, required=False, default=None) -> PinSpec:
    return PinSpec(pin_id, label, direction, data_type=data_type, kind="data", required=required, default=default)


def register_mafia_nodes(registry: NodeRegistry) -> None:
    source = "games/mafia_basic/blueprint_nodes.py"
    registry.register(NodeTypeDefinition(
        type_id="mafia.start_game", label="Deal Roles + Start Mafia", category="Mafia",
        input_pins=[_exec("exec", "Exec", "input")], output_pins=[_exec("then", "Then", "output")],
        executor=_start_game, source=source,
    ))
    registry.register(NodeTypeDefinition(
        type_id="mafia.begin_night", label="Prepare Night", category="Mafia",
        input_pins=[_exec("exec", "Exec", "input")], output_pins=[_exec("then", "Then", "output")],
        executor=_begin_night, source=source,
    ))
    registry.register(NodeTypeDefinition(
        type_id="mafia.begin_day", label="Prepare Day Vote", category="Mafia",
        input_pins=[_exec("exec", "Exec", "input")], output_pins=[_exec("then", "Then", "output")],
        executor=_begin_day, source=source,
    ))
    registry.register(NodeTypeDefinition(
        type_id="mafia.record_kill_vote", label="Record Mafia Vote", category="Mafia",
        input_pins=[_exec("exec", "Exec", "input"), _data("target_player", "Target", "input", "player_id", required=True)],
        output_pins=[
            _exec("then", "Then", "output"), _data("all_done", "All Mafia Done", "output", "bool"),
            _data("has_doctor", "Has Doctor", "output", "bool"), _data("has_detective", "Has Detective", "output", "bool"),
        ], executor=_record_kill, source=source,
    ))
    registry.register(NodeTypeDefinition(
        type_id="mafia.record_save", label="Record Doctor Save", category="Mafia",
        input_pins=[_exec("exec", "Exec", "input"), _data("target_player", "Target", "input", "player_id", required=True)],
        output_pins=[_exec("then", "Then", "output"), _data("has_detective", "Has Detective", "output", "bool")],
        executor=_record_save, source=source,
    ))
    registry.register(NodeTypeDefinition(
        type_id="mafia.record_investigation", label="Record Investigation", category="Mafia",
        input_pins=[_exec("exec", "Exec", "input"), _data("target_player", "Target", "input", "player_id", required=True)],
        output_pins=[_exec("then", "Then", "output")], executor=_record_investigation, source=source,
    ))
    registry.register(NodeTypeDefinition(
        type_id="mafia.resolve_night", label="Resolve Night", category="Mafia",
        input_pins=[_exec("exec", "Exec", "input")],
        output_pins=[_exec("then", "Then", "output"), _data("ended", "Game Ended", "output", "bool")],
        executor=_resolve_night, source=source,
    ))
    registry.register(NodeTypeDefinition(
        type_id="mafia.record_day_vote", label="Record Day Vote", category="Mafia",
        input_pins=[_exec("exec", "Exec", "input"), _data("target_player", "Target", "input", "player_id", required=True)],
        output_pins=[_exec("then", "Then", "output"), _data("all_done", "All Voters Done", "output", "bool")],
        executor=_record_vote, source=source,
    ))
    registry.register(NodeTypeDefinition(
        type_id="mafia.resolve_vote", label="Resolve Public Vote", category="Mafia",
        input_pins=[_exec("exec", "Exec", "input")],
        output_pins=[_exec("then", "Then", "output"), _data("ended", "Game Ended", "output", "bool")],
        executor=_resolve_vote, source=source,
    ))


def _run_operation(operation, ctx, payload):
    result = ActionResult()
    operation.execute(ctx, payload, result)
    return result


def _check_win(ctx) -> bool:
    if ctx.state.ended or not ctx.state.started:
        return bool(ctx.state.ended)
    mafia_count = len(alive_mafia(ctx.state))
    town_count = len(alive_town(ctx.state))
    if mafia_count == 0:
        winner_ids = [p.user_id for p in ctx.state.players.values() if p.private_vars.get("role") != "mafia"]
        ctx.end_game(winner_ids, "🏆 شهروندها برنده شدند؛ همه اعضای مافیا حذف شدند.")
    elif mafia_count >= town_count:
        winner_ids = [p.user_id for p in all_players_with_role(ctx.state, "mafia")]
        ctx.end_game(winner_ids, "🏆 مافیا برنده شد؛ تعداد مافیا با شهروندهای زنده برابر شد.")
    return bool(ctx.state.ended)


def _start_game(ctx, node, inputs):
    _run_operation(StartMafiaGameOperation(), ctx, {})
    return NodeExecutionResult(exec_output="then")


def _begin_night(ctx, node, inputs):
    ctx.state.vars["night"] = int(ctx.state.vars.get("night") or 0) + 1
    ctx.state.private_vars["mafia_targets"] = {}
    ctx.state.private_vars.pop("doctor_save_target", None)
    ctx.state.private_vars.pop("detective_done", None)
    ctx.log("night_started", {"night": ctx.state.vars["night"]})
    ctx.send_public(f"🌙 شب {ctx.state.vars['night']} شروع شد. بازیکن‌های دارای نقش شبانه تصمیم می‌گیرند.")
    return NodeExecutionResult(exec_output="then")


def _begin_day(ctx, node, inputs):
    ctx.state.vars["day"] = int(ctx.state.vars.get("day") or 0) + 1
    ctx.state.vars["votes"] = {}
    for player in ctx.state.players.values():
        player.vars["voted"] = False
    ctx.log("day_started", {"day": ctx.state.vars["day"]})
    ctx.send_public(f"☀️ روز {ctx.state.vars['day']} شروع شد. بازیکن‌های زنده باید رأی خود را ثبت کنند.")
    return NodeExecutionResult(exec_output="then")


def _record_kill(ctx, node, inputs):
    target = int(inputs["target_player"])
    _run_operation(ChooseKillTargetOperation(), ctx, {"target_player": target})
    mafia_ids = [p.user_id for p in alive_mafia(ctx.state)]
    submitted = ctx.state.private_vars.get("mafia_targets", {})
    return NodeExecutionResult(outputs={
        "all_done": bool(mafia_ids) and all(uid in submitted for uid in mafia_ids),
        "has_doctor": bool(players_with_role(ctx.state, "doctor")),
        "has_detective": bool(players_with_role(ctx.state, "detective")),
    }, exec_output="then")


def _record_save(ctx, node, inputs):
    target = int(inputs["target_player"])
    _run_operation(ChooseSaveTargetOperation(), ctx, {"target_player": target})
    return NodeExecutionResult(outputs={"has_detective": bool(players_with_role(ctx.state, "detective"))}, exec_output="then")


def _record_investigation(ctx, node, inputs):
    target = int(inputs["target_player"])
    _run_operation(InvestigateTargetOperation(), ctx, {"target_player": target})
    ctx.state.private_vars["detective_done"] = True
    return NodeExecutionResult(exec_output="then")


def _resolve_night(ctx, node, inputs):
    mafia_votes = ctx.state.private_vars.get("mafia_targets", {})
    target_id, tied_targets = resolve_plurality(mafia_votes)
    save_target = ctx.state.private_vars.get("doctor_save_target")
    if save_target is not None:
        ctx.state.private_vars["last_doctor_save_target"] = save_target
    if target_id is None:
        if tied_targets:
            ctx.send_public("🌙 رأی اعضای مافیا مساوی شد؛ کسی در شب کشته نشد.")
            ctx.log("night_resolved", {"killed": None, "saved": save_target, "mafia_tie": tied_targets})
        else:
            ctx.send_public("🌙 مافیا هدف معتبری ثبت نکرد؛ کسی کشته نشد.")
            ctx.log("night_resolved", {"killed": None, "saved": save_target})
    elif target_id == save_target:
        ctx.send_public("🌙 شب تمام شد؛ حمله مافیا ناموفق بود و کسی کشته نشد.")
        ctx.log("night_resolved", {"killed": None, "saved": target_id, "attacked": target_id})
        ctx.send_private(target_id, "🛡 دکتر امشب تو را از حمله مافیا نجات داد.")
    else:
        target = ctx.state.players[target_id]
        target.vars["alive"] = False
        reveal = role_reveal_text(target)
        ctx.send_public(f"🌙 {target.name} در شب کشته شد.{reveal}")
        ctx.log("night_resolved", {"killed": target_id, "saved": save_target, "role": target.private_vars.get("role")})
    return NodeExecutionResult(outputs={"ended": _check_win(ctx)}, exec_output="then")


def _record_vote(ctx, node, inputs):
    target = int(inputs["target_player"])
    _run_operation(VotePlayerOperation(), ctx, {"target_player": target})
    voters = alive_player_ids(ctx.state)
    votes = ctx.state.vars.get("votes", {})
    return NodeExecutionResult(outputs={"all_done": bool(voters) and all(uid in votes for uid in voters)}, exec_output="then")


def _resolve_vote(ctx, node, inputs):
    target_id, tied_targets = resolve_plurality(ctx.state.vars.get("votes", {}))
    if target_id is None:
        if tied_targets:
            ctx.send_public("🗳 رأی‌گیری مساوی شد؛ کسی حذف نشد.")
            ctx.log("vote_resolved", {"eliminated": None, "tie": tied_targets})
        else:
            ctx.send_public("🗳 رأی معتبری ثبت نشد؛ کسی حذف نشد.")
            ctx.log("vote_resolved", {"eliminated": None})
    else:
        player = ctx.state.players[target_id]
        player.vars["alive"] = False
        reveal = role_reveal_text(player)
        ctx.send_public(f"🗳 {player.name} با رأی شهر حذف شد.{reveal}")
        ctx.log("vote_resolved", {"eliminated": target_id, "role": player.private_vars.get("role")})
    return NodeExecutionResult(outputs={"ended": _check_win(ctx)}, exec_output="then")
