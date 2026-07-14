"""Project-scoped LangChain tools (WorkspaceManager only; no absolute paths)."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from ai_frontend_builder.contracts.enums import TodoStatus, WorkflowPhase
from ai_frontend_builder.errors import InvalidArtifactError
from ai_frontend_builder.filesystem.workspace import WorkspaceError, WorkspaceManager
from ai_frontend_builder.memory.project_memory import ProjectMemoryStore
from ai_frontend_builder.memory.todo_plan import TodoPlanService
from ai_frontend_builder.tools.artifacts import (
    normalize_artifact_path,
    validate_artifact_payload,
)
from ai_frontend_builder.tools.event_logger import EventLogger


class _RelPathArgs(BaseModel):
    relative_path: str = Field(
        description="Path relative to the active project root (e.g. specs/requirements.json)."
    )


class _WriteArtifactArgs(BaseModel):
    relative_path: str = Field(description="Relative JSON artifact path inside the project.")
    content_json: str = Field(
        description="JSON string payload to validate and persist (UTF-8, ensure_ascii=False)."
    )


class _ValidateArgs(BaseModel):
    relative_path: str = Field(description="Relative JSON artifact path to validate.")


class _TodoUpdateArgs(BaseModel):
    item_id: str = Field(description="Todo item id (e.g. product-analysis).")
    status: str = Field(description="pending|in_progress|done|failed|skipped")
    artifact_path: str | None = Field(default=None, description="Related artifact path.")
    error: str | None = Field(default=None, description="Error message when failed.")
    phase: str | None = Field(default=None, description="Optional WorkflowPhase value.")


class _MemoryUpdateArgs(BaseModel):
    decisions_json: str = Field(
        default="[]",
        description="JSON list of stable decision strings to append.",
    )
    unresolved_questions_json: str = Field(
        default="[]",
        description="JSON list replacing unresolved questions when non-empty array provided.",
    )
    completed_agent: str | None = Field(default=None)
    failed_agent: str | None = Field(default=None)
    completed_artifact: str | None = Field(default=None)
    current_phase: str | None = Field(default=None)
    branding_summary: str | None = Field(default=None)
    page_list_json: str | None = Field(default=None, description="JSON list of page ids.")
    design_token_names_json: str | None = Field(default=None)
    selected_components_json: str | None = Field(default=None)
    artifact_ref_key: str | None = Field(default=None)
    artifact_ref_path: str | None = Field(default=None)


class _ContextSummaryArgs(BaseModel):
    product_name: str = Field(description="Product name for the summary header.")
    blockers_json: str = Field(default="[]", description="JSON list of current blockers.")
    next_stage: str | None = Field(default=None, description="Next expected todo/stage id.")


class _EventArgs(BaseModel):
    event_type: str
    agent_name: str | None = None
    artifact: str | None = None
    duration_ms: int | None = None
    metadata_json: str = Field(default="{}", description="Sanitized metadata as JSON object.")


def _parse_json_list(raw: str, *, field: str) -> list[Any]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{field} must be valid JSON: {exc}") from exc
    if not isinstance(data, list):
        raise ValueError(f"{field} must be a JSON array")
    return data


def _tool_error(exc: Exception) -> str:
    return json.dumps(
        {"ok": False, "error_type": type(exc).__name__, "message": str(exc)},
        ensure_ascii=False,
    )


def _tool_ok(**payload: Any) -> str:
    return json.dumps({"ok": True, **payload}, ensure_ascii=False)


class ProjectToolContext:
    """Shared runtime context for project-scoped tools."""

    def __init__(
        self,
        workspace: WorkspaceManager,
        *,
        project_id: str,
        run_id: str,
        thread_id: str,
    ) -> None:
        self.workspace = workspace
        self.project_id = project_id
        self.run_id = run_id
        self.thread_id = thread_id
        self.plans = TodoPlanService(workspace)
        self.memory_store = ProjectMemoryStore(workspace)
        self.events = EventLogger(
            workspace,
            project_id,
            run_id=run_id,
            thread_id=thread_id,
        )


def build_project_tools(
    ctx: ProjectToolContext,
    *,
    include_coordinator_controls: bool = True,
) -> list[StructuredTool]:
    """Build narrowly scoped tools bound to one project."""

    def read_project_artifact(relative_path: str) -> str:
        try:
            path = normalize_artifact_path(relative_path)
            text = ctx.workspace.read_text(ctx.project_id, path)
            return _tool_ok(relative_path=path, content=text)
        except (WorkspaceError, OSError, FileNotFoundError) as exc:
            return _tool_error(exc)

    def write_project_artifact(relative_path: str, content_json: str) -> str:
        try:
            path = normalize_artifact_path(relative_path)
            # Security check before contract validation so traversal fails first.
            ctx.workspace.resolve_path(ctx.project_id, path)
            try:
                raw = json.loads(content_json)
            except json.JSONDecodeError as exc:
                raise InvalidArtifactError(f"content_json is not valid JSON: {exc}") from exc
            validated = validate_artifact_payload(path, raw)
            ctx.workspace.write_json(ctx.project_id, path, validated)
            ctx.events.append(
                "artifact_written",
                agent_name=None,
                artifact=path,
            )
            return _tool_ok(relative_path=path, bytes=len(content_json))
        except (WorkspaceError, InvalidArtifactError, OSError, ValueError) as exc:
            return _tool_error(exc)

    def validate_project_artifact(relative_path: str) -> str:
        try:
            path = normalize_artifact_path(relative_path)
            if not ctx.workspace.exists(ctx.project_id, path):
                raise InvalidArtifactError(f"Artifact does not exist: {path}")
            raw = ctx.workspace.read_json(ctx.project_id, path)
            validate_artifact_payload(path, raw)
            ctx.events.append("artifact_validated", artifact=path)
            return _tool_ok(relative_path=path, valid=True)
        except (WorkspaceError, InvalidArtifactError, OSError) as exc:
            return _tool_error(exc)

    def list_project_artifacts() -> str:
        try:
            status = ctx.workspace.list_artifact_status(ctx.project_id)
            return _tool_ok(artifacts=status)
        except WorkspaceError as exc:
            return _tool_error(exc)

    def read_project_memory() -> str:
        try:
            memory = ctx.memory_store.load(ctx.project_id)
            return _tool_ok(memory=memory.model_dump(mode="json"))
        except (WorkspaceError, OSError, FileNotFoundError, ValueError) as exc:
            return _tool_error(exc)

    tools: list[StructuredTool] = [
        StructuredTool.from_function(
            name="read_project_artifact",
            description="Read a text/JSON artifact relative to the active project root.",
            func=read_project_artifact,
            args_schema=_RelPathArgs,
        ),
        StructuredTool.from_function(
            name="write_project_artifact",
            description=(
                "Validate JSON against the registered Pydantic contract, then atomically "
                "persist it under the active project root."
            ),
            func=write_project_artifact,
            args_schema=_WriteArtifactArgs,
        ),
        StructuredTool.from_function(
            name="validate_project_artifact",
            description="Validate an existing project JSON artifact against its contract.",
            func=validate_project_artifact,
            args_schema=_ValidateArgs,
        ),
        StructuredTool.from_function(
            name="list_project_artifacts",
            description="List known artifact presence flags for the active project.",
            func=list_project_artifacts,
        ),
        StructuredTool.from_function(
            name="read_project_memory",
            description="Read concise ProjectMemory (decisions, thread_id, completed agents).",
            func=read_project_memory,
        ),
    ]

    if not include_coordinator_controls:
        return tools

    def update_todo_plan(
        item_id: str,
        status: str,
        artifact_path: str | None = None,
        error: str | None = None,
        phase: str | None = None,
    ) -> str:
        try:
            plan = ctx.plans.load(ctx.project_id)
            todo_status = TodoStatus(status)
            wf_phase = WorkflowPhase(phase) if phase else None
            ctx.plans.transition(
                plan,
                item_id,
                todo_status,
                artifact_path=artifact_path,
                error=error,
                phase=wf_phase,
            )
            ctx.events.append(
                "plan_updated",
                agent_name=None,
                artifact=artifact_path,
                metadata={"item_id": item_id, "status": status},
            )
            return _tool_ok(item_id=item_id, status=status)
        except (WorkspaceError, KeyError, ValueError, OSError) as exc:
            return _tool_error(exc)

    def update_project_memory(
        decisions_json: str = "[]",
        unresolved_questions_json: str = "[]",
        completed_agent: str | None = None,
        failed_agent: str | None = None,
        completed_artifact: str | None = None,
        current_phase: str | None = None,
        branding_summary: str | None = None,
        page_list_json: str | None = None,
        design_token_names_json: str | None = None,
        selected_components_json: str | None = None,
        artifact_ref_key: str | None = None,
        artifact_ref_path: str | None = None,
    ) -> str:
        try:
            memory = ctx.memory_store.load(ctx.project_id)
            decisions = _parse_json_list(decisions_json, field="decisions_json")
            for decision in decisions:
                text = str(decision)
                if text and text not in memory.stable_decisions:
                    memory.stable_decisions.append(text)
            # Only replace unresolved questions when the caller overrides the default.
            if unresolved_questions_json != "[]":
                questions = _parse_json_list(
                    unresolved_questions_json, field="unresolved_questions_json"
                )
                memory.unresolved_questions = [str(q) for q in questions]
            if completed_agent and completed_agent not in memory.completed_agents:
                memory.completed_agents.append(completed_agent)
            if failed_agent and failed_agent not in memory.failed_agents:
                memory.failed_agents.append(failed_agent)
            if completed_artifact:
                path = normalize_artifact_path(completed_artifact)
                if path not in memory.completed_artifacts:
                    memory.completed_artifacts.append(path)
            if current_phase:
                memory.current_phase = WorkflowPhase(current_phase)
            if branding_summary is not None:
                memory.branding_summary = branding_summary
            if page_list_json is not None:
                memory.page_list = [str(x) for x in _parse_json_list(page_list_json, field="pages")]
            if design_token_names_json is not None:
                memory.design_token_names = [
                    str(x)
                    for x in _parse_json_list(design_token_names_json, field="design_token_names")
                ]
            if selected_components_json is not None:
                memory.selected_components = [
                    str(x)
                    for x in _parse_json_list(selected_components_json, field="selected_components")
                ]
            if artifact_ref_key and artifact_ref_path:
                memory.artifact_refs[artifact_ref_key] = normalize_artifact_path(artifact_ref_path)
            memory.thread_id = ctx.thread_id
            memory.last_run_id = ctx.run_id
            ctx.memory_store.save(memory)
            ctx.events.append("memory_updated")
            return _tool_ok(project_id=memory.project_id, thread_id=memory.thread_id)
        except (WorkspaceError, ValueError, OSError) as exc:
            return _tool_error(exc)

    def update_context_summary(
        product_name: str,
        blockers_json: str = "[]",
        next_stage: str | None = None,
    ) -> str:
        try:
            from ai_frontend_builder.context.summary import ContextSummaryService

            blockers = [str(x) for x in _parse_json_list(blockers_json, field="blockers_json")]
            plan = ctx.plans.load(ctx.project_id)
            memory = ctx.memory_store.load(ctx.project_id)
            ContextSummaryService(ctx.workspace).write(
                ctx.project_id,
                product_name=product_name,
                plan=plan,
                memory=memory,
                blockers=blockers,
                next_stage=next_stage,
            )
            ctx.memory_store.save(memory)
            ctx.events.append("context_updated", artifact="memory/context-summary.md")
            return _tool_ok(path="memory/context-summary.md")
        except (WorkspaceError, ValueError, OSError) as exc:
            return _tool_error(exc)

    def append_project_event(
        event_type: str,
        agent_name: str | None = None,
        artifact: str | None = None,
        duration_ms: int | None = None,
        metadata_json: str = "{}",
    ) -> str:
        try:
            try:
                metadata = json.loads(metadata_json)
            except json.JSONDecodeError as exc:
                raise ValueError(f"metadata_json must be JSON object: {exc}") from exc
            if not isinstance(metadata, dict):
                raise ValueError("metadata_json must be a JSON object")
            ctx.events.append(
                event_type,
                agent_name=agent_name,
                artifact=artifact,
                duration_ms=duration_ms,
                metadata=metadata,
            )
            return _tool_ok(event_type=event_type)
        except (WorkspaceError, ValueError, OSError) as exc:
            return _tool_error(exc)

    tools.extend(
        [
            StructuredTool.from_function(
                name="update_todo_plan",
                description="Update a Todo Plan item status after validated work (Coordinator).",
                func=update_todo_plan,
                args_schema=_TodoUpdateArgs,
            ),
            StructuredTool.from_function(
                name="update_project_memory",
                description="Update concise ProjectMemory fields (no full transcripts).",
                func=update_project_memory,
                args_schema=_MemoryUpdateArgs,
            ),
            StructuredTool.from_function(
                name="update_context_summary",
                description="Rewrite memory/context-summary.md with paths and decisions only.",
                func=update_context_summary,
                args_schema=_ContextSummaryArgs,
            ),
            StructuredTool.from_function(
                name="append_project_event",
                description="Append a sanitized structured event to logs/events.jsonl.",
                func=append_project_event,
                args_schema=_EventArgs,
            ),
        ]
    )
    return tools
