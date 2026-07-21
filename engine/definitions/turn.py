from engine.definitions.action import ActionDefinition
from engine.definitions.models import ActionResult


class TurnDefinition:
    """Level 3: an action window that controls who may act."""

    id: str = ""
    name: str = ""

    def action_ids_for(self, ctx, user_id: int) -> list[str]:
        return []

    def action_ids_for_buttons(self, ctx) -> list[str]:
        return []

    def after_action(self, ctx, action: ActionDefinition, result: ActionResult) -> None:
        pass
