"""Fake SafeCommandRunner for deterministic Phase 4/5 tests (no Node/pnpm)."""

from __future__ import annotations

import json
from pathlib import Path

from ai_frontend_builder.config.settings import Settings, get_settings
from ai_frontend_builder.contracts.enums import BuildCommandType
from ai_frontend_builder.contracts.models import BuildCommandResult, utc_now
from ai_frontend_builder.errors import CommandSecurityError
from ai_frontend_builder.filesystem.atomic import write_text_atomic
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.verification.browser_reports import (
    DEFAULT_THEMES,
    DEFAULT_VIEWPORTS,
    route_slug,
)
from ai_frontend_builder.verification.commands import LOG_BASENAME, safe_display
from ai_frontend_builder.verification.runner import ResolvedPnpm, SafeCommandRunner

FAKE_AUDIT_ROUTES = ["/", "/about"]
_MINIMAL_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01"
    b"\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)
_LIGHT_PNG = _MINIMAL_PNG
_DARK_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x02\x00\x00\x00\x02"
    b"\x08\x06\x00\x00\x00\x72\xb6\x66\x00\x00\x00\x0cIDATx\x9cc\x00\x02"
    b"\x00\x00\x05\x00\x01\xe2!\xbc3\x00\x00\x00\x00IEND\xaeB`\x82"
)


