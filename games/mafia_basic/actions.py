from engine.definitions import ActionDefinition, ActionInputOption, ActionInputSpec
from games.mafia_basic.operations import (
    ChooseKillTargetOperation,
    ChooseSaveTargetOperation,
    InvestigateTargetOperation,
    JoinPlayerOperation,
    StartMafiaGameOperation,
    VotePlayerOperation,
)
from games.mafia_basic.rules import (
    DOCTOR_CAN_SELF_SAVE,
    DOCTOR_CANNOT_REPEAT_TARGET,
    alive_players,
)


class JoinGameAction(ActionDefinition):
    id = "join_game"
    label = "➕ ورود به بازی"
    operations = [JoinPlayerOperation()]


class StartGameAction(ActionDefinition):
    id = "start_game"
    label = "🚀 شروع بازی"
    operations = [StartMafiaGameOperation()]


class ChooseKillTargetAction(ActionDefinition):
    id = "choose_kill_target"
    label = "🔪 رأی شب مافیا"
    input_specs = [ActionInputSpec(id="target_player", label="هدف پیشنهادی مافیا را انتخاب کن:", kind="player")]
    operations = [ChooseKillTargetOperation()]

    def get_input_options(self, ctx, input_spec):
        return [
            ActionInputOption(value=str(player.user_id), label=player.name)
            for player in alive_players(ctx.state)
            if player.private_vars.get("role") != "mafia"
        ]


class ChooseSaveTargetAction(ActionDefinition):
    id = "choose_save_target"
    label = "🛡 انتخاب محافظت دکتر"
    input_specs = [
        ActionInputSpec(id="target_player", label="یک بازیکن زنده را برای محافظت انتخاب کن:", kind="player")
    ]
    operations = [ChooseSaveTargetOperation()]

    def get_input_options(self, ctx, input_spec):
        previous_target = ctx.state.private_vars.get("last_doctor_save_target")
        options = []
        for player in alive_players(ctx.state):
            if not DOCTOR_CAN_SELF_SAVE and player.user_id == ctx.actor_user_id:
                continue
            if DOCTOR_CANNOT_REPEAT_TARGET and previous_target == player.user_id:
                continue
            options.append(ActionInputOption(value=str(player.user_id), label=player.name))
        return options


class InvestigateTargetAction(ActionDefinition):
    id = "investigate_target"
    label = "🔎 بررسی کارآگاه"
    input_specs = [ActionInputSpec(id="target_player", label="یک بازیکن زنده را بررسی کن:", kind="player")]
    operations = [InvestigateTargetOperation()]

    def get_input_options(self, ctx, input_spec):
        return [
            ActionInputOption(value=str(player.user_id), label=player.name)
            for player in alive_players(ctx.state)
            if player.user_id != ctx.actor_user_id
        ]


class VotePlayerAction(ActionDefinition):
    id = "vote_player"
    label = "🗳 ثبت رأی روز"
    input_specs = [ActionInputSpec(id="target_player", label="به حذف چه کسی رأی می‌دهی؟", kind="player")]
    operations = [VotePlayerOperation()]

    def get_input_options(self, ctx, input_spec):
        return [
            ActionInputOption(value=str(player.user_id), label=player.name)
            for player in alive_players(ctx.state)
            if player.user_id != ctx.actor_user_id
        ]
