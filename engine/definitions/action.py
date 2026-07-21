from typing import Any

from engine.definitions.models import ActionInputOption, ActionInputSpec, ActionResult
from engine.definitions.operation import Operation


class ActionDefinition:
    """Level 4: an action selected by a player or the game."""

    id: str = ""
    label: str = ""
    operations: list[Operation] = []
    input_specs: list[ActionInputSpec] = []

    def apply_input_defaults(self, payload: dict[str, Any]) -> dict[str, Any]:
        normalized = dict(payload)
        for spec in self.input_specs:
            if spec.id not in normalized and spec.default is not None:
                normalized[spec.id] = spec.default
        return normalized

    def get_missing_input(self, payload: dict[str, Any]) -> ActionInputSpec | None:
        for spec in self.input_specs:
            if spec.required and spec.id not in payload:
                return spec
        return None

    def get_input_options(self, ctx, input_spec: ActionInputSpec) -> list[ActionInputOption]:
        return []

    def validate_payload(self, ctx, payload: dict[str, Any]) -> str | None:
        """Validate inputs against the same options exposed to adapters.

        This prevents a client from bypassing the UI and submitting a dead,
        hidden, or otherwise illegal target directly to the runtime.
        """
        for spec in self.input_specs:
            if spec.id not in payload or payload[spec.id] in (None, ""):
                if spec.required:
                    return f"ورودی «{spec.label}» الزامی است."
                continue
            options = self.get_input_options(ctx, spec)
            if options:
                allowed_values = {str(option.value) for option in options}
                if str(payload[spec.id]) not in allowed_values:
                    return f"انتخاب انجام‌شده برای «{spec.label}» معتبر نیست."
        return None

    def execute(self, ctx, payload: dict[str, Any]) -> ActionResult:
        ctx.trace("action", f"{self.__class__.__name__}.execute.start", {"action_id": self.id, "payload": payload})
        result = ActionResult()
        for operation in self.operations:
            ctx.trace("operation", f"{operation.__class__.__name__}.execute.start", {"operation_name": operation.name})
            operation.execute(ctx, payload, result)
            ctx.trace(
                "operation",
                f"{operation.__class__.__name__}.execute.end",
                {"operation_name": operation.name, "result_data": dict(result.data)},
            )
        ctx.trace("action", f"{self.__class__.__name__}.execute.end", {"action_id": self.id, "result_data": dict(result.data)})
        return result
