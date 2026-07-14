"""Generation-scoped tools for the frontend-developer sub-agent."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from ai_frontend_builder.contracts.models import (
    GeneratedAppFile,
    GeneratedAppManifest,
    GeneratedComponent,
    GeneratedRoute,
    GenerationPlan,
    to_json_dict,
    utc_now,
)
from ai_frontend_builder.filesystem.workspace import WorkspaceError, WorkspaceManager
from ai_frontend_builder.generation.writer import GeneratedAppWriter, GeneratedAppWriterError
from ai_frontend_builder.tools.event_logger import EventLogger


class GenerationToolContext:
    def __init__(
        self,
        workspace: WorkspaceManager,
        *,
        project_id: str,
        run_id: str,
        thread_id: str,
        writer: GeneratedAppWriter,
        plan: GenerationPlan,
        manifest: GeneratedAppManifest,
    ) -> None:
        self.workspace = workspace
        self.project_id = project_id
        self.run_id = run_id
        self.thread_id = thread_id
        self.writer = writer
        self.plan = plan
        self.manifest = manifest
        self.events = EventLogger(
            workspace, project_id, run_id=run_id, thread_id=thread_id
        )


def _ok(**payload: Any) -> str:
    return json.dumps({"ok": True, **payload}, ensure_ascii=False)


def _err(exc: Exception) -> str:
    return json.dumps(
        {"ok": False, "error_type": type(exc).__name__, "message": str(exc)},
        ensure_ascii=False,
    )


class _SpecName(BaseModel):
    spec_name: str = Field(
        description="One of: requirements, pages, design-tokens, branding, components, motion, plan"
    )


class _WriteSource(BaseModel):
    relative_path: str
    content: str
    category: str = "page"
    component_id: str | None = None
    component_name: str | None = None
    client_required: bool = False


class _PathOnly(BaseModel):
    relative_path: str


class _RegisterRoute(BaseModel):
    route: str
    source_file: str
    title_fa: str
    components_json: str = "[]"
    has_loading_state: bool = False
    has_error_state: bool = False
    has_empty_state: bool = False


class _RegisterComponent(BaseModel):
    id: str
    name: str
    relative_path: str
    client_required: bool = False


def build_generation_tools(ctx: GenerationToolContext) -> list[StructuredTool]:
    def read_validated_spec(spec_name: str) -> str:
        try:
            mapping = {
                "requirements": "specs/requirements.json",
                "pages": "specs/pages.json",
                "design-tokens": "specs/design-tokens.json",
                "branding": "specs/branding.json",
                "components": "specs/components.json",
                "motion": "specs/motion.json",
                "plan": "reports/generation-plan.json",
            }
            if spec_name not in mapping:
                raise ValueError(f"Unknown spec_name: {spec_name}")
            data = ctx.workspace.read_json(ctx.project_id, mapping[spec_name])
            return _ok(spec_name=spec_name, data=data)
        except (WorkspaceError, ValueError, OSError) as exc:
            return _err(exc)

    def read_generation_plan() -> str:
        try:
            return _ok(plan=to_json_dict(ctx.plan))
        except Exception as exc:  # noqa: BLE001
            return _err(exc)

    def write_generated_source_file(
        relative_path: str,
        content: str,
        category: str = "page",
        component_id: str | None = None,
        component_name: str | None = None,
        client_required: bool = False,
    ) -> str:
        try:
            meta = ctx.writer.write_text(
                relative_path,
                content,
                allow_protected=False,
                generated_by="frontend-developer",
            )
            # Upsert file entry
            ctx.manifest.files = [
                f for f in ctx.manifest.files if f.relative_path != meta.relative_path
            ]
            ctx.manifest.files.append(
                GeneratedAppFile(
                    relative_path=meta.relative_path,
                    category=category,
                    generated_by="frontend-developer",
                    protected=False,
                    content_sha256=meta.content_sha256,
                    size_bytes=meta.size_bytes,
                )
            )
            if component_id and component_name:
                ctx.manifest.components = [
                    c for c in ctx.manifest.components if c.id != component_id
                ]
                ctx.manifest.components.append(
                    GeneratedComponent(
                        id=component_id,
                        name=component_name,
                        relative_path=meta.relative_path,
                        client_required=client_required,
                    )
                )
            ctx.events.append(
                "generated_file_written",
                agent_name="frontend-developer",
                artifact=meta.relative_path,
                metadata={"category": category, "bytes": meta.size_bytes},
            )
            return _ok(relative_path=meta.relative_path, sha256=meta.content_sha256)
        except (GeneratedAppWriterError, WorkspaceError, ValueError) as exc:
            return _err(exc)

    def list_generated_source_files() -> str:
        try:
            return _ok(files=ctx.writer.list_files())
        except GeneratedAppWriterError as exc:
            return _err(exc)

    def read_generated_source_file(relative_path: str) -> str:
        try:
            return _ok(relative_path=relative_path, content=ctx.writer.read_text(relative_path))
        except GeneratedAppWriterError as exc:
            return _err(exc)

    def register_generated_route(
        route: str,
        source_file: str,
        title_fa: str,
        components_json: str = "[]",
        has_loading_state: bool = False,
        has_error_state: bool = False,
        has_empty_state: bool = False,
    ) -> str:
        try:
            components = json.loads(components_json)
            if not isinstance(components, list):
                raise ValueError("components_json must be a JSON array")
            if not ctx.writer.exists(source_file):
                raise GeneratedAppWriterError(
                    f"Cannot register route before source exists: {source_file}"
                )
            ctx.manifest.routes = [r for r in ctx.manifest.routes if r.route != route]
            ctx.manifest.routes.append(
                GeneratedRoute(
                    route=route,
                    source_file=source_file,
                    title_fa=title_fa,
                    components=[str(c) for c in components],
                    has_loading_state=has_loading_state,
                    has_error_state=has_error_state,
                    has_empty_state=has_empty_state,
                )
            )
            ctx.events.append(
                "generated_route_registered",
                agent_name="frontend-developer",
                artifact=source_file,
                metadata={"route": route},
            )
            return _ok(route=route, source_file=source_file)
        except (GeneratedAppWriterError, ValueError, json.JSONDecodeError) as exc:
            return _err(exc)

    def register_generated_component(
        id: str,
        name: str,
        relative_path: str,
        client_required: bool = False,
    ) -> str:
        try:
            if not ctx.writer.exists(relative_path):
                raise GeneratedAppWriterError(
                    f"Cannot register component before file exists: {relative_path}"
                )
            ctx.manifest.components = [c for c in ctx.manifest.components if c.id != id]
            ctx.manifest.components.append(
                GeneratedComponent(
                    id=id,
                    name=name,
                    relative_path=relative_path,
                    client_required=client_required,
                )
            )
            ctx.events.append(
                "generated_component_registered",
                agent_name="frontend-developer",
                artifact=relative_path,
                metadata={"id": id, "name": name},
            )
            return _ok(id=id, relative_path=relative_path)
        except GeneratedAppWriterError as exc:
            return _err(exc)

    def finalize_generated_manifest() -> str:
        try:
            expected = {r.route for r in ctx.plan.routes}
            registered = {r.route for r in ctx.manifest.routes}
            missing = sorted(expected - registered)
            if missing:
                raise GeneratedAppWriterError(
                    f"Cannot finalize manifest; missing routes: {missing}"
                )
            for route in ctx.manifest.routes:
                if not ctx.writer.exists(route.source_file):
                    raise GeneratedAppWriterError(
                        f"Route source missing at finalize: {route.source_file}"
                    )
            # Ensure all agent files listed exist in writer
            for entry in list(ctx.manifest.files):
                if entry.generated_by == "frontend-developer" and not ctx.writer.exists(
                    entry.relative_path
                ):
                    raise GeneratedAppWriterError(
                        f"Manifest file missing: {entry.relative_path}"
                    )
            ctx.manifest.updated_at = utc_now()
            ctx.workspace.write_json(
                ctx.project_id,
                "reports/generated-app-manifest.json",
                to_json_dict(ctx.manifest),
            )
            ctx.events.append(
                "manifest_created",
                agent_name="frontend-developer",
                artifact="reports/generated-app-manifest.json",
                metadata={
                    "files": len(ctx.manifest.files),
                    "routes": len(ctx.manifest.routes),
                },
            )
            return _ok(path="reports/generated-app-manifest.json")
        except (GeneratedAppWriterError, WorkspaceError, OSError) as exc:
            return _err(exc)

    return [
        StructuredTool.from_function(
            name="read_validated_spec",
            description="Read a validated Phase 2 specification JSON artifact.",
            func=read_validated_spec,
            args_schema=_SpecName,
        ),
        StructuredTool.from_function(
            name="read_generation_plan",
            description="Read the GenerationPlan for this project.",
            func=read_generation_plan,
        ),
        StructuredTool.from_function(
            name="write_generated_source_file",
            description=(
                "Write a non-protected source file under generated-app/. "
                "Protected scaffold files cannot be overwritten."
            ),
            func=write_generated_source_file,
            args_schema=_WriteSource,
        ),
        StructuredTool.from_function(
            name="list_generated_source_files",
            description="List files currently under generated-app/.",
            func=list_generated_source_files,
        ),
        StructuredTool.from_function(
            name="read_generated_source_file",
            description="Read a generated source file relative to generated-app/.",
            func=read_generated_source_file,
            args_schema=_PathOnly,
        ),
        StructuredTool.from_function(
            name="register_generated_route",
            description="Register a generated route after its page file exists.",
            func=register_generated_route,
            args_schema=_RegisterRoute,
        ),
        StructuredTool.from_function(
            name="register_generated_component",
            description="Register a generated component after its file exists.",
            func=register_generated_component,
            args_schema=_RegisterComponent,
        ),
        StructuredTool.from_function(
            name="finalize_generated_manifest",
            description="Persist GeneratedAppManifest after all expected routes exist.",
            func=finalize_generated_manifest,
        ),
    ]
