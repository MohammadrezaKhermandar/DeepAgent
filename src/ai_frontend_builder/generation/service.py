"""Phase 3 GenerationService — scaffold + real frontend-developer delegation."""

from __future__ import annotations

import secrets
from typing import Any

from deepagents import (
    GeneralPurposeSubagentProfile,
    HarnessProfile,
    create_deep_agent,
    register_harness_profile,
)
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI

from ai_frontend_builder.agents.mock_scripts import build_generation_scripted_models
from ai_frontend_builder.contracts.enums import TodoStatus, WorkflowPhase
from ai_frontend_builder.contracts.models import (
    BrandingSpec,
    ComponentManifest,
    DesignTokenSpec,
    FrontendGenerationResult,
    FrontendReadinessReport,
    GeneratedAppManifest,
    GenerationPlan,
    MotionSpec,
    PageSpec,
    RequirementsSpec,
    ReviewReport,
    to_json_dict,
    utc_now,
)
from ai_frontend_builder.errors import (
    InvalidArtifactError,
    MissingArtifactError,
    UnsupportedModelConfigError,
)
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.generation.planner import build_generation_plan
from ai_frontend_builder.generation.scaffolder import NextProjectScaffolder
from ai_frontend_builder.generation.tools import GenerationToolContext, build_generation_tools
from ai_frontend_builder.generation.validator import StaticGeneratedAppValidator
from ai_frontend_builder.generation.writer import PROTECTED_FILES, GeneratedAppWriter
from ai_frontend_builder.memory.checkpoints import CheckpointRepository
from ai_frontend_builder.memory.project_memory import ProjectMemoryStore
from ai_frontend_builder.memory.todo_plan import TodoPlanService
from ai_frontend_builder.tools.artifacts import require_valid_artifact_file
from ai_frontend_builder.tools.event_logger import EventLogger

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

GENERATION_SYSTEM_PROMPT = """You are the Generation Coordinator for Phase 3.

Required sequence:
1. Read the generation plan.
2. Delegate product-specific Next.js pages and section components to frontend-developer via task.
3. Do not overwrite protected scaffold files.
4. Ensure finalize_generated_manifest succeeds.
5. Finish with a short Persian/English summary.

Never call shell/execute. Never invent absolute paths.
"""

