"""Phase 2 Deep Agents orchestration tests (no OpenAI)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from ai_frontend_builder.agents.fake_runner import FakeAgentRunner, demo_requirements
from ai_frontend_builder.agents.subagents import (
    assert_coordinator_not_in_subagents,
    build_deep_agent_subagents,
    specialist_configs,
)
from ai_frontend_builder.contracts.enums import TodoStatus
from ai_frontend_builder.contracts.models import (
    BrandingSpec,
    ComponentManifest,
    FrontendReadinessReport,
    ProjectMemory,
    RequirementsSpec,
    ReviewReport,
    TodoPlan,
    to_json_dict,
)
from ai_frontend_builder.coordinator.service import CoordinatorService
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.memory.todo_plan import TodoPlanService
from ai_frontend_builder.tools.artifacts import AGENT_OUTPUT_ARTIFACTS, validate_artifact_payload
from ai_frontend_builder.tools.project_tools import ProjectToolContext, build_project_tools


@pytest.fixture(autouse=True)
def _clear_openai_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert os.environ.get("OPENAI_API_KEY") is None


def test_seven_specialists_configured() -> None:
    configs = specialist_configs()
    assert len(configs) == 7
    names = [c.name for c in configs]
    assert "coordinator" not in names
    assert len(set(names)) == 7
    for config in configs:
        assert config.output_artifacts
        assert config.name in AGENT_OUTPUT_ARTIFACTS


def test_coordinator_not_registered_as_subagent() -> None:
    from ai_frontend_builder.agents.scripted_model import ScriptedChatModel, ai_text

    model = ScriptedChatModel(responses=[ai_text("ok")])
    tools = []
    subagents = build_deep_agent_subagents(
        tools=tools,
        models={name: model for name in AGENT_OUTPUT_ARTIFACTS},
    )
    assert_coordinator_not_in_subagents(subagents)
    assert all(s["name"] != "coordinator" for s in subagents)


def test_registry_converted_to_deep_agent_subagent_defs() -> None:
    from ai_frontend_builder.agents.scripted_model import ScriptedChatModel, ai_text

    model = ScriptedChatModel(responses=[ai_text("ok")])
    subagents = build_deep_agent_subagents(
        tools=[],
        models={name: model for name in AGENT_OUTPUT_ARTIFACTS},
    )
    for spec in subagents:
        assert "name" in spec
        assert "description" in spec
        assert "system_prompt" in spec
        assert "tools" in spec
        assert "model" in spec
        assert "Forbidden" in spec["system_prompt"] or "forbidden" in spec["system_prompt"].lower()


def test_project_tools_reject_path_traversal(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    pid = wm.create_project(project_id="tool-secure")
    ctx = ProjectToolContext(wm, project_id=pid, run_id="run-1", thread_id="thread-1")
    tools = {t.name: t for t in build_project_tools(ctx)}
    result = json.loads(tools["read_project_artifact"].invoke({"relative_path": "../secret.txt"}))
    assert result["ok"] is False
    assert "traversal" in result["message"].lower()

    result = json.loads(
        tools["write_project_artifact"].invoke(
            {
                "relative_path": "../../outside.json",
                "content_json": "{}",
            }
        )
    )
    assert result["ok"] is False
    assert "traversal" in result["message"].lower()


def test_artifact_write_validated_before_persist(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    pid = wm.create_project(project_id="validate-write")
    ctx = ProjectToolContext(wm, project_id=pid, run_id="run-1", thread_id="thread-1")
    tools = {t.name: t for t in build_project_tools(ctx)}
    bad = tools["write_project_artifact"].invoke(
        {
            "relative_path": "specs/requirements.json",
            "content_json": json.dumps({"product_name": "x"}),
        }
    )
    payload = json.loads(bad)
    assert payload["ok"] is False
    assert not wm.exists(pid, "specs/requirements.json")

    good_req = demo_requirements()
    ok = tools["write_project_artifact"].invoke(
        {
            "relative_path": "specs/requirements.json",
            "content_json": json.dumps(to_json_dict(good_req), ensure_ascii=False),
        }
    )
    assert json.loads(ok)["ok"] is True
    RequirementsSpec.model_validate(wm.read_json(pid, "specs/requirements.json"))


def test_mocked_e2e_real_graph(tmp_path: Path) -> None:
    brief = (Path(__file__).parent / "fixtures" / "brief_fa.md").read_text(encoding="utf-8")
    wm = WorkspaceManager(tmp_path / "workspace")
    service = CoordinatorService(
        wm, mock_model=True, mock_scenario="happy", include_generation=False
    )
    result = service.build(brief=brief, project_name="demo-fa", project_id="demo-phase2")
    assert result.used_real_graph is True
    assert result.success is True
    assert result.thread_id
    pid = result.project_id

    RequirementsSpec.model_validate(wm.read_json(pid, "specs/requirements.json"))
    pages = wm.read_json(pid, "specs/pages.json")
    assert isinstance(pages, list) and len(pages) >= 2
    tokens = wm.read_json(pid, "specs/design-tokens.json")
    validate_artifact_payload("specs/design-tokens.json", tokens)
    BrandingSpec.model_validate(wm.read_json(pid, "specs/branding.json"))
    ComponentManifest.model_validate(wm.read_json(pid, "specs/components.json"))
    motion = wm.read_json(pid, "specs/motion.json")
    validate_artifact_payload("specs/motion.json", motion)
    FrontendReadinessReport.model_validate(wm.read_json(pid, "reports/frontend-readiness.json"))
    ReviewReport.model_validate(wm.read_json(pid, "reports/review-report.json"))

    memory = ProjectMemory.model_validate(wm.read_json(pid, "memory/project-memory.json"))
    assert memory.thread_id == result.thread_id
    assert memory.last_run_id == result.run_id

    plan = TodoPlan.model_validate(wm.read_json(pid, "plan/plan.json"))
    assert TodoPlanService(wm).get_item(plan, "product-analysis").status == TodoStatus.DONE
    assert TodoPlanService(wm).get_item(plan, "design-system").status == TodoStatus.DONE
    assert TodoPlanService(wm).get_item(plan, "color-branding").status == TodoStatus.DONE
    assert TodoPlanService(wm).get_item(plan, "ui-components").status == TodoStatus.DONE
    assert TodoPlanService(wm).get_item(plan, "animation").status == TodoStatus.DONE

    # Dependency order: product-analysis completed_at <= design-system
    pa = TodoPlanService(wm).get_item(plan, "product-analysis")
    ds = TodoPlanService(wm).get_item(plan, "design-system")
    assert pa.completed_at is not None and ds.completed_at is not None
    assert pa.completed_at <= ds.completed_at

    events = wm.path_events_log(pid).read_text(encoding="utf-8").strip().splitlines()
    types = [json.loads(line).get("event_type") or json.loads(line).get("type") for line in events]
    assert "agent_delegated" in types
    assert "run_started" in types

    summary = wm.read_text(pid, "memory/context-summary.md")
    assert "specs/requirements.json" in summary
    assert '"product_name"' not in summary  # no full JSON body dump
    assert wm.exists(pid, "memory/checkpoints.sqlite3")

    # No Next.js generation in Phase 2
    gen = wm.path_generated_app(pid)
    assert gen.exists()
    assert not any(gen.iterdir())


def test_invalid_product_analysis_blocks_downstream(tmp_path: Path) -> None:
    brief = (Path(__file__).parent / "fixtures" / "brief_fa.md").read_text(encoding="utf-8")
    wm = WorkspaceManager(tmp_path / "workspace")
    service = CoordinatorService(
        wm,
        mock_model=True,
        mock_scenario="invalid_product_analysis",
        include_generation=False,
    )
    result = service.build(brief=brief, project_name="bad-pa", project_id="bad-pa")
    assert result.success is False
    assert not wm.exists(result.project_id, "specs/design-tokens.json")
    assert not wm.exists(result.project_id, "specs/branding.json")
    assert not wm.exists(result.project_id, "specs/components.json")
    plan = TodoPlan.model_validate(wm.read_json(result.project_id, "plan/plan.json"))
    assert TodoPlanService(wm).get_item(plan, "product-analysis").status == TodoStatus.FAILED


def test_resume_reuses_thread_and_skips_completed(tmp_path: Path) -> None:
    brief = (Path(__file__).parent / "fixtures" / "brief_fa.md").read_text(encoding="utf-8")
    wm = WorkspaceManager(tmp_path / "workspace")
    # Seed a partial project as if product-analysis already completed.
    pid = wm.create_project(project_id="resume-demo")
    wm.write_text(pid, "input/brief.md", brief)
    plans = TodoPlanService(wm)
    plan = plans.initialize(pid)
    for item_id in ("receive-brief", "create-workspace", "create-plan", "product-analysis"):
        plans.transition(
            plan,
            item_id,
            TodoStatus.DONE,
            artifact_path="specs/requirements.json"
            if item_id == "product-analysis"
            else None,
        )
    req = demo_requirements()
    wm.write_json(pid, "specs/requirements.json", to_json_dict(req))
    wm.write_json(pid, "specs/pages.json", [to_json_dict(p) for p in req.pages])

    from ai_frontend_builder.memory.project_memory import ProjectMemoryStore

    memory = ProjectMemoryStore(wm).initialize(pid)
    memory.thread_id = "thread-stable-resume-001"
    memory.last_run_id = "run-old"
    memory.completed_agents = ["product-analysis"]
    memory.completed_artifacts = ["specs/requirements.json", "specs/pages.json"]
    ProjectMemoryStore(wm).save(memory)

    service = CoordinatorService(
        wm, mock_model=True, mock_scenario="resume", include_generation=False
    )
    result = service.resume(pid)
    assert result.success is True
    assert result.thread_id == "thread-stable-resume-001"
    assert result.thread_id != "run-old"
    memory2 = ProjectMemory.model_validate(wm.read_json(pid, "memory/project-memory.json"))
    assert memory2.thread_id == "thread-stable-resume-001"
    assert wm.exists(pid, "specs/design-tokens.json")
    assert wm.exists(pid, "specs/components.json")
    plan2 = TodoPlan.model_validate(wm.read_json(pid, "plan/plan.json"))
    assert TodoPlanService(wm).get_item(plan2, "product-analysis").status == TodoStatus.DONE
    assert TodoPlanService(wm).get_item(plan2, "design-system").status == TodoStatus.DONE


def test_status_performs_no_model_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    brief = (Path(__file__).parent / "fixtures" / "brief_fa.md").read_text(encoding="utf-8")
    wm = WorkspaceManager(tmp_path / "workspace")
    FakeAgentRunner(wm).run_mock_project(brief=brief, project_id="status-demo", project_name="x")

    # Ensure status does not call create_deep_agent / models.
    import ai_frontend_builder.coordinator.service as svc

    def _boom(*_a, **_k):  # noqa: ANN001
        raise AssertionError("status must not build a Deep Agent graph")

    monkeypatch.setattr(svc, "create_deep_agent", _boom)
    service = CoordinatorService(wm, mock_model=True, include_generation=False)
    snap = service.status("status-demo")
    assert snap.project_id == "status-demo"
    assert snap.todo_total == 13


def test_phase1_fake_runner_still_works(tmp_path: Path) -> None:
    brief = (Path(__file__).parent / "fixtures" / "brief_fa.md").read_text(encoding="utf-8")
    wm = WorkspaceManager(tmp_path / "workspace")
    result = FakeAgentRunner(wm).run_mock_project(
        brief=brief, project_id="phase1-compat", project_name="نوآویژن"
    )
    assert result["project_id"] == "phase1-compat"
    RequirementsSpec.model_validate(wm.read_json("phase1-compat", "specs/requirements.json"))
