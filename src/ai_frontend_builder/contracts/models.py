"""Pydantic v2 structured contracts for AI Frontend Builder."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ai_frontend_builder.contracts.enums import (
    BuildCheckStatus,
    Direction,
    LanguageCode,
    ProjectStatus,
    ReviewSeverity,
    TodoStatus,
    WorkflowPhase,
)


def utc_now() -> datetime:
    return datetime.now(UTC)


class StrictModel(BaseModel):
    """Base model that rejects unknown fields."""

    model_config = ConfigDict(extra="forbid", use_enum_values=True, validate_assignment=True)


class ProjectRequest(StrictModel):
    brief: str = Field(min_length=1)
    project_name: str | None = None
    language: LanguageCode = LanguageCode.FA
    direction: Direction = Direction.RTL
    model: str | None = None
    mock_model: bool = False
    output_dir: str | None = None
    thread_id: str | None = None


class ProjectMetadata(StrictModel):
    project_id: str
    project_name: str
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    status: ProjectStatus = ProjectStatus.CREATED
    current_phase: WorkflowPhase = WorkflowPhase.INIT
    language: LanguageCode = LanguageCode.FA
    direction: Direction = Direction.RTL
    model: str | None = None
    mock_model: bool = False
    thread_id: str | None = None
    repair_iteration: int = Field(default=0, ge=0, le=2)
    workspace_path: str


class TodoItem(StrictModel):
    id: str
    title: str
    description: str = ""
    status: TodoStatus = TodoStatus.PENDING
    phase: WorkflowPhase
    agent: str | None = None
    artifact_path: str | None = None
    error: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None


class TodoPlan(StrictModel):
    project_id: str
    version: int = 1
    current_phase: WorkflowPhase = WorkflowPhase.INIT
    items: list[TodoItem] = Field(default_factory=list)
    updated_at: datetime = Field(default_factory=utc_now)

    def progress(self) -> tuple[int, int]:
        done = sum(1 for item in self.items if item.status == TodoStatus.DONE)
        return done, len(self.items)


class PageSpec(StrictModel):
    id: str
    route: str
    title_fa: str
    purpose: str
    sections: list[str] = Field(default_factory=list)
    components: list[str] = Field(default_factory=list)
    responsive_behavior: str
    empty_state: str
    loading_state: str
    error_state: str


class RequirementsSpec(StrictModel):
    product_name: str
    product_type: str
    language: LanguageCode = LanguageCode.FA
    direction: Direction = Direction.RTL
    target_users: list[str] = Field(default_factory=list)
    goals: list[str] = Field(default_factory=list)
    pages: list[PageSpec] = Field(default_factory=list)
    functional_requirements: list[str] = Field(default_factory=list)
    non_functional_requirements: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)


class DesignTokenSpec(StrictModel):
    name: str
    category: str
    value: str
    description: str = ""
    css_variable: str


class BrandingSpec(StrictModel):
    brand_name: str
    tagline_fa: str
    voice: str
    primary_color: str
    secondary_color: str
    accent_color: str
    neutral_scale: list[str] = Field(default_factory=list)
    font_family_fa: str
    font_fallback: list[str] = Field(default_factory=list)
    logo_concept: str = ""
    imagery_guidance: str = ""


class ComponentSpec(StrictModel):
    id: str
    name: str
    description: str
    props: list[str] = Field(default_factory=list)
    variants: list[str] = Field(default_factory=list)
    used_on_pages: list[str] = Field(default_factory=list)
    client_required: bool = False
    a11y_notes: str = ""


class ComponentManifest(StrictModel):
    components: list[ComponentSpec] = Field(default_factory=list)
    shared_layouts: list[str] = Field(default_factory=list)
    notes: str = ""


class MotionSpec(StrictModel):
    id: str
    name: str
    trigger: str
    duration_ms: int = Field(ge=0)
    easing: str
    reduced_motion_fallback: str
    applies_to: list[str] = Field(default_factory=list)


class GeneratedFile(StrictModel):
    path: str
    purpose: str
    content_hash: str | None = None
    bytes: int | None = None


class DependencySpec(StrictModel):
    name: str
    version: str
    dev: bool = False


class RouteGenerationPlan(StrictModel):
    route: str
    page_id: str
    title_fa: str
    source_file: str
    sections: list[str] = Field(default_factory=list)
    components: list[str] = Field(default_factory=list)
    loading_file: str | None = None
    error_file: str | None = None


class GenerationFilePlan(StrictModel):
    relative_path: str
    category: str
    generated_by: str
    protected: bool = False
    purpose: str = ""


class GenerationPlan(StrictModel):
    project_id: str
    framework: str = "next.js-app-router"
    language: LanguageCode = LanguageCode.FA
    direction: Direction = Direction.RTL
    package_manager: str = "pnpm"
    shell_layout: str = "top-nav"
    product_type: str = "marketing-website"
    routes: list[RouteGenerationPlan] = Field(default_factory=list)
    shared_components: list[str] = Field(default_factory=list)
    page_components: list[str] = Field(default_factory=list)
    required_dependencies: list[DependencySpec] = Field(default_factory=list)
    protected_files: list[str] = Field(default_factory=list)
    generation_order: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)


class GeneratedAppFile(StrictModel):
    relative_path: str
    category: str
    generated_by: str
    protected: bool = False
    content_sha256: str
    size_bytes: int


class GeneratedRoute(StrictModel):
    route: str
    source_file: str
    title_fa: str
    components: list[str] = Field(default_factory=list)
    has_loading_state: bool = False
    has_error_state: bool = False
    has_empty_state: bool = False


class GeneratedComponent(StrictModel):
    id: str
    name: str
    relative_path: str
    client_required: bool = False


class GeneratedAppManifest(StrictModel):
    project_id: str
    framework: str = "next.js-app-router"
    shell_layout: str = "top-nav"
    files: list[GeneratedAppFile] = Field(default_factory=list)
    routes: list[GeneratedRoute] = Field(default_factory=list)
    components: list[GeneratedComponent] = Field(default_factory=list)
    protected_files: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class StaticValidationFinding(StrictModel):
    id: str
    severity: ReviewSeverity
    category: str
    relative_path: str
    message: str
    suggested_fix: str

    @field_validator("severity", mode="before")
    @classmethod
    def _validate_severity(cls, value: Any) -> Any:
        if isinstance(value, ReviewSeverity):
            return value
        if isinstance(value, str):
            try:
                return ReviewSeverity(value)
            except ValueError as exc:
                raise ValueError(
                    f"Invalid severity '{value}'. "
                    f"Allowed: {[s.value for s in ReviewSeverity]}"
                ) from exc
        raise ValueError(f"Invalid severity type: {type(value)!r}")


class StaticValidationReport(StrictModel):
    project_id: str
    passed: bool = False
    findings: list[StaticValidationFinding] = Field(default_factory=list)
    blocking_count: int = 0
    created_at: datetime = Field(default_factory=utc_now)

    def recompute_blocking(self) -> None:
        self.blocking_count = sum(
            1 for finding in self.findings if finding.severity == ReviewSeverity.BLOCKING
        )
        self.passed = self.blocking_count == 0


class FrontendGenerationResult(StrictModel):
    project_id: str
    run_id: str
    generated_app_path: str
    manifest_path: str
    plan_path: str = "reports/generation-plan.json"
    routes_count: int = 0
    components_count: int = 0
    files_count: int = 0
    validation_passed: bool = False
    blocking_findings: int = 0
    created_at: datetime = Field(default_factory=utc_now)


class BuildCheck(StrictModel):
    name: str
    command: list[str]
    status: BuildCheckStatus = BuildCheckStatus.NOT_RUN
    exit_code: int | None = None
    duration_ms: int | None = None
    stdout_excerpt: str = ""
    stderr_excerpt: str = ""


class BuildReport(StrictModel):
    project_id: str
    checks: list[BuildCheck] = Field(default_factory=list)
    passed: bool = False
    created_at: datetime = Field(default_factory=utc_now)


class ReviewFinding(StrictModel):
    id: str
    severity: ReviewSeverity
    category: str
    file: str
    message: str
    suggested_fix: str
    resolved: bool = False

    @field_validator("severity", mode="before")
    @classmethod
    def _validate_severity(cls, value: Any) -> Any:
        if isinstance(value, ReviewSeverity):
            return value
        if isinstance(value, str):
            try:
                return ReviewSeverity(value)
            except ValueError as exc:
                raise ValueError(
                    f"Invalid severity '{value}'. "
                    f"Allowed: {[s.value for s in ReviewSeverity]}"
                ) from exc
        raise ValueError(f"Invalid severity type: {type(value)!r}")


class ReviewReport(StrictModel):
    project_id: str
    findings: list[ReviewFinding] = Field(default_factory=list)
    blocking_count: int = 0
    iteration: int = 0
    created_at: datetime = Field(default_factory=utc_now)

    def recompute_blocking(self) -> None:
        self.blocking_count = sum(
            1
            for finding in self.findings
            if finding.severity == ReviewSeverity.BLOCKING and not finding.resolved
        )


class FrontendReadinessReport(StrictModel):
    """Phase 2 frontend-developer output — readiness only, no Next.js generation."""

    project_id: str
    ready: bool
    missing_artifacts: list[str] = Field(default_factory=list)
    invalid_artifacts: list[str] = Field(default_factory=list)
    checked_artifacts: list[str] = Field(default_factory=list)
    notes: str = ""
    created_at: datetime = Field(default_factory=utc_now)


class ProjectMemory(StrictModel):
    project_id: str
    thread_id: str | None = None
    last_run_id: str | None = None
    current_phase: WorkflowPhase = WorkflowPhase.INIT
    completed_agents: list[str] = Field(default_factory=list)
    failed_agents: list[str] = Field(default_factory=list)
    completed_artifacts: list[str] = Field(default_factory=list)
    retry_counts: dict[str, int] = Field(default_factory=dict)
    stable_decisions: list[str] = Field(default_factory=list)
    user_approved_choices: list[str] = Field(default_factory=list)
    page_list: list[str] = Field(default_factory=list)
    design_token_names: list[str] = Field(default_factory=list)
    branding_summary: str = ""
    selected_components: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    artifact_refs: dict[str, str] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class ProjectSummary(StrictModel):
    project_id: str
    product_name: str
    status: ProjectStatus
    current_phase: WorkflowPhase
    pages: list[str] = Field(default_factory=list)
    repair_iteration: int = 0
    artifact_paths: dict[str, str] = Field(default_factory=dict)
    notes: str = ""


class FinalReport(StrictModel):
    project_id: str
    success: bool
    product_name: str
    summary: str
    output_path: str
    build_passed: bool
    review_blocking_remaining: int
    repair_iterations_used: int
    artifact_paths: dict[str, str] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


def to_json_dict(model: BaseModel) -> dict[str, Any]:
    """Serialize a contract model to a JSON-compatible dict (UTF-8 friendly)."""
    return model.model_dump(mode="json")
