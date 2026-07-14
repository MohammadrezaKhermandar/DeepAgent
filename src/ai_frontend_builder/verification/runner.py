"""SafeCommandRunner — allowlisted pnpm invocations only."""

from __future__ import annotations

import platform
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from ai_frontend_builder.config.settings import Settings, get_settings
from ai_frontend_builder.contracts.enums import BuildCommandType
from ai_frontend_builder.contracts.models import BuildCommandResult, utc_now
from ai_frontend_builder.errors import CommandSecurityError, PnpmNotFoundError
from ai_frontend_builder.filesystem.atomic import write_text_atomic
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.verification.commands import (
    LOG_BASENAME,
    argv_for,
    safe_display,
)
from ai_frontend_builder.verification.env import redact_secrets, sanitize_environment

PNPM_INSTALL_HINT = (
    "pnpm is required for Phase 4 verification but was not found. "
    "Install Node.js 20+, then enable pnpm via Corepack without a global npm install:\n"
    "  corepack enable\n"
    "  corepack prepare pnpm@9.15.0 --activate\n"
    "Or install pnpm following https://pnpm.io/installation and ensure it is on PATH. "
    "npm and yarn are not accepted substitutes."
)


@dataclass(frozen=True)
class ResolvedPnpm:
    """Resolved executable prefix (never an agent-supplied absolute path)."""

    executable: str
    prefix_args: tuple[str, ...]
    display_name: str
    via_corepack: bool = False


def _is_windows_script(path: str) -> bool:
    lower = path.lower()
    return lower.endswith(".cmd") or lower.endswith(".bat")


def _resolve_node() -> str | None:
    if platform.system() == "Windows":
        return shutil.which("node.exe") or shutil.which("node")
    return shutil.which("node")


