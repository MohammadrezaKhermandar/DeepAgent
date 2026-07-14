"""Phase 3 generation tests (no OpenAI, no Node/pnpm)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from ai_frontend_builder.agents.fake_runner import (
    demo_branding,
    demo_components,
    demo_design_tokens,
    demo_motion,
    demo_requirements,
)
from ai_frontend_builder.contracts.enums import TodoStatus
from ai_frontend_builder.contracts.models import (
    FrontendReadinessReport,
    GeneratedAppManifest,
    ReviewReport,
    StaticValidationReport,
    to_json_dict,
)
from ai_frontend_builder.coordinator.service import CoordinatorService
from ai_frontend_builder.errors import InvalidArtifactError, MissingArtifactError
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.generation.planner import build_generation_plan, validate_route
from ai_frontend_builder.generation.scaffolder import NextProjectScaffolder
from ai_frontend_builder.generation.service import GenerationService
from ai_frontend_builder.generation.tools import GenerationToolContext, build_generation_tools
from ai_frontend_builder.generation.validator import StaticGeneratedAppValidator
from ai_frontend_builder.generation.writer import (
    PROTECTED_FILES,
    GeneratedAppWriter,
    GeneratedAppWriterError,
)
from ai_frontend_builder.memory.project_memory import ProjectMemoryStore
from ai_frontend_builder.memory.todo_plan import TodoPlanService


@pytest.fixture(autouse=True)
def _clear_openai_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert os.environ.get("OPENAI_API_KEY") is None


def _seed_phase2(wm: WorkspaceManager, pid: str, *, ready: bool = True, blocking: int = 0) -> None:
    brief = (Path(__file__).parent / "fixtures" / "brief_fa.md").read_text(encoding="utf-8")
    wm.create_project(project_id=pid)
    wm.write_text(pid, "input/brief.md", brief)
    req = demo_requirements()
    wm.write_json(pid, "specs/requirements.json", to_json_dict(req))
    wm.write_json(pid, "specs/pages.json", [to_json_dict(p) for p in req.pages])
    wm.write_json(
        pid, "specs/design-tokens.json", [to_json_dict(t) for t in demo_design_tokens()]
    )
    wm.write_json(pid, "specs/branding.json", to_json_dict(demo_branding()))
    wm.write_json(pid, "specs/components.json", to_json_dict(demo_components()))
    wm.write_json(pid, "specs/motion.json", [to_json_dict(m) for m in demo_motion()])
    wm.write_json(
        pid,
        "reports/frontend-readiness.json",
        to_json_dict(
            FrontendReadinessReport(
                project_id=pid,
                ready=ready,
                checked_artifacts=["specs/requirements.json"],
            )
        ),
    )
    report = ReviewReport(project_id=pid, findings=[], blocking_count=blocking)
    wm.write_json(pid, "reports/review-report.json", to_json_dict(report))
    plans = TodoPlanService(wm)
    plan = plans.initialize(pid)
    for item_id in (
        "receive-brief",
        "create-workspace",
        "create-plan",
        "product-analysis",
        "design-system",
        "color-branding",
        "ui-components",
        "animation",
    ):
        plans.transition(plan, item_id, TodoStatus.DONE)
    memory = ProjectMemoryStore(wm).initialize(pid)
    memory.thread_id = "thread-phase3-stable"
    memory.stable_decisions.append("product_name=نوآویژن")
    ProjectMemoryStore(wm).save(memory)


def test_missing_phase2_artifacts_block_generation(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    pid = wm.create_project(project_id="missing-specs")
    wm.write_text(pid, "input/brief.md", "x")
    ProjectMemoryStore(wm).initialize(pid)
    with pytest.raises((MissingArtifactError, InvalidArtifactError)):
        GenerationService(wm, mock_model=True).load_validated_specs(pid)


def test_invalid_readiness_blocks_generation(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    _seed_phase2(wm, "not-ready", ready=False)
    with pytest.raises(InvalidArtifactError, match="readiness"):
        GenerationService(wm, mock_model=True).load_validated_specs("not-ready")


def test_writer_rejects_absolute_and_traversal(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    pid = wm.create_project(project_id="writer-sec")
    writer = GeneratedAppWriter(wm, pid)
    with pytest.raises(GeneratedAppWriterError):
        writer.resolve(str(tmp_path / "escape.tsx"))
    with pytest.raises(GeneratedAppWriterError):
        writer.write_text("../outside.tsx", "x")
    with pytest.raises(GeneratedAppWriterError):
        writer.write_text("node_modules/pkg.js", "x")
    with pytest.raises(GeneratedAppWriterError):
        writer.write_text(".next/cache.js", "x")


def test_protected_files_cannot_be_overwritten_by_agent_tools(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    _seed_phase2(wm, "protected-demo")
    specs = GenerationService(wm, mock_model=True).load_validated_specs("protected-demo")
    plan = build_generation_plan(
        project_id="protected-demo",
        requirements=specs["requirements"],
        pages=specs["pages"],
        branding=specs["branding"],
        components=specs["components"],
    )
    writer = GeneratedAppWriter(wm, "protected-demo")
    NextProjectScaffolder(writer).scaffold(
        plan,
        requirements=specs["requirements"],
        branding=specs["branding"],
        tokens=specs["tokens"],
    )
    manifest = GeneratedAppManifest(project_id="protected-demo")
    ctx = GenerationToolContext(
        wm,
        project_id="protected-demo",
        run_id="run-1",
        thread_id="thread-1",
        writer=writer,
        plan=plan,
        manifest=manifest,
    )
    tools = {t.name: t for t in build_generation_tools(ctx)}
    result = json.loads(
        tools["write_generated_source_file"].invoke(
            {
                "relative_path": "package.json",
                "content": "{}",
                "category": "hack",
            }
        )
    )
    assert result["ok"] is False
    assert "Protected" in result["message"]


def test_scaffolder_package_json_rules(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    _seed_phase2(wm, "scaffold-demo")
    specs = GenerationService(wm, mock_model=True).load_validated_specs("scaffold-demo")
    plan = build_generation_plan(
        project_id="scaffold-demo",
        requirements=specs["requirements"],
        pages=specs["pages"],
        branding=specs["branding"],
        components=specs["components"],
    )
    writer = GeneratedAppWriter(wm, "scaffold-demo")
    files = NextProjectScaffolder(writer).scaffold(
        plan,
        requirements=specs["requirements"],
        branding=specs["branding"],
        tokens=specs["tokens"],
    )
    assert {f.relative_path for f in files if f.protected} == set(PROTECTED_FILES)
    pkg = json.loads(writer.read_text("package.json"))
    assert "preinstall" not in pkg.get("scripts", {})
    assert "postinstall" not in pkg.get("scripts", {})
    assert "*" not in json.dumps(pkg["dependencies"])
    assert pkg["dependencies"]["next"] == "15.5.18"
    assert pkg["aifb"]["templateVersion"] == "5.0.0"
    for script in ("dev", "build", "start", "lint", "typecheck"):
        assert script in pkg["scripts"]
    layout = writer.read_text("src/app/layout.tsx")
    assert 'lang="fa"' in layout
    assert 'dir="rtl"' in layout
    assert "DirectionProvider" in layout
    assert "ThemeProvider" in layout
    assert writer.exists("src/components/theme-toggle.tsx")
    css = writer.read_text("src/app/globals.css")
    assert "--background" in css and ".dark" in css and "--primary" in css


def test_duplicate_and_unsafe_routes_rejected() -> None:
    with pytest.raises(InvalidArtifactError):
        validate_route("/../secret")
    with pytest.raises(InvalidArtifactError):
        validate_route("about")
    req = demo_requirements()
    pages = list(req.pages)
    pages.append(pages[0].model_copy())
    with pytest.raises(InvalidArtifactError, match="Duplicate"):
        build_generation_plan(
            project_id="x",
            requirements=req,
            pages=pages,
            branding=demo_branding(),
            components=demo_components(),
        )


def test_mocked_generation_e2e_real_graph(tmp_path: Path) -> None:
    brief = (Path(__file__).parent / "fixtures" / "brief_fa.md").read_text(encoding="utf-8")
    wm = WorkspaceManager(tmp_path / "workspace")
    service = CoordinatorService(
        wm, mock_model=True, mock_scenario="happy", include_generation=True
    )
    result = service.build(brief=brief, project_name="demo-gen", project_id="demo-gen")
    assert result.used_real_graph is True
    assert result.success is True
    assert result.generation_passed is True
    assert result.thread_id
    pid = result.project_id

    layout = GeneratedAppWriter(wm, pid).read_text("src/app/layout.tsx")
    assert 'lang="fa"' in layout and 'dir="rtl"' in layout
    assert GeneratedAppWriter(wm, pid).exists("src/app/page.tsx")
    assert GeneratedAppWriter(wm, pid).exists("src/app/about/page.tsx")
    assert GeneratedAppWriter(wm, pid).exists("src/app/about/loading.tsx")

    manifest = GeneratedAppManifest.model_validate(
        wm.read_json(pid, "reports/generated-app-manifest.json")
    )
    routes = {r.route for r in manifest.routes}
    assert "/" in routes and "/about" in routes
    for entry in manifest.files:
        if entry.generated_by == "frontend-developer":
            assert (
                GeneratedAppWriter(wm, pid).sha256_of(entry.relative_path)
                == entry.content_sha256
            )

    report = StaticValidationReport.model_validate(
        wm.read_json(pid, "reports/static-validation.json")
    )
    assert report.passed is True

    events = [
        json.loads(line)
        for line in wm.path_events_log(pid).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    types = [e.get("event_type") or e.get("type") for e in events]
    assert "frontend_generation_delegated" in types
    assert "scaffold_created" in types
    assert "agent_delegated" in types
    assert "generation_completed" in types

    pkg = json.loads(GeneratedAppWriter(wm, pid).read_text("package.json"))
    assert "preinstall" not in pkg.get("scripts", {})


def test_manifest_hash_mismatch_and_missing_file(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    _seed_phase2(wm, "hash-demo")
    result = GenerationService(wm, mock_model=True).generate("hash-demo")
    assert result.validation_passed
    writer = GeneratedAppWriter(wm, "hash-demo")
    writer.write_text("src/app/page.tsx", "// changed\n", allow_protected=False)
    manifest = GeneratedAppManifest.model_validate(
        wm.read_json("hash-demo", "reports/generated-app-manifest.json")
    )
    plan = build_generation_plan(
        project_id="hash-demo",
        requirements=demo_requirements(),
        pages=demo_requirements().pages,
        branding=demo_branding(),
        components=demo_components(),
    )
    report = StaticGeneratedAppValidator(writer).validate(
        project_id="hash-demo", plan=plan, manifest=manifest
    )
    assert report.passed is False
    assert any("hash" in f.id or "hash" in f.message.lower() for f in report.findings)

    page = writer.root / "src/app/about/page.tsx"
    page.unlink()
    report2 = StaticGeneratedAppValidator(writer).validate(
        project_id="hash-demo", plan=plan, manifest=manifest
    )
    assert report2.passed is False


def test_placeholder_and_secret_reported(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    _seed_phase2(wm, "bad-content")
    GenerationService(wm, mock_model=True).generate("bad-content")
    writer = GeneratedAppWriter(wm, "bad-content")
    writer.write_text(
        "src/components/sections/bad.tsx",
        "export function Bad(){ return <p>TODO lorem ipsum sk-abcdefghijklmnop</p>; }\n",
        allow_protected=False,
    )
    plan = build_generation_plan(
        project_id="bad-content",
        requirements=demo_requirements(),
        pages=demo_requirements().pages,
        branding=demo_branding(),
        components=demo_components(),
    )
    manifest = GeneratedAppManifest.model_validate(
        wm.read_json("bad-content", "reports/generated-app-manifest.json")
    )
    report = StaticGeneratedAppValidator(writer).validate(
        project_id="bad-content", plan=plan, manifest=manifest
    )
    assert report.passed is False


def test_physical_direction_classes_reported(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    _seed_phase2(wm, "rtl-check")
    GenerationService(wm, mock_model=True).generate("rtl-check")
    writer = GeneratedAppWriter(wm, "rtl-check")
    writer.write_text(
        "src/components/sections/bad-dir.tsx",
        'export function BadDir(){ return <div className="ml-4 text-left">x</div>; }\n',
    )
    plan = build_generation_plan(
        project_id="rtl-check",
        requirements=demo_requirements(),
        pages=demo_requirements().pages,
        branding=demo_branding(),
        components=demo_components(),
    )
    manifest = GeneratedAppManifest.model_validate(
        wm.read_json("rtl-check", "reports/generated-app-manifest.json")
    )
    report = StaticGeneratedAppValidator(writer).validate(
        project_id="rtl-check", plan=plan, manifest=manifest
    )
    assert any(f.category == "rtl" for f in report.findings)


def test_resume_same_thread_skips_valid_and_fills_missing(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    _seed_phase2(wm, "resume-gen")
    first = GenerationService(wm, mock_model=True).generate("resume-gen")
    assert first.validation_passed
    writer = GeneratedAppWriter(wm, "resume-gen")
    about = writer.root / "src/app/about/page.tsx"
    about.unlink()
    service = CoordinatorService(wm, mock_model=True, include_generation=True)
    result = service.resume("resume-gen")
    assert result.thread_id == "thread-phase3-stable"
    assert result.success is True
    assert writer.exists("src/app/about/page.tsx")


def test_status_no_model_shows_generation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    wm = WorkspaceManager(tmp_path / "workspace")
    _seed_phase2(wm, "status-gen")
    GenerationService(wm, mock_model=True).generate("status-gen")
    import ai_frontend_builder.coordinator.service as svc

    monkeypatch.setattr(
        svc,
        "create_deep_agent",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("no model")),
    )
    snap = CoordinatorService(wm, mock_model=True, include_generation=False).status("status-gen")
    assert snap.manifest_present is True
    assert snap.routes_generated >= 2
    assert snap.static_validation_passed is True
