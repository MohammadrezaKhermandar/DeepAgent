"""CoordinatorService — Phase 2 application entry for real Deep Agents orchestration."""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field

from deepagents import (
    GeneralPurposeSubagentProfile,
    HarnessProfile,
    create_deep_agent,
    register_harness_profile,
)
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI

from ai_frontend_builder.agents.mock_scripts import build_scripted_models
from ai_frontend_builder.agents.subagents import (
    assert_coordinator_not_in_subagents,
    build_deep_agent_subagents,
)
from ai_frontend_builder.config.settings import Settings, get_settings
from ai_frontend_builder.contracts.enums import TodoStatus, WorkflowPhase
from ai_frontend_builder.coordinator.prompts import (
    COORDINATOR_SYSTEM_PROMPT,
    build_run_user_message,
)
from ai_frontend_builder.errors import (
    InvalidProjectStateError,
    ResumeFailureError,
    UnsupportedModelConfigError,
)
from ai_frontend_builder.filesystem.workspace import WorkspaceError, WorkspaceManager
from ai_frontend_builder.memory.checkpoints import CheckpointRepository
from ai_frontend_builder.memory.project_memory import ProjectMemoryStore
from ai_frontend_builder.memory.todo_plan import TodoPlanService
from ai_frontend_builder.tools.artifacts import (
    AGENT_OUTPUT_ARTIFACTS,
    require_valid_artifact_file,
)
from ai_frontend_builder.tools.event_logger import EventLogger
from ai_frontend_builder.tools.project_tools import ProjectToolContext, build_project_tools

# Built-in Deep Agents tools we replace with WorkspaceManager-scoped tools.
# FilesystemMiddleware scaffolding cannot be removed; tools are hidden via harness.
_EXCLUDED_BUILTIN_TOOLS = frozenset(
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

_HARNESS_REGISTERED = False

PHASE2_STAGE_ORDER = (
    "receive-brief",
    "create-workspace",
    "create-plan",
    "product-analysis",
    "design-system",
    "color-branding",
    "ui-components",
    "animation",
    "frontend-developer",
    "code-review",
)


@dataclass
class RunResult:
    project_id: str
    run_id: str
    thread_id: str
    success: bool
    workspace: str
    message: str
    completed_agents: list[str] = field(default_factory=list)
    failed_agents: list[str] = field(default_factory=list)
    used_real_graph: bool = True
    mock_model: bool = False
    generation_passed: bool | None = None
    generated_app_path: str | None = None
    routes_count: int = 0
    files_count: int = 0


@dataclass
class StatusSnapshot:
    project_id: str
    current_phase: str
    todo_done: int
    todo_total: int
    completed_agents: list[str]
    failed_agents: list[str]
    thread_id: str | None
    last_run_id: str | None
    artifact_validation: dict[str, str]
    blockers: list[str]
    workspace: str
    generation_state: str = "not_started"
    routes_generated: int = 0
    files_generated: int = 0
    manifest_present: bool = False
    static_validation_passed: bool | None = None
    blocking_findings: int = 0
    generated_app_path: str | None = None


def _ensure_harness_profile() -> None:
    global _HARNESS_REGISTERED
    if _HARNESS_REGISTERED:
        return
    register_harness_profile(
        "aifb",
        HarnessProfile(
            excluded_tools=_EXCLUDED_BUILTIN_TOOLS,
            general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False),
        ),
    )
    # ChatOpenAI reports provider "openai" — apply the same exclusions for real runs.
    register_harness_profile(
        "openai",
        HarnessProfile(
            excluded_tools=_EXCLUDED_BUILTIN_TOOLS,
            general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False),
        ),
    )
    _HARNESS_REGISTERED = True


def new_thread_id() -> str:
    return f"thread-{secrets.token_hex(8)}"


def new_run_id() -> str:
    return f"run-{secrets.token_hex(8)}"


def abbreviate_id(value: str | None, keep: int = 8) -> str:
    if not value:
        return "(none)"
    if len(value) <= keep + 3:
        return value
    return f"{value[:keep]}…"


