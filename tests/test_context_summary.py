"""Context summary tests."""

from __future__ import annotations

from pathlib import Path

from ai_frontend_builder.context.summary import (
    ContextSummaryService,
    build_context_summary_markdown,
)
from ai_frontend_builder.contracts.models import ProjectMemory
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.memory.todo_plan import TodoPlanService


def test_context_summary_references_artifacts(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    pid = wm.create_project(project_id="ctx-demo")
    plan = TodoPlanService(wm).initialize(pid)
    memory = ProjectMemory(
        project_id=pid,
        stable_decisions=["language=fa"],
        page_list=["home", "about"],
        artifact_refs={"requirements": "specs/requirements.json"},
    )
    md = build_context_summary_markdown(
        project_id=pid,
        product_name="نوآویژن",
        plan=plan,
        memory=memory,
        artifact_status={"plan": True, "requirements": False},
    )
    assert "نوآویژن" in md
    assert "specs/requirements.json" in md
    assert "home" in md

    service = ContextSummaryService(wm)
    service.write(pid, product_name="نوآویژن", plan=plan, memory=memory)
    saved = wm.read_text(pid, "memory/context-summary.md")
    assert "Context Summary" in saved
