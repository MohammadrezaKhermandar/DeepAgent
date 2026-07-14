"""Read-only tools for the Phase 5 final quality review sub-agent."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from ai_frontend_builder.config.settings import get_settings
from ai_frontend_builder.contracts.models import (
    AccessibilityReport,
    BrowserAuditReport,
    BuildReport,
    DependencySecurityReport,
    FinalQualityFinding,
    FinalQualityReviewReport,
    RuntimeReport,
    ScreenshotManifest,
    SEOReport,
    VisualLayoutReport,
    to_json_dict,
    utc_now,
)
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.generation.writer import GeneratedAppWriter, GeneratedAppWriterError
from ai_frontend_builder.skills.loader import SkillLoader
from ai_frontend_builder.tools.event_logger import EventLogger


class QualityToolContext:
    def __init__(
        self,
        workspace: WorkspaceManager,
        *,
        project_id: str,
        run_id: str,
        thread_id: str | None,
        build_report: BuildReport,
        audit_succeeded: bool,
        min_score: int,
    ) -> None:
        self.workspace = workspace
        self.project_id = project_id
        self.run_id = run_id
        self.thread_id = thread_id
        self.build_report = build_report
        self.audit_succeeded = audit_succeeded
        self.min_score = min_score
        self.writer = GeneratedAppWriter(workspace, project_id)
        self.events = EventLogger(
            workspace, project_id, run_id=run_id, thread_id=thread_id
        )
        self.report = FinalQualityReviewReport(
            project_id=project_id,
            read_only=True,
            skill_evidence_received=False,
            created_at=utc_now(),
        )
        self._skill_loader = SkillLoader(get_settings().resolve_skills_dir())


def _ok(**payload: Any) -> str:
    return json.dumps({"ok": True, **payload}, ensure_ascii=False)


def _err(exc: Exception) -> str:
    return json.dumps(
        {"ok": False, "error_type": type(exc).__name__, "message": str(exc)},
        ensure_ascii=False,
    )


class _PathOnly(BaseModel):
    relative_path: str


class _SkillName(BaseModel):
    skill_name: str = Field(description="accessibility or seo")


class _FindingPayload(BaseModel):
    id: str
    severity: str
    category: str
    message: str
    evidence: str = ""
    suggested_fix: str = ""
    repairable: bool = False


class _FinalizePayload(BaseModel):
    score: int = Field(ge=0, le=100)
    summary: str = ""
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


def build_quality_tools(ctx: QualityToolContext) -> list[StructuredTool]:
    """Read-only audit evidence tools + structured quality report writer only."""

    def read_build_report() -> str:
        try:
            return _ok(build_report=to_json_dict(ctx.build_report))
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def read_dependency_security_report() -> str:
        try:
            path = "reports/dependency-security-report.json"
            data = ctx.workspace.read_json(ctx.project_id, path)
            return _ok(relative_path=path, report=data)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def read_browser_audit_report() -> str:
        try:
            path = "reports/browser-audit-report.json"
            data = ctx.workspace.read_json(ctx.project_id, path)
            return _ok(relative_path=path, report=data)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def read_accessibility_report() -> str:
        try:
            path = "reports/browser/accessibility-report.json"
            data = ctx.workspace.read_json(ctx.project_id, path)
            return _ok(relative_path=path, report=data)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def read_seo_report() -> str:
        try:
            path = "reports/browser/seo-report.json"
            data = ctx.workspace.read_json(ctx.project_id, path)
            return _ok(relative_path=path, report=data)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def read_layout_report() -> str:
        try:
            path = "reports/browser/visual-layout-report.json"
            data = ctx.workspace.read_json(ctx.project_id, path)
            return _ok(relative_path=path, report=data)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def read_runtime_report() -> str:
        try:
            path = "reports/browser/runtime-report.json"
            data = ctx.workspace.read_json(ctx.project_id, path)
            return _ok(relative_path=path, report=data)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def read_screenshot_manifest() -> str:
        try:
            path = "reports/browser/screenshot-manifest.json"
            data = ctx.workspace.read_json(ctx.project_id, path)
            return _ok(relative_path=path, manifest=data)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def read_skill_instructions(skill_name: str) -> str:
        try:
            allowed = {"accessibility", "seo"}
            name = skill_name.strip().lower()
            if name not in allowed:
                raise GeneratedAppWriterError(
                    f"Skill not readable by quality review: {skill_name}"
                )
            skill = ctx._skill_loader.load_skill(name)
            ctx.report.skill_evidence_received = True
            return _ok(
                skill_name=skill.metadata.name,
                version=skill.metadata.version,
                tags=skill.metadata.tags,
                path=str(skill.path),
                instructions=skill.body[:8000],
            )
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def read_review_spec(relative_path: str) -> str:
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
                "reports/generated-app-manifest.json",
                "reports/source-review-report.json",
            }
            path = relative_path.replace("\\", "/").lstrip("./")
            if path not in allowed:
                raise GeneratedAppWriterError(f"Spec path not readable by quality review: {path}")
            data = ctx.workspace.read_json(ctx.project_id, path)
            return _ok(relative_path=path, data=data)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def read_generated_file(relative_path: str) -> str:
        try:
            content = ctx.writer.read_text(relative_path)
            excerpt = content if len(content) <= 12000 else content[:12000] + "\n…[truncated]"
            return _ok(relative_path=ctx.writer.normalize(relative_path), content=excerpt)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def list_generated_files() -> str:
        try:
            return _ok(files=ctx.writer.list_files())
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def record_quality_finding(payload: dict[str, Any]) -> str:
        try:
            finding = FinalQualityFinding.model_validate(payload)
            ctx.report.findings = [f for f in ctx.report.findings if f.id != finding.id]
            ctx.report.findings.append(finding)
            return _ok(finding_id=finding.id)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def finalize_quality_review(**kwargs: Any) -> str:
        try:
            payload = _FinalizePayload.model_validate(kwargs)
            ctx.report.score = payload.score
            ctx.report.runtime_correctness = payload.runtime_correctness
            ctx.report.visual_consistency_evidence = payload.visual_consistency_evidence
            ctx.report.responsive_behavior = payload.responsive_behavior
            ctx.report.rtl_correctness = payload.rtl_correctness
            ctx.report.persian_content_quality = payload.persian_content_quality
            ctx.report.accessibility_summary = payload.accessibility_summary
            ctx.report.seo_summary = payload.seo_summary
            ctx.report.design_system_consistency = payload.design_system_consistency
            ctx.report.theme_consistency = payload.theme_consistency
            ctx.report.console_runtime_summary = payload.console_runtime_summary
            ctx.report.dependency_warning_summary = payload.dependency_warning_summary
            ctx.report.delivery_readiness = payload.delivery_readiness or payload.summary
            ctx.report.recompute(
                min_score=ctx.min_score,
                audit_succeeded=ctx.audit_succeeded,
            )
            ctx.workspace.write_json(
                ctx.project_id,
                "reports/final-quality-review.json",
                to_json_dict(ctx.report),
            )
            ctx.events.append(
                "final_quality_review_completed",
                agent_name="code-review",
                artifact="reports/final-quality-review.json",
                metadata={
                    "approved": ctx.report.approved,
                    "score": ctx.report.score,
                    "summary": payload.summary[:240],
                },
            )
            return _ok(
                approved=ctx.report.approved,
                score=ctx.report.score,
                path="reports/final-quality-review.json",
            )
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    tools = [
        StructuredTool.from_function(
            name="read_build_report",
            description="Read the Phase 4 BuildReport.",
            func=read_build_report,
        ),
        StructuredTool.from_function(
            name="read_dependency_security_report",
            description="Read dependency security audit report.",
            func=read_dependency_security_report,
        ),
        StructuredTool.from_function(
            name="read_browser_audit_report",
            description="Read BrowserAuditReport summary.",
            func=read_browser_audit_report,
        ),
        StructuredTool.from_function(
            name="read_accessibility_report",
            description="Read accessibility (axe) report.",
            func=read_accessibility_report,
        ),
        StructuredTool.from_function(
            name="read_seo_report",
            description="Read on-page SEO report.",
            func=read_seo_report,
        ),
        StructuredTool.from_function(
            name="read_layout_report",
            description="Read visual layout report.",
            func=read_layout_report,
        ),
        StructuredTool.from_function(
            name="read_runtime_report",
            description="Read browser runtime/console report.",
            func=read_runtime_report,
        ),
        StructuredTool.from_function(
            name="read_screenshot_manifest",
            description="Read screenshot manifest (paths only, not pixels).",
            func=read_screenshot_manifest,
        ),
        StructuredTool.from_function(
            name="read_skill_instructions",
            description="Load accessibility or seo skill instructions.",
            func=lambda skill_name: read_skill_instructions(skill_name),
            args_schema=_SkillName,
        ),
        StructuredTool.from_function(
            name="read_review_spec",
            description="Read an allowed specs/reports JSON artifact.",
            func=lambda relative_path: read_review_spec(relative_path),
            args_schema=_PathOnly,
        ),
        StructuredTool.from_function(
            name="list_generated_files",
            description="List generated-app relative file paths.",
            func=list_generated_files,
        ),
        StructuredTool.from_function(
            name="read_generated_file",
            description="Read a generated-app source file (read-only).",
            func=lambda relative_path: read_generated_file(relative_path),
            args_schema=_PathOnly,
        ),
        StructuredTool.from_function(
            name="record_quality_finding",
            description="Record one structured FinalQualityFinding.",
            func=lambda **kwargs: record_quality_finding(kwargs),
            args_schema=_FindingPayload,
        ),
        StructuredTool.from_function(
            name="finalize_quality_review",
            description="Persist FinalQualityReviewReport (only write allowed).",
            func=lambda **kwargs: finalize_quality_review(**kwargs),
            args_schema=_FinalizePayload,
        ),
    ]
    return tools


def assert_quality_tools_readonly(tools: list[StructuredTool]) -> None:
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
        raise AssertionError(f"Quality tools must be read-only; found {overlap}")


# Re-export for type checkers
_ = (
    AccessibilityReport,
    BrowserAuditReport,
    DependencySecurityReport,
    RuntimeReport,
    SEOReport,
    ScreenshotManifest,
    VisualLayoutReport,
)
