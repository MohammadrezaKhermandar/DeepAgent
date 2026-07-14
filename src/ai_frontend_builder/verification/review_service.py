"""SourceReviewService — delegates to real code-review sub-agent."""

from __future__ import annotations

from deepagents import (
    GeneralPurposeSubagentProfile,
    HarnessProfile,
    create_deep_agent,
    register_harness_profile,
)
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage

from ai_frontend_builder.agents.mock_scripts import build_source_review_scripted_models
from ai_frontend_builder.config.settings import Settings, get_settings
from ai_frontend_builder.contracts.models import (
    BuildReport,
    SourceReviewReport,
    to_json_dict,
    utc_now,
)
from ai_frontend_builder.errors import DelegationFailureError, UnsupportedModelConfigError
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.memory.checkpoints import CheckpointRepository
from ai_frontend_builder.tools.event_logger import EventLogger
from ai_frontend_builder.verification.review_tools import (
    ReviewToolContext,
    assert_review_tools_readonly,
    build_review_tools,
)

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

SOURCE_REVIEW_COORDINATOR_PROMPT = (
    """You are the Verification Coordinator for Phase 4 source review.

1. Delegate source review to the code-review sub-agent via task.
2. Provide BuildReport, manifest, specs, and generated sources context.
3. Do not modify source files.
4. Ensure finalize_source_review is called.

Never call shell/execute.
"""
)

SOURCE_REVIEW_AGENT_PROMPT = """You are the code-review specialist for Phase 4 source review.

Review:
- BuildReport and lint/typecheck/build summaries
- GeneratedAppManifest
- requirements, pages, tokens, branding, components, motion
- relevant generated-app sources

Categories: build correctness, TypeScript safety, Next.js App Router, Server vs Client,
React design, component reuse, RTL, Persian UX, responsive structure, design tokens,
accessibility basics, reduced-motion, security, secret leakage, dependency quality,
performance risks, unnecessary client JS, giant components, dead code, placeholders.

Rules:
- Use only read-only tools plus record_source_finding / finalize_source_review.
- Never modify source code.
- Cite relative generated-app paths as evidence.
- Distinguish blocking issues from preferences.
- Do not invent speculative issues.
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


class SourceReviewService:
    def __init__(
        self,
        workspace: WorkspaceManager,
        *,
        settings: Settings | None = None,
        mock_model: bool = False,
        model: BaseChatModel | None = None,
        coordinator_model: BaseChatModel | None = None,
        review_scenario: str = "auto",
    ) -> None:
        self.workspace = workspace
        self.settings = settings or get_settings()
        self.mock_model = mock_model
        self.model = model
        self.coordinator_model = coordinator_model
        self.review_scenario = review_scenario
        self._review_calls = 0

    def review(
        self,
        project_id: str,
        *,
        run_id: str,
        thread_id: str,
        build_report: BuildReport,
    ) -> SourceReviewReport:
        pid = WorkspaceManager.normalize_project_id(project_id)
        self._review_calls += 1
        logger = EventLogger(
            self.workspace, pid, run_id=run_id, thread_id=thread_id
        )
        logger.append(
            "source_review_delegated",
            agent_name="code-review",
            metadata={"build_succeeded": build_report.succeeded},
        )

        ctx = ReviewToolContext(
            self.workspace,
            project_id=pid,
            run_id=run_id,
            thread_id=thread_id,
            build_report=build_report,
            min_score=self.settings.source_review_min_score,
        )
        tools = build_review_tools(ctx)
        assert_review_tools_readonly(tools)

        coord_model, review_model = self._resolve_models(pid, build_report)
        _ensure_harness()
        checkpoints = CheckpointRepository(self.workspace, pid)
        try:
            checkpointer = checkpoints.open()
            graph = create_deep_agent(
                model=coord_model,
                tools=[],
                system_prompt=SOURCE_REVIEW_COORDINATOR_PROMPT,
                subagents=[
                    {
                        "name": "code-review",
                        "description": (
                            "Phase 4 source-code reviewer. Read-only tools; writes "
                            "reports/source-review-report.json only."
                        ),
                        "system_prompt": SOURCE_REVIEW_AGENT_PROMPT,
                        "tools": tools,
                        "model": review_model,
                    }
                ],
                checkpointer=checkpointer,
                name="verification-review-coordinator",
            )
            config = {
                "configurable": {
                    "thread_id": f"{thread_id}-source-review-{run_id[-8:]}-{self._review_calls}"
                }
            }
            graph.invoke(
                {
                    "messages": [
                        HumanMessage(
                            content=(
                                f"Review generated sources for project `{pid}`. "
                                f"Build succeeded={build_report.succeeded}. "
                                "Delegate to code-review and finalize the source review report."
                            )
                        )
                    ]
                },
                config=config,
            )
        except Exception as exc:
            logger.append("source_review_completed", metadata={"error": str(exc)})
            raise DelegationFailureError(f"Source review failed: {exc}") from exc
        finally:
            checkpoints.close()

        if not self.workspace.exists(pid, "reports/source-review-report.json"):
            report = SourceReviewReport(
                project_id=pid,
                build_succeeded=build_report.succeeded,
                score=100 if build_report.succeeded else 0,
                created_at=utc_now(),
            )
            report.recompute(min_score=self.settings.source_review_min_score)
            self.workspace.write_json(
                pid, "reports/source-review-report.json", to_json_dict(report)
            )
        report = SourceReviewReport.model_validate(
            self.workspace.read_json(pid, "reports/source-review-report.json")
        )
        report.build_succeeded = build_report.succeeded
        report.recompute(min_score=self.settings.source_review_min_score)
        self.workspace.write_json(
            pid, "reports/source-review-report.json", to_json_dict(report)
        )
        return report

    def _resolve_models(
        self, project_id: str, build_report: BuildReport
    ) -> tuple[BaseChatModel, BaseChatModel]:
        if self.mock_model or self.model is not None:
            if self.coordinator_model is not None and self.model is not None:
                return self.coordinator_model, self.model
            with_blocking = self.review_scenario == "blocking"
            if self.review_scenario == "auto":
                # First review may inject a blocking finding for repair E2E when flagged.
                with_blocking = False
            if self.review_scenario == "repair_e2e":
                with_blocking = self._review_calls == 1
            models = build_source_review_scripted_models(
                project_id=project_id,
                build_succeeded=build_report.succeeded,
                with_blocking_finding=with_blocking,
            )
            return models["coordinator"], models["code-review"]

        if self.model is not None and self.coordinator_model is not None:
            return self.coordinator_model, self.model

        raise UnsupportedModelConfigError(
            "Source review requires --mock-model or configured OpenAI models."
        )
