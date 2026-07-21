from engine.definitions.action import ActionDefinition
from engine.definitions.models import ActionResult


class PhaseDefinition:
    """Level 2: a major stage of the game."""

    id: str = ""
    name: str = ""

    def on_enter(self, ctx) -> None:
        pass

    def after_action(self, ctx, action: ActionDefinition, result: ActionResult) -> None:
        pass
