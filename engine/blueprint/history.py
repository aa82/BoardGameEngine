from __future__ import annotations

from pathlib import Path
from time import time
from typing import Any
import json


class BlueprintHistoryStore:
    def __init__(self, source_dir: str | Path):
        self.source_dir = Path(source_dir).resolve()
        self.history_dir = self.source_dir / ".history"
        self.history_dir.mkdir(parents=True, exist_ok=True)

    def snapshot(self, kind: str, item_id: str, data: dict[str, Any], message: str = "") -> dict[str, Any]:
        timestamp = int(time() * 1000)
        safe_kind = "".join(ch for ch in kind if ch.isalnum() or ch in "_-")
        safe_id = "".join(ch for ch in item_id if ch.isalnum() or ch in "_-")
        record = {
            "timestamp": timestamp,
            "kind": safe_kind,
            "item_id": safe_id,
            "message": message or "Saved from Blueprint Studio",
            "data": data,
        }
        path = self.history_dir / f"{timestamp}_{safe_kind}_{safe_id}.json"
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        self._trim(safe_kind, safe_id)
        return {key: value for key, value in record.items() if key != "data"} | {"file": path.name}

    def list(self, kind: str | None = None, item_id: str | None = None) -> list[dict[str, Any]]:
        result = []
        for path in sorted(self.history_dir.glob("*.json"), reverse=True):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if kind and record.get("kind") != kind:
                continue
            if item_id and record.get("item_id") != item_id:
                continue
            result.append({key: value for key, value in record.items() if key != "data"} | {"file": path.name})
        return result

    def read(self, filename: str) -> dict[str, Any]:
        path = (self.history_dir / Path(filename).name).resolve()
        if path.parent != self.history_dir:
            raise ValueError("invalid history file")
        return json.loads(path.read_text(encoding="utf-8"))

    def _trim(self, kind: str, item_id: str, keep: int = 50) -> None:
        matches = sorted(self.history_dir.glob(f"*_{kind}_{item_id}.json"), reverse=True)
        for path in matches[keep:]:
            path.unlink(missing_ok=True)
