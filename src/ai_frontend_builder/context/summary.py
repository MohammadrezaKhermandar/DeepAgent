"""Context summary generation for future agent turns."""

from __future__ import annotations

from ai_frontend_builder.contracts.enums import TodoStatus
from ai_frontend_builder.contracts.models import ProjectMemory, TodoPlan
from ai_frontend_builder.filesystem.workspace import WorkspaceManager


def build_context_summary_markdown(
    *,
    project_id: str,
    product_name: str,
    plan: TodoPlan,
    memory: ProjectMemory,
    artifact_status: dict[str, bool],
    blockers: list[str] | None = None,
    next_stage: str | None = None,
) -> str:
    """Build a concise Markdown summary with artifact path references."""
    done, total = plan.progress()
    present = [name for name, ok in artifact_status.items() if ok]
    missing = [name for name, ok in artifact_status.items() if not ok]
    completed_stages = [
        item.id for item in plan.items if item.status == TodoStatus.DONE
    ]
    blockers = blockers or []
    if next_stage is None:
        next_stage = next(
            (item.id for item in plan.items if item.status != TodoStatus.DONE),
            None,
        )

    # Deterministic path map for known presence keys (no JSON bodies).
    presence_paths = {
        "brief": "input/brief.md",
        "plan": "plan/plan.json",
        "requirements": "specs/requirements.json",
        "pages": "specs/pages.json",
        "design_tokens": "specs/design-tokens.json",
        "branding": "specs/branding.json",
        "components": "specs/components.json",
        "motion": "specs/motion.json",
        "project_memory": "memory/project-memory.json",
        "context_summary": "memory/context-summary.md",
        "frontend_readiness": "reports/frontend-readiness.json",
        "review_report": "reports/review-report.json",
        "checkpoints": "memory/checkpoints.sqlite3",
    }

    lines = [
        f"# Context Summary — `{project_id}`",
        "",
        f"- **Product:** {product_name}",
        f"- **Phase:** `{plan.current_phase}`",
        f"- **Todo progress:** {done}/{total}",
        f"- **Thread:** `{memory.thread_id or '(none)'}`",
        f"- **Last run:** `{memory.last_run_id or '(none)'}`",
        f"- **Next stage:** `{next_stage or '(none)'}`",
        "",
        "## Completed stages",
    ]
    if completed_stages:
        lines.extend(f"- `{item}`" for item in completed_stages)
    else:
        lines.append("- (none yet)")

    lines.extend(["", "## Stable decisions"])
    if memory.stable_decisions:
        lines.extend(f"- {item}" for item in memory.stable_decisions)
    else:
        lines.append("- (none yet)")

    lines.extend(["", "## Pages"])
    if memory.page_list:
        lines.extend(f"- {page}" for page in memory.page_list)
    else:
        lines.append("- (none yet)")

    lines.extend(["", "## Artifact references"])
    refs = dict(memory.artifact_refs)
    for key, rel in presence_paths.items():
        if artifact_status.get(key) and key not in refs:
            refs[key] = rel
    for key, rel in sorted(refs.items()):
        lines.append(f"- `{key}` → `{rel}`")
    if not refs:
        lines.append("- (none yet)")

    lines.extend(
        [
            "",
            "## Artifact presence",
            f"- Present: {', '.join(present) if present else '(none)'}",
            f"- Missing: {', '.join(missing) if missing else '(none)'}",
            "",
            "## Unresolved questions",
        ]
    )
    if memory.unresolved_questions:
        lines.extend(f"- {q}" for q in memory.unresolved_questions)
    else:
        lines.append("- (none)")

    lines.extend(["", "## Current blockers"])
    if blockers:
        lines.extend(f"- {b}" for b in blockers)
    else:
        lines.append("- (none)")

    lines.append("")
    return "\n".join(lines)


class ContextSummaryService:
    def __init__(self, workspace: WorkspaceManager) -> None:
        self.workspace = workspace

    def write(
        self,
        project_id: str,
        *,
        product_name: str,
        plan: TodoPlan,
        memory: ProjectMemory,
        blockers: list[str] | None = None,
        next_stage: str | None = None,
    ) -> str:
        status = self.workspace.list_artifact_status(project_id)
        content = build_context_summary_markdown(
            project_id=project_id,
            product_name=product_name,
            plan=plan,
            memory=memory,
            artifact_status=status,
            blockers=blockers,
            next_stage=next_stage,
        )
        self.workspace.write_text(project_id, "memory/context-summary.md", content)
        memory.artifact_refs["context_summary"] = "memory/context-summary.md"
        return content
