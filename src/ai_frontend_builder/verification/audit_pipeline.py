"""Phase 5 audit and delivery finalization pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field

from ai_frontend_builder.config.settings import Settings, get_settings
from ai_frontend_builder.contracts.enums import FileOwner, ReviewSeverity
from ai_frontend_builder.contracts.models import (
    AccessibilityReport,
    BrowserAuditReport,
    BuildReport,
    DependencySecurityReport,
    FinalDeliveryReport,
    FinalQualityFinding,
    FinalQualityReviewReport,
    RepairReport,
    SEOReport,
    SourceReviewFinding,
    SourceReviewReport,
    VisualLayoutReport,
    to_json_dict,
    utc_now,
)
from ai_frontend_builder.coordinator.service import new_run_id
from ai_frontend_builder.errors import BrowserAuditError, VerificationBlockedError
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.memory.project_memory import ProjectMemoryStore
from ai_frontend_builder.tools.event_logger import EventLogger
from ai_frontend_builder.verification.browser_audit import BrowserAuditService
from ai_frontend_builder.verification.build_service import FrontendBuildService, load_build_report
from ai_frontend_builder.verification.finalize import product_name_from_memory
from ai_frontend_builder.verification.quality_review import FinalQualityReviewService
from ai_frontend_builder.verification.repair_service import (
    RepairService,
    select_repairable_findings,
)
from ai_frontend_builder.verification.review_service import SourceReviewService


@dataclass
class AuditResult:
    project_id: str
    run_id: str
    succeeded: bool
    browser_audit: BrowserAuditReport | None = None
    report_paths: dict[str, str] = field(default_factory=dict)
    message: str = ""


@dataclass
class Phase5Result:
    project_id: str
    run_id: str
    success: bool
    message: str
    build: BuildReport | None = None
    browser_audit: BrowserAuditReport | None = None
    quality: FinalQualityReviewReport | None = None
    delivery: FinalDeliveryReport | None = None
    repair: RepairReport | None = None
    phase5_repair_iterations: int = 0
    mock_model: bool = False
    report_paths: dict[str, str] = field(default_factory=dict)


def load_browser_audit(
    workspace: WorkspaceManager, project_id: str
) -> BrowserAuditReport | None:
    path = "reports/browser-audit-report.json"
    if not workspace.exists(project_id, path):
        return None
    return BrowserAuditReport.model_validate(workspace.read_json(project_id, path))


def audit_is_stale(workspace: WorkspaceManager, project_id: str) -> bool:
    audit = load_browser_audit(workspace, project_id)
    return audit is None or not audit.succeeded


def load_dependency_security(
    workspace: WorkspaceManager, project_id: str
) -> DependencySecurityReport | None:
    path = "reports/dependency-security-report.json"
    if not workspace.exists(project_id, path):
        return None
    return DependencySecurityReport.model_validate(workspace.read_json(project_id, path))


def _moderate_warning_text(security: DependencySecurityReport | None) -> str:
    if security is None or not security.warning_findings:
        return ""
    parts = [
        f"{f.dependency}@{f.detected_version}: {f.message or f.required_remediation}"
        for f in security.warning_findings[:5]
    ]
    suffix = ""
    if len(security.warning_findings) > 5:
        suffix = f" (+{len(security.warning_findings) - 5} more)"
    return "; ".join(parts) + suffix


def quality_findings_to_source_review(
    findings: list[FinalQualityFinding],
    *,
    default_path: str = "src/app/page.tsx",
) -> list[SourceReviewFinding]:
    converted: list[SourceReviewFinding] = []
    for finding in findings:
        if finding.resolved or not finding.repairable:
            continue
        if finding.severity not in {ReviewSeverity.BLOCKING, ReviewSeverity.HIGH}:
            continue
        converted.append(
            SourceReviewFinding(
                id=f"phase5-{finding.id}",
                severity=finding.severity,
                category=finding.category,
                relative_path=default_path,
                message=finding.message,
                evidence=finding.evidence,
                suggested_fix=finding.suggested_fix,
                file_owner=FileOwner.AGENT,
                repairable=True,
            )
        )
    return converted


def browser_findings_to_source_review(
    workspace: WorkspaceManager,
    project_id: str,
) -> list[SourceReviewFinding]:
    """Map agent-owned browser findings into SourceReviewFinding for repair."""
    converted: list[SourceReviewFinding] = []
    if workspace.exists(project_id, "reports/browser/accessibility-report.json"):
        a11y = AccessibilityReport.model_validate(
            workspace.read_json(project_id, "reports/browser/accessibility-report.json")
        )
        for idx, finding in enumerate(a11y.findings):
            if not finding.blocking or finding.repair_ownership != "agent":
                continue
            converted.append(
                SourceReviewFinding(
                    id=f"a11y-{idx}-{finding.rule_id}",
                    severity=ReviewSeverity.BLOCKING,
                    category="accessibility",
                    relative_path="src/app/layout.tsx",
                    message=finding.failure_summary or finding.description,
                    evidence=f"{finding.route} ({finding.theme})",
                    suggested_fix=finding.suggested_repair,
                    file_owner=FileOwner.AGENT,
                    repairable=bool(finding.suggested_repair),
                )
            )
    if workspace.exists(project_id, "reports/browser/seo-report.json"):
        seo = SEOReport.model_validate(
            workspace.read_json(project_id, "reports/browser/seo-report.json")
        )
        for finding in seo.findings:
            if not finding.blocking or finding.repair_ownership != "agent":
                continue
            converted.append(
                SourceReviewFinding(
                    id=f"seo-{finding.id}",
                    severity=ReviewSeverity.BLOCKING,
                    category="seo",
                    relative_path="src/app/layout.tsx",
                    message=finding.message,
                    evidence=finding.route,
                    suggested_fix=finding.suggested_repair,
                    file_owner=FileOwner.AGENT,
                    repairable=bool(finding.suggested_repair),
                )
            )
    if workspace.exists(project_id, "reports/browser/visual-layout-report.json"):
        layout = VisualLayoutReport.model_validate(
            workspace.read_json(project_id, "reports/browser/visual-layout-report.json")
        )
        for finding in layout.findings:
            if not finding.blocking or not finding.repairable:
                continue
            converted.append(
                SourceReviewFinding(
                    id=f"layout-{finding.id}",
                    severity=ReviewSeverity.BLOCKING,
                    category="layout",
                    relative_path="src/app/page.tsx",
                    message=finding.message,
                    evidence=f"{finding.route}/{finding.viewport}/{finding.theme}",
                    suggested_fix=finding.suggested_repair,
                    file_owner=FileOwner.AGENT,
                    repairable=True,
                )
            )
    return converted


class AuditService:
    """Run browser audit only (no repair)."""

    def __init__(
        self,
        workspace: WorkspaceManager,
        *,
        settings: Settings | None = None,
        fake_playwright: bool = False,
        headed: bool = False,
        keep_traces: bool = False,
        allow_repair: bool = False,
    ) -> None:
        self.workspace = workspace
        self.settings = settings or get_settings()
        self.fake_playwright = fake_playwright
        self.headed = headed
        self.keep_traces = keep_traces
        self.allow_repair = allow_repair
        self.browser_audit = BrowserAuditService(
            workspace,
            settings=self.settings,
            fake_playwright=fake_playwright,
            headed=headed,
            keep_traces=keep_traces,
        )

    def audit(
        self,
        project_id: str,
        *,
        run_id: str | None = None,
        thread_id: str | None = None,
        build_report: BuildReport | None = None,
    ) -> AuditResult:
        pid = WorkspaceManager.normalize_project_id(project_id)
        rid = run_id or new_run_id()
        memory = ProjectMemoryStore(self.workspace).load(pid)
        tid = thread_id or memory.thread_id or f"thread-{pid}"

        build = build_report or load_build_report(self.workspace, pid)
        if build is None or not build.succeeded:
            raise VerificationBlockedError(
                "Browser audit requires a successful BuildReport from Phase 4."
            )

        try:
            browser = self.browser_audit.audit(
                pid, run_id=rid, thread_id=tid, build_report=build
            )
        except BrowserAuditError as exc:
            return AuditResult(
                project_id=pid,
                run_id=rid,
                succeeded=False,
                message=str(exc),
            )

        paths = {
            "browser_audit_report": "reports/browser-audit-report.json",
            "screenshot_manifest": browser.screenshot_manifest_path,
            "accessibility_report": browser.accessibility_report_path,
            "seo_report": browser.seo_report_path,
            "visual_layout_report": browser.visual_layout_report_path,
            "runtime_report": browser.runtime_report_path,
            "gallery": browser.gallery_path,
        }
        return AuditResult(
            project_id=pid,
            run_id=rid,
            succeeded=browser.succeeded,
            browser_audit=browser,
            report_paths=paths,
            message="Browser audit completed." if browser.succeeded else "Browser audit failed.",
        )


class Phase5FinalizeService:
    """Phase 5 delivery: audit → quality review → optional repair → delivery report."""

    def __init__(
        self,
        workspace: WorkspaceManager,
        *,
        settings: Settings | None = None,
        mock_model: bool = False,
        fake_playwright: bool = False,
        headed: bool = False,
        keep_traces: bool = False,
        allow_repair: bool = True,
        max_phase5_repair_iterations: int | None = None,
    ) -> None:
        self.workspace = workspace
        self.settings = settings or get_settings()
        self.mock_model = mock_model
        self.allow_repair = allow_repair
        self.max_phase5_repair_iterations = min(
            max_phase5_repair_iterations
            if max_phase5_repair_iterations is not None
            else self.settings.max_phase5_repair_iterations,
            2,
        )
        self.audit_service = AuditService(
            workspace,
            settings=self.settings,
            fake_playwright=fake_playwright,
            headed=headed,
            keep_traces=keep_traces,
            allow_repair=False,
        )
        self.quality_service = FinalQualityReviewService(
            workspace, settings=self.settings, mock_model=mock_model
        )
        self.build_service = FrontendBuildService(workspace, settings=self.settings)
        self.repair_service = RepairService(
            workspace,
            settings=self.settings,
            mock_model=mock_model,
            build_service=self.build_service,
            review_service=SourceReviewService(
                workspace, settings=self.settings, mock_model=mock_model
            ),
        )
        self.memory_store = ProjectMemoryStore(workspace)

    def finalize(
        self,
        project_id: str,
        *,
        run_id: str | None = None,
        thread_id: str | None = None,
    ) -> Phase5Result:
        pid = WorkspaceManager.normalize_project_id(project_id)
        rid = run_id or new_run_id()
        memory = self.memory_store.load(pid)
        tid = thread_id or memory.thread_id or f"thread-{pid}"
        product = product_name_from_memory(memory, pid)
        logger = EventLogger(self.workspace, pid, run_id=rid, thread_id=tid)

        build = load_build_report(self.workspace, pid)
        if build is None or not build.succeeded:
            raise VerificationBlockedError(
                "Phase 5 finalize requires a successful BuildReport from Phase 4."
            )

        security = load_dependency_security(self.workspace, pid)
        browser: BrowserAuditReport | None = None
        quality: FinalQualityReviewReport | None = None
        repair: RepairReport | None = None
        phase5_iters = 0

        if audit_is_stale(self.workspace, pid):
            audit_result = self.audit_service.audit(
                pid, run_id=rid, thread_id=tid, build_report=build
            )
            browser = audit_result.browser_audit
        else:
            browser = load_browser_audit(self.workspace, pid)

        if browser is None:
            return Phase5Result(
                project_id=pid,
                run_id=rid,
                success=False,
                message="Browser audit evidence missing.",
                build=build,
                mock_model=self.mock_model,
            )

        quality = self.quality_service.review(
            pid,
            run_id=rid,
            thread_id=tid,
            build_report=build,
            browser_audit=browser,
        )

        if not quality.approved and self.allow_repair and self.max_phase5_repair_iterations > 0:
            for _ in range(self.max_phase5_repair_iterations):
                source_findings = quality_findings_to_source_review(quality.findings)
                source_findings.extend(browser_findings_to_source_review(self.workspace, pid))
                selected = select_repairable_findings(source_findings)
                if not selected:
                    break

                synthetic_review = SourceReviewReport(
                    project_id=pid,
                    build_succeeded=build.succeeded,
                    findings=source_findings,
                    score=quality.score,
                    created_at=utc_now(),
                )
                synthetic_review.recompute(min_score=self.settings.source_review_min_score)
                repair, review_after, build_after = self.repair_service.run(
                    pid,
                    run_id=rid,
                    thread_id=tid,
                    initial_review=synthetic_review,
                    allow_repair=True,
                    max_iterations=1,
                )
                phase5_iters += 1
                if build_after is not None:
                    build = build_after

                audit_result = self.audit_service.audit(
                    pid, run_id=rid, thread_id=tid, build_report=build
                )
                browser = audit_result.browser_audit
                if browser is None:
                    break

                quality = self.quality_service.review(
                    pid,
                    run_id=rid,
                    thread_id=tid,
                    build_report=build,
                    browser_audit=browser,
                )
                if quality.approved:
                    break

        delivery = self._write_delivery_report(
            pid,
            run_id=rid,
            product_name=product,
            build=build,
            security=security,
            browser=browser,
            quality=quality,
            repair=repair,
            phase5_iters=phase5_iters,
        )

        memory = self.memory_store.load(pid)
        memory.last_run_id = rid
        memory.artifact_refs["browser_audit_report"] = "reports/browser-audit-report.json"
        memory.artifact_refs["accessibility_report"] = (
            browser.accessibility_report_path if browser else ""
        )
        memory.artifact_refs["seo_report"] = browser.seo_report_path if browser else ""
        memory.artifact_refs["final_quality_review"] = "reports/final-quality-review.json"
        memory.artifact_refs["final_delivery_report"] = "reports/final-delivery-report.json"
        if "code-review" not in memory.completed_agents:
            memory.completed_agents.append("code-review")
        self.memory_store.save(memory)

        success = bool(
            build.succeeded
            and browser
            and browser.succeeded
            and quality
            and quality.approved
            and delivery.approved
        )
        logger.append(
            "final_delivery_completed",
            metadata={"success": success, "approved": delivery.approved},
        )

        paths = dict(delivery.output_paths)
        return Phase5Result(
            project_id=pid,
            run_id=rid,
            success=success,
            message=delivery.message,
            build=build,
            browser_audit=browser,
            quality=quality,
            delivery=delivery,
            repair=repair,
            phase5_repair_iterations=phase5_iters,
            mock_model=self.mock_model,
            report_paths=paths,
        )

    def _write_delivery_report(
        self,
        project_id: str,
        *,
        run_id: str,
        product_name: str,
        build: BuildReport,
        security: DependencySecurityReport | None,
        browser: BrowserAuditReport,
        quality: FinalQualityReviewReport,
        repair: RepairReport | None,
        phase5_iters: int,
    ) -> FinalDeliveryReport:
        brief_excerpt = ""
        if self.workspace.exists(project_id, "input/brief.md"):
            brief_excerpt = self.workspace.read_text(project_id, "input/brief.md")[:400]

        routes: list[str] = list(browser.routes)
        moderate_warning = _moderate_warning_text(security)
        remaining: list[str] = []
        if moderate_warning:
            remaining.append(f"dependency_moderate: {moderate_warning}")
        if browser.blocking_reasons:
            remaining.extend(browser.blocking_reasons)
        for finding in quality.findings:
            if not finding.resolved and finding.severity == ReviewSeverity.BLOCKING:
                remaining.append(f"quality:{finding.id}")

        output_paths = {
            "build_report": "reports/build-report.json",
            "dependency_security_report": "reports/dependency-security-report.json",
            "browser_audit_report": "reports/browser-audit-report.json",
            "accessibility_report": browser.accessibility_report_path,
            "seo_report": browser.seo_report_path,
            "screenshot_manifest": browser.screenshot_manifest_path,
            "final_quality_review": "reports/final-quality-review.json",
            "final_delivery_report": "reports/final-delivery-report.json",
            "gallery": browser.gallery_path,
        }

        approved = (
            build.succeeded
            and (security.passed if security else True)
            and browser.succeeded
            and quality.approved
        )
        message = (
            "Delivery approved — implementation passed Phase 5 quality review."
            if approved
            else "Delivery not approved — see reports for blocking findings."
        )

        delivery = FinalDeliveryReport(
            project_id=project_id,
            run_id=run_id,
            approved=approved,
            product_name=product_name,
            original_brief_excerpt=brief_excerpt,
            generated_routes=routes,
            agent_collaboration_summary=(
                "Phase 2 specs → Phase 3 generation → Phase 4 verification → Phase 5 audit."
            ),
            design_system_summary=quality.design_system_consistency or "See design tokens spec.",
            build_passed=build.succeeded,
            dependency_audit_passed=security.passed if security else False,
            dependency_moderate_warning=moderate_warning,
            browser_audit_passed=browser.succeeded,
            accessibility_passed=browser.accessibility_passed,
            seo_passed=browser.seo_passed,
            screenshot_count=browser.screenshot_count,
            repair_iterations=repair.iterations_used if repair else 0,
            phase5_repair_iterations=phase5_iters,
            remaining_warnings=remaining,
            output_paths=output_paths,
            local_run_instructions=(
                "cd generated-app && pnpm install --ignore-scripts && pnpm build && pnpm start"
            ),
            demo_instructions=(
                f"Open {browser.gallery_path} for screenshot gallery evidence."
            ),
            final_quality_approved=quality.approved,
            message=message,
            created_at=utc_now(),
        )
        self.workspace.write_json(
            project_id, "reports/final-delivery-report.json", to_json_dict(delivery)
        )
        self.workspace.write_text(
            project_id,
            "reports/final-delivery-report.md",
            self._delivery_markdown(delivery),
        )
        return delivery

    def _delivery_markdown(self, delivery: FinalDeliveryReport) -> str:
        lines = [
            f"# Final Delivery Report — `{delivery.project_id}`",
            "",
            f"- approved: {delivery.approved}",
            f"- product: {delivery.product_name}",
            f"- build_passed: {delivery.build_passed}",
            f"- dependency_audit_passed: {delivery.dependency_audit_passed}",
            f"- browser_audit_passed: {delivery.browser_audit_passed}",
            f"- accessibility_passed: {delivery.accessibility_passed}",
            f"- seo_passed: {delivery.seo_passed}",
            f"- final_quality_approved: {delivery.final_quality_approved}",
            f"- screenshot_count: {delivery.screenshot_count}",
            f"- phase5_repair_iterations: {delivery.phase5_repair_iterations}",
            "",
        ]
        if delivery.dependency_moderate_warning:
            lines.extend(
                [
                    "## Dependency warnings (moderate/low)",
                    delivery.dependency_moderate_warning,
                    "",
                ]
            )
        if delivery.remaining_warnings:
            lines.append("## Remaining warnings")
            for warning in delivery.remaining_warnings:
                lines.append(f"- {warning}")
            lines.append("")
        lines.extend(
            [
                "## Local run",
                "```bash",
                delivery.local_run_instructions,
                "```",
                "",
                f"## Demo\n{delivery.demo_instructions}",
                "",
                f"_{delivery.message}_",
            ]
        )
        return "\n".join(lines)
