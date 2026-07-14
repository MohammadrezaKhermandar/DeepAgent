"""BrowserAuditService — Phase 5 Playwright browser verification."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from ai_frontend_builder.config.settings import Settings, get_settings
from ai_frontend_builder.contracts.enums import BuildCommandType
from ai_frontend_builder.contracts.models import (
    BrowserAuditReport,
    BuildReport,
    GeneratedAppManifest,
    SkillExecutionRecord,
    to_json_dict,
    utc_now,
)
from ai_frontend_builder.errors import BrowserAuditError, VerificationBlockedError
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.tools.event_logger import EventLogger
from ai_frontend_builder.verification.browser_reports import (
    DEFAULT_THEMES,
    DEFAULT_VIEWPORTS,
    build_gallery_html,
    normalize_accessibility_raw,
    normalize_layout_raw,
    normalize_runtime_raw,
    normalize_screenshot_raw,
    normalize_seo_raw,
    parse_accessibility_raw,
    parse_layout_raw,
    parse_runtime_raw,
    parse_screenshot_raw,
    parse_seo_raw,
)
from ai_frontend_builder.verification.build_service import load_build_report
from ai_frontend_builder.verification.preview_server import PreviewServerManager
from ai_frontend_builder.verification.runner import SafeCommandRunner
from ai_frontend_builder.verification.skill_execution import SkillExecutionService

CommandRunnerFactory = Callable[[WorkspaceManager, str], SafeCommandRunner]

RAW_REPORT_FILES = {
    "screenshots": "screenshots-raw.json",
    "accessibility": "accessibility-raw.json",
    "seo": "seo-raw.json",
    "layout": "layout-raw.json",
    "runtime": "runtime-raw.json",
}


class BrowserAuditService:
    """Run Playwright browser audit against a local production preview."""

    def __init__(
        self,
        workspace: WorkspaceManager,
        *,
        settings: Settings | None = None,
        runner_factory: CommandRunnerFactory | None = None,
        fake_playwright: bool = False,
        install_chromium: bool | None = None,
        headed: bool = False,
        keep_traces: bool = False,
    ) -> None:
        self.workspace = workspace
        self.settings = settings or get_settings()
        self.fake_playwright = fake_playwright
        self.headed = headed
        self.keep_traces = keep_traces
        self.install_chromium = (
            install_chromium if install_chromium is not None else not fake_playwright
        )
        self.runner_factory = runner_factory or (
            lambda wm, pid: SafeCommandRunner(wm, pid, settings=self.settings)
        )
        self.skills = SkillExecutionService(settings=self.settings)

    def audit(
        self,
        project_id: str,
        *,
        run_id: str,
        thread_id: str | None = None,
        build_report: BuildReport | None = None,
    ) -> BrowserAuditReport:
        pid = WorkspaceManager.normalize_project_id(project_id)
        logger = EventLogger(
            self.workspace, pid, run_id=run_id, thread_id=thread_id
        )
        logger.append("browser_audit_started", metadata={"fake_playwright": self.fake_playwright})

        build = build_report or load_build_report(self.workspace, pid)
        if build is None or not build.succeeded:
            raise VerificationBlockedError(
                "Browser audit requires a successful BuildReport from Phase 4."
            )

        manifest = GeneratedAppManifest.model_validate(
            self.workspace.read_json(pid, "reports/generated-app-manifest.json")
        )
        routes = [route.route for route in manifest.routes] or ["/"]
        browser_dir = self.workspace.resolve_path(pid, "reports/browser")
        screenshots_dir = browser_dir / "screenshots" / run_id
        traces_dir = browser_dir / "traces"
        screenshots_dir.mkdir(parents=True, exist_ok=True)
        traces_dir.mkdir(parents=True, exist_ok=True)

        self.skills.discover_and_log(logger)
        accessibility_skill = self.skills.load_skill("accessibility", logger)
        seo_skill = self.skills.load_skill("seo", logger)
        skill_records: list[SkillExecutionRecord] = []

        preview: PreviewServerManager | None = None
        preview_base_url = "http://127.0.0.1:0"
        preview_terminated = self.fake_playwright
        chromium_installed = False
        playwright_result = None
        report: BrowserAuditReport | None = None

        try:
            if self.install_chromium:
                chromium_installed = self._install_chromium(pid)
                if not chromium_installed:
                    raise BrowserAuditError(
                        "Playwright Chromium install failed. "
                        "If your region blocks cdn.playwright.dev, set "
                        "PLAYWRIGHT_DOWNLOAD_HOST to a reachable mirror "
                        "(e.g. https://cdn.npmmirror.com/binaries/playwright)."
                    )

            if not self.fake_playwright:
                preview = PreviewServerManager(
                    self.workspace, pid, settings=self.settings
                )
                preview.start()
                preview_base_url = preview.base_url
                logger.append(
                    "preview_started",
                    metadata={"base_url": preview_base_url, "port": preview.port},
                )

            audit_env = {
                "PLAYWRIGHT_BASE_URL": preview_base_url,
                "AIFB_PREVIEW_BASE_URL": preview_base_url,
                "AIFB_AUDIT_ROUTES": json.dumps(routes, ensure_ascii=False),
                "AIFB_BROWSER_REPORT_DIR": str(browser_dir.resolve()),
                "AIFB_RUN_ID": run_id,
                "AIFB_HEADED": "1" if self.headed else "0",
                "AIFB_KEEP_TRACES": "1" if self.keep_traces else "0",
            }
            audit_runner = self.runner_factory(self.workspace, pid)
            audit_runner._env_override = audit_env  # noqa: SLF001
            playwright_result = audit_runner.run(BuildCommandType.BROWSER_AUDIT)
            if not playwright_result.succeeded:
                detail = (playwright_result.stderr_summary or "")[:500]
                raise BrowserAuditError(
                    f"Playwright browser audit command failed. {detail}".strip()
                )

            parsed = self._parse_and_persist(
                pid,
                run_id=run_id,
                routes=routes,
                accessibility_skill=accessibility_skill,
                seo_skill=seo_skill,
                skill_records=skill_records,
            )

            report = BrowserAuditReport(
                project_id=pid,
                run_id=run_id,
                preview_base_url=preview_base_url,
                routes=routes,
                chromium_installed=chromium_installed,
                playwright_result=playwright_result,
                skill_records=skill_records,
                screenshot_count=len(parsed["manifest"].screenshots),
                expected_screenshot_count=parsed["manifest"].expected_count,
                layout_passed=parsed["layout"].passed,
                runtime_passed=parsed["runtime"].passed,
                accessibility_passed=parsed["accessibility"].passed,
                seo_passed=parsed["seo"].passed,
                screenshots_complete=parsed["manifest"].complete,
                preview_terminated=False,
                created_at=utc_now(),
            )
            self.workspace.write_json(
                pid, "reports/browser-audit-report.json", to_json_dict(report)
            )
            logger.append(
                "browser_audit_completed",
                metadata={"succeeded": report.succeeded},
            )
        except Exception as exc:
            logger.append(
                "browser_audit_failed",
                metadata={"error": str(exc)},
            )
            if isinstance(exc, BrowserAuditError):
                raise
            raise BrowserAuditError(str(exc)) from exc
        finally:
            if preview is not None:
                preview.stop()
                preview_terminated = True
                logger.append("preview_stopped", metadata={"base_url": preview_base_url})
            if report is not None:
                report.preview_terminated = preview_terminated
                report.recompute()
                self.workspace.write_json(
                    pid, "reports/browser-audit-report.json", to_json_dict(report)
                )
            elif self.workspace.exists(pid, "reports/browser-audit-report.json"):
                try:
                    existing = BrowserAuditReport.model_validate(
                        self.workspace.read_json(pid, "reports/browser-audit-report.json")
                    )
                    existing.preview_terminated = preview_terminated
                    existing.recompute()
                    self.workspace.write_json(
                        pid,
                        "reports/browser-audit-report.json",
                        to_json_dict(existing),
                    )
                except Exception:
                    pass

        if report is None:
            raise BrowserAuditError("Browser audit produced no report.")
        return report

    def _install_chromium(self, project_id: str) -> bool:
        """Install Playwright Chromium; retry via known mirror on CDN geo-blocks."""
        import os

        runner = self.runner_factory(self.workspace, project_id)
        result = runner.run(BuildCommandType.PLAYWRIGHT_INSTALL_CHROMIUM)
        if result.succeeded:
            return True

        combined = f"{result.stdout_summary}\n{result.stderr_summary}".lower()
        geo_blocked = any(
            token in combined
            for token in (
                "accessdenied",
                "not available in your location",
                "403",
                "download failure",
                "failed to download",
            )
        )
        already_mirrored = bool(os.environ.get("PLAYWRIGHT_DOWNLOAD_HOST"))
        if not geo_blocked or already_mirrored:
            return False

        # Official cdn.playwright.dev is blocked in some regions; retry once with
        # a documented public binary mirror (overridable via PLAYWRIGHT_DOWNLOAD_HOST).
        mirror = "https://cdn.npmmirror.com/binaries/playwright"
        runner._env_override = {"PLAYWRIGHT_DOWNLOAD_HOST": mirror}  # noqa: SLF001
        retry = runner.run(BuildCommandType.PLAYWRIGHT_INSTALL_CHROMIUM)
        return retry.succeeded

    def _parse_and_persist(
        self,
        project_id: str,
        *,
        run_id: str,
        routes: list[str],
        accessibility_skill: Any,
        seo_skill: Any,
        skill_records: list[SkillExecutionRecord],
    ) -> dict[str, Any]:
        browser_dir = self.workspace.resolve_path(project_id, "reports/browser")
        raw: dict[str, dict[str, Any]] = {}
        for key, filename in RAW_REPORT_FILES.items():
            path = browser_dir / filename
            if not path.is_file():
                raise BrowserAuditError(f"Missing browser raw report: {filename}")
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if key == "screenshots":
                loaded = normalize_screenshot_raw(loaded, run_id=run_id)
            elif key == "accessibility":
                loaded = normalize_accessibility_raw(loaded)
            elif key == "seo":
                loaded = normalize_seo_raw(loaded)
            elif key == "layout":
                loaded = normalize_layout_raw(loaded)
            elif key == "runtime":
                loaded = normalize_runtime_raw(loaded)
            raw[key] = loaded

        accessibility_record = None
        if accessibility_skill is not None:
            accessibility_record = self.skills.build_record(
                accessibility_skill,
                "reports/browser/accessibility-report.json",
                applied_checks=["axe", "rtl-semantics"],
                result="applied",
            )
            skill_records.append(accessibility_record)

        seo_record = None
        if seo_skill is not None:
            seo_record = self.skills.build_record(
                seo_skill,
                "reports/browser/seo-report.json",
                applied_checks=["document_title", "meta_description", "internal_links"],
                result="applied",
            )
            skill_records.append(seo_record)

        manifest = parse_screenshot_raw(
            raw["screenshots"],
            project_id=project_id,
            run_id=run_id,
            manifest_routes=routes,
            viewports=DEFAULT_VIEWPORTS,
            themes=DEFAULT_THEMES,
        )
        accessibility = parse_accessibility_raw(
            raw["accessibility"],
            project_id=project_id,
            run_id=run_id,
            skill=accessibility_record,
        )
        seo = parse_seo_raw(
            raw["seo"],
            project_id=project_id,
            run_id=run_id,
            manifest_routes=routes,
            skill=seo_record,
        )
        layout = parse_layout_raw(
            raw["layout"],
            project_id=project_id,
            run_id=run_id,
        )
        runtime = parse_runtime_raw(
            raw["runtime"],
            project_id=project_id,
            run_id=run_id,
        )

        gallery = build_gallery_html(manifest)
        self.workspace.write_json(
            project_id, "reports/browser/screenshot-manifest.json", to_json_dict(manifest)
        )
        self.workspace.write_json(
            project_id,
            "reports/browser/accessibility-report.json",
            to_json_dict(accessibility),
        )
        self.workspace.write_json(
            project_id, "reports/browser/seo-report.json", to_json_dict(seo)
        )
        self.workspace.write_json(
            project_id, "reports/browser/visual-layout-report.json", to_json_dict(layout)
        )
        self.workspace.write_json(
            project_id, "reports/browser/runtime-report.json", to_json_dict(runtime)
        )
        self.workspace.write_text(project_id, "reports/browser/gallery.html", gallery)

        return {
            "manifest": manifest,
            "accessibility": accessibility,
            "seo": seo,
            "layout": layout,
            "runtime": runtime,
        }
