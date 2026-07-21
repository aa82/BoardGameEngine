from dataclasses import dataclass, field
from typing import Any


@dataclass
class ActionInputOption:
    value: str
    label: str


@dataclass
class ActionInputSpec:
    id: str
    label: str
    kind: str = "text"
    data_type: str = "string"
    required: bool = True
    default: Any = None


@dataclass
class InputRequest:
    action_id: str
    input_id: str
    prompt: str
    options: list[ActionInputOption]


@dataclass
class ActionView:
    id: str
    label: str
    needs_input: bool = False




@dataclass
class ActionInputView:
    id: str
    label: str
    kind: str = "text"
    data_type: str = "string"
    required: bool = True
    default: Any = None
    options: list[ActionInputOption] = field(default_factory=list)


@dataclass
class ActionControlView:
    id: str
    label: str
    allowed: bool
    needs_input: bool = False
    inputs: list[ActionInputView] = field(default_factory=list)
    unavailable_reason: str = ""


@dataclass
class ActionResult:
    data: dict[str, Any] = field(default_factory=dict)
