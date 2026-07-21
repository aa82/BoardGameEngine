from engine.definitions import ActionDefinition
from games.simple_race.operations import JoinPlayerOperation, MarkGameStartedOperation, RollDiceAndMoveOperation


class JoinGameAction(ActionDefinition):
    id = "join_game"
    label = "➕ ورود به بازی"
    operations = [JoinPlayerOperation()]


class StartGameAction(ActionDefinition):
    id = "start_game"
    label = "🚀 شروع بازی"
    operations = [MarkGameStartedOperation()]


class RollDiceAction(ActionDefinition):
    id = "roll_dice"
    label = "🎲 تاس بریز"
    operations = [RollDiceAndMoveOperation()]