class CoordinatorService:
    """Application-level Coordinator: create/resume runs on a real Deep Agent graph."""

    def __init__(
        self,
        workspace: WorkspaceManager,
        *,
        settings: Settings | None = None,
        mock_model: bool = False,
        model_name: str | None = None,
        mock_scenario: str = "happy",
        include_generation: bool = True,
        regenerate: bool = False,
    ) -> None:
        self.workspace = workspace
        self.settings = settings or get_settings()
        self.mock_model = mock_model
        self.model_name = model_name
        self.mock_scenario = mock_scenario
        self.include_generation = include_generation
        self.regenerate = regenerate
        self.plans = TodoPlanService(workspace)
        self.memory_store = ProjectMemoryStore(workspace)

    def build(
        self,
        *,
        brief: str,
        project_name: str | None = None,
        project_id: str | None = None,
    ) -> RunResult:
        pid = self.workspace.create_project(project_id=project_id, project_name=project_name)
        thread_id = new_thread_id()
        run_id = new_run_id()
        logger = EventLogger(self.workspace, pid, run_id=run_id, thread_id=thread_id)
        logger.append("run_started", metadata={"mock_model": self.mock_model})

        self.workspace.write_text(pid, "input/brief.md", brief.strip() + "\n")
        plan = self.plans.initialize(pid)
        for item_id in ("receive-brief", "create-workspace", "create-plan"):
            artifact = {
                "receive-brief": "input/brief.md",
                "create-workspace": str(self.workspace.project_root(pid)),
                "create-plan": "plan/plan.json",
            }[item_id]
            self.plans.transition(
                plan,
                item_id,
                TodoStatus.DONE,
                artifact_path=artifact,
                phase=WorkflowPhase.INIT,
            )

        memory = self.memory_store.initialize(pid)
        memory.thread_id = thread_id
        memory.last_run_id = run_id
        memory.current_phase = WorkflowPhase.PRODUCT_ANALYSIS
        self.memory_store.save(memory)

        result = self._invoke(
            project_id=pid,
            run_id=run_id,
            thread_id=thread_id,
            resume=False,
            product_name=project_name or pid,
        )
        return self._maybe_generate(result)

    def resume(self, project_id: str) -> RunResult:
        pid = WorkspaceManager.normalize_project_id(project_id)
        root = self.workspace.project_root(pid)
        if not root.exists():
            raise ResumeFailureError(f"Project not found: {pid}")
        try:
            memory = self.memory_store.load(pid)
            plan = self.plans.load(pid)
        except (WorkspaceError, OSError, ValueError) as exc:
            raise ResumeFailureError(f"Cannot load project state for {pid}: {exc}") from exc

        if not memory.thread_id:
            raise ResumeFailureError(
                f"Project {pid} has no thread_id; refusing to create an unrelated thread."
            )

        thread_id = memory.thread_id
        run_id = new_run_id()
        memory.last_run_id = run_id
        self.memory_store.save(memory)

        logger = EventLogger(self.workspace, pid, run_id=run_id, thread_id=thread_id)
        logger.append("run_resumed", metadata={"phase": str(plan.current_phase)})

        product_name = next(
            (d.split("=", 1)[1] for d in memory.stable_decisions if d.startswith("product_name=")),
            pid,
        )

        # If Phase 2 specs are already valid, skip upstream re-run and generate/resume app.
        completed_valid, _next, _blockers = self._resume_hints(pid)
        phase2_complete = all(
            stage in completed_valid
            for stage in (
                "product-analysis",
                "design-system",
                "color-branding",
                "ui-components",
                "animation",
            )
        ) and self.workspace.exists(pid, "reports/frontend-readiness.json")

        if phase2_complete and self.include_generation:
            result = RunResult(
                project_id=pid,
                run_id=run_id,
                thread_id=thread_id,
                success=True,
                workspace=str(root),
                message="Phase 2 complete; resuming generation.",
                completed_agents=list(memory.completed_agents),
                failed_agents=list(memory.failed_agents),
                used_real_graph=True,
                mock_model=self.mock_model,
            )
            logger.append("generation_resumed")
            return self._maybe_generate(result)

        result = self._invoke(
            project_id=pid,
            run_id=run_id,
            thread_id=thread_id,
            resume=True,
            product_name=product_name,
            mock_scenario_override="resume" if self.mock_model else None,
        )
        return self._maybe_generate(result)

    def generate(self, project_id: str, *, regenerate: bool | None = None) -> RunResult:
        """Generate (or regenerate) generated-app from validated Phase 2 artifacts."""
        pid = WorkspaceManager.normalize_project_id(project_id)
        memory = self.memory_store.load(pid)
        if not memory.thread_id:
            raise ResumeFailureError(
                f"Project {pid} has no thread_id; refusing to create an unrelated thread."
            )
        run_id = new_run_id()
        result = RunResult(
            project_id=pid,
            run_id=run_id,
            thread_id=memory.thread_id,
            success=True,
            workspace=str(self.workspace.project_root(pid)),
            message="Generation requested.",
            used_real_graph=True,
            mock_model=self.mock_model,
        )
        previous = self.include_generation
        previous_regen = self.regenerate
        try:
            self.include_generation = True
            if regenerate is not None:
                self.regenerate = regenerate
            return self._maybe_generate(result)
        finally:
            self.include_generation = previous
            self.regenerate = previous_regen

    def _maybe_generate(self, result: RunResult) -> RunResult:
        if not self.include_generation or not result.success:
            return result
        from ai_frontend_builder.generation.service import GenerationService

        gen = GenerationService(
            self.workspace,
            mock_model=self.mock_model,
            model_name=self.model_name,
            openai_api_key=self.settings.openai_api_key,
            settings_model=self.settings.openai_model,
        )
        try:
            gen_result = gen.generate(
                result.project_id,
                run_id=result.run_id,
                thread_id=result.thread_id,
                regenerate=self.regenerate,
            )
        except Exception as exc:
            result.success = False
            result.message = f"Generation failed: {exc}"
            result.generation_passed = False
            return result

        result.generation_passed = gen_result.validation_passed
        result.generated_app_path = gen_result.generated_app_path
        result.routes_count = gen_result.routes_count
        result.files_count = gen_result.files_count
        if not gen_result.validation_passed:
            result.success = False
            result.message = (
                f"Static validation failed with {gen_result.blocking_findings} blocking finding(s)."
            )
        else:
            result.message = (
                (result.message + " ") if result.message else ""
            ) + "Phase 3 generation complete."
        return result

    def status(self, project_id: str) -> StatusSnapshot:
        """Return project status without invoking any model."""
        pid = WorkspaceManager.normalize_project_id(project_id)
        root = self.workspace.project_root(pid)
        if not root.exists():
            raise InvalidProjectStateError(f"Project not found: {pid}")
        plan = self.plans.load(pid)
        memory = self.memory_store.load(pid)
        done, total = plan.progress()
        validation = self._artifact_validation_state(pid)
        blockers = list(memory.unresolved_questions)
        for item in plan.items:
            if item.status == TodoStatus.FAILED and item.error:
                blockers.append(f"{item.id}: {item.error}")

        generation_state = "not_started"
        routes_generated = 0
        files_generated = 0
        manifest_present = self.workspace.exists(pid, "reports/generated-app-manifest.json")
        static_passed: bool | None = None
        blocking_findings = 0
        generated_app_path = str(self.workspace.path_generated_app(pid))
        if manifest_present:
            generation_state = "manifest_present"
            try:
                from ai_frontend_builder.contracts.models import GeneratedAppManifest

                manifest = GeneratedAppManifest.model_validate(
                    self.workspace.read_json(pid, "reports/generated-app-manifest.json")
                )
                routes_generated = len(manifest.routes)
                files_generated = len(manifest.files)
            except Exception:  # noqa: BLE001
                generation_state = "manifest_invalid"
        if self.workspace.exists(pid, "reports/static-validation.json"):
            try:
                from ai_frontend_builder.contracts.models import StaticValidationReport

                report = StaticValidationReport.model_validate(
                    self.workspace.read_json(pid, "reports/static-validation.json")
                )
                static_passed = report.passed
                blocking_findings = report.blocking_count
                generation_state = "validated" if report.passed else "validation_failed"
            except Exception:  # noqa: BLE001
                generation_state = "validation_invalid"
        if any(self.workspace.path_generated_app(pid).iterdir()):
            files_generated = max(
                files_generated,
                sum(1 for _ in self.workspace.path_generated_app(pid).rglob("*") if _.is_file()),
            )
            if generation_state == "not_started":
                generation_state = "partial"

        return StatusSnapshot(
            project_id=pid,
            current_phase=str(plan.current_phase),
            todo_done=done,
            todo_total=total,
            completed_agents=list(memory.completed_agents),
            failed_agents=list(memory.failed_agents),
            thread_id=memory.thread_id,
            last_run_id=memory.last_run_id,
            artifact_validation=validation,
            blockers=blockers,
            workspace=str(root),
            generation_state=generation_state,
            routes_generated=routes_generated,
            files_generated=files_generated,
            manifest_present=manifest_present,
            static_validation_passed=static_passed,
            blocking_findings=blocking_findings,
            generated_app_path=generated_app_path,
        )

    def _invoke(
        self,
        *,
        project_id: str,
        run_id: str,
        thread_id: str,
        resume: bool,
        product_name: str,
        mock_scenario_override: str | None = None,
    ) -> RunResult:
        _ensure_harness_profile()
        scenario = mock_scenario_override or self.mock_scenario
        models = self._resolve_models(project_id=project_id, scenario=scenario)
        coord_model = models["coordinator"]

        tool_ctx = ProjectToolContext(
            self.workspace,
            project_id=project_id,
            run_id=run_id,
            thread_id=thread_id,
        )
        coordinator_tools = build_project_tools(tool_ctx, include_coordinator_controls=True)
        specialist_tools = build_project_tools(tool_ctx, include_coordinator_controls=False)

        specialist_models = {name: models[name] for name in AGENT_OUTPUT_ARTIFACTS}
        subagents = build_deep_agent_subagents(
            tools=specialist_tools,
            models=specialist_models,
        )
        assert_coordinator_not_in_subagents(subagents)

        completed_valid, next_stage, blockers = self._resume_hints(project_id)
        brief = self.workspace.read_text(project_id, "input/brief.md")
        user_message = build_run_user_message(
            project_id=project_id,
            brief_excerpt=brief,
            resume=resume,
            completed_valid_stages=completed_valid,
            next_stage=next_stage,
            blockers=blockers,
        )

        checkpoints = CheckpointRepository(self.workspace, project_id)
        logger = EventLogger(
            self.workspace, project_id, run_id=run_id, thread_id=thread_id
        )
        success = False
        message = ""
        try:
            checkpointer = checkpoints.open()
            graph = create_deep_agent(
                model=coord_model,
                tools=coordinator_tools,
                system_prompt=COORDINATOR_SYSTEM_PROMPT,
                subagents=subagents,
                checkpointer=checkpointer,
                name="coordinator",
            )
            config = {"configurable": {"thread_id": thread_id}}
            result = graph.invoke(
                {"messages": [HumanMessage(content=user_message)]},
                config=config,
            )
            messages = result.get("messages", [])
            if messages:
                last = messages[-1]
                message = getattr(last, "content", "") or ""
            memory = self.memory_store.load(project_id)
            plan = self.plans.load(project_id)
            failed = any(item.status == TodoStatus.FAILED for item in plan.items)
            success = not failed and "failed" not in message.lower()
            if scenario == "invalid_product_analysis":
                success = False
            logger.append(
                "run_completed" if success else "run_failed",
                metadata={"message_excerpt": str(message)[:240]},
            )
            memory.last_run_id = run_id
            memory.thread_id = thread_id
            if success:
                memory.current_phase = WorkflowPhase.COMPLETED
            elif failed or scenario == "invalid_product_analysis":
                memory.current_phase = WorkflowPhase.FAILED
            self.memory_store.save(memory)
            return RunResult(
                project_id=project_id,
                run_id=run_id,
                thread_id=thread_id,
                success=success,
                workspace=str(self.workspace.project_root(project_id)),
                message=str(message),
                completed_agents=list(memory.completed_agents),
                failed_agents=list(memory.failed_agents),
                used_real_graph=True,
                mock_model=self.mock_model,
            )
        except Exception as exc:
            logger.append("run_failed", metadata={"error": str(exc)})
            raise
        finally:
            checkpoints.close()

    def _resolve_models(
        self, *, project_id: str, scenario: str
    ) -> dict[str, BaseChatModel]:
        if self.mock_model:
            product_name = project_id
            try:
                brief = self.workspace.read_text(project_id, "input/brief.md")
                if "نوآویژن" in brief:
                    product_name = "نوآویژن"
            except WorkspaceError:
                pass
            return build_scripted_models(
                project_id=project_id,
                product_name=product_name,
                scenario=scenario,
            )

        try:
            model_id = self.settings.require_model(self.model_name)
        except ValueError as exc:
            raise UnsupportedModelConfigError(str(exc)) from exc
        if not self.settings.openai_api_key:
            raise UnsupportedModelConfigError(
                "OPENAI_API_KEY is not set. Provide it in the environment for real model runs, "
                "or use --mock-model."
            )
        chat = ChatOpenAI(model=model_id, api_key=self.settings.openai_api_key)
        # Same ChatOpenAI instance is fine per specialist; Deep Agents clones binding.
        names = ["coordinator", *AGENT_OUTPUT_ARTIFACTS.keys()]
        return {name: chat for name in names}

    def _resume_hints(
        self, project_id: str
    ) -> tuple[list[str], str | None, list[str]]:
        plan = self.plans.load(project_id)
        completed_valid: list[str] = []
        blockers: list[str] = []
        for stage in PHASE2_STAGE_ORDER:
            item = next((i for i in plan.items if i.id == stage), None)
            if item is None:
                continue
            outputs = AGENT_OUTPUT_ARTIFACTS.get(stage, ())
            if not outputs:
                if item.status == TodoStatus.DONE:
                    completed_valid.append(stage)
                continue
            all_valid = True
            for rel in outputs:
                try:
                    require_valid_artifact_file(
                        exists=self.workspace.exists(project_id, rel),
                        relative=rel,
                        reader=lambda r=rel: self.workspace.read_json(project_id, r),
                    )
                except Exception as exc:  # noqa: BLE001
                    all_valid = False
                    if item.status == TodoStatus.DONE:
                        blockers.append(f"{rel}: {exc}")
                    break
            if all_valid and item.status == TodoStatus.DONE:
                completed_valid.append(stage)

        next_stage = next(
            (
                stage
                for stage in PHASE2_STAGE_ORDER
                if stage not in completed_valid
            ),
            None,
        )
        return completed_valid, next_stage, blockers

    def _artifact_validation_state(self, project_id: str) -> dict[str, str]:
        state: dict[str, str] = {}
        for rel in (
            "specs/requirements.json",
            "specs/pages.json",
            "specs/design-tokens.json",
            "specs/branding.json",
            "specs/components.json",
            "specs/motion.json",
            "reports/frontend-readiness.json",
            "reports/review-report.json",
        ):
            if not self.workspace.exists(project_id, rel):
                state[rel] = "missing"
                continue
            try:
                require_valid_artifact_file(
                    exists=True,
                    relative=rel,
                    reader=lambda r=rel: self.workspace.read_json(project_id, r),
                )
                state[rel] = "valid"
            except Exception:  # noqa: BLE001
                state[rel] = "invalid"
        return state
