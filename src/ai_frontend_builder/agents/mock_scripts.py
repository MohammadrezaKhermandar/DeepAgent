"""Deterministic scripted response libraries for Phase 2 mock orchestration."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import AIMessage

from ai_frontend_builder.agents.fake_runner import (
    demo_branding,
    demo_components,
    demo_design_tokens,
    demo_motion,
    demo_requirements,
)
from ai_frontend_builder.agents.scripted_model import (
    ScriptedChatModel,
    ai_text,
    ai_tool_call,
    ai_tool_calls,
)
from ai_frontend_builder.contracts.models import (
    FrontendReadinessReport,
    GenerationPlan,
    PageSpec,
    ReviewFinding,
    ReviewReport,
    to_json_dict,
)


def _dump(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False)


def product_analysis_responses(product_name: str = "نوآویژن") -> list[AIMessage]:
    requirements = demo_requirements(product_name=product_name)
    pages = [to_json_dict(page) for page in requirements.pages]
    return [
        ai_tool_call(
            "write_project_artifact",
            {
                "relative_path": "specs/requirements.json",
                "content_json": _dump(to_json_dict(requirements)),
            },
            "pa-req",
        ),
        ai_tool_call(
            "write_project_artifact",
            {
                "relative_path": "specs/pages.json",
                "content_json": _dump(pages),
            },
            "pa-pages",
        ),
        ai_text("Product analysis complete. Wrote requirements.json and pages.json."),
    ]


def design_system_responses() -> list[AIMessage]:
    tokens = [to_json_dict(token) for token in demo_design_tokens()]
    return [
        ai_tool_call(
            "write_project_artifact",
            {
                "relative_path": "specs/design-tokens.json",
                "content_json": _dump(tokens),
            },
            "ds-write",
        ),
        ai_text("Design system complete. Wrote design-tokens.json."),
    ]


def color_branding_responses(product_name: str = "نوآویژن") -> list[AIMessage]:
    branding = demo_branding(product_name=product_name)
    return [
        ai_tool_call(
            "write_project_artifact",
            {
                "relative_path": "specs/branding.json",
                "content_json": _dump(to_json_dict(branding)),
            },
            "cb-write",
        ),
        ai_text("Color branding complete. Wrote branding.json."),
    ]


def ui_components_responses() -> list[AIMessage]:
    components = demo_components()
    return [
        ai_tool_call(
            "write_project_artifact",
            {
                "relative_path": "specs/components.json",
                "content_json": _dump(to_json_dict(components)),
            },
            "ui-write",
        ),
        ai_text("UI components complete. Wrote components.json."),
    ]


def animation_responses() -> list[AIMessage]:
    motion = [to_json_dict(item) for item in demo_motion()]
    return [
        ai_tool_call(
            "write_project_artifact",
            {
                "relative_path": "specs/motion.json",
                "content_json": _dump(motion),
            },
            "an-write",
        ),
        ai_text("Animation complete. Wrote motion.json."),
    ]


def frontend_developer_responses(project_id: str) -> list[AIMessage]:
    report = FrontendReadinessReport(
        project_id=project_id,
        ready=True,
        missing_artifacts=[],
        invalid_artifacts=[],
        checked_artifacts=[
            "specs/requirements.json",
            "specs/pages.json",
            "specs/design-tokens.json",
            "specs/branding.json",
            "specs/components.json",
            "specs/motion.json",
        ],
        notes="Phase 2 readiness only; Next.js generation deferred to Phase 3.",
    )
    return [
        ai_tool_call(
            "write_project_artifact",
            {
                "relative_path": "reports/frontend-readiness.json",
                "content_json": _dump(to_json_dict(report)),
            },
            "fd-write",
        ),
        ai_text("Frontend readiness check complete."),
    ]


def code_review_responses(project_id: str) -> list[AIMessage]:
    report = ReviewReport(
        project_id=project_id,
        findings=[
            ReviewFinding(
                id="spec-rtl-ok",
                severity="low",
                category="rtl",
                file="specs/requirements.json",
                message="Direction rtl present in requirements.",
                suggested_fix="Keep rtl default.",
            )
        ],
        blocking_count=0,
        iteration=0,
    )
    report.recompute_blocking()
    return [
        ai_tool_call(
            "write_project_artifact",
            {
                "relative_path": "reports/review-report.json",
                "content_json": _dump(to_json_dict(report)),
            },
            "cr-write",
        ),
        ai_text("Specification review complete."),
    ]


def invalid_product_analysis_responses() -> list[AIMessage]:
    """Writes intentionally invalid requirements to exercise blocking behavior."""
    return [
        ai_tool_call(
            "write_project_artifact",
            {
                "relative_path": "specs/requirements.json",
                "content_json": _dump({"product_name": "broken"}),  # missing required fields
            },
            "pa-bad",
        ),
        ai_text("Attempted product analysis with incomplete payload."),
    ]


def coordinator_happy_path_responses() -> list[AIMessage]:
    """Scripted Coordinator that delegates through all Phase 2 specialists."""
    return [
        ai_tool_call(
            "read_project_artifact",
            {"relative_path": "input/brief.md"},
            "coord-brief",
        ),
        ai_tool_call("read_project_memory", {}, "coord-mem"),
        ai_tool_call(
            "append_project_event",
            {
                "event_type": "agent_delegated",
                "agent_name": "product-analysis",
                "metadata_json": "{}",
            },
            "coord-del-pa",
        ),
        ai_tool_call(
            "task",
            {
                "description": (
                    "Analyze the project brief and write specs/requirements.json "
                    "and specs/pages.json via write_project_artifact."
                ),
                "subagent_type": "product-analysis",
            },
            "coord-task-pa",
        ),
        ai_tool_calls(
            [
                (
                    "validate_project_artifact",
                    {"relative_path": "specs/requirements.json"},
                    "coord-val-req",
                ),
                (
                    "validate_project_artifact",
                    {"relative_path": "specs/pages.json"},
                    "coord-val-pages",
                ),
            ]
        ),
        ai_tool_call(
            "update_todo_plan",
            {
                "item_id": "product-analysis",
                "status": "done",
                "artifact_path": "specs/requirements.json",
                "phase": "product_analysis",
            },
            "coord-todo-pa",
        ),
        ai_tool_call(
            "append_project_event",
            {
                "event_type": "agent_completed",
                "agent_name": "product-analysis",
                "artifact": "specs/requirements.json",
                "metadata_json": "{}",
            },
            "coord-done-pa",
        ),
        # Parallel design-system + color-branding (supported by Deep Agents task tool).
        ai_tool_calls(
            [
                (
                    "append_project_event",
                    {
                        "event_type": "agent_delegated",
                        "agent_name": "design-system",
                        "metadata_json": "{}",
                    },
                    "coord-del-ds",
                ),
                (
                    "append_project_event",
                    {
                        "event_type": "agent_delegated",
                        "agent_name": "color-branding",
                        "metadata_json": "{}",
                    },
                    "coord-del-cb",
                ),
                (
                    "task",
                    {
                        "description": "Write specs/design-tokens.json from requirements/pages.",
                        "subagent_type": "design-system",
                    },
                    "coord-task-ds",
                ),
                (
                    "task",
                    {
                        "description": "Write specs/branding.json from brief/requirements.",
                        "subagent_type": "color-branding",
                    },
                    "coord-task-cb",
                ),
            ]
        ),
        ai_tool_calls(
            [
                (
                    "validate_project_artifact",
                    {"relative_path": "specs/design-tokens.json"},
                    "coord-val-tokens",
                ),
                (
                    "validate_project_artifact",
                    {"relative_path": "specs/branding.json"},
                    "coord-val-brand",
                ),
            ]
        ),
        ai_tool_call(
            "update_todo_plan",
            {
                "item_id": "design-system",
                "status": "done",
                "artifact_path": "specs/design-tokens.json",
                "phase": "design_system",
            },
            "coord-todo-ds",
        ),
        ai_tool_call(
            "update_todo_plan",
            {
                "item_id": "color-branding",
                "status": "done",
                "artifact_path": "specs/branding.json",
                "phase": "color_branding",
            },
            "coord-todo-cb",
        ),
        ai_tool_call(
            "task",
            {
                "description": "Write specs/components.json from approved specs.",
                "subagent_type": "ui-components",
            },
            "coord-task-ui",
        ),
        ai_tool_call(
            "validate_project_artifact",
            {"relative_path": "specs/components.json"},
            "coord-val-comp",
        ),
        ai_tool_call(
            "update_todo_plan",
            {
                "item_id": "ui-components",
                "status": "done",
                "artifact_path": "specs/components.json",
                "phase": "ui_components",
            },
            "coord-todo-ui",
        ),
        ai_tool_call(
            "append_project_event",
            {
                "event_type": "agent_delegated",
                "agent_name": "animation",
                "metadata_json": "{}",
            },
            "coord-del-an",
        ),
        ai_tool_call(
            "task",
            {
                "description": "Write specs/motion.json with reduced-motion fallbacks.",
                "subagent_type": "animation",
            },
            "coord-task-an",
        ),
        ai_tool_call(
            "validate_project_artifact",
            {"relative_path": "specs/motion.json"},
            "coord-val-motion",
        ),
        ai_tool_call(
            "update_todo_plan",
            {
                "item_id": "animation",
                "status": "done",
                "artifact_path": "specs/motion.json",
                "phase": "animation",
            },
            "coord-todo-an",
        ),
        ai_tool_call(
            "append_project_event",
            {
                "event_type": "agent_delegated",
                "agent_name": "frontend-developer",
                "metadata_json": "{}",
            },
            "coord-del-fd",
        ),
        ai_tool_call(
            "task",
            {
                "description": (
                    "Verify frontend specs and write reports/frontend-readiness.json. "
                    "Do not create Next.js files."
                ),
                "subagent_type": "frontend-developer",
            },
            "coord-task-fd",
        ),
        ai_tool_call(
            "validate_project_artifact",
            {"relative_path": "reports/frontend-readiness.json"},
            "coord-val-fd",
        ),
        ai_tool_call(
            "update_todo_plan",
            {
                "item_id": "frontend-developer",
                "status": "done",
                "artifact_path": "reports/frontend-readiness.json",
                "phase": "frontend_development",
            },
            "coord-todo-fd",
        ),
        ai_tool_call(
            "update_todo_plan",
            {
                "item_id": "validation",
                "status": "skipped",
                "error": "Deferred to Phase 4",
                "phase": "validation",
            },
            "coord-skip-val",
        ),
        ai_tool_call(
            "append_project_event",
            {
                "event_type": "agent_delegated",
                "agent_name": "code-review",
                "metadata_json": "{}",
            },
            "coord-del-cr",
        ),
        ai_tool_call(
            "task",
            {
                "description": (
                    "Review specification completeness and write reports/review-report.json."
                ),
                "subagent_type": "code-review",
            },
            "coord-task-cr",
        ),
        ai_tool_call(
            "validate_project_artifact",
            {"relative_path": "reports/review-report.json"},
            "coord-val-cr",
        ),
        ai_tool_call(
            "update_todo_plan",
            {
                "item_id": "code-review",
                "status": "done",
                "artifact_path": "reports/review-report.json",
                "phase": "code_review",
            },
            "coord-todo-cr",
        ),
        ai_tool_call(
            "update_todo_plan",
            {
                "item_id": "repair",
                "status": "skipped",
                "error": "Deferred to Phase 4",
            },
            "coord-skip-repair",
        ),
        ai_tool_call(
            "update_project_memory",
            {
                "decisions_json": _dump(
                    ["language=fa", "direction=rtl", "theme=light+dark", "phase2_specs_complete"]
                ),
                "unresolved_questions_json": _dump(["آیا فرم تماس در فاز اول لازم است؟"]),
                "completed_agent": "code-review",
                "completed_artifact": "reports/review-report.json",
                "current_phase": "final_report",
                "page_list_json": _dump(["home", "about"]),
                "design_token_names_json": _dump(
                    ["color-primary", "space-md", "radius-md"]
                ),
                "selected_components_json": _dump(
                    ["site-header", "hero-section", "primary-button"]
                ),
                "branding_summary": "نوآویژن — ساخت فرانت‌اند هوشمند، سریع و فارسی",
                "artifact_ref_key": "review_report",
                "artifact_ref_path": "reports/review-report.json",
            },
            "coord-mem-upd",
        ),
        ai_tool_call(
            "update_context_summary",
            {
                "product_name": "نوآویژن",
                "blockers_json": "[]",
                "next_stage": "final-report",
            },
            "coord-ctx",
        ),
        ai_tool_call(
            "update_todo_plan",
            {
                "item_id": "final-report",
                "status": "done",
                "phase": "completed",
            },
            "coord-todo-final",
        ),
        ai_text(
            "Phase 2 run summary: all specification artifacts validated; "
            "frontend readiness and specification review complete. "
            "Next.js generation is deferred to Phase 3."
        ),
    ]


def coordinator_block_on_invalid_pa_responses() -> list[AIMessage]:
    return [
        ai_tool_call(
            "task",
            {
                "description": "Analyze brief and write requirements/pages.",
                "subagent_type": "product-analysis",
            },
            "coord-task-pa-bad",
        ),
        ai_tool_call(
            "validate_project_artifact",
            {"relative_path": "specs/requirements.json"},
            "coord-val-bad",
        ),
        ai_tool_call(
            "update_todo_plan",
            {
                "item_id": "product-analysis",
                "status": "failed",
                "error": "Invalid requirements.json",
                "phase": "failed",
            },
            "coord-fail-pa",
        ),
        ai_tool_call(
            "append_project_event",
            {
                "event_type": "agent_failed",
                "agent_name": "product-analysis",
                "artifact": "specs/requirements.json",
                "metadata_json": _dump({"reason": "invalid_artifact"}),
            },
            "coord-evt-fail",
        ),
        ai_tool_call(
            "update_project_memory",
            {
                "failed_agent": "product-analysis",
                "current_phase": "failed",
                "decisions_json": "[]",
                "unresolved_questions_json": _dump(
                    ["product-analysis produced invalid requirements"]
                ),
            },
            "coord-mem-fail",
        ),
        ai_text(
            "Run failed: product-analysis output invalid. Downstream agents blocked."
        ),
    ]


def coordinator_resume_skip_completed_responses() -> list[AIMessage]:
    """Resume after product-analysis already valid — continue from design-system."""
    return [
        ai_tool_call("read_project_memory", {}, "resume-mem"),
        ai_tool_call(
            "validate_project_artifact",
            {"relative_path": "specs/requirements.json"},
            "resume-val-req",
        ),
        ai_tool_call(
            "validate_project_artifact",
            {"relative_path": "specs/pages.json"},
            "resume-val-pages",
        ),
        ai_tool_calls(
            [
                (
                    "task",
                    {
                        "description": "Write specs/design-tokens.json.",
                        "subagent_type": "design-system",
                    },
                    "resume-task-ds",
                ),
                (
                    "task",
                    {
                        "description": "Write specs/branding.json.",
                        "subagent_type": "color-branding",
                    },
                    "resume-task-cb",
                ),
            ]
        ),
        ai_tool_calls(
            [
                (
                    "validate_project_artifact",
                    {"relative_path": "specs/design-tokens.json"},
                    "resume-val-tokens",
                ),
                (
                    "validate_project_artifact",
                    {"relative_path": "specs/branding.json"},
                    "resume-val-brand",
                ),
            ]
        ),
        ai_tool_call(
            "update_todo_plan",
            {
                "item_id": "design-system",
                "status": "done",
                "artifact_path": "specs/design-tokens.json",
                "phase": "design_system",
            },
            "resume-todo-ds",
        ),
        ai_tool_call(
            "update_todo_plan",
            {
                "item_id": "color-branding",
                "status": "done",
                "artifact_path": "specs/branding.json",
                "phase": "color_branding",
            },
            "resume-todo-cb",
        ),
        ai_tool_call(
            "task",
            {
                "description": "Write specs/components.json.",
                "subagent_type": "ui-components",
            },
            "resume-task-ui",
        ),
        ai_tool_call(
            "validate_project_artifact",
            {"relative_path": "specs/components.json"},
            "resume-val-ui",
        ),
        ai_tool_call(
            "update_todo_plan",
            {
                "item_id": "ui-components",
                "status": "done",
                "artifact_path": "specs/components.json",
            },
            "resume-todo-ui",
        ),
        ai_tool_call(
            "task",
            {"description": "Write specs/motion.json.", "subagent_type": "animation"},
            "resume-task-an",
        ),
        ai_tool_call(
            "validate_project_artifact",
            {"relative_path": "specs/motion.json"},
            "resume-val-an",
        ),
        ai_tool_call(
            "update_todo_plan",
            {
                "item_id": "animation",
                "status": "done",
                "artifact_path": "specs/motion.json",
            },
            "resume-todo-an",
        ),
        ai_tool_call(
            "task",
            {
                "description": "Write reports/frontend-readiness.json.",
                "subagent_type": "frontend-developer",
            },
            "resume-task-fd",
        ),
        ai_tool_call(
            "validate_project_artifact",
            {"relative_path": "reports/frontend-readiness.json"},
            "resume-val-fd",
        ),
        ai_tool_call(
            "update_todo_plan",
            {
                "item_id": "frontend-developer",
                "status": "done",
                "artifact_path": "reports/frontend-readiness.json",
            },
            "resume-todo-fd",
        ),
        ai_tool_call(
            "update_todo_plan",
            {"item_id": "validation", "status": "skipped", "error": "Deferred to Phase 4"},
            "resume-skip-val",
        ),
        ai_tool_call(
            "task",
            {
                "description": "Write reports/review-report.json.",
                "subagent_type": "code-review",
            },
            "resume-task-cr",
        ),
        ai_tool_call(
            "validate_project_artifact",
            {"relative_path": "reports/review-report.json"},
            "resume-val-cr",
        ),
        ai_tool_call(
            "update_todo_plan",
            {
                "item_id": "code-review",
                "status": "done",
                "artifact_path": "reports/review-report.json",
            },
            "resume-todo-cr",
        ),
        ai_tool_call(
            "update_todo_plan",
            {"item_id": "repair", "status": "skipped", "error": "Deferred to Phase 4"},
            "resume-skip-repair",
        ),
        ai_tool_call(
            "update_project_memory",
            {
                "decisions_json": _dump(["resumed_same_thread"]),
                "completed_agent": "code-review",
                "current_phase": "completed",
            },
            "resume-mem-upd",
        ),
        ai_tool_call(
            "update_context_summary",
            {"product_name": "نوآویژن", "blockers_json": "[]", "next_stage": "final-report"},
            "resume-ctx",
        ),
        ai_tool_call(
            "update_todo_plan",
            {"item_id": "final-report", "status": "done", "phase": "completed"},
            "resume-final",
        ),
        ai_text("Resume complete on the same thread_id; skipped valid product-analysis."),
    ]


def build_scripted_models(
    *,
    project_id: str,
    product_name: str = "نوآویژن",
    scenario: str = "happy",
) -> dict[str, ScriptedChatModel]:
    """Return Coordinator + specialist ScriptedChatModel instances for a scenario."""
    if scenario == "invalid_product_analysis":
        return {
            "coordinator": ScriptedChatModel(
                responses=coordinator_block_on_invalid_pa_responses(),
                model_name="coordinator-scripted",
            ),
            "product-analysis": ScriptedChatModel(
                responses=invalid_product_analysis_responses(),
                model_name="product-analysis-scripted",
            ),
            "design-system": ScriptedChatModel(
                responses=design_system_responses(), model_name="design-system-scripted"
            ),
            "color-branding": ScriptedChatModel(
                responses=color_branding_responses(product_name),
                model_name="color-branding-scripted",
            ),
            "ui-components": ScriptedChatModel(
                responses=ui_components_responses(), model_name="ui-components-scripted"
            ),
            "animation": ScriptedChatModel(
                responses=animation_responses(), model_name="animation-scripted"
            ),
            "frontend-developer": ScriptedChatModel(
                responses=frontend_developer_responses(project_id),
                model_name="frontend-developer-scripted",
            ),
            "code-review": ScriptedChatModel(
                responses=code_review_responses(project_id),
                model_name="code-review-scripted",
            ),
        }
    if scenario == "resume":
        coord = coordinator_resume_skip_completed_responses()
    else:
        coord = coordinator_happy_path_responses()

    return {
        "coordinator": ScriptedChatModel(responses=coord, model_name="coordinator-scripted"),
        "product-analysis": ScriptedChatModel(
            responses=product_analysis_responses(product_name),
            model_name="product-analysis-scripted",
        ),
        "design-system": ScriptedChatModel(
            responses=design_system_responses(), model_name="design-system-scripted"
        ),
        "color-branding": ScriptedChatModel(
            responses=color_branding_responses(product_name),
            model_name="color-branding-scripted",
        ),
        "ui-components": ScriptedChatModel(
            responses=ui_components_responses(), model_name="ui-components-scripted"
        ),
        "animation": ScriptedChatModel(
            responses=animation_responses(), model_name="animation-scripted"
        ),
        "frontend-developer": ScriptedChatModel(
            responses=frontend_developer_responses(project_id),
            model_name="frontend-developer-scripted",
        ),
        "code-review": ScriptedChatModel(
            responses=code_review_responses(project_id),
            model_name="code-review-scripted",
        ),
    }


def frontend_generation_responses(
    plan: GenerationPlan,
    pages: list[PageSpec],
) -> list[AIMessage]:
    """Scripted frontend-developer tool calls for Phase 3 generation."""
    from ai_frontend_builder.generation.product_sources import (
        COMPONENT_SOURCES,
        component_file_for,
        error_source,
        loading_source,
        page_source,
    )

    responses: list[AIMessage] = [
        ai_tool_call("read_generation_plan", {}, "fd-gen-plan"),
    ]
    # Emit components first
    needed: set[str] = set()
    for page in pages:
        needed.update(page.components)
    for name in sorted(needed):
        if name not in COMPONENT_SOURCES:
            continue
        path = component_file_for(name)
        responses.append(
            ai_tool_call(
                "write_generated_source_file",
                {
                    "relative_path": path,
                    "content": COMPONENT_SOURCES[name],
                    "category": "component",
                    "component_id": name.lower(),
                    "component_name": name,
                    "client_required": False,
                },
                f"fd-comp-{name}",
            )
        )
        responses.append(
            ai_tool_call(
                "register_generated_component",
                {
                    "id": name.lower(),
                    "name": name,
                    "relative_path": path,
                    "client_required": False,
                },
                f"fd-reg-comp-{name}",
            )
        )

    page_by_id = {p.id: p for p in pages}
    for route_plan in plan.routes:
        page = page_by_id[route_plan.page_id]
        responses.append(
            ai_tool_call(
                "write_generated_source_file",
                {
                    "relative_path": route_plan.source_file,
                    "content": page_source(page),
                    "category": "page",
                },
                f"fd-page-{page.id}",
            )
        )
        if route_plan.loading_file:
            responses.append(
                ai_tool_call(
                    "write_generated_source_file",
                    {
                        "relative_path": route_plan.loading_file,
                        "content": loading_source(page),
                        "category": "state",
                    },
                    f"fd-loading-{page.id}",
                )
            )
        if route_plan.error_file:
            responses.append(
                ai_tool_call(
                    "write_generated_source_file",
                    {
                        "relative_path": route_plan.error_file,
                        "content": error_source(page),
                        "category": "state",
                    },
                    f"fd-error-{page.id}",
                )
            )
        responses.append(
            ai_tool_call(
                "register_generated_route",
                {
                    "route": route_plan.route,
                    "source_file": route_plan.source_file,
                    "title_fa": route_plan.title_fa,
                    "components_json": _dump(route_plan.components),
                    "has_loading_state": True,
                    "has_error_state": True,
                    "has_empty_state": True,
                },
                f"fd-reg-route-{page.id}",
            )
        )

    responses.append(ai_tool_call("finalize_generated_manifest", {}, "fd-finalize"))
    responses.append(ai_text("Frontend generation complete for all planned routes."))
    return responses


def generation_coordinator_responses() -> list[AIMessage]:
    return [
        ai_tool_call("read_generation_plan", {}, "gen-coord-plan"),
        ai_tool_call(
            "task",
            {
                "description": (
                    "Generate product-specific Next.js pages, section components, "
                    "loading/error states, register routes/components, and finalize manifest."
                ),
                "subagent_type": "frontend-developer",
            },
            "gen-coord-task-fd",
        ),
        ai_text("Generation delegation complete."),
    ]


def build_generation_scripted_models(
    *,
    plan: GenerationPlan,
    pages: list[PageSpec],
) -> dict[str, ScriptedChatModel]:
    return {
        "coordinator": ScriptedChatModel(
            responses=generation_coordinator_responses(),
            model_name="generation-coordinator-scripted",
        ),
        "frontend-developer": ScriptedChatModel(
            responses=frontend_generation_responses(plan, pages),
            model_name="frontend-developer-generation-scripted",
        ),
    }
