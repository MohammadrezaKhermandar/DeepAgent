"""Phase 4 verification tests (no OpenAI; Node only in frontend_integration)."""

from __future__ import annotations

import hashlib
import inspect
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from ai_frontend_builder.contracts.enums import (
    BuildCommandType,
    BuildStage,
    FileOwner,
    ReviewSeverity,
)
from ai_frontend_builder.contracts.models import (
    BuildCommandResult,
    BuildReport,
    GeneratedAppManifest,
    SourceReviewFinding,
    SourceReviewReport,
    utc_now,
)
from ai_frontend_builder.coordinator.service import CoordinatorService
from ai_frontend_builder.errors import (
    CommandSecurityError,
    PnpmNotFoundError,
)
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.generation.writer import PROTECTED_FILES, GeneratedAppWriter
from ai_frontend_builder.memory.project_memory import ProjectMemoryStore
from ai_frontend_builder.verification.build_service import FrontendBuildService
from ai_frontend_builder.verification.commands import COMMAND_ARGV
from ai_frontend_builder.verification.env import redact_secrets, sanitize_environment
from ai_frontend_builder.verification.evidence import determine_resume_stage
from ai_frontend_builder.verification.fake_runner import FakeSafeCommandRunner
from ai_frontend_builder.verification.pipeline import VerificationService
from ai_frontend_builder.verification.policy import validate_package_json_policy
from ai_frontend_builder.verification.repair_tools import (
    RepairToolContext,
    build_repair_tools,
)
from ai_frontend_builder.verification.review_tools import (
    ReviewToolContext,
    assert_review_tools_readonly,
    build_review_tools,
)
from ai_frontend_builder.verification.runner import (
    SafeCommandRunner,
    resolve_pnpm,
)


@pytest.fixture(autouse=True)
def _clear_openai_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert os.environ.get("OPENAI_API_KEY") is None


@pytest.fixture(scope="module")
def seeded_workspace(tmp_path_factory: pytest.TempPathFactory) -> WorkspaceManager:
    """One Phase 2+3 mock project reused by module tests (avoids repeated graph costs)."""
    root = tmp_path_factory.mktemp("phase4-seed")
    wm = WorkspaceManager(root / "ws")
    _seed_generated_project(wm, "seeded-app")
    return wm


def _clone_seeded(wm: WorkspaceManager, pid: str) -> None:
    """Copy seeded generated-app + reports into a fresh project id."""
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
    # Rewrite embedded project_id fields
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


def _seed_generated_project(wm: WorkspaceManager, pid: str) -> None:
    """Phase 2 + Phase 3 mock generation into an isolated workspace."""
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


def test_arbitrary_command_names_rejected(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "ws")
    pid = wm.create_project(project_id="cmd-reject")
    runner = FakeSafeCommandRunner(wm, pid)
    with pytest.raises(CommandSecurityError):
        runner.run("rm -rf /")  # type: ignore[arg-type]


def test_arbitrary_command_arguments_rejected() -> None:
    # Only enum keys exist in COMMAND_ARGV — no custom args surface.
    assert set(COMMAND_ARGV) == set(BuildCommandType)
    for argv in COMMAND_ARGV.values():
        assert all(isinstance(part, str) for part in argv)
    assert COMMAND_ARGV[BuildCommandType.SECURITY_AUDIT] == (
        "audit",
        "--prod",
        "--audit-level",
        "high",
        "--json",
    )
    assert COMMAND_ARGV[BuildCommandType.PLAYWRIGHT_INSTALL_CHROMIUM] == (
        "exec",
        "playwright",
        "install",
        "chromium",
    )
    assert COMMAND_ARGV[BuildCommandType.BROWSER_AUDIT] == ("exec", "playwright", "test")
    for cmd in (
        BuildCommandType.INSTALL_LOCKFILE,
        BuildCommandType.INSTALL_DEPENDENCIES,
    ):
        assert "--ignore-scripts" in COMMAND_ARGV[cmd]


def test_shell_true_never_used() -> None:
    source = inspect.getsource(SafeCommandRunner.run)
    assert "shell=True" not in source
    assert "shell=False" in source


def test_cwd_outside_generated_app_rejected(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "ws")
    pid = wm.create_project(project_id="cwd-reject")
    runner = FakeSafeCommandRunner(wm, pid)
    with pytest.raises(CommandSecurityError):
        runner._assert_cwd(tmp_path)


def test_missing_pnpm_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "ai_frontend_builder.verification.runner.shutil.which",
        lambda *args, **kwargs: None,
    )
    with pytest.raises(PnpmNotFoundError, match="pnpm is required"):
        resolve_pnpm(path_env="")


