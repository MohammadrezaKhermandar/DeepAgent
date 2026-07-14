"""Coordinator Agent package — real ``create_deep_agent`` wiring (Phase 2)."""

from ai_frontend_builder.coordinator.prompts import COORDINATOR_SYSTEM_PROMPT
from ai_frontend_builder.coordinator.service import (
    CoordinatorService,
    RunResult,
    StatusSnapshot,
    abbreviate_id,
)

__all__ = [
    "COORDINATOR_SYSTEM_PROMPT",
    "CoordinatorService",
    "RunResult",
    "StatusSnapshot",
    "abbreviate_id",
]
