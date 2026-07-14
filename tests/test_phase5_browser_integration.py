"""Phase 5 real Chromium browser integration (slow; requires Node/pnpm)."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from ai_frontend_builder.contracts.models import GeneratedAppManifest
from ai_frontend_builder.coordinator.service import CoordinatorService
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.memory.project_memory import ProjectMemoryStore
from ai_frontend_builder.verification.browser_audit import BrowserAuditService
from ai_frontend_builder.verification.browser_reports import expected_screenshot_count
from ai_frontend_builder.verification.pipeline import VerificationService


@pytest.fixture(autouse=True)
def _clear_openai_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert os.environ.get("OPENAI_API_KEY") is None


def _seed_generated_project(wm: WorkspaceManager, pid: str) -> None:
    brief = (Path(__file__).parent / "fixtures" / "brief_fa.md").read_text(encoding="utf-8")
    service = CoordinatorService(
        wm,
        mock_model=True,
        include_generation=True,
        include_verification=False,
    )
    result = service.build(brief=brief, project_name=pid, project_id=pid)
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


@pytest.fixture(scope="module")
def seeded_workspace(tmp_path_factory: pytest.TempPathFactory) -> WorkspaceManager:
    root = tmp_path_factory.mktemp("phase5-integration-seed")
    wm = WorkspaceManager(root / "ws")
    _seed_generated_project(wm, "seeded-app")
    return wm


def _require_node_toolchain() -> None:
    pnpm = shutil.which("pnpm") or shutil.which("pnpm.cmd")
    corepack = shutil.which("corepack") or shutil.which("corepack.cmd")
    if not pnpm and not corepack:
        pytest.skip("pnpm is unavailable; install via Corepack (see README).")
    if shutil.which("node") is None:
        pytest.skip("Node.js is unavailable.")


@pytest.mark.browser_integration
def test_real_browser_integration_audit(seeded_workspace: WorkspaceManager) -> None:
    """Real production preview + Chromium audit against a freshly built app."""
    _require_node_toolchain()

    wm = seeded_workspace
    _clone_seeded(wm, "browser-real")
    verify = VerificationService(
        wm,
        mock_model=True,
        allow_repair=False,
        review_scenario="auto",
    )
    result = verify.verify("browser-real", resume=False)
    assert result.build is not None and result.build.succeeded is True

    audit = BrowserAuditService(
        wm,
        fake_playwright=False,
        install_chromium=True,
        headed=False,
        keep_traces=False,
    )
    report = audit.audit("browser-real", run_id="browser-int-1", thread_id="thr-browser")
    assert report.preview_terminated is True
    assert report.chromium_installed is True
    assert report.screenshots_complete is True

    manifest = GeneratedAppManifest.model_validate(
        wm.read_json("browser-real", "reports/generated-app-manifest.json")
    )
    routes = [r.route for r in manifest.routes]
    assert report.routes == routes
    assert report.screenshot_count >= expected_screenshot_count(routes)
    assert report.accessibility_passed is True
    assert report.seo_passed is True
    assert report.layout_passed is True
    assert report.runtime_passed is True
    assert report.succeeded is True
    assert wm.exists("browser-real", "reports/browser/accessibility-report.json")
    assert wm.exists("browser-real", "reports/browser/seo-report.json")
    assert wm.exists("browser-real", "reports/browser/screenshot-manifest.json")
    assert wm.exists("browser-real", "reports/browser/gallery.html")
    skill_names = {s.skill_name for s in report.skill_records}
    assert "accessibility" in skill_names
    assert "seo" in skill_names