class FakeSafeCommandRunner(SafeCommandRunner):
    """Simulates allowlisted pnpm stages without spawning processes."""

    def __init__(
        self,
        workspace: WorkspaceManager,
        project_id: str,
        *,
        settings: Settings | None = None,
        fail_on: BuildCommandType | None = None,
        fail_times: int = 1,
        create_lockfile: bool = True,
        audit_json: dict | None = None,
        audit_timed_out: bool = False,
        audit_exit_code: int | None = None,
        browser_audit_success: bool = True,
        axe_critical: bool = False,
        axe_serious: bool = False,
        layout_overflow: bool = False,
        missing_title: bool = False,
        console_error: bool = False,
        theme_toggle_ok: bool = True,
        reduced_motion_ok: bool = True,
    ) -> None:
        super().__init__(
            workspace,
            project_id,
            settings=settings or get_settings(),
            pnpm=ResolvedPnpm(
                executable="pnpm",
                prefix_args=(),
                display_name="pnpm",
                via_corepack=False,
            ),
        )
        self.fail_on = fail_on
        self.fail_times = fail_times
        self._fail_counts: dict[BuildCommandType, int] = {}
        self.create_lockfile = create_lockfile
        self.audit_json = audit_json
        self.audit_timed_out = audit_timed_out
        self.audit_exit_code = audit_exit_code
        self.browser_audit_success = browser_audit_success
        self.axe_critical = axe_critical
        self.axe_serious = axe_serious
        self.layout_overflow = layout_overflow
        self.missing_title = missing_title
        self.console_error = console_error
        self.theme_toggle_ok = theme_toggle_ok
        self.reduced_motion_ok = reduced_motion_ok
        self.calls: list[BuildCommandType] = []
        self.shell_true_used = False

    def run(self, command_type: BuildCommandType) -> BuildCommandResult:
        if not isinstance(command_type, BuildCommandType):
            raise CommandSecurityError(
                f"Arbitrary command names are rejected: {command_type!r}"
            )
        self.calls.append(command_type)
        cwd = self._assert_cwd(self.generated_app)
        _ = cwd
        basename = LOG_BASENAME[command_type]
        stdout_path = self.resolve_log_path(basename, "stdout")
        stderr_path = self.resolve_log_path(basename, "stderr")

        should_fail = False
        if self.fail_on == command_type:
            count = self._fail_counts.get(command_type, 0)
            if count < self.fail_times:
                should_fail = True
                self._fail_counts[command_type] = count + 1

        if (
            command_type == BuildCommandType.INSTALL_LOCKFILE
            and self.create_lockfile
            and not should_fail
        ):
            lock = Path(self.generated_app) / "pnpm-lock.yaml"
            # Always recreate when missing; when regenerating (deleted by build service), rewrite.
            pkg = Path(self.generated_app) / "package.json"
            next_ver = "15.5.18"
            if pkg.is_file():
                try:
                    data = json.loads(pkg.read_text(encoding="utf-8"))
                    deps = data.get("dependencies") or {}
                    if isinstance(deps, dict) and isinstance(deps.get("next"), str):
                        next_ver = deps["next"]
                except (OSError, json.JSONDecodeError):
                    pass
            lock.write_text(
                "lockfileVersion: '9.0'\n"
                "packages:\n"
                f"  next@{next_ver}:\n"
                f"    version: {next_ver}\n",
                encoding="utf-8",
                newline="\n",
            )

        stdout = f"fake ok {command_type.value}\n"
        stderr = ""
        exit_code = 0
        timed_out = False

        if command_type == BuildCommandType.SECURITY_AUDIT:
            payload = self.audit_json or {
                "metadata": {
                    "vulnerabilities": {
                        "critical": 0,
                        "high": 0,
                        "moderate": 0,
                        "low": 0,
                    }
                }
            }
            stdout = json.dumps(payload)
            critical = int(
                ((payload.get("metadata") or {}).get("vulnerabilities") or {}).get(
                    "critical"
                )
                or 0
            )
            high = int(
                ((payload.get("metadata") or {}).get("vulnerabilities") or {}).get("high")
                or 0
            )
            if self.audit_timed_out:
                timed_out = True
                exit_code = None  # type: ignore[assignment]
                should_fail = True
                stderr = "fake audit timeout\n"
                stdout = ""
            elif self.audit_exit_code is not None:
                exit_code = self.audit_exit_code
                should_fail = exit_code != 0
            elif critical > 0 or high > 0:
                exit_code = 1
                should_fail = True

        if command_type == BuildCommandType.PLAYWRIGHT_INSTALL_CHROMIUM:
            stdout = "fake playwright chromium install ok\n"
            should_fail = False

        if command_type == BuildCommandType.BROWSER_AUDIT:
            try:
                self._write_browser_raw_reports()
            except OSError as exc:
                should_fail = True
                stderr = f"fake browser audit write failed: {exc}\n"
                stdout = ""
            if not self.browser_audit_success:
                should_fail = True
                stderr = stderr or "fake browser audit failure\n"
                stdout = ""

        if should_fail and command_type not in {
            BuildCommandType.SECURITY_AUDIT,
            BuildCommandType.PLAYWRIGHT_INSTALL_CHROMIUM,
            BuildCommandType.BROWSER_AUDIT,
        }:
            exit_code = 1
            stderr = f"fake failure in {command_type.value} (agent-owned source)\n"
            stdout = ""
        elif should_fail and command_type == BuildCommandType.SECURITY_AUDIT and not timed_out:
            if not stdout:
                stderr = f"fake failure in {command_type.value}\n"
        elif should_fail and command_type == BuildCommandType.BROWSER_AUDIT:
            exit_code = 1

        write_text_atomic(stdout_path, stdout)
        write_text_atomic(stderr_path, stderr)
        return BuildCommandResult(
            command_type=command_type,
            safe_display_command=safe_display(command_type),
            exit_code=exit_code if not timed_out else None,
            succeeded=exit_code == 0 and not timed_out,
            timed_out=timed_out,
            started_at=utc_now(),
            finished_at=utc_now(),
            duration_ms=5,
            stdout_log_path=f"reports/build-logs/{basename}.stdout.log",
            stderr_log_path=f"reports/build-logs/{basename}.stderr.log",
            stdout_summary=stdout[:4000],
            stderr_summary=stderr[:4000],
        )

    def _write_browser_raw_reports(self) -> None:
        env = self._env_override or {}
        report_dir = Path(
            env.get("AIFB_BROWSER_REPORT_DIR")
            or self.workspace.resolve_path(self.project_id, "reports/browser")
        )
        run_id = str(env.get("AIFB_RUN_ID") or "fake-run")
        routes_raw = env.get("AIFB_AUDIT_ROUTES")
        if isinstance(routes_raw, str) and routes_raw.strip():
            routes = json.loads(routes_raw)
        else:
            routes = list(FAKE_AUDIT_ROUTES)
        if not isinstance(routes, list) or not routes:
            routes = list(FAKE_AUDIT_ROUTES)

        report_dir.mkdir(parents=True, exist_ok=True)
        screenshots: list[dict[str, object]] = []
        layout_checks: list[dict[str, object]] = []
        seo_pages: list[dict[str, object]] = []

        for route in routes:
            slug = route_slug(str(route))
            title = None if self.missing_title and route == routes[0] else f"Title {route}"
            seo_pages.append(
                {
                    "route": route,
                    "title": title,
                    "description": f"Description for {route}",
                    "canonical": None,
                    "internal_links": [r for r in routes if r != route][:1],
                    "broken_internal_links": [],
                }
            )
            for viewport in DEFAULT_VIEWPORTS:
                for theme in DEFAULT_THEMES:
                    filename = f"{slug}-{viewport}-{theme}.png"
                    rel_path = f"screenshots/{run_id}/{filename}"
                    shot_path = report_dir / rel_path
                    shot_path.parent.mkdir(parents=True, exist_ok=True)
                    png_bytes = _DARK_PNG if theme == "dark" else _LIGHT_PNG
                    shot_path.write_bytes(png_bytes)
                    screenshots.append(
                        {
                            "route": route,
                            "route_slug": slug,
                            "viewport": viewport,
                            "theme": theme,
                            "relative_path": rel_path,
                            "width": 1280,
                            "height": 720,
                            "byte_size": len(png_bytes),
                            "run_id": run_id,
                        }
                    )
                    layout_checks.append(
                        {
                            "route": route,
                            "viewport": viewport,
                            "theme": theme,
                            "lang": "fa",
                            "dir": "rtl",
                            "has_h1": True,
                            "horizontal_overflow": self.layout_overflow,
                            "theme_toggle_ok": self.theme_toggle_ok,
                            "reduced_motion_ok": self.reduced_motion_ok,
                        }
                    )

        violations: list[dict[str, object]] = []
        if self.axe_critical:
            violations.append(
                {
                    "rule_id": "color-contrast",
                    "impact": "critical",
                    "description": "Elements must have sufficient color contrast",
                    "help_url": "https://dequeuniversity.com/rules/axe/4.9/color-contrast",
                    "route": routes[0],
                    "theme": DEFAULT_THEMES[0],
                    "nodes": ["#main"],
                    "failure_summary": "Fix any of the following: contrast ratio",
                }
            )
        if self.axe_serious:
            violations.append(
                {
                    "rule_id": "aria-required-attr",
                    "impact": "serious",
                    "description": "Required ARIA attributes must be provided",
                    "help_url": "https://dequeuniversity.com/rules/axe/4.9/aria-required-attr",
                    "route": routes[0],
                    "theme": DEFAULT_THEMES[0],
                    "nodes": ["#nav"],
                    "failure_summary": "Fix all of the following: missing aria-label",
                }
            )

        runtime_payload: dict[str, list[dict[str, str]]] = {
            "console_errors": [],
            "page_errors": [],
            "failed_requests": [],
        }
        if self.console_error:
            runtime_payload["console_errors"].append(
                {
                    "route": routes[0],
                    "theme": DEFAULT_THEMES[0],
                    "message": "Fake console error",
                    "severity": "blocking",
                }
            )
            runtime_payload["page_errors"].append(
                {
                    "route": routes[0],
                    "theme": DEFAULT_THEMES[0],
                    "message": "Fake page error",
                    "severity": "blocking",
                }
            )
            runtime_payload["failed_requests"].append(
                {
                    "route": routes[0],
                    "theme": DEFAULT_THEMES[0],
                    "message": "Fake failed request",
                    "url": "/missing-asset.js",
                    "severity": "blocking",
                }
            )

        payloads = {
            "screenshots-raw.json": {
                "project_id": self.project_id,
                "run_id": run_id,
                "routes": routes,
                "viewports": list(DEFAULT_VIEWPORTS),
                "themes": list(DEFAULT_THEMES),
                "screenshots": screenshots,
            },
            "accessibility-raw.json": {
                "routes_checked": routes,
                "themes_checked": list(DEFAULT_THEMES),
                "violations": violations,
            },
            "seo-raw.json": {
                "routes_checked": routes,
                "production_base_url": None,
                "pages": seo_pages,
            },
            "layout-raw.json": {
                "routes_checked": routes,
                "checks": layout_checks,
            },
            "runtime-raw.json": runtime_payload,
        }
        for filename, payload in payloads.items():
            path = report_dir / filename
            path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
