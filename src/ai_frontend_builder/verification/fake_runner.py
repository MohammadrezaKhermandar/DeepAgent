"""Fake SafeCommandRunner for deterministic Phase 4 tests (no Node/pnpm)."""

from __future__ import annotations

import json
from pathlib import Path

from ai_frontend_builder.config.settings import Settings, get_settings
from ai_frontend_builder.contracts.enums import BuildCommandType
from ai_frontend_builder.contracts.models import BuildCommandResult, utc_now
from ai_frontend_builder.errors import CommandSecurityError
from ai_frontend_builder.filesystem.atomic import write_text_atomic
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.verification.commands import LOG_BASENAME, safe_display
from ai_frontend_builder.verification.runner import ResolvedPnpm, SafeCommandRunner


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

        if should_fail and command_type != BuildCommandType.SECURITY_AUDIT:
            exit_code = 1
            stderr = f"fake failure in {command_type.value} (agent-owned source)\n"
            stdout = ""
        elif should_fail and command_type == BuildCommandType.SECURITY_AUDIT and not timed_out:
            if not stdout:
                stderr = f"fake failure in {command_type.value}\n"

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
