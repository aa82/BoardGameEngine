from __future__ import annotations

from collections import defaultdict
from threading import Condition, RLock
from time import monotonic
from typing import Any


class RealtimeEventBus:
    """In-process revision bus used to wake WebSocket clients after state changes."""

    def __init__(self) -> None:
        self._condition = Condition(RLock())
        self._revisions: dict[int, int] = defaultdict(int)
        self._last_events: dict[int, dict[str, Any]] = {}

    def revision(self, chat_id: int) -> int:
        with self._condition:
            return self._revisions[int(chat_id)]

    def publish(self, chat_id: int, event_type: str = "state_changed", data: dict[str, Any] | None = None) -> int:
        chat_id = int(chat_id)
        with self._condition:
            self._revisions[chat_id] += 1
            revision = self._revisions[chat_id]
            self._last_events[chat_id] = {
                "type": event_type,
                "chat_id": chat_id,
                "revision": revision,
                "data": data or {},
            }
            self._condition.notify_all()
            return revision

    def wait(self, chat_id: int, after_revision: int, timeout: float = 25.0) -> dict[str, Any]:
        chat_id = int(chat_id)
        deadline = monotonic() + timeout
        with self._condition:
            while self._revisions[chat_id] <= after_revision:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    return {"type": "heartbeat", "chat_id": chat_id, "revision": self._revisions[chat_id]}
                self._condition.wait(remaining)
            return dict(self._last_events.get(chat_id) or {
                "type": "state_changed",
                "chat_id": chat_id,
                "revision": self._revisions[chat_id],
            })
