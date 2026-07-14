"""Pydantic v2 structured contracts for AI Frontend Builder."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ai_frontend_builder.contracts.enums import (
    BuildCheckStatus,
    BuildCommandType,
    BuildStage,
    Direction,
    FileOwner,
    LanguageCode,
    ProjectStatus,
    ReviewKind,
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
    template_version: str = "4.1.0"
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
    template_version: str = "4.1.0"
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
    """Legacy stage check summary kept for compatibility with FinalReport consumers."""

    name: str
    command: list[str] = Field(default_factory=list)
    status: BuildCheckStatus = BuildCheckStatus.NOT_RUN
    exit_code: int | None = None
    duration_ms: int | None = None
    stdout_excerpt: str = ""
    stderr_excerpt: str = ""


class BuildEnvironment(StrictModel):
    node_version: str | None = None
    pnpm_version: str | None = None
    pnpm_resolved_as: str = ""
    platform: str = ""
    cwd: str = ""


class BuildCommandResult(StrictModel):
    command_type: BuildCommandType
    safe_display_command: str
    exit_code: int | None = None
    succeeded: bool = False
    timed_out: bool = False
    started_at: datetime = Field(default_factory=utc_now)
    finished_at: datetime | None = None
    duration_ms: int | None = None
    stdout_log_path: str = ""
    stderr_log_path: str = ""
    stdout_summary: str = ""
    stderr_summary: str = ""


class BuildFailure(StrictModel):
    stage: BuildStage
    command_type: BuildCommandType | None = None
    message: str
    exit_code: int | None = None
    timed_out: bool = False
    classification: str = "command_failure"


class BuildReport(StrictModel):
    project_id: str
    run_id: str = ""
    generated_app_path: str = ""
    environment: BuildEnvironment = Field(default_factory=BuildEnvironment)
    lockfile_created: bool = False
    install: BuildCommandResult | None = None
    security_audit: BuildCommandResult | None = None
    lint: BuildCommandResult | None = None
    typecheck: BuildCommandResult | None = None
    build: BuildCommandResult | None = None
    dependency_security_report_path: str = "reports/dependency-security-report.json"
    checks: list[BuildCheck] = Field(default_factory=list)
    succeeded: bool = False
    passed: bool = False
    blocking_stage: BuildStage | None = None
    failure: BuildFailure | None = None
    created_at: datetime = Field(default_factory=utc_now)

    def sync_passed(self) -> None:
        self.passed = self.succeeded


class DependencySecurityFinding(StrictModel):
    dependency: str
    detected_version: str
    minimum_accepted_version: str
    severity: str
    advisory_reference: str
    required_remediation: str
    message: str = ""


class DependencySecurityReport(StrictModel):
    project_id: str
    package_name: str = "next"
    declared_version: str | None = None
    resolved_version: str | None = None
    minimum_accepted_version: str = "15.5.18"
    template_version: str = "4.1.0"
    audit_command_result: BuildCommandResult | None = None
    critical_count: int = 0
    high_count: int = 0
    moderate_count: int = 0
    low_count: int = 0
    blocking_findings: list[DependencySecurityFinding] = Field(default_factory=list)
    warning_findings: list[DependencySecurityFinding] = Field(default_factory=list)
    audit_log_path: str = ""
    policy_passed: bool = False
    audit_passed: bool = False
    passed: bool = False
    checked_at: datetime = Field(default_factory=utc_now)

    def recompute_passed(self) -> None:
        self.passed = self.policy_passed and self.audit_passed and not self.blocking_findings


class ReviewFinding(StrictModel):
    """Phase 2 specification review finding."""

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
    """Phase 2 specification review report (not source review)."""

    project_id: str
    review_kind: ReviewKind = ReviewKind.SPECIFICATION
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


class SourceReviewFinding(StrictModel):
    id: str
    severity: ReviewSeverity
    category: str
    relative_path: str
    line_hint: int | None = None
    message: str
    evidence: str = ""
    suggested_fix: str = ""
    file_owner: FileOwner = FileOwner.AGENT
    repairable: bool = False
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


class SourceReviewReport(StrictModel):
    project_id: str
    review_kind: ReviewKind = ReviewKind.SOURCE_CODE
    findings: list[SourceReviewFinding] = Field(default_factory=list)
    blocking_count: int = 0
    high_count: int = 0
    medium_count: int = 0
    low_count: int = 0
    score: int = Field(default=0, ge=0, le=100)
    approved: bool = False
    build_succeeded: bool = False
    created_at: datetime = Field(default_factory=utc_now)

    def recompute(self, *, min_score: int = 80) -> None:
        self.blocking_count = sum(
            1
            for f in self.findings
            if f.severity == ReviewSeverity.BLOCKING and not f.resolved
        )
        self.high_count = sum(
            1
            for f in self.findings
            if f.severity == ReviewSeverity.HIGH and not f.resolved
        )
        self.medium_count = sum(
            1
            for f in self.findings
            if f.severity == ReviewSeverity.MEDIUM and not f.resolved
        )
        self.low_count = sum(
            1
            for f in self.findings
            if f.severity == ReviewSeverity.LOW and not f.resolved
        )
        unresolved_high_correctness = any(
            f.severity == ReviewSeverity.HIGH
            and not f.resolved
            and f.category
            in {
                "build_correctness",
                "typescript_safety",
                "security",
                "secret_leakage",
                "next_app_router",
            }
            for f in self.findings
        )
        self.approved = (
            self.build_succeeded
            and self.blocking_count == 0
            and not unresolved_high_correctness
            and self.score >= min_score
        )


class RepairAction(StrictModel):
    finding_id: str
    relative_path: str
    action: str
    previous_sha256: str | None = None
    new_sha256: str | None = None
    succeeded: bool = False
    message: str = ""


class RepairIteration(StrictModel):
    iteration: int = Field(ge=1, le=2)
    findings_selected: list[str] = Field(default_factory=list)
    files_changed: list[str] = Field(default_factory=list)
    actions: list[RepairAction] = Field(default_factory=list)
    manifest_updated: bool = False
    static_validation_passed: bool = False
    build_succeeded: bool = False
    remaining_blocking_findings: int = 0
    started_at: datetime = Field(default_factory=utc_now)
    finished_at: datetime | None = None
    stop_reason: str | None = None


class RepairReport(StrictModel):
    project_id: str
    run_id: str = ""
    iterations: list[RepairIteration] = Field(default_factory=list)
    max_iterations: int = 2
    iterations_used: int = 0
    succeeded: bool = False
    stop_reason: str = ""
    created_at: datetime = Field(default_factory=utc_now)


class FinalValidationReport(StrictModel):
    project_id: str
    run_id: str = ""
    success: bool = False
    build_passed: bool = False
    source_review_approved: bool = False
    repair_iterations_used: int = 0
    remaining_blocking_findings: int = 0
    report_paths: dict[str, str] = Field(default_factory=dict)
    message: str = ""
    created_at: datetime = Field(default_factory=utc_now)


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
