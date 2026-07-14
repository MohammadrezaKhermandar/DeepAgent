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
    template_version: str = "5.0.0"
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
    template_version: str = "5.0.0"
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
    template_version: str = "5.0.0"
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
    browser_audit_passed: bool | None = None
    final_quality_approved: bool | None = None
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


# ---------------------------------------------------------------------------
# Phase 5 — browser audit, skills, final quality / delivery
# ---------------------------------------------------------------------------


class SkillExecutionRecord(StrictModel):
    skill_name: str
    skill_version: str
    skill_path: str
    applied_checks: list[str] = Field(default_factory=list)
    execution_result: str = "not_run"
    report_path: str = ""
    warning: str = ""


class ScreenshotEntry(StrictModel):
    route: str
    route_slug: str
    viewport: str
    theme: str
    relative_path: str
    width: int = 0
    height: int = 0
    byte_size: int = 0
    run_id: str = ""


class ScreenshotManifest(StrictModel):
    project_id: str
    run_id: str = ""
    expected_count: int = 0
    screenshots: list[ScreenshotEntry] = Field(default_factory=list)
    complete: bool = False
    gallery_path: str = "reports/browser/gallery.html"
    created_at: datetime = Field(default_factory=utc_now)

    def recompute(self) -> None:
        self.complete = (
            self.expected_count > 0 and len(self.screenshots) >= self.expected_count
        )


class LayoutFinding(StrictModel):
    id: str
    route: str
    viewport: str
    theme: str
    check: str
    severity: str
    message: str
    blocking: bool = False
    repairable: bool = False
    suggested_repair: str = ""


class VisualLayoutReport(StrictModel):
    project_id: str
    run_id: str = ""
    findings: list[LayoutFinding] = Field(default_factory=list)
    blocking_count: int = 0
    routes_checked: list[str] = Field(default_factory=list)
    passed: bool = False
    created_at: datetime = Field(default_factory=utc_now)

    def recompute(self) -> None:
        self.blocking_count = sum(1 for f in self.findings if f.blocking)
        self.passed = self.blocking_count == 0


class RuntimeIssue(StrictModel):
    kind: str  # console_error | page_error | failed_request
    route: str
    theme: str = ""
    message: str
    url: str = ""
    severity: str = "blocking"


class RuntimeReport(StrictModel):
    project_id: str
    run_id: str = ""
    console_errors: list[RuntimeIssue] = Field(default_factory=list)
    page_errors: list[RuntimeIssue] = Field(default_factory=list)
    failed_requests: list[RuntimeIssue] = Field(default_factory=list)
    unexpected_error_count: int = 0
    passed: bool = False
    created_at: datetime = Field(default_factory=utc_now)

    def recompute(self) -> None:
        self.unexpected_error_count = (
            len(self.console_errors) + len(self.page_errors) + len(self.failed_requests)
        )
        self.passed = self.unexpected_error_count == 0


class AccessibilityFinding(StrictModel):
    rule_id: str
    impact: str
    description: str
    help_url: str = ""
    route: str
    theme: str
    nodes: list[str] = Field(default_factory=list)
    failure_summary: str = ""
    suggested_repair: str = ""
    repair_ownership: str = "agent"
    blocking: bool = False


class AccessibilityReport(StrictModel):
    project_id: str
    run_id: str = ""
    skill: SkillExecutionRecord | None = None
    findings: list[AccessibilityFinding] = Field(default_factory=list)
    critical_count: int = 0
    serious_count: int = 0
    moderate_count: int = 0
    minor_count: int = 0
    routes_checked: list[str] = Field(default_factory=list)
    themes_checked: list[str] = Field(default_factory=list)
    passed: bool = False
    limitations_note: str = (
        "Axe detects only automatically testable issues; this is not full WCAG compliance."
    )
    created_at: datetime = Field(default_factory=utc_now)

    def recompute(self) -> None:
        self.critical_count = sum(1 for f in self.findings if f.impact == "critical")
        self.serious_count = sum(1 for f in self.findings if f.impact == "serious")
        self.moderate_count = sum(1 for f in self.findings if f.impact == "moderate")
        self.minor_count = sum(1 for f in self.findings if f.impact == "minor")
        for finding in self.findings:
            finding.blocking = finding.impact in {"critical", "serious"}
        self.passed = self.critical_count == 0 and self.serious_count == 0


class SEOFinding(StrictModel):
    id: str
    route: str
    check: str
    severity: str
    message: str
    blocking: bool = False
    suggested_repair: str = ""
    repair_ownership: str = "agent"


