"""Mocked coordinator workflow (FakeAgentRunner) tests."""

from __future__ import annotations

from pathlib import Path

from ai_frontend_builder.agents.fake_runner import FakeAgentRunner
from ai_frontend_builder.contracts.models import ProjectMemory, RequirementsSpec, TodoPlan
from ai_frontend_builder.filesystem.workspace import WorkspaceManager


def test_mock_workflow_creates_required_artifacts(tmp_path: Path) -> None:
    brief = (Path(__file__).parent / "fixtures" / "brief_fa.md").read_text(encoding="utf-8")
    wm = WorkspaceManager(tmp_path / "workspace")
    runner = FakeAgentRunner(wm)
    result = runner.run_mock_project(
        brief=brief,
        project_name="demo-fa",
        project_id="demo-fa",
    )
    pid = result["project_id"]
    assert pid == "demo-fa"

    plan = TodoPlan.model_validate(wm.read_json(pid, "plan/plan.json"))
    memory = ProjectMemory.model_validate(wm.read_json(pid, "memory/project-memory.json"))
    requirements = RequirementsSpec.model_validate(wm.read_json(pid, "specs/requirements.json"))

    assert plan.project_id == pid
    assert memory.project_id == pid
    assert requirements.direction == "rtl"
    assert len(requirements.pages) >= 2
    assert wm.exists(pid, "specs/branding.json")
    assert wm.exists(pid, "specs/components.json")
    assert wm.exists(pid, "specs/motion.json")
    assert wm.exists(pid, "memory/context-summary.md")
    assert wm.exists(pid, "logs/events.jsonl")
    assert "نوآ" in requirements.product_name or requirements.product_name == "demo-fa"
