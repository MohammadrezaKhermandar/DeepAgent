"""Narrowly scoped repair tools for frontend-developer (agent-owned files only)."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from ai_frontend_builder.contracts.enums import FileOwner
from ai_frontend_builder.contracts.models import (
    GeneratedAppFile,
    GeneratedAppManifest,
    RepairAction,
    SourceReviewFinding,
    SourceReviewReport,
    to_json_dict,
    utc_now,
)
from ai_frontend_builder.errors import RepairOwnershipError
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.generation.writer import (
    PROTECTED_FILES,
    GeneratedAppWriter,
    GeneratedAppWriterError,
)
from ai_frontend_builder.tools.event_logger import EventLogger


class RepairToolContext:
    def __init__(
        self,
        workspace: WorkspaceManager,
        *,
        project_id: str,
        run_id: str,
        thread_id: str | None,
        findings: list[SourceReviewFinding],
        iteration: int,
    ) -> None:
        self.workspace = workspace
        self.project_id = project_id
        self.run_id = run_id
        self.thread_id = thread_id
        self.findings = {f.id: f for f in findings}
        self.iteration = iteration
        self.writer = GeneratedAppWriter(workspace, project_id)
        self.events = EventLogger(
            workspace, project_id, run_id=run_id, thread_id=thread_id
        )
        self.actions: list[RepairAction] = []
        self.files_changed: list[str] = []
        self.finalized = False


def _ok(**payload: Any) -> str:
    return json.dumps({"ok": True, **payload}, ensure_ascii=False)


def _err(exc: Exception) -> str:
    return json.dumps(
        {"ok": False, "error_type": type(exc).__name__, "message": str(exc)},
        ensure_ascii=False,
    )


def _load_manifest(ctx: RepairToolContext) -> GeneratedAppManifest:
    return GeneratedAppManifest.model_validate(
        ctx.workspace.read_json(ctx.project_id, "reports/generated-app-manifest.json")
    )


def _file_owner(relative: str, manifest: GeneratedAppManifest) -> FileOwner:
    rel = relative.replace("\\", "/").lstrip("./")
    if rel in PROTECTED_FILES or rel in manifest.protected_files:
        return FileOwner.PROTECTED
    for entry in manifest.files:
        if entry.relative_path == rel:
            return FileOwner.PROTECTED if entry.protected else FileOwner.AGENT
    if rel in PROTECTED_FILES:
        return FileOwner.PROTECTED
    return FileOwner.AGENT


def _update_manifest_hash(
    ctx: RepairToolContext, relative: str, content: str
) -> None:
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    manifest = _load_manifest(ctx)
    updated: list[GeneratedAppFile] = []
    found = False
    for entry in manifest.files:
        if entry.relative_path == relative:
            found = True
            updated.append(
                entry.model_copy(
                    update={
                        "content_sha256": digest,
                        "size_bytes": len(content.encode("utf-8")),
                        "generated_by": "frontend-developer",
                    }
                )
            )
        else:
            updated.append(entry)
    if not found:
        updated.append(
            GeneratedAppFile(
                relative_path=relative,
                category="repair",
                generated_by="frontend-developer",
                protected=False,
                content_sha256=digest,
                size_bytes=len(content.encode("utf-8")),
            )
        )
    manifest.files = updated
    manifest.updated_at = utc_now()
    ctx.workspace.write_json(
        ctx.project_id, "reports/generated-app-manifest.json", to_json_dict(manifest)
    )


class _FindingId(BaseModel):
    finding_id: str


class _PathOnly(BaseModel):
    relative_path: str


class _ReplaceSource(BaseModel):
    relative_path: str
    content: str
    expected_sha256: str = Field(
        description="Current file SHA-256; replacement rejected if mismatched."
    )
    finding_id: str | None = None


class _FinalizeRepair(BaseModel):
    summary: str = ""


def build_repair_tools(ctx: RepairToolContext) -> list[StructuredTool]:
    def read_repair_finding(finding_id: str) -> str:
        try:
            finding = ctx.findings.get(finding_id)
            if finding is None:
                raise KeyError(f"Unknown finding: {finding_id}")
            return _ok(finding=to_json_dict(finding))
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def list_repairable_files() -> str:
        try:
            manifest = _load_manifest(ctx)
            repairable = []
            for entry in manifest.files:
                if entry.protected or entry.relative_path in PROTECTED_FILES:
                    continue
                repairable.append(entry.relative_path)
            # Also include agent-owned findings paths.
            for finding in ctx.findings.values():
                if (
                    finding.repairable
                    and finding.relative_path not in repairable
                    and finding.relative_path not in PROTECTED_FILES
                ):
                    repairable.append(finding.relative_path)
            return _ok(files=sorted(set(repairable)))
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def read_agent_owned_source(relative_path: str) -> str:
        try:
            rel = ctx.writer.normalize(relative_path)
            if ctx.writer.is_protected(rel):
                raise RepairOwnershipError(
                    f"Protected file cannot be read for repair mutation tooling: {rel}"
                )
            content = ctx.writer.read_text(rel)
            digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
            return _ok(relative_path=rel, content=content, sha256=digest)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def replace_agent_owned_source(
        relative_path: str,
        content: str,
        expected_sha256: str,
        finding_id: str | None = None,
    ) -> str:
        try:
            rel = ctx.writer.normalize(relative_path)
            manifest = _load_manifest(ctx)
            owner = _file_owner(rel, manifest)
            if owner == FileOwner.PROTECTED or ctx.writer.is_protected(rel):
                raise RepairOwnershipError(
                    f"Protected file cannot be repaired by frontend-developer: {rel}"
                )
            if ctx.writer.exists(rel):
                current = ctx.writer.read_text(rel)
                current_hash = hashlib.sha256(current.encode("utf-8")).hexdigest()
                if current_hash != expected_sha256:
                    raise GeneratedAppWriterError(
                        f"Stale file hash for {rel}: expected {expected_sha256}, got {current_hash}"
                    )
            elif expected_sha256 not in {"", "0" * 64}:
                raise GeneratedAppWriterError(
                    f"File does not exist but expected_sha256 was provided for {rel}"
                )

            meta = ctx.writer.write_text(
                rel, content, allow_protected=False, generated_by="frontend-developer"
            )
            _update_manifest_hash(ctx, rel, content)
            action = RepairAction(
                finding_id=finding_id or "",
                relative_path=rel,
                action="replace",
                previous_sha256=expected_sha256,
                new_sha256=meta.content_sha256,
                succeeded=True,
            )
            ctx.actions.append(action)
            if rel not in ctx.files_changed:
                ctx.files_changed.append(rel)
            ctx.events.append(
                "source_file_repaired",
                agent_name="frontend-developer",
                metadata={"relative_path": rel, "finding_id": finding_id},
            )
            return _ok(relative_path=rel, sha256=meta.content_sha256)
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def apply_validated_agent_patch(
        relative_path: str,
        content: str,
        expected_sha256: str,
        finding_id: str | None = None,
    ) -> str:
        # Complete validated file replacement is the supported patch strategy.
        return replace_agent_owned_source(
            relative_path, content, expected_sha256, finding_id
        )

    def finalize_repair_iteration(summary: str = "") -> str:
        try:
            ctx.finalized = True
            ctx.events.append(
                "repair_iteration_completed",
                agent_name="frontend-developer",
                metadata={
                    "iteration": ctx.iteration,
                    "files_changed": list(ctx.files_changed),
                    "summary": summary[:240],
                },
            )
            return _ok(
                iteration=ctx.iteration,
                files_changed=ctx.files_changed,
                actions=[to_json_dict(a) for a in ctx.actions],
            )
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    return [
        StructuredTool.from_function(
            name="read_repair_finding",
            description="Read one selected SourceReviewFinding.",
            func=lambda finding_id: read_repair_finding(finding_id),
            args_schema=_FindingId,
        ),
        StructuredTool.from_function(
            name="list_repairable_files",
            description="List agent-owned generated-app paths eligible for repair.",
            func=list_repairable_files,
        ),
        StructuredTool.from_function(
            name="read_agent_owned_source",
            description="Read an agent-owned source file with its current SHA-256.",
            func=lambda relative_path: read_agent_owned_source(relative_path),
            args_schema=_PathOnly,
        ),
        StructuredTool.from_function(
            name="replace_agent_owned_source",
            description="Replace an agent-owned file when expected_sha256 matches.",
            func=lambda **kwargs: replace_agent_owned_source(**kwargs),
            args_schema=_ReplaceSource,
        ),
        StructuredTool.from_function(
            name="apply_validated_agent_patch",
            description="Apply a validated full-file replacement (strict ownership).",
            func=lambda **kwargs: apply_validated_agent_patch(**kwargs),
            args_schema=_ReplaceSource,
        ),
        StructuredTool.from_function(
            name="finalize_repair_iteration",
            description="Mark the current repair iteration complete.",
            func=lambda summary="": finalize_repair_iteration(summary),
            args_schema=_FinalizeRepair,
        ),
    ]


def load_source_review(
    workspace: WorkspaceManager, project_id: str
) -> SourceReviewReport | None:
    if not workspace.exists(project_id, "reports/source-review-report.json"):
        return None
    return SourceReviewReport.model_validate(
        workspace.read_json(project_id, "reports/source-review-report.json")
    )