class SEOReport(StrictModel):
    project_id: str
    run_id: str = ""
    skill: SkillExecutionRecord | None = None
    findings: list[SEOFinding] = Field(default_factory=list)
    blocking_count: int = 0
    routes_checked: list[str] = Field(default_factory=list)
    canonical_status: str = "deferred"
    production_base_url: str | None = None
    passed: bool = False
    limitations_note: str = (
        "On-page SEO checks only; ranking is not guaranteed. "
        "Canonical URLs are deferred when no production base URL is configured."
    )
    created_at: datetime = Field(default_factory=utc_now)

    def recompute(self) -> None:
        self.blocking_count = sum(1 for f in self.findings if f.blocking)
        self.passed = self.blocking_count == 0


class BrowserAuditReport(StrictModel):
    project_id: str
    run_id: str = ""
    preview_base_url: str = ""
    routes: list[str] = Field(default_factory=list)
    chromium_installed: bool = False
    playwright_result: BuildCommandResult | None = None
    screenshot_manifest_path: str = "reports/browser/screenshot-manifest.json"
    accessibility_report_path: str = "reports/browser/accessibility-report.json"
    seo_report_path: str = "reports/browser/seo-report.json"
    visual_layout_report_path: str = "reports/browser/visual-layout-report.json"
    runtime_report_path: str = "reports/browser/runtime-report.json"
    gallery_path: str = "reports/browser/gallery.html"
    skill_records: list[SkillExecutionRecord] = Field(default_factory=list)
    screenshot_count: int = 0
    expected_screenshot_count: int = 0
    layout_passed: bool = False
    runtime_passed: bool = False
    accessibility_passed: bool = False
    seo_passed: bool = False
    screenshots_complete: bool = False
    preview_terminated: bool = False
    succeeded: bool = False
    blocking_reasons: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)

    def recompute(self) -> None:
        reasons: list[str] = []
        if not self.screenshots_complete:
            reasons.append("screenshot_matrix_incomplete")
        if not self.layout_passed:
            reasons.append("layout_blocking_findings")
        if not self.runtime_passed:
            reasons.append("runtime_errors")
        if not self.accessibility_passed:
            reasons.append("axe_critical_or_serious")
        if not self.seo_passed:
            reasons.append("seo_blocking_findings")
        if not self.preview_terminated:
            reasons.append("preview_not_terminated")
        self.blocking_reasons = reasons
        self.succeeded = len(reasons) == 0


class FinalQualityFinding(StrictModel):
    id: str
    severity: ReviewSeverity
    category: str
    message: str
    evidence: str = ""
    suggested_fix: str = ""
    repairable: bool = False
    resolved: bool = False


class FinalQualityReviewReport(StrictModel):
    project_id: str
    review_kind: ReviewKind = ReviewKind.FINAL_QUALITY
    findings: list[FinalQualityFinding] = Field(default_factory=list)
    score: int = Field(default=0, ge=0, le=100)
    approved: bool = False
    runtime_correctness: str = ""
    visual_consistency_evidence: str = ""
    responsive_behavior: str = ""
    rtl_correctness: str = ""
    persian_content_quality: str = ""
    accessibility_summary: str = ""
    seo_summary: str = ""
    design_system_consistency: str = ""
    theme_consistency: str = ""
    console_runtime_summary: str = ""
    dependency_warning_summary: str = ""
    delivery_readiness: str = ""
    skill_evidence_received: bool = False
    read_only: bool = True
    created_at: datetime = Field(default_factory=utc_now)

    def recompute(self, *, min_score: int = 80, audit_succeeded: bool = False) -> None:
        blocking = sum(
            1
            for f in self.findings
            if f.severity == ReviewSeverity.BLOCKING and not f.resolved
        )
        self.approved = (
            audit_succeeded and blocking == 0 and self.score >= min_score and self.read_only
        )


class FinalDeliveryReport(StrictModel):
    project_id: str
    run_id: str = ""
    approved: bool = False
    product_name: str = ""
    original_brief_excerpt: str = ""
    generated_routes: list[str] = Field(default_factory=list)
    agent_collaboration_summary: str = ""
    design_system_summary: str = ""
    build_passed: bool = False
    dependency_audit_passed: bool = False
    dependency_moderate_warning: str = ""
    browser_audit_passed: bool = False
    accessibility_passed: bool = False
    seo_passed: bool = False
    screenshot_count: int = 0
    repair_iterations: int = 0
    phase5_repair_iterations: int = 0
    remaining_warnings: list[str] = Field(default_factory=list)
    output_paths: dict[str, str] = Field(default_factory=dict)
    local_run_instructions: str = ""
    demo_instructions: str = ""
    final_quality_approved: bool = False
    message: str = ""
    created_at: datetime = Field(default_factory=utc_now)


def to_json_dict(model: BaseModel) -> dict[str, Any]:
    """Serialize a contract model to a JSON-compatible dict (UTF-8 friendly)."""
    return model.model_dump(mode="json")