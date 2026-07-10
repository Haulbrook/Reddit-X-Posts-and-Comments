"""Tracks which posts have already been surfaced so re-runs only show new opportunities."""

import json
from datetime import datetime, timezone
from pathlib import Path


class SeenState:
    def __init__(self, path: str):
        self.path = Path(path)
        self._seen = {}
        if self.path.exists():
            try:
                self._seen = json.loads(self.path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                self._seen = {}

    def is_seen(self, op_id: str) -> bool:
        return op_id in self._seen

    def mark(self, op_id: str) -> None:
        self._seen[op_id] = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._seen, indent=1), encoding="utf-8")
