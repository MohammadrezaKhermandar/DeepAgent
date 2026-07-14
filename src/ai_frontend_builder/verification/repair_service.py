"""RepairService — bounded frontend-developer repair loop."""

from __future__ import annotations

from deepagents import (
    GeneralPurposeSubagentProfile,
    HarnessProfile,
    create_deep_agent,
    register_harness_profile,
)
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage

from ai_frontend_builder.agents.mock_scripts import build_repair_scripted_models
from ai_frontend_builder.config.settings import Settings, get_settings
from ai_frontend_builder.contracts.enums import BuildStage, FileOwner, ReviewSeverity
from ai_frontend_builder.contracts.models import (
    BuildReport,
    GenerationPlan,
    RepairIteration,
    RepairReport,
    SourceReviewFinding,
    SourceReviewReport,
    to_json_dict,
    utc_now,
)
from ai_frontend_builder.errors import DelegationFailureError, UnsupportedModelConfigError
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.generation.validator import StaticGeneratedAppValidator
from ai_frontend_builder.memory.checkpoints import CheckpointRepository
from ai_frontend_builder.tools.event_logger import EventLogger
from ai_frontend_builder.verification.build_service import FrontendBuildService
from ai_frontend_builder.verification.repair_tools import RepairToolContext, build_repair_tools
from ai_frontend_builder.verification.review_service import SourceReviewService

_EXCLUDED = frozenset(
    {
        "execute",
        "ls",
        "read_file",
        "write_file",
        "edit_file",
        "glob",
        "grep",
        "write_todos",
    }
)
_HARNESS_OK = False

REPAIR_COORDINATOR_PROMPT = """You are the Verification Coordinator for Phase 4 repairs.

1. Delegate permitted repairs to frontend-developer via task.
2. Only agent-owned files may change.
3. Never grant shell tools.
"""

REPAIR_FD_PROMPT = """You are frontend-developer repairing Phase 4 source findings.

Rules:
- Repair only agent-owned files listed by list_repairable_files.
- Use expected_sha256 from read_agent_owned_source before replace_agent_owned_source.
- Never modify protected files (package.json, layout.tsx, globals.css, etc.).
- Call finalize_repair_iteration when done.
"""


def _ensure_harness() -> None:
    global _HARNESS_OK
    if _HARNESS_OK:
        return
    register_harness_profile(
        "aifb",
        HarnessProfile(
            excluded_tools=_EXCLUDED,
            general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False),
        ),
    )
    register_harness_profile(
        "openai",
        HarnessProfile(
            excluded_tools=_EXCLUDED,
            general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False),
        ),
    )
    _HARNESS_OK = True


def select_repairable_findings(
    findings: list[SourceReviewFinding],
) -> list[SourceReviewFinding]:
    selected: list[SourceReviewFinding] = []
    for finding in findings:
        if finding.resolved:
            continue
        if finding.severity not in {ReviewSeverity.BLOCKING, ReviewSeverity.HIGH}:
            continue
        if finding.file_owner == FileOwner.PROTECTED:
            continue
        if not finding.repairable:
            continue
        selected.append(finding)
    return selected


