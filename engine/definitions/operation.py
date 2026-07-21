from engine.definitions.models import ActionResult


class Operation:
    """Level 5: a small effect that changes game state."""

    name: str = "operation"

    def execute(self, ctx, payload: dict, result: ActionResult) -> None:
        raise NotImplementedError
