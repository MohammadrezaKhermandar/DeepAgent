"""Context summary generation for future agent turns."""

from __future__ import annotations

from ai_frontend_builder.contracts.models import ProjectMemory, TodoPlan
from ai_frontend_builder.filesystem.workspace import WorkspaceManager


def build_context_summary_markdown(
    *,
    project_id: str,
    product_name: str,
    plan: TodoPlan,
    memory: ProjectMemory,
    artifact_status: dict[str, bool],
) -> str:
    """Build a concise Markdown summary with artifact path references."""
    done, total = plan.progress()
    present = [name for name, ok in artifact_status.items() if ok]
    missing = [name for name, ok in artifact_status.items() if not ok]

    lines = [
        f"# Context Summary — `{project_id}`",
        "",
        f"- **Product:** {product_name}",
        f"- **Phase:** `{plan.current_phase}`",
        f"- **Todo progress:** {done}/{total}",
        "",
        "## Stable decisions",
    ]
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
    for key, rel in sorted(memory.artifact_refs.items()):
        lines.append(f"- `{key}` → `{rel}`")
    if not memory.artifact_refs:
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
    ) -> str:
        status = self.workspace.list_artifact_status(project_id)
        content = build_context_summary_markdown(
            project_id=project_id,
            product_name=product_name,
            plan=plan,
            memory=memory,
            artifact_status=status,
        )
        self.workspace.write_text(project_id, "memory/context-summary.md", content)
        memory.artifact_refs["context_summary"] = "memory/context-summary.md"
        return content
