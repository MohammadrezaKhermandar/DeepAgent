"""Artifact path → Pydantic contract mapping and validation helpers."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import TypeAdapter

from ai_frontend_builder.contracts.models import (
    BrandingSpec,
    ComponentManifest,
    DesignTokenSpec,
    FrontendReadinessReport,
    MotionSpec,
    PageSpec,
    ProjectMemory,
    RequirementsSpec,
    ReviewReport,
    TodoPlan,
)
from ai_frontend_builder.errors import InvalidArtifactError, MissingArtifactError

# Relative path → validator that returns JSON-serializable data (or raises).
ArtifactValidator = Callable[[Any], Any]

_pages_adapter = TypeAdapter(list[PageSpec])
_tokens_adapter = TypeAdapter(list[DesignTokenSpec])
_motion_adapter = TypeAdapter(list[MotionSpec])


def _validate_model(model_type: type, data: Any) -> Any:
    return model_type.model_validate(data).model_dump(mode="json")


def _validate_pages(data: Any) -> Any:
    return _pages_adapter.validate_python(data)


def _validate_tokens(data: Any) -> Any:
    return _tokens_adapter.validate_python(data)


def _validate_motion(data: Any) -> Any:
    return _motion_adapter.validate_python(data)


ARTIFACT_CONTRACTS: dict[str, ArtifactValidator] = {
    "specs/requirements.json": lambda d: _validate_model(RequirementsSpec, d),
    "specs/pages.json": _validate_pages,
    "specs/design-tokens.json": _validate_tokens,
    "specs/branding.json": lambda d: _validate_model(BrandingSpec, d),
    "specs/components.json": lambda d: _validate_model(ComponentManifest, d),
    "specs/motion.json": _validate_motion,
    "reports/frontend-readiness.json": lambda d: _validate_model(FrontendReadinessReport, d),
    "reports/review-report.json": lambda d: _validate_model(ReviewReport, d),
    "plan/plan.json": lambda d: _validate_model(TodoPlan, d),
    "memory/project-memory.json": lambda d: _validate_model(ProjectMemory, d),
}

# Agent → primary output artifact(s) for registry / docs.
AGENT_OUTPUT_ARTIFACTS: dict[str, tuple[str, ...]] = {
    "product-analysis": ("specs/requirements.json", "specs/pages.json"),
    "design-system": ("specs/design-tokens.json",),
    "color-branding": ("specs/branding.json",),
    "ui-components": ("specs/components.json",),
    "animation": ("specs/motion.json",),
    "frontend-developer": ("reports/frontend-readiness.json",),
    "code-review": ("reports/review-report.json",),
}


def normalize_artifact_path(relative: str) -> str:
    path = relative.replace("\\", "/").strip()
    while path.startswith("./"):
        path = path[2:]
    return path.lstrip("/")


def get_validator(relative: str) -> ArtifactValidator | None:
    return ARTIFACT_CONTRACTS.get(normalize_artifact_path(relative))


def validate_artifact_payload(relative: str, data: Any) -> Any:
    """Validate payload for a known JSON artifact; return normalized JSON data."""
    path = normalize_artifact_path(relative)
    validator = ARTIFACT_CONTRACTS.get(path)
    if validator is None:
        raise InvalidArtifactError(
            f"No Pydantic contract registered for artifact '{path}'. "
            f"Known: {sorted(ARTIFACT_CONTRACTS)}"
        )
    try:
        validated = validator(data)
    except Exception as exc:  # noqa: BLE001 — surface as typed artifact error
        raise InvalidArtifactError(f"Invalid artifact '{path}': {exc}") from exc
    if hasattr(validated, "model_dump"):
        return validated.model_dump(mode="json")
    if isinstance(validated, list) and validated and hasattr(validated[0], "model_dump"):
        return [item.model_dump(mode="json") for item in validated]
    return validated


def require_valid_artifact_file(
    *,
    exists: bool,
    relative: str,
    reader: Callable[[], Any],
) -> Any:
    """Load and validate an on-disk artifact; raise typed errors on failure."""
    path = normalize_artifact_path(relative)
    if not exists:
        raise MissingArtifactError(f"Missing required artifact: {path}")
    try:
        raw = reader()
    except Exception as exc:  # noqa: BLE001
        raise InvalidArtifactError(f"Could not read artifact '{path}': {exc}") from exc
    return validate_artifact_payload(path, raw)
