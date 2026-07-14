"""VerificationService — Phase 4 orchestration entry point."""

from __future__ import annotations

from dataclasses import dataclass, field

from ai_frontend_builder.config.settings import Settings, get_settings
from ai_frontend_builder.contracts.enums import BuildStage
from ai_frontend_builder.contracts.models import (
    BuildReport,
    FinalValidationReport,
    RepairReport,
    SourceReviewReport,
)
from ai_frontend_builder.coordinator.service import new_run_id
from ai_frontend_builder.errors import BuildPipelineError, PnpmNotFoundError
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.memory.project_memory import ProjectMemoryStore
from ai_frontend_builder.verification.build_service import (
    FrontendBuildService,
    load_build_report,
)
from ai_frontend_builder.verification.evidence import determine_resume_stage
from ai_frontend_builder.verification.finalize import (
    FinalizationService,
    product_name_from_memory,
)
from ai_frontend_builder.verification.repair_service import RepairService
from ai_frontend_builder.verification.review_service import SourceReviewService
from ai_frontend_builder.verification.runner import SafeCommandRunner


@dataclass
class VerificationResult:
    project_id: str
    run_id: str
    success: bool
    message: str
    build: BuildReport | None = None
    review: SourceReviewReport | None = None
    repair: RepairReport | None = None
    final: FinalValidationReport | None = None
    resume_stage: str | None = None
    skipped_verification: bool = False
    used_real_graph: bool = True
    mock_model: bool = False
    report_paths: dict[str, str] = field(default_factory=dict)


class VerificationService:
    """Full Phase 4 pipeline: build → source review → repair → finalize."""

    def __init__(
        self,
        workspace: WorkspaceManager,
        *,
        settings: Settings | None = None,
        mock_model: bool = False,
        runner_factory=None,
        allow_repair: bool = True,
        max_repair_iterations: int | None = None,
        review_scenario: str = "auto",
    ) -> None:
        self.workspace = workspace
        self.settings = settings or get_settings()
        self.mock_model = mock_model
        self.allow_repair = allow_repair
        self.max_repair_iterations = max_repair_iterations
        self.build_service = FrontendBuildService(
            workspace,
            settings=self.settings,
            runner_factory=runner_factory,
        )
        self.review_service = SourceReviewService(
            workspace,
            settings=self.settings,
            mock_model=mock_model,
            review_scenario=review_scenario,
        )
        self.repair_service = RepairService(
            workspace,
            settings=self.settings,
            mock_model=mock_model,
            build_service=self.build_service,
            review_service=self.review_service,
        )
        self.finalize_service = FinalizationService(workspace)
        self.memory_store = ProjectMemoryStore(workspace)

    def verify(
        self,
        project_id: str,
        *,
        thread_id: str | None = None,
        run_id: str | None = None,
        resume: bool = False,
        skip_verification: bool = False,
    ) -> VerificationResult:
        pid = WorkspaceManager.normalize_project_id(project_id)
        memory = self.memory_store.load(pid)
        tid = thread_id or memory.thread_id or f"thread-{pid}"
        rid = run_id or new_run_id()
        product = product_name_from_memory(memory, pid)

        if skip_verification:
            final = self.finalize_service.finalize(
                pid,
                run_id=rid,
                thread_id=tid,
                build=None,
                review=None,
                repair=None,
                product_name=product,
                skipped_verification=True,
            )
            return VerificationResult(
                project_id=pid,
                run_id=rid,
                success=False,
                message=final.message,
                final=final,
                skipped_verification=True,
                mock_model=self.mock_model,
                report_paths=final.report_paths,
            )

        previous = load_build_report(self.workspace, pid) if resume else None
        start_from = (
            determine_resume_stage(self.workspace, pid, previous=previous)
            if resume
            else BuildStage.LOCKFILE
        )

        build: BuildReport | None = None
        review: SourceReviewReport | None = None
        repair: RepairReport | None = None

        try:
            if start_from != BuildStage.SOURCE_REVIEW:
                build_start = (
                    BuildStage.LINT
                    if start_from == BuildStage.SOURCE_REVIEW
                    else start_from
                )
                if start_from in {
                    BuildStage.LOCKFILE,
                    BuildStage.INSTALL,
                    BuildStage.LINT,
                    BuildStage.TYPECHECK,
                    BuildStage.BUILD,
                }:
                    build = self.build_service.run(
                        pid,
                        run_id=rid,
                        thread_id=tid,
                        start_from=build_start,
                        previous=previous if resume else None,
                    )
                else:
                    build = previous
            else:
                build = previous or load_build_report(self.workspace, pid)

            if build is None or not build.succeeded:
                final = self.finalize_service.finalize(
                    pid,
                    run_id=rid,
                    thread_id=tid,
                    build=build,
                    review=None,
                    repair=None,
                    product_name=product,
                )
                return VerificationResult(
                    project_id=pid,
                    run_id=rid,
                    success=False,
                    message=(
                        build.failure.message
                        if build and build.failure
                        else "Build pipeline failed before source review."
                    ),
                    build=build,
                    final=final,
                    resume_stage=str(start_from),
                    mock_model=self.mock_model,
                    report_paths=final.report_paths,
                )

            # Install failure must not blindly invoke repair — already handled above.

            review = self.review_service.review(
                pid, run_id=rid, thread_id=tid, build_report=build
            )

            if not review.approved and self.allow_repair:
                repair, review, build_after = self.repair_service.run(
                    pid,
                    run_id=rid,
                    thread_id=tid,
                    initial_review=review,
                    allow_repair=True,
                    max_iterations=self.max_repair_iterations,
                )
                if build_after is not None:
                    build = build_after
            elif not review.approved and not self.allow_repair:
                repair = RepairReport(
                    project_id=pid,
                    run_id=rid,
                    stop_reason="repair_disabled",
                    succeeded=False,
                )
                self.workspace.write_json(
                    pid,
                    "reports/repair-report.json",
                    repair.model_dump(mode="json"),
                )

            final = self.finalize_service.finalize(
                pid,
                run_id=rid,
                thread_id=tid,
                build=build,
                review=review,
                repair=repair,
                product_name=product,
            )
            return VerificationResult(
                project_id=pid,
                run_id=rid,
                success=final.success,
                message=final.message,
                build=build,
                review=review,
                repair=repair,
                final=final,
                resume_stage=str(start_from),
                mock_model=self.mock_model,
                report_paths=final.report_paths,
            )
        except PnpmNotFoundError as exc:
            return VerificationResult(
                project_id=pid,
                run_id=rid,
                success=False,
                message=str(exc),
                build=build,
                resume_stage=str(start_from),
                mock_model=self.mock_model,
            )
        except BuildPipelineError as exc:
            final = self.finalize_service.finalize(
                pid,
                run_id=rid,
                thread_id=tid,
                build=build,
                review=review,
                repair=repair,
                product_name=product,
            )
            return VerificationResult(
                project_id=pid,
                run_id=rid,
                success=False,
                message=str(exc),
                build=build,
                review=review,
                repair=repair,
                final=final,
                resume_stage=str(start_from),
                mock_model=self.mock_model,
                report_paths=final.report_paths,
            )


def default_runner_factory(settings: Settings):
    def factory(wm: WorkspaceManager, pid: str) -> SafeCommandRunner:
        return SafeCommandRunner(wm, pid, settings=settings)

    return factory
