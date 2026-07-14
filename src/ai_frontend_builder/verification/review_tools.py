"""Read-only tools for the Phase 4 code-review sub-agent."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from ai_frontend_builder.contracts.enums import FileOwner
from ai_frontend_builder.contracts.models import (
    BuildReport,
    GeneratedAppManifest,
    SourceReviewFinding,
    SourceReviewReport,
    to_json_dict,
    utc_now,
)
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.generation.writer import GeneratedAppWriter, GeneratedAppWriterError
from ai_frontend_builder.tools.event_logger import EventLogger


class ReviewToolContext:
    def __init__(
        self,
        workspace: WorkspaceManager,
        *,
        project_id: str,
        run_id: str,
        thread_id: str | None,
        build_report: BuildReport,
        min_score: int,
    ) -> None:
        self.workspace = workspace
        self.project_id = project_id
        self.run_id = run_id
        self.thread_id = thread_id
        self.build_report = build_report
        self.min_score = min_score
        self.writer = GeneratedAppWriter(workspace, project_id)
        self.events = EventLogger(
            workspace, project_id, run_id=run_id, thread_id=thread_id
        )
        self.report = SourceReviewReport(
            project_id=project_id,
            build_succeeded=build_report.succeeded,
            created_at=utc_now(),
        )


def _ok(**payload: Any) -> str:
    return json.dumps({"ok": True, **payload}, ensure_ascii=False)


def _err(exc: Exception) -> str:
    return json.dumps(
        {"ok": False, "error_type": type(exc).__name__, "message": str(exc)},
        ensure_ascii=False,
    )


class _PathOnly(BaseModel):
    relative_path: str


class _FindingPayload(BaseModel):
    id: str
    severity: str
    category: str
    relative_path: str
    message: str
    evidence: str = ""
    suggested_fix: str = ""
    line_hint: int | None = None
    file_owner: str = "agent"
    repairable: bool = False


class _FinalizePayload(BaseModel):
    score: int = Field(ge=0, le=100)
    summary: str = ""


def build_review_tools(ctx: ReviewToolContext) -> list[StructuredTool]:
    """Read-only source tools + structured report writer only."""

    def read_build_report() -> str:
        try:
            return _ok(build_report=to_json_dict(ctx.build_report))
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def read_manifest() -> str:
        try:
            data = ctx.workspace.read_json(
                ctx.project_id, "reports/generated-app-manifest.json"
            )
            return _ok(manifest=data)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def read_spec(relative_path: str) -> str:
        try:
            allowed = {
                "specs/requirements.json",
                "specs/pages.json",
                "specs/design-tokens.json",
                "specs/branding.json",
                "specs/components.json",
                "specs/motion.json",
                "reports/generation-plan.json",
                "reports/static-validation.json",
            }
            path = relative_path.replace("\\", "/").lstrip("./")
            if path not in allowed:
                raise GeneratedAppWriterError(f"Spec path not readable by review: {path}")
            data = ctx.workspace.read_json(ctx.project_id, path)
            return _ok(relative_path=path, data=data)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def read_generated_source(relative_path: str) -> str:
        try:
            content = ctx.writer.read_text(relative_path)
            # Cap evidence size for tool responses.
            excerpt = content if len(content) <= 12000 else content[:12000] + "\n…[truncated]"
            return _ok(relative_path=ctx.writer.normalize(relative_path), content=excerpt)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def list_generated_files() -> str:
        try:
            return _ok(files=ctx.writer.list_files())
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def record_finding(payload: dict[str, Any]) -> str:
        try:
            finding = SourceReviewFinding.model_validate(payload)
            if ctx.writer.is_protected(finding.relative_path):
                finding.file_owner = FileOwner.PROTECTED
                finding.repairable = False
            ctx.report.findings = [
                f for f in ctx.report.findings if f.id != finding.id
            ]
            ctx.report.findings.append(finding)
            return _ok(finding_id=finding.id)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def finalize_source_review(score: int, summary: str = "") -> str:
        try:
            ctx.report.score = score
            ctx.report.build_succeeded = ctx.build_report.succeeded
            ctx.report.recompute(min_score=ctx.min_score)
            ctx.workspace.write_json(
                ctx.project_id,
                "reports/source-review-report.json",
                to_json_dict(ctx.report),
            )
            ctx.events.append(
                "source_review_completed",
                agent_name="code-review",
                artifact="reports/source-review-report.json",
                metadata={
                    "approved": ctx.report.approved,
                    "blocking": ctx.report.blocking_count,
                    "score": ctx.report.score,
                    "summary": summary[:240],
                },
            )
            return _ok(
                approved=ctx.report.approved,
                blocking_count=ctx.report.blocking_count,
                score=ctx.report.score,
                path="reports/source-review-report.json",
            )
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    tools = [
        StructuredTool.from_function(
            name="read_build_report",
            description="Read the Phase 4 BuildReport (command evidence summaries).",
            func=read_build_report,
        ),
        StructuredTool.from_function(
            name="read_generated_manifest",
            description="Read GeneratedAppManifest.",
            func=read_manifest,
        ),
        StructuredTool.from_function(
            name="read_review_spec",
            description="Read an allowed specs/reports JSON artifact.",
            func=lambda relative_path: read_spec(relative_path),
            args_schema=_PathOnly,
        ),
        StructuredTool.from_function(
            name="read_generated_source",
            description="Read a generated-app source file (read-only).",
            func=lambda relative_path: read_generated_source(relative_path),
            args_schema=_PathOnly,
        ),
        StructuredTool.from_function(
            name="list_generated_files",
            description="List generated-app relative file paths.",
            func=list_generated_files,
        ),
        StructuredTool.from_function(
            name="record_source_finding",
            description="Record one structured SourceReviewFinding.",
            func=lambda **kwargs: record_finding(kwargs),
            args_schema=_FindingPayload,
        ),
        StructuredTool.from_function(
            name="finalize_source_review",
            description="Persist SourceReviewReport (only write allowed).",
            func=lambda score, summary="": finalize_source_review(score, summary),
            args_schema=_FinalizePayload,
        ),
    ]
    return tools


def assert_review_tools_readonly(tools: list[StructuredTool]) -> None:
    forbidden = {
        "write_generated_source",
        "replace_agent_owned_source",
        "apply_validated_agent_patch",
        "execute",
        "write_file",
        "edit_file",
    }
    names = {t.name for t in tools}
    overlap = names & forbidden
    if overlap:
        raise AssertionError(f"Review tools must be read-only; found {overlap}")


# Re-export for type checkers
_ = GeneratedAppManifest
