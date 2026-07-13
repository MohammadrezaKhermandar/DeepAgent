"""Todo plan transition tests."""

from __future__ import annotations

from pathlib import Path

from ai_frontend_builder.contracts.enums import TodoStatus, WorkflowPhase
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.memory.todo_plan import TodoPlanService


def test_plan_transitions_persist(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    pid = wm.create_project(project_id="plan-demo")
    service = TodoPlanService(wm)
    plan = service.initialize(pid)
    assert plan.current_phase == WorkflowPhase.INIT
    assert len(plan.items) == 13

    service.transition(
        plan,
        "product-analysis",
        TodoStatus.IN_PROGRESS,
        phase=WorkflowPhase.PRODUCT_ANALYSIS,
    )
    service.transition(
        plan,
        "product-analysis",
        TodoStatus.DONE,
        artifact_path="specs/requirements.json",
    )

    reloaded = service.load(pid)
    item = service.get_item(reloaded, "product-analysis")
    assert item.status == TodoStatus.DONE
    assert item.artifact_path == "specs/requirements.json"
    assert reloaded.current_phase == WorkflowPhase.PRODUCT_ANALYSIS
    done, total = reloaded.progress()
    assert done == 1
    assert total == 13