class RepairService:
    def __init__(
        self,
        workspace: WorkspaceManager,
        *,
        settings: Settings | None = None,
        mock_model: bool = False,
        build_service: FrontendBuildService | None = None,
        review_service: SourceReviewService | None = None,
    ) -> None:
        self.workspace = workspace
        self.settings = settings or get_settings()
        self.mock_model = mock_model
        self.build_service = build_service or FrontendBuildService(
            workspace, settings=self.settings
        )
        self.review_service = review_service or SourceReviewService(
            workspace, settings=self.settings, mock_model=mock_model
        )

    def run(
        self,
        project_id: str,
        *,
        run_id: str,
        thread_id: str,
        initial_review: SourceReviewReport,
        allow_repair: bool = True,
        max_iterations: int | None = None,
    ) -> tuple[RepairReport, SourceReviewReport, BuildReport | None]:
        pid = WorkspaceManager.normalize_project_id(project_id)
        max_iter = min(
            max_iterations if max_iterations is not None else self.settings.max_repair_iterations,
            2,
        )
        logger = EventLogger(self.workspace, pid, run_id=run_id, thread_id=thread_id)
        report = RepairReport(
            project_id=pid,
            run_id=run_id,
            max_iterations=max_iter,
            created_at=utc_now(),
        )
        review = initial_review
        build_report: BuildReport | None = None

        if not allow_repair:
            report.stop_reason = "repair_disabled"
            report.succeeded = review.approved
            self._persist(pid, report)
            return report, review, build_report

        if review.approved:
            report.succeeded = True
            report.stop_reason = "already_approved"
            self._persist(pid, report)
            return report, review, build_report

        prior_signature: str | None = None
        for iteration in range(1, max_iter + 1):
            selected = select_repairable_findings(review.findings)
            if not selected:
                only_protected = any(
                    (not f.resolved)
                    and f.severity in {ReviewSeverity.BLOCKING, ReviewSeverity.HIGH}
                    and f.file_owner == FileOwner.PROTECTED
                    for f in review.findings
                )
                report.stop_reason = (
                    "protected_defects_remain" if only_protected else "no_repairable_findings"
                )
                break

            signature = "|".join(
                sorted(f"{f.id}:{f.relative_path}:{f.message}" for f in selected)
            )
            if prior_signature == signature:
                report.stop_reason = "repeated_unchanged_finding"
                logger.append(
                    "repair_limit_reached",
                    metadata={"reason": report.stop_reason, "iteration": iteration},
                )
                break
            prior_signature = signature

            logger.append(
                "repair_iteration_started",
                metadata={"iteration": iteration, "findings": [f.id for f in selected]},
            )
            logger.append(
                "repair_delegated",
                agent_name="frontend-developer",
                metadata={"iteration": iteration},
            )

            iter_result = RepairIteration(
                iteration=iteration,
                findings_selected=[f.id for f in selected],
                started_at=utc_now(),
            )
            ctx = self._delegate_repair(
                pid, run_id=run_id, thread_id=thread_id, findings=selected, iteration=iteration
            )
            iter_result.files_changed = list(ctx.files_changed)
            iter_result.actions = list(ctx.actions)
            iter_result.manifest_updated = bool(ctx.files_changed)

            # Static validation after repair
            plan = GenerationPlan.model_validate(
                self.workspace.read_json(pid, "reports/generation-plan.json")
            )
            from ai_frontend_builder.contracts.models import GeneratedAppManifest
            from ai_frontend_builder.generation.writer import GeneratedAppWriter

            manifest = GeneratedAppManifest.model_validate(
                self.workspace.read_json(pid, "reports/generated-app-manifest.json")
            )
            writer = GeneratedAppWriter(self.workspace, pid)
            static = StaticGeneratedAppValidator(writer).validate(
                project_id=pid, plan=plan, manifest=manifest
            )
            self.workspace.write_json(
                pid, "reports/static-validation.json", to_json_dict(static)
            )
            iter_result.static_validation_passed = static.passed
            if not static.passed:
                iter_result.stop_reason = "static_validation_failed"
                iter_result.finished_at = utc_now()
                report.iterations.append(iter_result)
                report.iterations_used = iteration
                report.stop_reason = "static_validation_failed"
                break

            # Rebuild from lint (manifest changed → evidence stale)
            build_report = self.build_service.run(
                pid,
                run_id=run_id,
                thread_id=thread_id,
                start_from=BuildStage.LINT,
            )
            iter_result.build_succeeded = build_report.succeeded
            if not build_report.succeeded:
                iter_result.stop_reason = "build_failed_after_repair"
                iter_result.finished_at = utc_now()
                report.iterations.append(iter_result)
                report.iterations_used = iteration
                report.stop_reason = "build_failed_after_repair"
                break

            review = self.review_service.review(
                pid,
                run_id=run_id,
                thread_id=thread_id,
                build_report=build_report,
            )
            iter_result.remaining_blocking_findings = review.blocking_count
            iter_result.finished_at = utc_now()
            report.iterations.append(iter_result)
            report.iterations_used = iteration

            if review.approved:
                report.succeeded = True
                report.stop_reason = "approved"
                break
        else:
            report.stop_reason = "repair_limit_reached"
            logger.append(
                "repair_limit_reached",
                metadata={"iterations": max_iter},
            )

        if not report.succeeded and not report.stop_reason:
            report.stop_reason = "repair_limit_reached"
        self._persist(pid, report)
        return report, review, build_report

    def _delegate_repair(
        self,
        project_id: str,
        *,
        run_id: str,
        thread_id: str,
        findings: list[SourceReviewFinding],
        iteration: int,
    ) -> RepairToolContext:
        ctx = RepairToolContext(
            self.workspace,
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            findings=findings,
            iteration=iteration,
        )
        tools = build_repair_tools(ctx)
        coord_model, fd_model = self._resolve_models(project_id, findings, iteration)
        _ensure_harness()
        checkpoints = CheckpointRepository(self.workspace, project_id)
        try:
            checkpointer = checkpoints.open()
            graph = create_deep_agent(
                model=coord_model,
                tools=[],
                system_prompt=REPAIR_COORDINATOR_PROMPT,
                subagents=[
                    {
                        "name": "frontend-developer",
                        "description": (
                            "Phase 4 repair agent for agent-owned generated sources only."
                        ),
                        "system_prompt": REPAIR_FD_PROMPT,
                        "tools": tools,
                        "model": fd_model,
                    }
                ],
                checkpointer=checkpointer,
                name="verification-repair-coordinator",
            )
            config = {
                "configurable": {
                    "thread_id": f"{thread_id}-repair-{iteration}-{run_id[-8:]}"
                }
            }
            graph.invoke(
                {
                    "messages": [
                        HumanMessage(
                            content=(
                                f"Repair iteration {iteration} for `{project_id}`. "
                                f"Findings: {[f.id for f in findings]}. "
                                "Delegate to frontend-developer."
                            )
                        )
                    ]
                },
                config=config,
            )
        except Exception as exc:
            raise DelegationFailureError(f"Repair delegation failed: {exc}") from exc
        finally:
            checkpoints.close()
        return ctx

    def _resolve_models(
        self,
        project_id: str,
        findings: list[SourceReviewFinding],
        iteration: int,
    ) -> tuple[BaseChatModel, BaseChatModel]:
        if self.mock_model:
            models = build_repair_scripted_models(
                project_id=project_id,
                findings=findings,
                iteration=iteration,
                workspace=self.workspace,
            )
            return models["coordinator"], models["frontend-developer"]
        raise UnsupportedModelConfigError(
            "Repair requires --mock-model or configured OpenAI models."
        )

    def _persist(self, project_id: str, report: RepairReport) -> None:
        self.workspace.write_json(
            project_id, "reports/repair-report.json", to_json_dict(report)
        )
