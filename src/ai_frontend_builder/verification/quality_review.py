"""FinalQualityReviewService — delegates to code-review sub-agent (read-only)."""

from __future__ import annotations

from deepagents import (
    GeneralPurposeSubagentProfile,
    HarnessProfile,
    create_deep_agent,
    register_harness_profile,
)
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage

from ai_frontend_builder.agents.mock_scripts import build_final_quality_scripted_models
from ai_frontend_builder.config.settings import Settings, get_settings
from ai_frontend_builder.contracts.models import (
    BrowserAuditReport,
    BuildReport,
    FinalQualityReviewReport,
    to_json_dict,
    utc_now,
)
from ai_frontend_builder.errors import DelegationFailureError, UnsupportedModelConfigError
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.memory.checkpoints import CheckpointRepository
from ai_frontend_builder.skills.loader import SkillLoader
from ai_frontend_builder.tools.event_logger import EventLogger
from ai_frontend_builder.verification.quality_tools import (
    QualityToolContext,
    assert_quality_tools_readonly,
    build_quality_tools,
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

FINAL_QUALITY_COORDINATOR_PROMPT = (
    """You are the Verification Coordinator for Phase 5 quality review.

1. Delegate final quality review to the code-review sub-agent via task.
2. Provide browser audit, accessibility, SEO, layout, runtime, and build evidence.
3. Do not modify source files.
4. Ensure finalize_quality_review is called.

Never call shell/execute.
"""
)

FINAL_QUALITY_AGENT_BASE_PROMPT = """You are the code-review specialist for Phase 5 quality review.

Review:
- BuildReport and dependency security summary
- BrowserAuditReport and sub-reports (accessibility, SEO, layout, runtime)
- Screenshot manifest paths (evidence paths only — you cannot see screenshot pixels)
- requirements, pages, tokens, branding, components, motion
- relevant generated-app sources when needed

Categories: runtime correctness, visual/layout consistency (from reports),
responsive behavior, RTL, Persian content quality, accessibility (axe evidence),
SEO on-page checks, design-system consistency, theme consistency,
console/runtime errors, dependency warnings, delivery readiness.

Rules:
- Use only read-only tools plus record_quality_finding / finalize_quality_review.
- Never modify source code.
- Screenshot paths are file references only; do not claim you inspected pixels.
- Cite report paths and generated-app paths as evidence.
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


def _build_agent_prompt(settings: Settings) -> str:
    loader = SkillLoader(settings.resolve_skills_dir())
    sections = [FINAL_QUALITY_AGENT_BASE_PROMPT]
    for name in loader.names():
        if name in {"accessibility", "seo"}:
            try:
                skill = loader.load_skill(name)
                sections.append(
                    f"\n## Skill: {skill.metadata.name} v{skill.metadata.version}\n"
                    f"{skill.body[:4000]}"
                )
            except KeyError:
                continue
    return "\n".join(sections)


class FinalQualityReviewService:
    def __init__(
        self,
        workspace: WorkspaceManager,
        *,
        settings: Settings | None = None,
        mock_model: bool = False,
        model: BaseChatModel | None = None,
        coordinator_model: BaseChatModel | None = None,
    ) -> None:
        self.workspace = workspace
        self.settings = settings or get_settings()
        self.mock_model = mock_model
        self.model = model
        self.coordinator_model = coordinator_model
        self._review_calls = 0

    def review(
        self,
        project_id: str,
        *,
        run_id: str,
        thread_id: str,
        build_report: BuildReport,
        browser_audit: BrowserAuditReport,
    ) -> FinalQualityReviewReport:
        pid = WorkspaceManager.normalize_project_id(project_id)
        self._review_calls += 1
        audit_succeeded = browser_audit.succeeded
        logger = EventLogger(
            self.workspace, pid, run_id=run_id, thread_id=thread_id
        )
        logger.append(
            "final_quality_review_delegated",
            agent_name="code-review",
            metadata={"audit_succeeded": audit_succeeded},
        )

        ctx = QualityToolContext(
            self.workspace,
            project_id=pid,
            run_id=run_id,
            thread_id=thread_id,
            build_report=build_report,
            audit_succeeded=audit_succeeded,
            min_score=self.settings.final_quality_min_score,
        )
        tools = build_quality_tools(ctx)
        assert_quality_tools_readonly(tools)

        coord_model, review_model = self._resolve_models(pid, audit_succeeded)
        agent_prompt = _build_agent_prompt(self.settings)
        _ensure_harness()
        checkpoints = CheckpointRepository(self.workspace, pid)
        try:
            checkpointer = checkpoints.open()
            graph = create_deep_agent(
                model=coord_model,
                tools=[],
                system_prompt=FINAL_QUALITY_COORDINATOR_PROMPT,
                subagents=[
                    {
                        "name": "code-review",
                        "description": (
                            "Phase 5 final quality reviewer. Read-only tools; writes "
                            "reports/final-quality-review.json only."
                        ),
                        "system_prompt": agent_prompt,
                        "tools": tools,
                        "model": review_model,
                    }
                ],
                checkpointer=checkpointer,
                name="verification-quality-coordinator",
            )
            config = {
                "configurable": {
                    "thread_id": (
                        f"{thread_id}-final-quality-{run_id[-8:]}-{self._review_calls}"
                    )
                }
            }
            graph.invoke(
                {
                    "messages": [
                        HumanMessage(
                            content=(
                                f"Perform final quality review for project `{pid}`. "
                                f"Browser audit succeeded={audit_succeeded}. "
                                "Delegate to code-review and finalize the quality report. "
                                "Screenshot manifest entries are file paths only."
                            )
                        )
                    ]
                },
                config=config,
            )
        except Exception as exc:
            logger.append(
                "final_quality_review_completed",
                metadata={"error": str(exc)},
            )
            raise DelegationFailureError(f"Final quality review failed: {exc}") from exc
        finally:
            checkpoints.close()

        if not self.workspace.exists(pid, "reports/final-quality-review.json"):
            report = FinalQualityReviewReport(
                project_id=pid,
                score=100 if audit_succeeded else 0,
                read_only=True,
                created_at=utc_now(),
            )
            report.recompute(
                min_score=self.settings.final_quality_min_score,
                audit_succeeded=audit_succeeded,
            )
            self.workspace.write_json(
                pid, "reports/final-quality-review.json", to_json_dict(report)
            )
        report = FinalQualityReviewReport.model_validate(
            self.workspace.read_json(pid, "reports/final-quality-review.json")
        )
        report.recompute(
            min_score=self.settings.final_quality_min_score,
            audit_succeeded=audit_succeeded,
        )
        self.workspace.write_json(
            pid, "reports/final-quality-review.json", to_json_dict(report)
        )
        return report

    def _resolve_models(
        self, project_id: str, audit_succeeded: bool
    ) -> tuple[BaseChatModel, BaseChatModel]:
        if self.mock_model or self.model is not None:
            if self.coordinator_model is not None and self.model is not None:
                return self.coordinator_model, self.model
            models = build_final_quality_scripted_models(
                project_id=project_id,
                audit_succeeded=audit_succeeded,
            )
            return models["coordinator"], models["code-review"]

        if self.model is not None and self.coordinator_model is not None:
            return self.coordinator_model, self.model

        raise UnsupportedModelConfigError(
            "Final quality review requires --mock-model or configured OpenAI models."
        )
