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
        "system_prompt",
        "prompt",
    }
)

KNOWN_EVENT_TYPES = frozenset(
    {
        "run_started",
        "run_resumed",
        "plan_updated",
        "agent_delegated",
        "agent_completed",
        "agent_failed",
        "artifact_written",
        "artifact_validated",
        "context_updated",
        "memory_updated",
        "run_completed",
        "run_failed",
        "project_created",
        "brief_saved",
        "mock_artifacts_ready",
        "test",
        "generation_started",
        "generation_plan_created",
        "scaffold_created",
        "frontend_generation_delegated",
        "generated_file_written",
        "generated_route_registered",
        "generated_component_registered",
        "manifest_created",
        "static_validation_started",
        "static_validation_completed",
        "generation_completed",
        "generation_failed",
        "generation_resumed",
        "regeneration_started",
        "verification_started",
        "pnpm_detected",
        "lockfile_created",
        "dependency_install_started",
        "dependency_install_completed",
        "build_stage_started",
        "build_stage_completed",
        "build_stage_failed",
        "source_review_delegated",
        "source_review_completed",
        "repair_iteration_started",
        "repair_delegated",
        "source_file_repaired",
        "repair_iteration_completed",
        "repair_limit_reached",
        "final_validation_completed",
        "verification_completed",
        "verification_failed",
        "skill_discovered",
        "skill_loaded",
        "skill_execution_started",
        "skill_execution_completed",
        "skill_execution_failed",
        "preview_started",
        "preview_stopped",
        "browser_audit_started",
        "browser_audit_completed",
        "browser_audit_failed",
        "final_quality_review_delegated",
        "final_quality_review_completed",
        "final_delivery_completed",
    }
)


def _sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            lowered = key.lower()
            if lowered in SECRET_KEYS or "api_key" in lowered or "prompt" in lowered:
                cleaned[key] = "***REDACTED***"
            else:
                cleaned[key] = _sanitize(item)
        return cleaned
    if isinstance(value, list):
        return [_sanitize(item) for item in value]
    return value


class EventLogger:
    """Append structured events to ``logs/events.jsonl``."""

    def __init__(
        self,
        workspace: WorkspaceManager,
        project_id: str,
        *,
        run_id: str | None = None,
        thread_id: str | None = None,
    ) -> None:
        self.workspace = workspace
        self.project_id = project_id
        self.run_id = run_id
        self.thread_id = thread_id

    def append(
        self,
        event_type: str,
        *,
        agent_name: str | None = None,
        artifact: str | None = None,
        duration_ms: int | None = None,
        metadata: dict[str, Any] | None = None,
        **payload: Any,
    ) -> None:
        # Backward-compatible: Phase 1 called append(type, **payload).
        extra = dict(payload)
        if metadata is not None:
            extra.update(metadata)

        record: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "ts": datetime.now(UTC).isoformat(),  # Phase 1 compat
            "project_id": self.project_id,
            "run_id": self.run_id,
            "thread_id": self.thread_id,
            "event_type": event_type,
            "type": event_type,  # Phase 1 compat
            "agent_name": agent_name,
            "artifact": artifact,
            "duration_ms": duration_ms,
            "payload": _sanitize(extra),
        }
        path = self.workspace.path_events_log(self.project_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record, ensure_ascii=False) + "\n"
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line)
