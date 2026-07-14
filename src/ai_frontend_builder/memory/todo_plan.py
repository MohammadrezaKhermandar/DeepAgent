"""Todo plan creation and transitions."""

from __future__ import annotations

from ai_frontend_builder.contracts.enums import TodoStatus, WorkflowPhase
from ai_frontend_builder.contracts.models import TodoItem, TodoPlan, to_json_dict, utc_now
from ai_frontend_builder.filesystem.workspace import WorkspaceManager

DEFAULT_TODO_DEFINITIONS: list[tuple[str, str, WorkflowPhase, str | None]] = [
    ("receive-brief", "Receive and persist project brief", WorkflowPhase.INIT, "coordinator"),
    ("create-workspace", "Create isolated project workspace", WorkflowPhase.INIT, "coordinator"),
    ("create-plan", "Create and persist Todo Plan", WorkflowPhase.INIT, "coordinator"),
    (
        "product-analysis",
        "Run Product Analysis",
        WorkflowPhase.PRODUCT_ANALYSIS,
        "product-analysis",
    ),
    (
        "design-system",
        "Define design system tokens",
        WorkflowPhase.DESIGN_SYSTEM,
        "design-system",
    ),
    (
        "color-branding",
        "Define color and branding",
        WorkflowPhase.COLOR_BRANDING,
        "color-branding",
    ),
    (
        "ui-components",
        "Specify reusable UI components",
        WorkflowPhase.UI_COMPONENTS,
        "ui-components",
    ),
    ("animation", "Specify motion and animation", WorkflowPhase.ANIMATION, "animation"),
    (
        "frontend-developer",
        "Verify frontend specification readiness (Phase 2)",
        WorkflowPhase.FRONTEND_DEVELOPMENT,
        "frontend-developer",
    ),
    (
        "validation",
        "Run lint, typecheck, and build (Phase 4)",
        WorkflowPhase.VALIDATION,
        "coordinator",
    ),
    (
        "code-review",
        "Review specification completeness (Phase 2)",
        WorkflowPhase.CODE_REVIEW,
        "code-review",
    ),
    (
        "repair",
        "Repair blocking issues (max 2 iterations) (Phase 4)",
        WorkflowPhase.REPAIR,
        "frontend-developer",
    ),
    (
        "final-report",
        "Produce Phase 2 run summary",
        WorkflowPhase.FINAL_REPORT,
        "coordinator",
    ),
]


def create_default_plan(project_id: str) -> TodoPlan:
    items = [
        TodoItem(
            id=item_id,
            title=title,
            description=title,
            status=TodoStatus.PENDING,
            phase=phase,
            agent=agent,
        )
        for item_id, title, phase, agent in DEFAULT_TODO_DEFINITIONS
    ]
    return TodoPlan(project_id=project_id, items=items, current_phase=WorkflowPhase.INIT)


class TodoPlanService:
    """Load, mutate, and persist todo plans."""

    def __init__(self, workspace: WorkspaceManager) -> None:
        self.workspace = workspace

    def initialize(self, project_id: str) -> TodoPlan:
        plan = create_default_plan(project_id)
        self.save(plan)
        return plan

    def save(self, plan: TodoPlan) -> None:
        plan.updated_at = utc_now()
        self.workspace.write_json(plan.project_id, "plan/plan.json", to_json_dict(plan))

    def load(self, project_id: str) -> TodoPlan:
        data = self.workspace.read_json(project_id, "plan/plan.json")
        return TodoPlan.model_validate(data)

    def get_item(self, plan: TodoPlan, item_id: str) -> TodoItem:
        for item in plan.items:
            if item.id == item_id:
                return item
        raise KeyError(f"Todo item not found: {item_id}")

    def transition(
        self,
        plan: TodoPlan,
        item_id: str,
        status: TodoStatus,
        *,
        artifact_path: str | None = None,
        error: str | None = None,
        phase: WorkflowPhase | None = None,
    ) -> TodoPlan:
        item = self.get_item(plan, item_id)
        now = utc_now()
        if status == TodoStatus.IN_PROGRESS and item.started_at is None:
            item.started_at = now
        if status in {TodoStatus.DONE, TodoStatus.FAILED, TodoStatus.SKIPPED}:
            item.completed_at = now
        item.status = status
        if artifact_path is not None:
            item.artifact_path = artifact_path
        if error is not None:
            item.error = error
        if phase is not None:
            plan.current_phase = phase
        elif status == TodoStatus.IN_PROGRESS:
            plan.current_phase = item.phase
        self.save(plan)
        return plan