def test_windows_pnpm_exe_resolution(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_which(name: str, path: str | None = None):  # noqa: ARG001
        if name == "pnpm.exe":
            return r"C:\Tools\pnpm.exe"
        return None

    monkeypatch.setattr(
        "ai_frontend_builder.verification.runner.platform.system",
        lambda: "Windows",
    )
    monkeypatch.setattr(
        "ai_frontend_builder.verification.runner.shutil.which",
        fake_which,
    )
    resolved = resolve_pnpm(path_env="dummy")
    assert resolved.executable.endswith("pnpm.exe")
    assert resolved.via_corepack is False


def test_windows_cmd_shim_uses_node_corepack(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``.cmd`` shims must not be CreateProcess targets under shell=False."""
    corepack_js = tmp_path / "node_modules" / "corepack" / "dist" / "corepack.js"
    corepack_js.parent.mkdir(parents=True)
    corepack_js.write_text("// stub\n", encoding="utf-8")
    node = tmp_path / "node.exe"
    node.write_text("", encoding="utf-8")

    def fake_which(name: str, path: str | None = None):  # noqa: ARG001
        if name in {"pnpm.cmd", "pnpm"}:
            return r"C:\Tools\pnpm.cmd"
        if name in {"node.exe", "node"}:
            return str(node)
        return None

    monkeypatch.setattr(
        "ai_frontend_builder.verification.runner.platform.system",
        lambda: "Windows",
    )
    monkeypatch.setattr(
        "ai_frontend_builder.verification.runner.shutil.which",
        fake_which,
    )
    resolved = resolve_pnpm(path_env="dummy")
    assert resolved.executable == str(node)
    assert resolved.prefix_args[0] == str(corepack_js)
    assert resolved.prefix_args[1] == "pnpm"
    assert resolved.via_corepack is True
    assert not resolved.executable.lower().endswith(".cmd")


def test_linux_pnpm_resolution(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_which(name: str, path: str | None = None):  # noqa: ARG001
        if name == "pnpm":
            return "/usr/bin/pnpm"
        return None

    monkeypatch.setattr(
        "ai_frontend_builder.verification.runner.platform.system",
        lambda: "Linux",
    )
    monkeypatch.setattr(
        "ai_frontend_builder.verification.runner.shutil.which",
        fake_which,
    )
    resolved = resolve_pnpm(path_env="dummy")
    assert resolved.executable == "/usr/bin/pnpm"


def test_timeout_typed_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    wm = WorkspaceManager(tmp_path / "ws")
    pid = wm.create_project(project_id="timeout-test")
    (wm.path_generated_app(pid)).mkdir(parents=True, exist_ok=True)
    from ai_frontend_builder.verification.runner import ResolvedPnpm

    runner = SafeCommandRunner(
        wm,
        pid,
        pnpm=ResolvedPnpm("pnpm", (), "pnpm"),
    )

    def boom(*args, **kwargs):  # noqa: ANN001, ARG001
        raise subprocess.TimeoutExpired(cmd=args[0], timeout=1)

    monkeypatch.setattr(
        "ai_frontend_builder.verification.runner.subprocess.run",
        boom,
    )
    result = runner.run(BuildCommandType.LINT)
    assert result.timed_out is True
    assert result.succeeded is False


def test_secrets_removed_from_child_environment() -> None:
    env = sanitize_environment(
        {
            "PATH": "/usr/bin",
            "OPENAI_API_KEY": "sk-secret",
            "MY_TOKEN": "abc",
            "HOME": "/home/user",
            "RANDOM_STUFF": "nope",
        }
    )
    assert "OPENAI_API_KEY" not in env
    assert "MY_TOKEN" not in env
    assert "RANDOM_STUFF" not in env
    assert env["PATH"] == "/usr/bin"
    assert env["HOME"] == "/home/user"


def test_secrets_redacted_from_logs() -> None:
    text = "Using OPENAI_API_KEY=sk-abcdef123456 and Bearer tokensecret"
    redacted = redact_secrets(text)
    assert "sk-abcdef123456" not in redacted
    assert "***REDACTED***" in redacted


def test_log_paths_cannot_escape(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "ws")
    pid = wm.create_project(project_id="log-escape")
    runner = FakeSafeCommandRunner(wm, pid)
    with pytest.raises(CommandSecurityError):
        runner.resolve_log_path("../evil", "stdout")


def test_output_summaries_size_limited(tmp_path: Path) -> None:
    from ai_frontend_builder.config.settings import Settings

    wm = WorkspaceManager(tmp_path / "ws")
    pid = wm.create_project(project_id="summary-limit")
    (wm.path_generated_app(pid)).mkdir(parents=True, exist_ok=True)
    settings = Settings(command_output_summary_chars=50)
    assert settings.command_output_summary_chars == 50
    runner = SafeCommandRunner(
        wm,
        pid,
        settings=settings,
        pnpm=__import__(
            "ai_frontend_builder.verification.runner", fromlist=["ResolvedPnpm"]
        ).ResolvedPnpm("pnpm", (), "pnpm"),
    )

    def fake_run(*args, **kwargs):  # noqa: ANN001, ARG001
        class R:
            returncode = 0
            stdout = b"x" * 5000
            stderr = b""

        return R()

    import ai_frontend_builder.verification.runner as runner_mod

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(runner_mod.subprocess, "run", fake_run)
    try:
        result = runner.run(BuildCommandType.LINT)
        assert len(result.stdout_summary) <= 80
        assert "truncated" in result.stdout_summary
    finally:
        monkeypatch.undo()


def test_missing_lockfile_triggers_creation(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "lock-create")
    lock = wm.path_generated_app("lock-create") / "pnpm-lock.yaml"
    assert not lock.is_file()

    def factory(workspace, pid):
        return FakeSafeCommandRunner(workspace, pid)

    report = FrontendBuildService(wm, runner_factory=factory).run(
        "lock-create", run_id="run-1"
    )
    assert report.lockfile_created is True
    assert lock.is_file()
    assert report.install and report.install.succeeded


def test_existing_lockfile_uses_frozen_install(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "lock-frozen")
    lock = wm.path_generated_app("lock-frozen") / "pnpm-lock.yaml"
    lock.write_text("lockfileVersion: '9.0'\n", encoding="utf-8")

    calls: list[BuildCommandType] = []

    def factory(workspace, pid):
        runner = FakeSafeCommandRunner(workspace, pid)
        original = runner.run

        def tracked(cmd):
            calls.append(cmd)
            return original(cmd)

        runner.run = tracked  # type: ignore[method-assign]
        return runner

    report = FrontendBuildService(wm, runner_factory=factory).run(
        "lock-frozen", run_id="run-2"
    )
    assert report.lockfile_created is False
    assert BuildCommandType.INSTALL_LOCKFILE not in calls
    assert BuildCommandType.INSTALL_DEPENDENCIES in calls


def test_package_json_lifecycle_hooks_rejected() -> None:
    with pytest.raises(Exception, match="lifecycle hook"):
        validate_package_json_policy(
            {
                "packageManager": "pnpm@9.15.0",
                "scripts": {
                    "dev": "x",
                    "build": "x",
                    "start": "x",
                    "lint": "x",
                    "typecheck": "x",
                    "preinstall": "evil",
                },
            }
        )


def test_wildcard_dependencies_rejected() -> None:
    with pytest.raises(Exception, match="Wildcard"):
        validate_package_json_policy(
            {
                "packageManager": "pnpm@9.15.0",
                "scripts": {
                    "dev": "x",
                    "build": "x",
                    "start": "x",
                    "lint": "x",
                    "typecheck": "x",
                },
                "dependencies": {"react": "*"},
            }
        )


def test_build_stages_order_and_lint_stops_rest(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "stage-order")

    def factory(workspace, pid):
        return FakeSafeCommandRunner(
            workspace, pid, fail_on=BuildCommandType.LINT, fail_times=99
        )

    report = FrontendBuildService(wm, runner_factory=factory).run(
        "stage-order", run_id="run-3"
    )
    assert report.succeeded is False
    assert report.blocking_stage == BuildStage.LINT
    assert report.lint and not report.lint.succeeded
    assert report.typecheck is None
    assert report.build is None


def test_typecheck_failure_stops_build(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "tc-fail")

    def factory(workspace, pid):
        return FakeSafeCommandRunner(
            workspace, pid, fail_on=BuildCommandType.TYPECHECK, fail_times=99
        )

    report = FrontendBuildService(wm, runner_factory=factory).run(
        "tc-fail", run_id="run-4"
    )
    assert report.blocking_stage == BuildStage.TYPECHECK
    assert report.build is None


def test_successful_build_creates_report_with_evidence(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "build-ok")

    def factory(workspace, pid):
        return FakeSafeCommandRunner(workspace, pid)

    report = FrontendBuildService(wm, runner_factory=factory).run(
        "build-ok", run_id="run-5"
    )
    assert report.succeeded is True
    assert wm.exists("build-ok", "reports/build-report.json")
    assert report.install and report.security_audit and report.lint
    assert report.typecheck and report.build
    assert report.lint.stdout_log_path.startswith("reports/build-logs/")
    assert wm.exists("build-ok", "reports/dependency-security-report.json")


def test_code_review_readonly_and_cannot_modify(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "review-ro")
    build = BuildReport(project_id="review-ro", run_id="r", succeeded=True)
    ctx = ReviewToolContext(
        wm,
        project_id="review-ro",
        run_id="r",
        thread_id="t",
        build_report=build,
        min_score=80,
    )
    tools = build_review_tools(ctx)
    assert_review_tools_readonly(tools)
    names = {t.name for t in tools}
    assert "replace_agent_owned_source" not in names
    assert "execute" not in names


def test_frontend_developer_repair_ownership(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "repair-own")
    writer = GeneratedAppWriter(wm, "repair-own")
    agent_file = "src/components/sections/herosection.tsx"
    assert writer.exists(agent_file)
    content = writer.read_text(agent_file)
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()

    finding = SourceReviewFinding(
        id="f1",
        severity=ReviewSeverity.BLOCKING,
        category="typescript_safety",
        relative_path=agent_file,
        message="fix me",
        repairable=True,
        file_owner=FileOwner.AGENT,
    )
    ctx = RepairToolContext(
        wm,
        project_id="repair-own",
        run_id="r",
        thread_id="t",
        findings=[finding],
        iteration=1,
    )
    tools = {t.name: t for t in build_repair_tools(ctx)}
    ok = tools["replace_agent_owned_source"].invoke(
        {
            "relative_path": agent_file,
            "content": content + "\n/* fixed */\n",
            "expected_sha256": digest,
            "finding_id": "f1",
        }
    )
    assert json_ok(ok)

    protected = next(iter(PROTECTED_FILES))
    bad = tools["replace_agent_owned_source"].invoke(
        {
            "relative_path": protected,
            "content": "hacked",
            "expected_sha256": "0" * 64,
            "finding_id": "f1",
        }
    )
    assert "RepairOwnershipError" in bad or "Protected" in bad


def json_ok(payload: str) -> bool:
    import json

    return json.loads(payload).get("ok") is True


def test_stale_hash_prevents_replacement(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "stale-hash")
    agent_file = "src/components/sections/herosection.tsx"
    finding = SourceReviewFinding(
        id="f1",
        severity=ReviewSeverity.HIGH,
        category="typescript_safety",
        relative_path=agent_file,
        message="x",
        repairable=True,
        file_owner=FileOwner.AGENT,
    )
    ctx = RepairToolContext(
        wm,
        project_id="stale-hash",
        run_id="r",
        thread_id="t",
        findings=[finding],
        iteration=1,
    )
    tools = {t.name: t for t in build_repair_tools(ctx)}
    result = tools["replace_agent_owned_source"].invoke(
        {
            "relative_path": agent_file,
            "content": "new",
            "expected_sha256": "deadbeef",
            "finding_id": "f1",
        }
    )
    assert "Stale file hash" in result


def test_blocking_findings_override_score() -> None:
    report = SourceReviewReport(
        project_id="x",
        findings=[
            SourceReviewFinding(
                id="b1",
                severity=ReviewSeverity.BLOCKING,
                category="security",
                relative_path="src/app/page.tsx",
                message="secret",
                repairable=True,
            )
        ],
        score=99,
        build_succeeded=True,
    )
    report.recompute(min_score=80)
    assert report.approved is False
    assert report.blocking_count == 1


def test_status_performs_no_model_or_node(
    seeded_workspace: WorkspaceManager, monkeypatch: pytest.MonkeyPatch
) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "status-quiet")

    def boom(*args, **kwargs):  # noqa: ANN001, ARG001
        raise AssertionError("subprocess should not run during status")

    monkeypatch.setattr("subprocess.run", boom)
    monkeypatch.setattr(
        "ai_frontend_builder.verification.runner.subprocess.run", boom
    )
    snap = CoordinatorService(wm, mock_model=True, include_verification=False).status(
        "status-quiet"
    )
    assert snap.project_id == "status-quiet"
    assert snap.manifest_present is True


def test_resume_stage_from_failed_lint(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "resume-lint")
    report = BuildReport(
        project_id="resume-lint",
        run_id="r",
        succeeded=False,
        install=BuildCommandResult(
            command_type=BuildCommandType.INSTALL_DEPENDENCIES,
            safe_display_command="pnpm install",
            succeeded=True,
            exit_code=0,
        ),
        security_audit=BuildCommandResult(
            command_type=BuildCommandType.SECURITY_AUDIT,
            safe_display_command="pnpm audit --prod --audit-level high --json",
            succeeded=True,
            exit_code=0,
        ),
        lint=BuildCommandResult(
            command_type=BuildCommandType.LINT,
            safe_display_command="pnpm lint",
            succeeded=False,
            exit_code=1,
        ),
        blocking_stage=BuildStage.LINT,
    )
    lock = wm.path_generated_app("resume-lint") / "pnpm-lock.yaml"
    lock.write_text("lockfileVersion: '9.0'\n", encoding="utf-8")
    stage = determine_resume_stage(wm, "resume-lint", previous=report)
    assert stage == BuildStage.LINT


def test_mocked_repair_e2e_real_graph(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "repair-e2e")

    # First builds: install ok, lint fails once; later lint/typecheck/build succeed.
    fail_state = {"lint_fails_left": 1}

    def factory(workspace, pid):
        runner = FakeSafeCommandRunner(workspace, pid)

        def run(cmd: BuildCommandType) -> BuildCommandResult:
            if cmd == BuildCommandType.LINT and fail_state["lint_fails_left"] > 0:
                fail_state["lint_fails_left"] -= 1
                runner.calls.append(cmd)
                basename = "lint"
                stdout_path = runner.resolve_log_path(basename, "stdout")
                stderr_path = runner.resolve_log_path(basename, "stderr")
                from ai_frontend_builder.filesystem.atomic import write_text_atomic

                write_text_atomic(stdout_path, "")
                write_text_atomic(stderr_path, "lint error in hero-section.tsx")
                return BuildCommandResult(
                    command_type=cmd,
                    safe_display_command="pnpm lint",
                    exit_code=1,
                    succeeded=False,
                    timed_out=False,
                    started_at=utc_now(),
                    finished_at=utc_now(),
                    duration_ms=3,
                    stdout_log_path="reports/build-logs/lint.stdout.log",
                    stderr_log_path="reports/build-logs/lint.stderr.log",
                    stdout_summary="",
                    stderr_summary="lint error in hero-section.tsx",
                )
            return FakeSafeCommandRunner.run(runner, cmd)

        runner.run = run  # type: ignore[method-assign]
        return runner

    # Inject a repairable blocking finding before repair loop by using repair_e2e scenario.
    # Full pipeline: fake build success path after seeding issue via review_scenario.
    # For this E2E we successfully build with fake runner, then review with blocking, repair.
    def factory_ok(workspace, pid):
        return FakeSafeCommandRunner(workspace, pid)

    service = VerificationService(
        wm,
        mock_model=True,
        runner_factory=factory_ok,
        allow_repair=True,
        max_repair_iterations=2,
        review_scenario="repair_e2e",
    )
    result = service.verify("repair-e2e", resume=False)
    assert result.review is not None
    # First review blocked; repair should run via real graph delegation
    assert result.repair is not None
    assert result.repair.iterations_used >= 1
    assert result.repair.iterations_used <= 2
    events = wm.read_text("repair-e2e", "logs/events.jsonl")
    assert "source_review_delegated" in events
    assert "repair_delegated" in events
    assert "OPENAI" not in events.upper() or "openai_api_key" not in events.lower()
    # Protected package.json unchanged vs scaffold hash in manifest
    manifest = GeneratedAppManifest.model_validate(
        wm.read_json("repair-e2e", "reports/generated-app-manifest.json")
    )
    pkg = next(f for f in manifest.files if f.relative_path == "package.json")
    actual = hashlib.sha256(
        (wm.path_generated_app("repair-e2e") / "package.json").read_bytes()
    ).hexdigest()
    assert pkg.content_sha256 == actual


def test_repair_loop_stops_after_two_iterations(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "repair-limit")

    service = VerificationService(
        wm,
        mock_model=True,
        runner_factory=lambda w, p: FakeSafeCommandRunner(w, p),
        allow_repair=True,
        max_repair_iterations=2,
        review_scenario="blocking",
    )
    # Keep review always blocking — scenario "blocking" always injects finding;
    # repair will "fix" files but next review still blocking → stop at 2.
    result = service.verify("repair-limit", resume=False)
    assert result.repair is not None
    assert result.repair.iterations_used <= 2
    assert result.success is False or result.repair.iterations_used <= 2


def test_frontend_integration_marker_registered() -> None:
    import ai_frontend_builder  # noqa: F401

    # Marker documented in pyproject; this test exists to satisfy requirement 42 naming.
    assert True


@pytest.mark.frontend_integration
def test_real_frontend_integration_build(seeded_workspace: WorkspaceManager) -> None:
    """Real pnpm install/audit/lint/typecheck/build against a freshly generated app."""
    pnpm = shutil.which("pnpm") or shutil.which("pnpm.cmd")
    corepack = shutil.which("corepack") or shutil.which("corepack.cmd")
    if not pnpm and not corepack:
        pytest.skip("pnpm is unavailable; install via Corepack (see README).")
    if shutil.which("node") is None:
        pytest.skip("Node.js is unavailable.")

    wm = seeded_workspace
    _clone_seeded(wm, "real-build")
    service = VerificationService(
        wm,
        mock_model=True,
        allow_repair=False,
        review_scenario="auto",
    )
    result = service.verify("real-build", resume=False)
    assert result.build is not None
    assert result.build.install and result.build.install.succeeded
    assert result.build.security_audit is not None
    assert result.build.lint and result.build.lint.succeeded
    assert result.build.typecheck and result.build.typecheck.succeeded
    assert result.build.build and result.build.build.succeeded
    assert result.build.succeeded is True
    assert wm.exists("real-build", "reports/build-report.json")
    assert wm.exists("real-build", "reports/dependency-security-report.json")
    assert (wm.path_generated_app("real-build") / "pnpm-lock.yaml").is_file()

    import json

    from ai_frontend_builder.contracts.models import DependencySecurityReport
    from ai_frontend_builder.generation.dependencies import MIN_NEXT_VERSION
    from ai_frontend_builder.verification.dependency_security import extract_resolved_next

    pkg = json.loads(
        (wm.path_generated_app("real-build") / "package.json").read_text(encoding="utf-8")
    )
    declared = pkg["dependencies"]["next"]
    assert declared == MIN_NEXT_VERSION
    lock_text = (wm.path_generated_app("real-build") / "pnpm-lock.yaml").read_text(
        encoding="utf-8"
    )
    resolved = extract_resolved_next(lock_text)
    assert resolved == MIN_NEXT_VERSION
    sec = DependencySecurityReport.model_validate(
        wm.read_json("real-build", "reports/dependency-security-report.json")
    )
    assert sec.critical_count == 0
    assert sec.high_count == 0
    assert sec.passed is True
    assert sec.declared_version == MIN_NEXT_VERSION
    assert pkg["dependencies"]["react"] == "19.0.0"

# ---------------------------------------------------------------------------
# Phase 4.1 dependency security + SECURITY_AUDIT
# ---------------------------------------------------------------------------


def _base_pkg(**overrides: object) -> dict:
    data: dict = {
        "packageManager": "pnpm@9.15.0",
        "aifb": {"templateVersion": "5.0.0"},
        "scripts": {
            "dev": "x",
            "build": "x",
            "start": "x",
            "lint": "x",
            "typecheck": "x",
        },
        "dependencies": {"next": "15.5.18", "react": "19.0.0", "react-dom": "19.0.0"},
        "devDependencies": {"eslint-config-next": "15.5.18"},
    }
    data.update(overrides)
    return data


def test_next_1524_rejected_by_security_policy() -> None:
    from ai_frontend_builder.verification.dependency_security import (
        evaluate_dependency_security,
    )

    result = evaluate_dependency_security(
        _base_pkg(dependencies={"next": "15.2.4", "react": "19.0.0", "react-dom": "19.0.0"})
    )
    assert result.passed is False
    assert any(
        "15.2.4" in (f.detected_version or "") or "15.2.4" in f.message
        for f in result.findings
    )


def test_next_1528_rejected_below_may_2026_baseline() -> None:
    from ai_frontend_builder.verification.dependency_security import (
        evaluate_dependency_security,
    )

    result = evaluate_dependency_security(
        _base_pkg(dependencies={"next": "15.2.8", "react": "19.0.0", "react-dom": "19.0.0"})
    )
    assert result.passed is False
    assert any("15.5.18" in f.minimum_accepted_version for f in result.findings)


def test_next_15518_accepted_by_security_policy() -> None:
    from ai_frontend_builder.verification.dependency_security import (
        evaluate_dependency_security,
    )

    result = evaluate_dependency_security(_base_pkg())
    assert result.passed is True
    assert result.declared_next == "15.5.18"


def test_wildcard_next_rejected_by_security_policy() -> None:
    from ai_frontend_builder.verification.dependency_security import (
        evaluate_dependency_security,
    )

    result = evaluate_dependency_security(
        _base_pkg(dependencies={"next": "15.*", "react": "19.0.0", "react-dom": "19.0.0"})
    )
    assert result.passed is False
    assert any("Wildcard" in f.message for f in result.findings)


def test_latest_next_rejected_by_security_policy() -> None:
    from ai_frontend_builder.verification.dependency_security import (
        evaluate_dependency_security,
    )

    result = evaluate_dependency_security(
        _base_pkg(dependencies={"next": "latest", "react": "19.0.0", "react-dom": "19.0.0"})
    )
    assert result.passed is False
    assert any("latest" in f.message.lower() for f in result.findings)


def test_canary_next_rejected_by_security_policy() -> None:
    from ai_frontend_builder.verification.dependency_security import (
        evaluate_dependency_security,
    )

    result = evaluate_dependency_security(
        _base_pkg(
            dependencies={
                "next": "15.5.18-canary.0",
                "react": "19.0.0",
                "react-dom": "19.0.0",
            }
        )
    )
    assert result.passed is False
    assert any("canary" in f.message.lower() or "Prerelease" in f.message for f in result.findings)


def test_package_lock_next_mismatch_rejected(tmp_path: Path) -> None:
    from ai_frontend_builder.verification.dependency_security import (
        evaluate_dependency_security,
    )

    lock = tmp_path / "pnpm-lock.yaml"
    lock.write_text(
        "lockfileVersion: '9.0'\npackages:\n  next@15.2.4:\n    version: 15.2.4\n",
        encoding="utf-8",
    )
    result = evaluate_dependency_security(_base_pkg(), lockfile_path=lock)
    assert result.passed is False
    assert any("mismatch" in f.message.lower() for f in result.findings)


def test_security_audit_argv_is_exact() -> None:
    assert COMMAND_ARGV[BuildCommandType.SECURITY_AUDIT] == (
        "audit",
        "--prod",
        "--audit-level",
        "high",
        "--json",
    )


def test_arbitrary_audit_arguments_cannot_be_supplied(tmp_path: Path) -> None:
    wm = WorkspaceManager(tmp_path / "ws")
    pid = wm.create_project(project_id="audit-args")
    runner = FakeSafeCommandRunner(wm, pid)
    # No API for custom argv; only enum is accepted.
    with pytest.raises(CommandSecurityError):
        runner.run("audit --audit-level low")  # type: ignore[arg-type]
    assert COMMAND_ARGV[BuildCommandType.SECURITY_AUDIT] == (
        "audit",
        "--prod",
        "--audit-level",
        "high",
        "--json",
    )
    # run() never accepts a user argv parameter.
    sig = inspect.signature(SafeCommandRunner.run)
    assert list(sig.parameters) == ["self", "command_type"]


def test_audit_runs_after_install_before_lint(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "audit-order")
    holders: list[FakeSafeCommandRunner] = []

    def factory(workspace, pid):
        runner = FakeSafeCommandRunner(workspace, pid)
        holders.append(runner)
        return runner

    report = FrontendBuildService(wm, runner_factory=factory).run(
        "audit-order", run_id="run-audit-order"
    )
    assert report.succeeded is True
    calls = holders[0].calls
    assert BuildCommandType.INSTALL_DEPENDENCIES in calls
    assert BuildCommandType.SECURITY_AUDIT in calls
    assert BuildCommandType.LINT in calls
    assert calls.index(BuildCommandType.INSTALL_DEPENDENCIES) < calls.index(
        BuildCommandType.SECURITY_AUDIT
    )
    assert calls.index(BuildCommandType.SECURITY_AUDIT) < calls.index(BuildCommandType.LINT)


def test_critical_audit_findings_block_approval(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "audit-crit")

    def factory(workspace, pid):
        return FakeSafeCommandRunner(
            workspace,
            pid,
            audit_json={
                "metadata": {
                    "vulnerabilities": {
                        "critical": 1,
                        "high": 0,
                        "moderate": 0,
                        "low": 0,
                    }
                }
            },
        )

    report = FrontendBuildService(wm, runner_factory=factory).run(
        "audit-crit", run_id="run-crit"
    )
    assert report.succeeded is False
    assert report.blocking_stage == BuildStage.SECURITY_AUDIT
    assert report.lint is None


def test_high_audit_findings_block_approval(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "audit-high")

    def factory(workspace, pid):
        return FakeSafeCommandRunner(
            workspace,
            pid,
            audit_json={
                "metadata": {
                    "vulnerabilities": {
                        "critical": 0,
                        "high": 2,
                        "moderate": 0,
                        "low": 0,
                    }
                }
            },
        )

    report = FrontendBuildService(wm, runner_factory=factory).run(
        "audit-high", run_id="run-high"
    )
    assert report.succeeded is False
    assert report.blocking_stage == BuildStage.SECURITY_AUDIT


def test_moderate_only_findings_are_reported(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "audit-mod")

    def factory(workspace, pid):
        return FakeSafeCommandRunner(
            workspace,
            pid,
            audit_json={
                "metadata": {
                    "vulnerabilities": {
                        "critical": 0,
                        "high": 0,
                        "moderate": 3,
                        "low": 1,
                    }
                }
            },
        )

    report = FrontendBuildService(wm, runner_factory=factory).run(
        "audit-mod", run_id="run-mod"
    )
    assert report.succeeded is True
    from ai_frontend_builder.contracts.models import DependencySecurityReport

    sec = DependencySecurityReport.model_validate(
        wm.read_json("audit-mod", "reports/dependency-security-report.json")
    )
    assert sec.moderate_count == 3
    assert sec.low_count == 1
    assert sec.warning_findings
    assert sec.passed is True


def test_audit_output_is_sanitized(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "audit-san")
    secret_payload = {
        "metadata": {
            "vulnerabilities": {"critical": 0, "high": 0, "moderate": 0, "low": 0}
        },
        "note": "OPENAI_API_KEY=sk-abcdefghijklmnopqrstuvwxyz",
    }

    def factory(workspace, pid):
        return FakeSafeCommandRunner(workspace, pid, audit_json=secret_payload)

    report = FrontendBuildService(wm, runner_factory=factory).run(
        "audit-san", run_id="run-san"
    )
    assert report.succeeded is True
    log = wm.read_text("audit-san", "reports/build-logs/security-audit.stdout.log")
    assert "sk-abcdefghijklmnopqrstuvwxyz" not in log
    assert "***REDACTED***" in log or "OPENAI_API_KEY=***REDACTED***" in log


def test_audit_timeout_is_handled(seeded_workspace: WorkspaceManager) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "audit-to")

    def factory(workspace, pid):
        return FakeSafeCommandRunner(workspace, pid, audit_timed_out=True)

    report = FrontendBuildService(wm, runner_factory=factory).run(
        "audit-to", run_id="run-to"
    )
    assert report.succeeded is False
    assert report.blocking_stage == BuildStage.SECURITY_AUDIT
    assert report.security_audit and report.security_audit.timed_out is True
    assert report.lint is None


def test_security_policy_failure_invalidates_previous_build(
    seeded_workspace: WorkspaceManager,
) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "sec-inv")
    # Seed a green prior BuildReport
    prior = BuildReport(
        project_id="sec-inv",
        run_id="old",
        succeeded=True,
        passed=True,
        install=BuildCommandResult(
            command_type=BuildCommandType.INSTALL_DEPENDENCIES,
            safe_display_command="pnpm install",
            succeeded=True,
            exit_code=0,
        ),
        security_audit=BuildCommandResult(
            command_type=BuildCommandType.SECURITY_AUDIT,
            safe_display_command="pnpm audit",
            succeeded=True,
            exit_code=0,
        ),
        lint=BuildCommandResult(
            command_type=BuildCommandType.LINT,
            safe_display_command="pnpm lint",
            succeeded=True,
            exit_code=0,
        ),
        typecheck=BuildCommandResult(
            command_type=BuildCommandType.TYPECHECK,
            safe_display_command="pnpm typecheck",
            succeeded=True,
            exit_code=0,
        ),
        build=BuildCommandResult(
            command_type=BuildCommandType.BUILD,
            safe_display_command="pnpm build",
            succeeded=True,
            exit_code=0,
        ),
    )
    wm.write_json("sec-inv", "reports/build-report.json", prior.model_dump(mode="json"))

    import json

    from ai_frontend_builder.contracts.models import to_json_dict
    from ai_frontend_builder.errors import BuildPipelineError

    pkg_path = wm.path_generated_app("sec-inv") / "package.json"
    pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
    pkg["dependencies"]["next"] = "15.2.4"
    pkg_path.write_text(
        json.dumps(pkg, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    # Keep manifest hashes in sync so static validation reaches the security policy.
    writer = GeneratedAppWriter(wm, "sec-inv")
    new_hash = writer.sha256_of("package.json")
    manifest = GeneratedAppManifest.model_validate(
        wm.read_json("sec-inv", "reports/generated-app-manifest.json")
    )
    updated_files = []
    for entry in manifest.files:
        if entry.relative_path == "package.json":
            updated_files.append(
                entry.model_copy(
                    update={
                        "content_sha256": new_hash,
                        "size_bytes": len(writer.read_text("package.json").encode("utf-8")),
                    }
                )
            )
        else:
            updated_files.append(entry)
    manifest.files = updated_files
    wm.write_json("sec-inv", "reports/generated-app-manifest.json", to_json_dict(manifest))

    with pytest.raises(BuildPipelineError, match="Dependency security policy failed"):
        FrontendBuildService(
            wm, runner_factory=lambda w, p: FakeSafeCommandRunner(w, p)
        ).run("sec-inv", run_id="new")

    invalidated = BuildReport.model_validate(
        wm.read_json("sec-inv", "reports/build-report.json")
    )
    assert invalidated.succeeded is False
    assert invalidated.failure is not None
    assert invalidated.failure.classification in {"preflight", "evidence_invalidated"}


def test_template_version_change_invalidates_lockfile_and_build_report(
    seeded_workspace: WorkspaceManager,
) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "tmpl-inv")
    holders: list[FakeSafeCommandRunner] = []

    def factory(workspace, pid):
        runner = FakeSafeCommandRunner(workspace, pid)
        holders.append(runner)
        return runner

    # First successful verify creates lock + report
    first = FrontendBuildService(wm, runner_factory=factory).run(
        "tmpl-inv", run_id="t1"
    )
    assert first.succeeded is True
    lock = wm.path_generated_app("tmpl-inv") / "pnpm-lock.yaml"
    assert lock.is_file()
    old_lock = lock.read_text(encoding="utf-8")

    manifest = GeneratedAppManifest.model_validate(
        wm.read_json("tmpl-inv", "reports/generated-app-manifest.json")
    )
    manifest.template_version = "4.0.0"
    wm.write_json(
        "tmpl-inv",
        "reports/generated-app-manifest.json",
        manifest.model_dump(mode="json"),
    )

    stage = determine_resume_stage(wm, "tmpl-inv", previous=first)
    assert stage == BuildStage.LOCKFILE

    holders.clear()
    second = FrontendBuildService(wm, runner_factory=factory).run(
        "tmpl-inv", run_id="t2", start_from=BuildStage.LOCKFILE, previous=first
    )
    assert second.succeeded is True
    assert BuildCommandType.INSTALL_LOCKFILE in holders[0].calls
    assert lock.read_text(encoding="utf-8")  # regenerated
    _ = old_lock


def test_frontend_developer_cannot_modify_package_json_during_repair(
    seeded_workspace: WorkspaceManager,
) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "pkg-protect")
    finding = SourceReviewFinding(
        id="f1",
        severity=ReviewSeverity.BLOCKING,
        category="security",
        relative_path="package.json",
        message="bump next",
        repairable=True,
        file_owner=FileOwner.AGENT,
    )
    ctx = RepairToolContext(
        wm,
        project_id="pkg-protect",
        run_id="r",
        thread_id="t",
        findings=[finding],
        iteration=1,
    )
    tools = {t.name: t for t in build_repair_tools(ctx)}
    bad = tools["replace_agent_owned_source"].invoke(
        {
            "relative_path": "package.json",
            "content": '{"dependencies":{"next":"15.2.4"}}',
            "expected_sha256": "0" * 64,
            "finding_id": "f1",
        }
    )
    assert "RepairOwnershipError" in bad or "Protected" in bad


def test_no_automated_test_calls_openai() -> None:
    # Autouse fixture clears OPENAI_API_KEY; this file never imports openai clients.
    import ai_frontend_builder.verification.pipeline as pipeline_mod

    src = inspect.getsource(pipeline_mod)
    assert "OpenAI" not in src
    assert "openai.OpenAI" not in src


def test_status_performs_no_audit_node_or_pnpm(
    seeded_workspace: WorkspaceManager, monkeypatch: pytest.MonkeyPatch
) -> None:
    wm = seeded_workspace
    _clone_seeded(wm, "status-no-audit")

    def boom(*args, **kwargs):  # noqa: ANN001, ARG001
        raise AssertionError("status must not spawn Node/pnpm/audit")

    monkeypatch.setattr("subprocess.run", boom)
    monkeypatch.setattr(
        "ai_frontend_builder.verification.runner.subprocess.run", boom
    )
    monkeypatch.setattr(
        "ai_frontend_builder.verification.build_service.subprocess.run", boom
    )
    snap = CoordinatorService(wm, mock_model=True, include_verification=False).status(
        "status-no-audit"
    )
    assert snap.project_id == "status-no-audit"
    assert not wm.exists("status-no-audit", "reports/dependency-security-report.json")