FD_GENERATION_PROMPT = """You are the frontend-developer specialist for Phase 3.

Responsibility:
- Read validated specs and the GenerationPlan.
- Write product-specific routes, sections, loading/error states under generated-app/.
- Register routes and components.
- Finalize the GeneratedAppManifest.

Forbidden:
- Overwrite protected scaffold files (package.json, layout.tsx, globals.css, etc.).
- Use unrestricted shell or absolute paths.
- Leave TODO/Lorem Ipsum placeholders.
- Invent routes not present in the plan.

Use only generation-scoped tools.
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


class GenerationService:
    """Hybrid deterministic scaffolder + agentic frontend-developer generation."""

    def __init__(
        self,
        workspace: WorkspaceManager,
        *,
        mock_model: bool = False,
        model_name: str | None = None,
        openai_api_key: str | None = None,
        settings_model: str | None = None,
    ) -> None:
        self.workspace = workspace
        self.mock_model = mock_model
        self.model_name = model_name
        self.openai_api_key = openai_api_key
        self.settings_model = settings_model
        self.plans = TodoPlanService(workspace)
        self.memory_store = ProjectMemoryStore(workspace)

    def load_validated_specs(self, project_id: str) -> dict[str, Any]:
        required = [
            ("input/brief.md", None),
            ("specs/requirements.json", "requirements"),
            ("specs/pages.json", "pages"),
            ("specs/design-tokens.json", "tokens"),
            ("specs/branding.json", "branding"),
            ("specs/components.json", "components"),
            ("specs/motion.json", "motion"),
            ("reports/frontend-readiness.json", "readiness"),
            ("reports/review-report.json", "review"),
        ]
        out: dict[str, Any] = {}
        for rel, key in required:
            if key is None:
                if not self.workspace.exists(project_id, rel):
                    raise MissingArtifactError(f"Missing required artifact: {rel}")
                out["brief"] = self.workspace.read_text(project_id, rel)
                continue
            data = require_valid_artifact_file(
                exists=self.workspace.exists(project_id, rel),
                relative=rel,
                reader=lambda r=rel: self.workspace.read_json(project_id, r),
            )
            out[key] = data

        requirements = RequirementsSpec.model_validate(out["requirements"])
        pages = [PageSpec.model_validate(p) for p in out["pages"]]
        tokens = [DesignTokenSpec.model_validate(t) for t in out["tokens"]]
        branding = BrandingSpec.model_validate(out["branding"])
        components = ComponentManifest.model_validate(out["components"])
        motion = [MotionSpec.model_validate(m) for m in out["motion"]]
        readiness = FrontendReadinessReport.model_validate(out["readiness"])
        review = ReviewReport.model_validate(out["review"])

        if not pages:
            raise InvalidArtifactError("No pages available for generation.")
        if not readiness.ready:
            raise InvalidArtifactError("Frontend readiness is false; generation blocked.")
        review.recompute_blocking()
        if review.blocking_count > 0:
            raise InvalidArtifactError(
                f"Specification review has {review.blocking_count} blocking issue(s)."
            )
        if not tokens:
            raise InvalidArtifactError("Mandatory design tokens are missing.")
        known = {c.name for c in components.components}
        for page in pages:
            for name in page.components:
                if name not in known:
                    raise InvalidArtifactError(
                        f"Unresolved component reference '{name}' on page '{page.id}'."
                    )

        return {
            "brief": out["brief"],
            "requirements": requirements,
            "pages": pages,
            "tokens": tokens,
            "branding": branding,
            "components": components,
            "motion": motion,
            "readiness": readiness,
            "review": review,
        }

    def generate(
        self,
        project_id: str,
        *,
        run_id: str | None = None,
        thread_id: str | None = None,
        regenerate: bool = False,
    ) -> FrontendGenerationResult:
        _ensure_harness()
        pid = WorkspaceManager.normalize_project_id(project_id)
        specs = self.load_validated_specs(pid)
        memory = self.memory_store.load(pid)
        tid = thread_id or memory.thread_id or f"thread-{secrets.token_hex(8)}"
        rid = run_id or f"run-{secrets.token_hex(8)}"
        memory.thread_id = tid
        memory.last_run_id = rid
        self.memory_store.save(memory)

        logger = EventLogger(self.workspace, pid, run_id=rid, thread_id=tid)
        event = "regeneration_started" if regenerate else "generation_started"
        logger.append(event, agent_name="coordinator")

        plan = build_generation_plan(
            project_id=pid,
            requirements=specs["requirements"],
            pages=specs["pages"],
            branding=specs["branding"],
            components=specs["components"],
        )
        self.workspace.write_json(pid, "reports/generation-plan.json", to_json_dict(plan))
        logger.append(
            "generation_plan_created",
            artifact="reports/generation-plan.json",
            metadata={"routes": len(plan.routes), "shell": plan.shell_layout},
        )

        writer = GeneratedAppWriter(self.workspace, pid)
        todo = self.plans.load(pid)
        self.plans.transition(
            todo,
            "frontend-developer",
            TodoStatus.IN_PROGRESS,
            phase=WorkflowPhase.FRONTEND_DEVELOPMENT,
        )

        scaffolder = NextProjectScaffolder(writer)
        scaffold_files = scaffolder.scaffold(
            plan,
            requirements=specs["requirements"],
            branding=specs["branding"],
            tokens=specs["tokens"],
        )
        logger.append(
            "scaffold_created",
            metadata={"files": len(scaffold_files)},
        )

        manifest = GeneratedAppManifest(
            project_id=pid,
            shell_layout=plan.shell_layout,
            template_version=plan.template_version,
            files=list(scaffold_files),
            protected_files=sorted(PROTECTED_FILES),
        )

        # Idempotency: keep valid agent-owned files unless regenerate
        if not regenerate and self.workspace.exists(pid, "reports/generated-app-manifest.json"):
            try:
                existing = GeneratedAppManifest.model_validate(
                    self.workspace.read_json(pid, "reports/generated-app-manifest.json")
                )
                for entry in existing.files:
                    if entry.generated_by != "frontend-developer":
                        continue
                    if (
                        writer.exists(entry.relative_path)
                        and writer.sha256_of(entry.relative_path) == entry.content_sha256
                        and not any(
                            f.relative_path == entry.relative_path for f in manifest.files
                        )
                    ):
                        manifest.files.append(entry)
                for route in existing.routes:
                    if writer.exists(route.source_file) and not any(
                        r.route == route.route for r in manifest.routes
                    ):
                        manifest.routes.append(route)
                for comp in existing.components:
                    if writer.exists(comp.relative_path) and not any(
                        c.id == comp.id for c in manifest.components
                    ):
                        manifest.components.append(comp)
            except Exception:  # noqa: BLE001 — resume best-effort
                pass

        missing_routes = [
            r for r in plan.routes if not writer.exists(r.source_file) or regenerate
        ]
        if missing_routes or regenerate or not manifest.routes:
            logger.append(
                "frontend_generation_delegated",
                agent_name="frontend-developer",
            )
            self._invoke_frontend_developer(
                project_id=pid,
                run_id=rid,
                thread_id=tid,
                plan=plan,
                manifest=manifest,
                writer=writer,
                pages=specs["pages"],
            )
        else:
            # All routes exist from prior valid generation — still persist manifest
            manifest.updated_at = utc_now()
            self.workspace.write_json(
                pid, "reports/generated-app-manifest.json", to_json_dict(manifest)
            )

        if not self.workspace.exists(pid, "reports/generated-app-manifest.json"):
            self.workspace.write_json(
                pid, "reports/generated-app-manifest.json", to_json_dict(manifest)
            )
        manifest = GeneratedAppManifest.model_validate(
            self.workspace.read_json(pid, "reports/generated-app-manifest.json")
        )

        logger.append("static_validation_started")
        validator = StaticGeneratedAppValidator(writer)
        report = validator.validate(project_id=pid, plan=plan, manifest=manifest)
        self.workspace.write_json(
            pid, "reports/static-validation.json", to_json_dict(report)
        )
        logger.append(
            "static_validation_completed",
            metadata={"passed": report.passed, "blocking": report.blocking_count},
        )

        if report.passed:
            self.plans.transition(
                todo,
                "frontend-developer",
                TodoStatus.DONE,
                artifact_path="generated-app/",
                phase=WorkflowPhase.FRONTEND_DEVELOPMENT,
            )
            memory = self.memory_store.load(pid)
            if "frontend-developer" not in memory.completed_agents:
                memory.completed_agents.append("frontend-developer")
            memory.completed_artifacts.append("generated-app/")
            memory.artifact_refs["generated_app"] = "generated-app/"
            memory.artifact_refs["generation_plan"] = "reports/generation-plan.json"
            memory.artifact_refs["generated_manifest"] = "reports/generated-app-manifest.json"
            memory.artifact_refs["static_validation"] = "reports/static-validation.json"
            memory.stable_decisions.append(f"shell_layout={plan.shell_layout}")
            memory.current_phase = WorkflowPhase.FRONTEND_DEVELOPMENT
            self.memory_store.save(memory)
            from ai_frontend_builder.context.summary import ContextSummaryService

            ContextSummaryService(self.workspace).write(
                pid,
                product_name=specs["branding"].brand_name,
                plan=self.plans.load(pid),
                memory=memory,
                blockers=[],
                next_stage="validation",
            )
            logger.append("generation_completed", metadata={"routes": len(plan.routes)})
        else:
            self.plans.transition(
                todo,
                "frontend-developer",
                TodoStatus.FAILED,
                error=f"Static validation failed: {report.blocking_count} blocking",
                phase=WorkflowPhase.FAILED,
            )
            logger.append(
                "generation_failed",
                metadata={"blocking": report.blocking_count},
            )

        return FrontendGenerationResult(
            project_id=pid,
            run_id=rid,
            generated_app_path=str(writer.root),
            manifest_path="reports/generated-app-manifest.json",
            plan_path="reports/generation-plan.json",
            routes_count=len(manifest.routes),
            components_count=len(manifest.components),
            files_count=len(writer.list_files()),
            validation_passed=report.passed,
            blocking_findings=report.blocking_count,
        )

    def _invoke_frontend_developer(
        self,
        *,
        project_id: str,
        run_id: str,
        thread_id: str,
        plan: GenerationPlan,
        manifest: GeneratedAppManifest,
        writer: GeneratedAppWriter,
        pages: list[PageSpec],
    ) -> None:
        tool_ctx = GenerationToolContext(
            self.workspace,
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
            writer=writer,
            plan=plan,
            manifest=manifest,
        )
        tools = build_generation_tools(tool_ctx)
        if self.mock_model:
            models = build_generation_scripted_models(plan=plan, pages=pages)
            coord_model = models["coordinator"]
            fd_model = models["frontend-developer"]
        else:
            if not self.openai_api_key or not (self.model_name or self.settings_model):
                raise UnsupportedModelConfigError(
                    "Real generation requires OPENAI_API_KEY and OPENAI_MODEL/--model."
                )
            model_id = self.model_name or self.settings_model
            chat = ChatOpenAI(model=model_id, api_key=self.openai_api_key)
            coord_model = chat
            fd_model = chat

        subagents = [
            {
                "name": "frontend-developer",
                "description": "Generate product-specific Next.js pages and components.",
                "system_prompt": FD_GENERATION_PROMPT,
                "tools": tools,
                "model": fd_model,
            }
        ]
        checkpoints = CheckpointRepository(self.workspace, project_id)
        try:
            checkpointer = checkpoints.open()
            graph = create_deep_agent(
                model=coord_model,
                tools=tools,  # coordinator can also inspect plan
                system_prompt=GENERATION_SYSTEM_PROMPT,
                subagents=subagents,
                checkpointer=checkpointer,
                name="generation-coordinator",
            )
            graph.invoke(
                {
                    "messages": [
                        HumanMessage(
                            content=(
                                f"Generate the Next.js application for project {project_id}. "
                                f"Routes: {[r.route for r in plan.routes]}. "
                                "Delegate to frontend-developer via the task tool."
                            )
                        )
                    ]
                },
                config={"configurable": {"thread_id": f"{thread_id}-gen"}},
            )
            # Persist in-memory manifest mutations from tools
            tool_ctx.manifest.updated_at = utc_now()
            self.workspace.write_json(
                project_id,
                "reports/generated-app-manifest.json",
                to_json_dict(tool_ctx.manifest),
            )
        finally:
            checkpoints.close()
