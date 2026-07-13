"""Event logger sanitization tests."""

from __future__ import annotations

import json
from pathlib import Path

from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.tools.event_logger import EventLogger


def test_event_logger_redacts_secrets(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    pid = wm.create_project(project_id="log-demo")
    logger = EventLogger(wm, pid)
    logger.append("test", openai_api_key="sk-secret", nested={"api_key": "x", "ok": 1})
    lines = wm.path_events_log(pid).read_text(encoding="utf-8").strip().splitlines()
    record = json.loads(lines[-1])
    assert record["payload"]["openai_api_key"] == "***REDACTED***"
    assert record["payload"]["nested"]["api_key"] == "***REDACTED***"
    assert record["payload"]["nested"]["ok"] == 1
