"""PreviewServerManager — local Next.js production preview for Phase 5."""

from __future__ import annotations

import platform
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from ai_frontend_builder.config.settings import Settings, get_settings
from ai_frontend_builder.errors import CommandSecurityError, PreviewServerError
from ai_frontend_builder.filesystem.atomic import write_text_atomic
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.verification.env import redact_secrets, sanitize_environment
from ai_frontend_builder.verification.runner import resolve_pnpm

_ALLOWED_HOSTNAMES = frozenset({"127.0.0.1", "localhost"})


def _pick_free_port(hostname: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((hostname, 0))
        return int(sock.getsockname()[1])


def _limit_text(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    omitted = len(text) - max_chars
    return text[:max_chars] + f"\n…[truncated {omitted} chars]"


def _terminate_process_tree(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    try:
        import psutil  # type: ignore[import-untyped]

        parent = psutil.Process(process.pid)
        children = parent.children(recursive=True)
        for child in children:
            child.terminate()
        parent.terminate()
        _, alive = psutil.wait_procs([parent, *children], timeout=5)
        for proc in alive:
            proc.kill()
    except ImportError:
        if platform.system() == "Windows":
            subprocess.run(  # noqa: S603
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                capture_output=True,
                check=False,
                shell=False,
            )
        else:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()


class PreviewServerManager:
    """Spawn ``pnpm start`` bound to loopback only; health-check before use."""

    def __init__(
        self,
        workspace: WorkspaceManager,
        project_id: str,
        *,
        settings: Settings | None = None,
        hostname: str = "127.0.0.1",
        port: int | None = None,
    ) -> None:
        self.workspace = workspace
        self.project_id = WorkspaceManager.normalize_project_id(project_id)
        self.settings = settings or get_settings()
        if hostname not in _ALLOWED_HOSTNAMES:
            raise CommandSecurityError(
                f"Preview hostname must be loopback; got {hostname!r}"
            )
        self.hostname = hostname
        self.port = port if port is not None else _pick_free_port(hostname)
        self.generated_app = self.workspace.path_generated_app(self.project_id)
        self.logs_dir = self.workspace.resolve_path(
            self.project_id, "reports/build-logs"
        )
        self._process: subprocess.Popen[bytes] | None = None
        self._started = False
        self._stdout_path: Path | None = None
        self._stderr_path: Path | None = None

    @property
    def base_url(self) -> str:
        host = "127.0.0.1" if self.hostname == "localhost" else self.hostname
        return f"http://{host}:{self.port}"

    @property
    def process(self) -> subprocess.Popen[bytes] | None:
        return self._process

    @property
    def started(self) -> bool:
        return self._started

    def start(self) -> None:
        if self._started:
            return

        pnpm = resolve_pnpm()
        argv = [
            pnpm.executable,
            *pnpm.prefix_args,
            "start",
            "--hostname",
            "127.0.0.1",
            "--port",
            str(self.port),
        ]
        for part in argv:
            if not isinstance(part, str) or "\x00" in part:
                raise CommandSecurityError("Invalid preview argv element.")

        cwd = self.generated_app.resolve()
        project = self.workspace.project_root(self.project_id).resolve()
        try:
            cwd.relative_to(project)
        except ValueError as exc:
            raise CommandSecurityError(
                f"Preview cwd escapes project workspace: {cwd}"
            ) from exc

        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self._stdout_path = self.logs_dir / "preview.stdout.log"
        self._stderr_path = self.logs_dir / "preview.stderr.log"
        write_text_atomic(self._stdout_path, "")
        write_text_atomic(self._stderr_path, "")

        import os

        preview_env = {str(k): str(v) for k, v in os.environ.items()}
        preview_env["NODE_ENV"] = "production"
        child_env = sanitize_environment(preview_env)
        popen_kwargs: dict[str, object] = {
            "cwd": str(cwd),
            "env": child_env,
            "shell": False,
        }
        if platform.system() == "Windows":
            popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW  # type: ignore[attr-defined]

        try:
            with (
                self._stdout_path.open("ab") as stdout_handle,
                self._stderr_path.open("ab") as stderr_handle,
            ):
                self._process = subprocess.Popen(  # noqa: S603
                    argv,
                    stdout=stdout_handle,
                    stderr=stderr_handle,
                    **popen_kwargs,
                )
        except OSError as exc:
            raise PreviewServerError(f"Failed to spawn preview server: {exc}") from exc

        try:
            self._wait_until_ready()
            self._started = True
        except Exception:
            self.stop()
            raise

    def _wait_until_ready(self) -> None:
        if self._process is None:
            raise PreviewServerError("Preview process was not started.")

        deadline = time.monotonic() + self.settings.preview_startup_timeout_seconds
        last_error = ""
        while time.monotonic() < deadline:
            if self._process.poll() is not None:
                raise PreviewServerError(
                    f"Preview process exited early with code {self._process.returncode}"
                )
            try:
                with urllib.request.urlopen(  # noqa: S310 — loopback health check only
                    self.base_url,
                    timeout=2,
                ) as response:
                    if response.status < 500:
                        return
                    last_error = f"HTTP {response.status}"
            except urllib.error.HTTPError as exc:
                if exc.code < 500:
                    return
                last_error = f"HTTP {exc.code}"
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = str(exc)
            time.sleep(0.25)

        raise PreviewServerError(
            f"Preview server did not become ready within "
            f"{self.settings.preview_startup_timeout_seconds}s ({last_error})"
        )

    def stop(self) -> None:
        if self._process is not None:
            _terminate_process_tree(self._process)
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
            self._process = None
        if self._stdout_path is not None and self._stdout_path.is_file():
            try:
                raw = self._stdout_path.read_text(encoding="utf-8")
                write_text_atomic(
                    self._stdout_path,
                    redact_secrets(
                        _limit_text(raw, self.settings.command_output_memory_chars)
                    ),
                )
            except OSError:
                pass
        if self._stderr_path is not None and self._stderr_path.is_file():
            try:
                raw = self._stderr_path.read_text(encoding="utf-8")
                write_text_atomic(
                    self._stderr_path,
                    redact_secrets(
                        _limit_text(raw, self.settings.command_output_memory_chars)
                    ),
                )
            except OSError:
                pass
        self._started = False

    def __enter__(self) -> PreviewServerManager:
        self.start()
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> bool:
        self.stop()
        return False
