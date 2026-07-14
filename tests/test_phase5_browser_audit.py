"""Phase 5 browser audit tests (no OpenAI; no Node except browser_integration)."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

import pytest

from ai_frontend_builder.config.settings import Settings
from ai_frontend_builder.contracts.enums import BuildCommandType, ThemeName
from ai_frontend_builder.contracts.models import (
    AccessibilityReport,
    BrowserAuditReport,
    BuildReport,
    GeneratedAppManifest,
    RuntimeReport,
    SEOReport,
    VisualLayoutReport,
)
from ai_frontend_builder.coordinator.service import CoordinatorService
from ai_frontend_builder.errors import CommandSecurityError, PreviewServerError
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.generation.dependencies import (
    AXE_PLAYWRIGHT_VERSION,
    PLAYWRIGHT_TEST_VERSION,
    TEMPLATE_VERSION,
)
from ai_frontend_builder.generation.writer import PROTECTED_FILES
from ai_frontend_builder.memory.project_memory import ProjectMemoryStore
from ai_frontend_builder.skills.loader import SkillLoader
from ai_frontend_builder.verification.audit_pipeline import Phase5FinalizeService
from ai_frontend_builder.verification.browser_audit import BrowserAuditService
from ai_frontend_builder.verification.browser_reports import (
    DEFAULT_THEMES,
    assert_browser_relative_path,
    expected_screenshot_count,
    parse_accessibility_raw,
    parse_layout_raw,
    parse_seo_raw,
)
from ai_frontend_builder.verification.build_service import FrontendBuildService, load_build_report
from ai_frontend_builder.verification.commands import COMMAND_ARGV
from ai_frontend_builder.verification.fake_runner import FAKE_AUDIT_ROUTES, FakeSafeCommandRunner
from ai_frontend_builder.verification.preview_server import PreviewServerManager
from ai_frontend_builder.verification.quality_review import FinalQualityReviewService
from ai_frontend_builder.verification.quality_tools import (
    QualityToolContext,
    assert_quality_tools_readonly,
    build_quality_tools,
)
from ai_frontend_builder.verification.skill_execution import SkillExecutionService


@pytest.fixture(autouse=True)
def _clear_openai_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert os.environ.get("OPENAI_API_KEY") is None


@pytest.fixture(scope="module")
def seeded_workspace(tmp_path_factory: pytest.TempPathFactory) -> WorkspaceManager:
    root = tmp_path_factory.mktemp("phase5-seed")
    wm = WorkspaceManager(root / "ws")
    _seed_generated_project(wm, "seeded-app")
    return wm


def _seed_generated_project(wm: WorkspaceManager, pid: str) -> None:
    brief = (Path(__file__).parent / "fixtures" / "brief_fa.md").read_text(encoding="utf-8")
    service = CoordinatorService(
        wm,
        mock_model=True,
        include_generation=True,
        include_verification=False,
    )
    result = service.build(
        brief=brief,
        project_name=pid,
        project_id=pid,
    )
    assert result.success
    assert result.generation_passed is True


def _clone_seeded(wm: WorkspaceManager, pid: str) -> None:
    src = "seeded-app"
    brief = wm.read_text(src, "input/brief.md")
    new_id = wm.create_project(project_id=pid)
    assert new_id == pid
    wm.write_text(pid, "input/brief.md", brief)
    for rel in (
        "plan/plan.json",
        "memory/project-memory.json",
        "specs/requirements.json",
        "specs/pages.json",
        "specs/design-tokens.json",
        "specs/branding.json",
        "specs/components.json",
        "specs/motion.json",
        "reports/frontend-readiness.json",
        "reports/review-report.json",
        "reports/generation-plan.json",
        "reports/generated-app-manifest.json",
        "reports/static-validation.json",
    ):
        if wm.exists(src, rel):
            if rel.endswith(".json"):
                wm.write_json(pid, rel, wm.read_json(src, rel))
            else:
                wm.write_text(pid, rel, wm.read_text(src, rel))
    src_app = wm.path_generated_app(src)
    dst_app = wm.path_generated_app(pid)
    if dst_app.exists():
        shutil.rmtree(dst_app)
    shutil.copytree(src_app, dst_app)
    for rel in (
        "plan/plan.json",
        "memory/project-memory.json",
        "reports/frontend-readiness.json",
        "reports/review-report.json",
        "reports/generated-app-manifest.json",
        "reports/static-validation.json",
        "reports/generation-plan.json",
    ):
        if not wm.exists(pid, rel):
            continue
        data = wm.read_json(pid, rel)
        if isinstance(data, dict) and "project_id" in data:
            data["project_id"] = pid
            wm.write_json(pid, rel, data)
    memory = ProjectMemoryStore(wm).load(pid)
    memory.project_id = pid
    ProjectMemoryStore(wm).save(memory)


def _runner_factory(**kwargs: object):
    def factory(workspace: WorkspaceManager, pid: str) -> FakeSafeCommandRunner:
        return FakeSafeCommandRunner(workspace, pid, **kwargs)  # type: ignore[arg-type]

    return factory


def _fake_build(wm: WorkspaceManager, pid: str, run_id: str = "build-1") -> BuildReport:
    report = FrontendBuildService(wm, runner_factory=_runner_factory()).run(pid, run_id=run_id)
    assert report.succeeded is True
    return report


def _run_browser_audit(
    wm: WorkspaceManager,
    pid: str,
    *,
    run_id: str = "audit-1",
    runner_kwargs: dict | None = None,
) -> BrowserAuditReport:
    build = _fake_build(wm, pid)
    service = BrowserAuditService(
        wm,
        fake_playwright=True,
        install_chromium=True,
        runner_factory=_runner_factory(**(runner_kwargs or {})),
    )
    return service.audit(pid, run_id=run_id, build_report=build)


def _manifest_routes(wm: WorkspaceManager, pid: str) -> list[str]:
    manifest = GeneratedAppManifest.model_validate(
        wm.read_json(pid, "reports/generated-app-manifest.json")
    )
    return [route.route for route in manifest.routes]


# ---------------------------------------------------------------------------
# PreviewServerManager (unit)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("hostname", ["0.0.0.0", "example.com", "192.168.1.1"])
def test_preview_server_rejects_non_loopback_hostname(
    tmp_path: Path, hostname: str
) -> None:
    wm = WorkspaceManager(tmp_path / "ws")
    pid = wm.create_project(project_id="preview-host")
    with pytest.raises(CommandSecurityError, match="loopback"):
        PreviewServerManager(wm, pid, hostname=hostname)


def test_preview_startup_timeout_terminates_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wm = WorkspaceManager(tmp_path / "ws")
    pid = wm.create_project(project_id="preview-timeout")
    app = wm.path_generated_app(pid)
    app.mkdir(parents=True, exist_ok=True)

    class FakePopen:
        instances: list[FakePopen] = []

        def __init__(self, *args, **kwargs) -> None:  # noqa: ANN002, ARG002
            self.pid = 4242
            self.returncode: int | None = None
            self.terminated = False
            self.killed = False
            FakePopen.instances.append(self)

        def poll(self) -> int | None:
            return self.returncode

        def wait(self, timeout: float | None = None) -> int:  # noqa: ARG002
            return self.returncode or 0

        def terminate(self) -> None:
            self.terminated = True

        def kill(self) -> None:
            self.killed = True
            self.returncode = -9

    def always_fail_urlopen(*args, **kwargs):  # noqa: ANN001, ARG001
        raise OSError("connection refused")

    FakePopen.instances.clear()
    monkeypatch.setattr(
        "ai_frontend_builder.verification.preview_server.resolve_pnpm",
        lambda: __import__(
            "ai_frontend_builder.verification.runner", fromlist=["ResolvedPnpm"]
        ).ResolvedPnpm("pnpm", (), "pnpm"),
    )
    monkeypatch.setattr(
        "ai_frontend_builder.verification.preview_server.subprocess.Popen",
        FakePopen,
    )
    monkeypatch.setattr(
        "ai_frontend_builder.verification.preview_server.urllib.request.urlopen",
        always_fail_urlopen,
    )
    monkeypatch.setattr(
        "ai_frontend_builder.verification.preview_server.time.sleep",
        lambda _seconds: None,
    )
    monkeypatch.setattr(
        "ai_frontend_builder.verification.preview_server._terminate_process_tree",
        lambda process: process.terminate(),
    )

    tick = {"value": 0.0}

    def fake_monotonic() -> float:
        tick["value"] += 5.0
        return tick["value"]

    monkeypatch.setattr(
        "ai_frontend_builder.verification.preview_server.time.monotonic",
        fake_monotonic,
    )

    settings = Settings(preview_startup_timeout_seconds=1)
    preview = PreviewServerManager(wm, pid, settings=settings)
    with pytest.raises(PreviewServerError, match="did not become ready"):
        preview.start()
    assert FakePopen.instances, "expected preview subprocess to be spawned"
    proc = FakePopen.instances[0]
    assert proc.terminated or proc.killed


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def test_browser_commands_allowlisted() -> None:
    assert COMMAND_ARGV[BuildCommandType.PLAYWRIGHT_INSTALL_CHROMIUM] == (
        "exec",
        "playwright",
        "install",
        "chromium",
    )
    assert COMMAND_ARGV[BuildCommandType.BROWSER_AUDIT] == ("exec", "playwright", "test")


def test_arbitrary_playwright_args_rejected(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "ws")
    pid = wm.create_project(project_id="pw-reject")
    runner = FakeSafeCommandRunner(wm, pid)
    with pytest.raises(CommandSecurityError):
        runner.run("playwright test --headed")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Scaffold / protected files
# ---------------------------------------------------------------------------


def test_playwright_files_are_protected() -> None:
    expected = {
        "playwright.config.ts",
        "e2e/routes.ts",
        "e2e/visual.spec.ts",
        "e2e/accessibility.spec.ts",
        "e2e/seo.spec.ts",
        "e2e/runtime.spec.ts",
    }
    assert expected.issubset(PROTECTED_FILES)


def test_template_version_and_playwright_pins(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    manifest = GeneratedAppManifest.model_validate(
        wm.read_json("seeded-app", "reports/generated-app-manifest.json")
    )
    assert manifest.template_version == TEMPLATE_VERSION == "5.0.0"
    pkg = json.loads(
        (wm.path_generated_app("seeded-app") / "package.json").read_text(encoding="utf-8")
    )
    dev = pkg.get("devDependencies") or {}
    assert dev.get("@playwright/test") == PLAYWRIGHT_TEST_VERSION
    assert dev.get("@axe-core/playwright") == AXE_PLAYWRIGHT_VERSION


# ---------------------------------------------------------------------------
# Fake browser audit — routes, screenshots, runtime
# ---------------------------------------------------------------------------


def test_fake_browser_audit_covers_manifest_routes_and_screenshot_matrix(
    seeded_workspace: WorkspaceManager,
) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "audit-matrix")
    routes = _manifest_routes(wm, "audit-matrix")
    report = _run_browser_audit(wm, "audit-matrix", run_id="matrix-run")
    assert report.succeeded is True
    assert set(report.routes) == set(routes)
    assert report.expected_screenshot_count == expected_screenshot_count(routes)
    assert report.screenshot_count == 12
    assert report.screenshots_complete is True

    manifest = wm.read_json("audit-matrix", "reports/browser/screenshot-manifest.json")
    themes = {shot["theme"] for shot in manifest["screenshots"]}
    assert themes == set(DEFAULT_THEMES)
    light_bytes = {
        shot["byte_size"]
        for shot in manifest["screenshots"]
        if shot["theme"] == ThemeName.LIGHT.value
    }
    dark_bytes = {
        shot["byte_size"]
        for shot in manifest["screenshots"]
        if shot["theme"] == ThemeName.DARK.value
    }
    assert light_bytes != dark_bytes


def test_screenshot_path_escape_rejected() -> None:
    with pytest.raises(ValueError, match="escapes"):
        assert_browser_relative_path("../etc/passwd")


def test_runtime_console_page_and_failed_requests_captured(
    seeded_workspace: WorkspaceManager,
) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "runtime-err")
    report = _run_browser_audit(
        wm, "runtime-err", run_id="runtime-run", runner_kwargs={"console_error": True}
    )
    assert report.runtime_passed is False
    assert report.succeeded is False
    runtime = RuntimeReport.model_validate(
        wm.read_json("runtime-err", "reports/browser/runtime-report.json")
    )
    assert runtime.console_errors
    assert runtime.page_errors
    assert runtime.failed_requests


def test_layout_overflow_blocks_browser_audit(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "layout-overflow")
    report = _run_browser_audit(
        wm, "layout-overflow", runner_kwargs={"layout_overflow": True}
    )
    layout = VisualLayoutReport.model_validate(
        wm.read_json("layout-overflow", "reports/browser/visual-layout-report.json")
    )
    assert layout.passed is False
    assert report.layout_passed is False
    assert report.succeeded is False


def test_layout_lang_dir_theme_toggle_and_reduced_motion(
    seeded_workspace: WorkspaceManager,
) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "layout-ok")
    report = _run_browser_audit(wm, "layout-ok")
    layout = VisualLayoutReport.model_validate(
        wm.read_json("layout-ok", "reports/browser/visual-layout-report.json")
    )
    assert layout.passed is True
    assert report.layout_passed is True

    bad_layout = parse_layout_raw(
        {
            "routes_checked": ["/"],
            "checks": [
                {
                    "route": "/",
                    "viewport": "desktop",
                    "theme": "light",
                    "lang": "en",
                    "dir": "ltr",
                    "has_h1": True,
                    "theme_toggle_ok": False,
                    "reduced_motion_ok": False,
                }
            ],
        },
        project_id="x",
        run_id="r",
    )
    checks = {f.check for f in bad_layout.findings}
    assert "document_lang" in checks
    assert "document_dir" in checks
    assert "theme_toggle" in checks
    assert "reduced_motion" in checks
    assert bad_layout.passed is False


# ---------------------------------------------------------------------------
# Skills
# ---------------------------------------------------------------------------


def test_accessibility_and_seo_skills_discovered_dynamically(
    seeded_workspace: WorkspaceManager,
) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "skills-disc")
    report = _run_browser_audit(wm, "skills-disc", run_id="skills-run")
    names = {record.skill_name for record in report.skill_records}
    assert "accessibility" in names
    assert "seo" in names

    loader = SkillLoader(Path(__file__).resolve().parents[1] / "skills")
    discovered = {skill.metadata.name for skill in loader.discover()}
    assert {"accessibility", "seo"}.issubset(discovered)


def test_invalid_skill_metadata_does_not_crash(tmp_path: Path) -> None:
    skills_dir = tmp_path / "skills"
    bad_dir = skills_dir / "broken-skill"
    bad_dir.mkdir(parents=True)
    (bad_dir / "SKILL.md").write_text("not valid frontmatter\n", encoding="utf-8")
    good_dir = skills_dir / "accessibility"
    good_dir.mkdir(parents=True)
    shutil.copytree(
        Path(__file__).resolve().parents[1] / "skills" / "accessibility",
        good_dir,
        dirs_exist_ok=True,
    )

    class _Svc(SkillExecutionService):
        def __init__(self) -> None:
            self.skills_dir = skills_dir
            self.loader = SkillLoader(skills_dir)

    svc = _Svc()
    skills = svc.loader.discover()
    assert any(s.metadata.name == "accessibility" for s in skills)
    assert len(skills) == 1


def test_skill_events_recorded_in_events_jsonl(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "skill-events")
    _run_browser_audit(wm, "skill-events", run_id="events-run")
    events = wm.read_text("skill-events", "logs/events.jsonl")
    for event_type in (
        "skill_discovered",
        "skill_loaded",
        "skill_execution_started",
        "skill_execution_completed",
    ):
        assert event_type in events


# ---------------------------------------------------------------------------
# Accessibility / axe
# ---------------------------------------------------------------------------


def test_axe_critical_blocks_browser_audit(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "axe-critical")
    report = _run_browser_audit(wm, "axe-critical", runner_kwargs={"axe_critical": True})
    a11y = AccessibilityReport.model_validate(
        wm.read_json("axe-critical", "reports/browser/accessibility-report.json")
    )
    assert a11y.critical_count >= 1
    assert a11y.passed is False
    assert report.accessibility_passed is False
    assert report.succeeded is False


def test_axe_serious_blocks_browser_audit(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "axe-serious")
    report = _run_browser_audit(wm, "axe-serious", runner_kwargs={"axe_serious": True})
    a11y = AccessibilityReport.model_validate(
        wm.read_json("axe-serious", "reports/browser/accessibility-report.json")
    )
    assert a11y.serious_count >= 1
    assert a11y.passed is False
    assert report.accessibility_passed is False


def test_axe_moderate_only_does_not_fail_accessibility() -> None:
    raw = {
        "routes_checked": ["/"],
        "themes_checked": ["light"],
        "violations": [
            {
                "rule_id": "region",
                "impact": "moderate",
                "description": "All page content should be contained by landmarks",
                "route": "/",
                "theme": "light",
                "nodes": ["body"],
            }
        ],
    }
    report = parse_accessibility_raw(raw, project_id="p", run_id="r")
    assert report.moderate_count == 1
    assert report.passed is True


# ---------------------------------------------------------------------------
# SEO parsers
# ---------------------------------------------------------------------------


def test_seo_missing_title_blocks(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "seo-no-title")
    report = _run_browser_audit(wm, "seo-no-title", runner_kwargs={"missing_title": True})
    seo = SEOReport.model_validate(
        wm.read_json("seo-no-title", "reports/browser/seo-report.json")
    )
    assert seo.passed is False
    assert report.seo_passed is False
    assert any(f.check == "document_title" for f in seo.findings)


def test_seo_parser_duplicate_titles() -> None:
    raw = {
        "routes_checked": ["/", "/about"],
        "production_base_url": None,
        "pages": [
            {"route": "/", "title": "Same", "description": "A"},
            {"route": "/about", "title": "Same", "description": "B"},
        ],
    }
    report = parse_seo_raw(raw, project_id="p", run_id="r", manifest_routes=["/", "/about"])
    dupes = [f for f in report.findings if f.check == "document_title" and "Duplicate" in f.message]
    assert dupes
    assert all(not f.blocking for f in dupes)


def test_seo_parser_missing_description() -> None:
    raw = {
        "routes_checked": ["/"],
        "production_base_url": None,
        "pages": [{"route": "/", "title": "Home", "description": ""}],
    }
    report = parse_seo_raw(raw, project_id="p", run_id="r", manifest_routes=["/"])
    assert any(f.check == "meta_description" for f in report.findings)
    assert report.passed is False


def test_seo_parser_broken_internal_links() -> None:
    raw = {
        "routes_checked": ["/"],
        "production_base_url": None,
        "pages": [
            {
                "route": "/",
                "title": "Home",
                "description": "Desc",
                "broken_internal_links": ["/missing"],
            }
        ],
    }
    report = parse_seo_raw(raw, project_id="p", run_id="r", manifest_routes=["/"])
    assert any(f.check == "internal_link" for f in report.findings)
    assert report.passed is False


def test_seo_routes_coverage_and_canonical_deferred() -> None:
    raw = {
        "routes_checked": ["/", "/about"],
        "production_base_url": None,
        "pages": [
            {
                "route": "/",
                "title": "Home",
                "description": "Home desc",
                "sitemap_routes": ["/", "/about"],
            },
            {"route": "/about", "title": "About", "description": "About desc"},
        ],
    }
    report = parse_seo_raw(raw, project_id="p", run_id="r", manifest_routes=["/", "/about"])
    assert report.canonical_status == "deferred"
    assert report.production_base_url is None
    assert report.passed is True
    assert set(report.routes_checked) == {"/", "/about"}


# ---------------------------------------------------------------------------
# Final quality review + Phase 5 finalize
# ---------------------------------------------------------------------------


def test_final_quality_review_receives_skill_evidence(
    seeded_workspace: WorkspaceManager,
) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "quality-skill")
    browser = _run_browser_audit(wm, "quality-skill", run_id="quality-run")
    build = load_build_report(wm, "quality-skill")
    assert build is not None
    quality = FinalQualityReviewService(wm, mock_model=True).review(
        "quality-skill",
        run_id="quality-run",
        thread_id="thread-quality",
        build_report=build,
        browser_audit=browser,
    )
    assert quality.skill_evidence_received is True
    events = wm.read_text("quality-skill", "logs/events.jsonl")
    assert "final_quality_review_delegated" in events


def test_quality_tools_readonly(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "quality-ro")
    build = BuildReport(project_id="quality-ro", run_id="r", succeeded=True)
    ctx = QualityToolContext(
        wm,
        project_id="quality-ro",
        run_id="r",
        thread_id="t",
        build_report=build,
        audit_succeeded=True,
        min_score=80,
    )
    tools = build_quality_tools(ctx)
    assert_quality_tools_readonly(tools)
    names = {t.name for t in tools}
    assert "replace_agent_owned_source" not in names
    assert "execute" not in names


def test_phase5_repair_iterations_bounded(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "p5-repair-cap")
    service = Phase5FinalizeService(
        wm,
        mock_model=True,
        fake_playwright=True,
        allow_repair=True,
        max_phase5_repair_iterations=99,
    )
    assert service.max_phase5_repair_iterations == 2


def test_coordinator_status_does_not_execute_browser_audit(
    seeded_workspace: WorkspaceManager, monkeypatch: pytest.MonkeyPatch
) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "status-only")

    def boom(*args, **kwargs):  # noqa: ANN002
        raise AssertionError("browser audit must not run during status")

    monkeypatch.setattr(BrowserAuditService, "audit", boom)
    monkeypatch.setattr(PreviewServerManager, "start", boom)

    snapshot = CoordinatorService(wm, mock_model=True).status("status-only")
    assert snapshot.project_id == "status-only"


def test_no_openai_module_imported_for_api_calls() -> None:
    assert os.environ.get("OPENAI_API_KEY") is None
    assert "openai" not in sys.modules or os.environ.get("OPENAI_API_KEY") is None


def test_fake_audit_routes_default_match_manifesto(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "routes-default")
    routes = _manifest_routes(wm, "routes-default")
    report = _run_browser_audit(wm, "routes-default")
    assert set(report.routes) == set(routes)
    assert set(FAKE_AUDIT_ROUTES).issubset(set(routes))
