"""JSONL event logging without secrets."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from ai_frontend_builder.filesystem.workspace import WorkspaceManager

SECRET_KEYS = frozenset(
    {
        "openai_api_key",
        "api_key",
        "apikey",
        "authorization",
        "password",
        "token",
        "secret",
    }
)


def _sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            if key.lower() in SECRET_KEYS or "api_key" in key.lower():
                cleaned[key] = "***REDACTED***"
            else:
                cleaned[key] = _sanitize(item)
        return cleaned
    if isinstance(value, list):
        return [_sanitize(item) for item in value]
    return value


class EventLogger:
    """Append structured events to ``logs/events.jsonl``."""

    def __init__(self, workspace: WorkspaceManager, project_id: str) -> None:
        self.workspace = workspace
        self.project_id = project_id

    def append(self, event_type: str, **payload: Any) -> None:
        record = {
            "ts": datetime.now(UTC).isoformat(),
            "project_id": self.project_id,
            "type": event_type,
            "payload": _sanitize(payload),
        }
        path = self.workspace.path_events_log(self.project_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record, ensure_ascii=False) + "\n"
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line)