def _resolve_corepack_js(node_executable: str) -> Path | None:
    """Locate corepack.js beside Node — avoids Windows .cmd CreateProcess crashes."""
    node_dir = Path(node_executable).resolve().parent
    candidates = [
        node_dir / "node_modules" / "corepack" / "dist" / "corepack.js",
        node_dir / "node_modules" / "corepack" / "dist" / "corepack.cjs",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _via_node_corepack() -> ResolvedPnpm | None:
    node = _resolve_node()
    if node is None:
        return None
    corepack_js = _resolve_corepack_js(node)
    if corepack_js is None:
        return None
    return ResolvedPnpm(
        executable=node,
        prefix_args=(str(corepack_js), "pnpm"),
        display_name="node corepack pnpm",
        via_corepack=True,
    )


def resolve_pnpm(*, path_env: str | None = None) -> ResolvedPnpm:
    """Locate pnpm safely. Prefers PATH; may use ``node corepack.js pnpm`` as fallback.

    On Windows, ``.cmd``/``.bat`` shims are never used as the subprocess executable
    (``shell=False`` + CreateProcess is unreliable and can abort with 0xC0000409).
    """
    use_default_path = path_env is None
    search_path = None if use_default_path else path_env

    candidates = ["pnpm"]
    if platform.system() == "Windows":
        candidates = ["pnpm.exe", "pnpm"]

    for name in candidates:
        found = (
            shutil.which(name)
            if use_default_path
            else shutil.which(name, path=search_path)
        )
        if found is None:
            continue
        name_only = Path(found).name
        if not name_only.lower().startswith("pnpm"):
            continue
        if _is_windows_script(found):
            # Never execute .cmd via shell=False — fall through to node/corepack.
            continue
        return ResolvedPnpm(
            executable=found,
            prefix_args=(),
            display_name=name_only,
            via_corepack=False,
        )

    # Prefer node + corepack.js (cross-platform, no .cmd shim).
    via_node = _via_node_corepack()
    if via_node is not None:
        return via_node

    # Last resort: corepack on PATH, but only if it is not a Windows script.
    if use_default_path:
        corepack = shutil.which("corepack") or shutil.which("corepack.cmd")
    else:
        corepack = shutil.which("corepack", path=search_path) or shutil.which(
            "corepack.cmd", path=search_path
        )
    if corepack is not None and not _is_windows_script(corepack):
        return ResolvedPnpm(
            executable=corepack,
            prefix_args=("pnpm",),
            display_name="corepack pnpm",
            via_corepack=True,
        )

    raise PnpmNotFoundError(PNPM_INSTALL_HINT)


def _decode_output(raw: bytes | str | None) -> str:
    if raw is None:
        return ""
    if isinstance(raw, str):
        return raw
    return raw.decode("utf-8", errors="replace")


def _limit_text(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    omitted = len(text) - max_chars
    return text[:max_chars] + f"\n…[truncated {omitted} chars]"


class SafeCommandRunner:
    """Run only predefined BuildCommandType values under generated-app/."""

    def __init__(
        self,
        workspace: WorkspaceManager,
        project_id: str,
        *,
        settings: Settings | None = None,
        pnpm: ResolvedPnpm | None = None,
        env: dict[str, str] | None = None,
    ) -> None:
        self.workspace = workspace
        self.project_id = WorkspaceManager.normalize_project_id(project_id)
        self.settings = settings or get_settings()
        self._pnpm = pnpm
        self._env_override = env
        self.generated_app = self.workspace.path_generated_app(self.project_id)
        self.logs_dir = self.workspace.resolve_path(
            self.project_id, "reports/build-logs"
        )

    def ensure_pnpm(self) -> ResolvedPnpm:
        if self._pnpm is None:
            self._pnpm = resolve_pnpm()
        return self._pnpm

    def _merged_env(self) -> dict[str, str]:
        """Merge trusted extras onto the process environment before sanitizing."""
        import os

        merged = {str(k): str(v) for k, v in os.environ.items()}
        if self._env_override:
            merged.update({str(k): str(v) for k, v in self._env_override.items()})
        return merged

    def build_argv(self, command_type: BuildCommandType) -> list[str]:
        if not isinstance(command_type, BuildCommandType):
            raise CommandSecurityError(
                f"Arbitrary command names are rejected: {command_type!r}"
            )
        pnpm = self.ensure_pnpm()
        return [pnpm.executable, *pnpm.prefix_args, *argv_for(command_type)]

    def resolve_log_path(self, basename: str, stream: str) -> Path:
        if "/" in basename or "\\" in basename or ".." in basename:
            raise CommandSecurityError(f"Unsafe log basename: {basename}")
        if stream not in {"stdout", "stderr"}:
            raise CommandSecurityError(f"Unknown log stream: {stream}")
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        path = (self.logs_dir / f"{basename}.{stream}.log").resolve()
        try:
            path.relative_to(self.logs_dir.resolve())
        except ValueError as exc:
            raise CommandSecurityError(
                f"Log path escapes reports/build-logs/: {path}"
            ) from exc
        return path

    def _assert_cwd(self, cwd: Path) -> Path:
        resolved = cwd.resolve()
        expected = self.generated_app.resolve()
        if resolved != expected:
            raise CommandSecurityError(
                f"cwd must be generated-app ({expected}); got {resolved}"
            )
        project = self.workspace.project_root(self.project_id).resolve()
        try:
            resolved.relative_to(project)
        except ValueError as exc:
            raise CommandSecurityError(
                f"cwd escapes active project: {resolved}"
            ) from exc
        return resolved

    def run(self, command_type: BuildCommandType) -> BuildCommandResult:
        """Execute an allowlisted command. Never accepts raw argv from callers."""
        if not isinstance(command_type, BuildCommandType):
            raise CommandSecurityError(
                f"Arbitrary command names are rejected: {command_type!r}"
            )

        argv = self.build_argv(command_type)
        # Guard: never allow shell metacharacters via unexpected argv expansion.
        for part in argv:
            if not isinstance(part, str) or "\x00" in part:
                raise CommandSecurityError("Invalid argv element.")

        cwd = self._assert_cwd(self.generated_app)
        timeout = self.settings.timeout_for_command(command_type.value)
        basename = LOG_BASENAME[command_type]
        stdout_path = self.resolve_log_path(basename, "stdout")
        stderr_path = self.resolve_log_path(basename, "stderr")

        child_env = sanitize_environment(self._merged_env())
        started = utc_now()
        t0 = time.perf_counter()
        timed_out = False
        exit_code: int | None = None
        stdout_text = ""
        stderr_text = ""

        try:
            completed = subprocess.run(  # noqa: S603 — argv is from closed allowlist
                argv,
                cwd=str(cwd),
                env=child_env,
                capture_output=True,
                text=False,
                timeout=timeout,
                shell=False,
                check=False,
            )
            exit_code = completed.returncode
            stdout_text = _decode_output(completed.stdout)
            stderr_text = _decode_output(completed.stderr)
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            exit_code = None
            stdout_text = _decode_output(exc.stdout)
            stderr_text = _decode_output(exc.stderr) + (
                f"\n[timed out after {timeout}s]"
            )
            # TimeoutExpired kills the process on most platforms via communicate().
        except OSError as exc:
            exit_code = -1
            stderr_text = f"Failed to start command: {exc}"

        finished = utc_now()
        duration_ms = int((time.perf_counter() - t0) * 1000)

        mem_limit = self.settings.command_output_memory_chars
        stdout_text = redact_secrets(_limit_text(stdout_text, mem_limit))
        stderr_text = redact_secrets(_limit_text(stderr_text, mem_limit))

        write_text_atomic(stdout_path, stdout_text)
        write_text_atomic(stderr_path, stderr_text)

        summary_limit = self.settings.command_output_summary_chars
        rel_stdout = f"reports/build-logs/{basename}.stdout.log"
        rel_stderr = f"reports/build-logs/{basename}.stderr.log"

        succeeded = (not timed_out) and exit_code == 0
        return BuildCommandResult(
            command_type=command_type,
            safe_display_command=safe_display(command_type),
            exit_code=exit_code,
            succeeded=succeeded,
            timed_out=timed_out,
            started_at=started,
            finished_at=finished,
            duration_ms=duration_ms,
            stdout_log_path=rel_stdout,
            stderr_log_path=rel_stderr,
            stdout_summary=_limit_text(stdout_text, summary_limit),
            stderr_summary=_limit_text(stderr_text, summary_limit),
        )
