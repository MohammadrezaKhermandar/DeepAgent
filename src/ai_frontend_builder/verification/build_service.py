"""FrontendBuildService — install, audit, lint, typecheck, production build."""

from __future__ import annotations

import contextlib
import hashlib
import platform
import subprocess
from collections.abc import Callable
from pathlib import Path

from ai_frontend_builder.config.settings import Settings, get_settings
from ai_frontend_builder.contracts.enums import (
    BuildCheckStatus,
    BuildCommandType,
    BuildStage,
)
from ai_frontend_builder.contracts.models import (
    BuildCheck,
    BuildCommandResult,
    BuildEnvironment,
    BuildFailure,
    BuildReport,
    DependencySecurityFinding,
    DependencySecurityReport,
    GeneratedAppFile,
    GeneratedAppManifest,
    GenerationPlan,
    StaticValidationReport,
    to_json_dict,
    utc_now,
)
from ai_frontend_builder.errors import BuildPipelineError, PnpmNotFoundError
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.generation.dependencies import MIN_NEXT_VERSION, TEMPLATE_VERSION
from ai_frontend_builder.generation.validator import StaticGeneratedAppValidator
from ai_frontend_builder.generation.writer import GeneratedAppWriter
from ai_frontend_builder.tools.event_logger import EventLogger
from ai_frontend_builder.verification.dependency_security import (
    NEXT_ADVISORY_REFERENCE,
    evaluate_dependency_security,
    extract_declared_next,
    extract_nonblocking_audit_findings,
    extract_resolved_next,
    parse_pnpm_audit_json,
)
from ai_frontend_builder.verification.env import redact_secrets
from ai_frontend_builder.verification.policy import (
    load_package_json,
    validate_package_json_policy,
)
from ai_frontend_builder.verification.runner import SafeCommandRunner

CommandRunnerFactory = Callable[[WorkspaceManager, str], SafeCommandRunner]


class FrontendBuildService:
    """Runs the Phase 4 build pipeline with SafeCommandRunner."""

    def __init__(
        self,
        workspace: WorkspaceManager,
        *,
        settings: Settings | None = None,
        runner_factory: CommandRunnerFactory | None = None,
    ) -> None:
        self.workspace = workspace
        self.settings = settings or get_settings()
        self.runner_factory = runner_factory or (
            lambda wm, pid: SafeCommandRunner(wm, pid, settings=self.settings)
        )

    def run(
        self,
        project_id: str,
        *,
        run_id: str,
        thread_id: str | None = None,
        start_from: BuildStage | None = None,
        previous: BuildReport | None = None,
    ) -> BuildReport:
        pid = WorkspaceManager.normalize_project_id(project_id)
        logger = EventLogger(
            self.workspace, pid, run_id=run_id, thread_id=thread_id
        )
        logger.append("verification_started", metadata={"start_from": str(start_from)})

        # Never reuse a prior green BuildReport when starting fresh from lockfile
        # or when prior evidence is absent; callers pass previous only for resume fields.
        report = BuildReport(
            project_id=pid,
            run_id=run_id,
            generated_app_path=str(self.workspace.path_generated_app(pid)),
            created_at=utc_now(),
        )
        if previous is not None and start_from not in {
            None,
            BuildStage.PREFLIGHT,
            BuildStage.LOCKFILE,
        }:
            # Carry successful earlier stage results when resuming mid-pipeline.
            report.environment = previous.environment
            report.lockfile_created = previous.lockfile_created
            report.install = previous.install
            report.security_audit = previous.security_audit
            report.lint = previous.lint
            report.typecheck = previous.typecheck
            report.build = previous.build
            report.checks = list(previous.checks)
            report.dependency_security_report_path = previous.dependency_security_report_path

        report.run_id = run_id
        report.generated_app_path = str(self.workspace.path_generated_app(pid))

        try:
            self._preflight(pid, logger)
            runner = self.runner_factory(self.workspace, pid)
            pnpm = runner.ensure_pnpm()
            env = self._detect_environment(runner, pnpm.display_name)
            report.environment = env
            logger.append(
                "pnpm_detected",
                metadata={
                    "pnpm": env.pnpm_version,
                    "node": env.node_version,
                    "resolved_as": pnpm.display_name,
                },
            )

            stages = self._stages_from(start_from)
            for stage in stages:
                ok = self._run_stage(stage, report, runner, logger, pid)
                if not ok:
                    report.succeeded = False
                    report.passed = False
                    self._persist(pid, report)
                    logger.append(
                        "verification_failed",
                        metadata={"blocking_stage": str(report.blocking_stage)},
                    )
                    return report

            report.succeeded = True
            report.passed = True
            report.blocking_stage = None
            report.failure = None
            self._persist(pid, report)
            logger.append(
                "build_stage_completed",
                metadata={"stage": "build", "succeeded": True},
            )
            return report
        except PnpmNotFoundError as exc:
            report.succeeded = False
            report.passed = False
            report.blocking_stage = BuildStage.PREFLIGHT
            report.failure = BuildFailure(
                stage=BuildStage.PREFLIGHT,
                message=str(exc),
                classification="pnpm_missing",
            )
            self._persist(pid, report)
            logger.append("verification_failed", metadata={"error": str(exc)})
            raise
        except BuildPipelineError as exc:
            report.succeeded = False
            report.passed = False
            report.blocking_stage = report.blocking_stage or BuildStage.PREFLIGHT
            report.failure = BuildFailure(
                stage=report.blocking_stage or BuildStage.PREFLIGHT,
                message=str(exc),
                classification="preflight",
            )
            self._persist(pid, report)
            logger.append("verification_failed", metadata={"error": str(exc)})
            # Invalidate prior successful evidence when security policy fails.
            if "Dependency security policy failed" in str(exc):
                self._invalidate_stale_build_evidence(pid)
            raise

    def _stages_from(self, start_from: BuildStage | None) -> list[BuildStage]:
        order = [
            BuildStage.LOCKFILE,
            BuildStage.INSTALL,
            BuildStage.SECURITY_AUDIT,
            BuildStage.LINT,
            BuildStage.TYPECHECK,
            BuildStage.BUILD,
        ]
        if start_from is None or start_from in {
            BuildStage.PREFLIGHT,
            BuildStage.LOCKFILE,
        }:
            return order
        if start_from == BuildStage.INSTALL:
            return order[1:]
        if start_from == BuildStage.SECURITY_AUDIT:
            return order[2:]
        if start_from == BuildStage.LINT:
            return order[3:]
        if start_from == BuildStage.TYPECHECK:
            return order[4:]
        if start_from == BuildStage.BUILD:
            return order[5:]
        return order

    def _preflight(self, project_id: str, logger: EventLogger) -> None:
        if not self.workspace.exists(project_id, "reports/generated-app-manifest.json"):
            raise BuildPipelineError("Missing GeneratedAppManifest; run Phase 3 first.")
        manifest = GeneratedAppManifest.model_validate(
            self.workspace.read_json(project_id, "reports/generated-app-manifest.json")
        )
        if not self.workspace.exists(project_id, "reports/generation-plan.json"):
            raise BuildPipelineError("Missing GenerationPlan.")
        plan = GenerationPlan.model_validate(
            self.workspace.read_json(project_id, "reports/generation-plan.json")
        )
        logger.append("static_validation_started", metadata={"phase": "preflight"})
        writer = GeneratedAppWriter(self.workspace, project_id)
        report = StaticGeneratedAppValidator(writer).validate(
            project_id=project_id, plan=plan, manifest=manifest
        )
        self.workspace.write_json(
            project_id, "reports/static-validation.json", to_json_dict(report)
        )
        logger.append(
            "static_validation_completed",
            metadata={"passed": report.passed, "blocking": report.blocking_count},
        )
        if not report.passed:
            raise BuildPipelineError(
                f"Static validation failed with {report.blocking_count} blocking finding(s)."
            )

        app = self.workspace.path_generated_app(project_id)
        pkg_path = app / "package.json"
        pkg = load_package_json(pkg_path)
        validate_package_json_policy(pkg)

        lock_path = app / "pnpm-lock.yaml"
        # Declared-version policy always runs; lock mismatch only when lock exists.
        security = evaluate_dependency_security(
            pkg,
            lockfile_path=lock_path if lock_path.is_file() else None,
            expected_template_version=TEMPLATE_VERSION,
        )
        # Persist early security snapshot (policy-only; audit fills later).
        self._persist_policy_security_report(project_id, pkg, security)
        if not security.passed:
            details = "; ".join(f.message or f.detected_version for f in security.findings)
            raise BuildPipelineError(f"Dependency security policy failed: {details}")

        logger.append(
            "dependency_security_policy_passed",
            metadata={
                "declared_next": security.declared_next,
                "template_version": security.template_version or TEMPLATE_VERSION,
            },
        )

    def _run_stage(
        self,
        stage: BuildStage,
        report: BuildReport,
        runner: SafeCommandRunner,
        logger: EventLogger,
        project_id: str,
    ) -> bool:
        logger.append("build_stage_started", metadata={"stage": stage.value})
        if stage == BuildStage.LOCKFILE:
            return self._ensure_lockfile(report, runner, logger, project_id)
        if stage == BuildStage.INSTALL:
            return self._run_command(
                BuildCommandType.INSTALL_DEPENDENCIES,
                stage,
                report,
                runner,
                logger,
                project_id,
                attr="install",
            )
        if stage == BuildStage.SECURITY_AUDIT:
            return self._run_security_audit(report, runner, logger, project_id)
        if stage == BuildStage.LINT:
            return self._run_command(
                BuildCommandType.LINT, stage, report, runner, logger, project_id, attr="lint"
            )
        if stage == BuildStage.TYPECHECK:
            return self._run_command(
                BuildCommandType.TYPECHECK,
                stage,
                report,
                runner,
                logger,
                project_id,
                attr="typecheck",
            )
        if stage == BuildStage.BUILD:
            return self._run_command(
                BuildCommandType.BUILD,
                stage,
                report,
                runner,
                logger,
                project_id,
                attr="build",
            )
        return True

    def _should_regenerate_lockfile(self, project_id: str, lock_path: Path) -> bool:
        if not lock_path.is_file():
            return True
        app = self.workspace.path_generated_app(project_id)
        pkg_path = app / "package.json"
        pkg_hash = (
            hashlib.sha256(pkg_path.read_bytes()).hexdigest() if pkg_path.is_file() else None
        )
        manifest: GeneratedAppManifest | None = None
        if self.workspace.exists(project_id, "reports/generated-app-manifest.json"):
            try:
                manifest = GeneratedAppManifest.model_validate(
                    self.workspace.read_json(
                        project_id, "reports/generated-app-manifest.json"
                    )
                )
            except Exception:  # noqa: BLE001
                manifest = None

        if manifest is not None:
            if manifest.template_version != TEMPLATE_VERSION:
                return True
            pkg_entry = next(
                (f for f in manifest.files if f.relative_path == "package.json"), None
            )
            if pkg_entry and pkg_hash and pkg_entry.content_sha256 != pkg_hash:
                return True

        # Lock vs declared next mismatch → regenerate.
        if pkg_path.is_file():
            pkg = load_package_json(pkg_path)
            security = evaluate_dependency_security(
                pkg,
                lockfile_path=lock_path,
                expected_template_version=TEMPLATE_VERSION,
            )
            if any("mismatch" in (f.message or "").lower() for f in security.findings):
                return True
        return False

    def _ensure_lockfile(
        self,
        report: BuildReport,
        runner: SafeCommandRunner,
        logger: EventLogger,
        project_id: str,
    ) -> bool:
        lock_path = self.workspace.path_generated_app(project_id) / "pnpm-lock.yaml"
        regenerate = self._should_regenerate_lockfile(project_id, lock_path)
        if lock_path.is_file() and not regenerate:
            report.lockfile_created = False
            self._track_lockfile_in_manifest(project_id, lock_path)
            return True

        if lock_path.is_file() and regenerate:
            lock_path.unlink()
            logger.append(
                "lockfile_invalidated",
                metadata={"reason": "package_or_template_drift"},
            )

        logger.append("dependency_install_started", metadata={"mode": "lockfile_only"})
        result = runner.run(BuildCommandType.INSTALL_LOCKFILE)
        self._attach_check(report, "lockfile", result)
        if not result.succeeded:
            report.blocking_stage = BuildStage.LOCKFILE
            report.failure = BuildFailure(
                stage=BuildStage.LOCKFILE,
                command_type=BuildCommandType.INSTALL_LOCKFILE,
                message="Failed to create pnpm-lock.yaml",
                exit_code=result.exit_code,
                timed_out=result.timed_out,
            )
            logger.append(
                "build_stage_failed",
                metadata={"stage": "lockfile", "exit_code": result.exit_code},
            )
            return False
        if not lock_path.is_file():
            report.blocking_stage = BuildStage.LOCKFILE
            report.failure = BuildFailure(
                stage=BuildStage.LOCKFILE,
                command_type=BuildCommandType.INSTALL_LOCKFILE,
                message="pnpm lockfile command succeeded but pnpm-lock.yaml is missing.",
            )
            return False
        report.lockfile_created = True
        self._track_lockfile_in_manifest(project_id, lock_path)
        logger.append("lockfile_created", metadata={"path": "generated-app/pnpm-lock.yaml"})
        return True

    def _run_security_audit(
        self,
        report: BuildReport,
        runner: SafeCommandRunner,
        logger: EventLogger,
        project_id: str,
    ) -> bool:
        logger.append("security_audit_started", metadata={"command": "security_audit"})
        result = runner.run(BuildCommandType.SECURITY_AUDIT)
        report.security_audit = result
        self._attach_check(report, "security_audit", result)

        app = self.workspace.path_generated_app(project_id)
        pkg = load_package_json(app / "package.json")
        lock_text = None
        lock_path = app / "pnpm-lock.yaml"
        if lock_path.is_file():
            lock_text = lock_path.read_text(encoding="utf-8")

        declared = extract_declared_next(pkg)
        resolved = extract_resolved_next(lock_text) if lock_text else None

        sanitized_stdout = redact_secrets(result.stdout_summary or "")
        counts = parse_pnpm_audit_json(sanitized_stdout)
        # Prefer full log file when available for richer JSON.
        if result.stdout_log_path:
            stdout_log = self.workspace.path_build_logs(project_id) / Path(
                result.stdout_log_path
            ).name
            if stdout_log.is_file():
                try:
                    raw = redact_secrets(stdout_log.read_text(encoding="utf-8"))
                    counts = parse_pnpm_audit_json(raw)
                    stdout_log.write_text(raw, encoding="utf-8")
                except OSError:
                    pass

        critical = int(counts.get("critical") or 0)
        high = int(counts.get("high") or 0)
        moderate = int(counts.get("moderate") or 0)
        low = int(counts.get("low") or 0)

        blocking: list[DependencySecurityFinding] = []
        warnings: list[DependencySecurityFinding] = []
        timed_out = result.timed_out
        audit_ok = (not timed_out) and critical == 0 and high == 0

        if timed_out:
            blocking.append(
                DependencySecurityFinding(
                    dependency="pnpm-audit",
                    detected_version="timeout",
                    minimum_accepted_version=MIN_NEXT_VERSION,
                    severity="blocking",
                    advisory_reference=NEXT_ADVISORY_REFERENCE,
                    required_remediation=(
                        "Re-run verification after increasing "
                        "AIFB_SECURITY_AUDIT_TIMEOUT_SECONDS if needed."
                    ),
                    message="Security audit timed out.",
                )
            )
            audit_ok = False
        elif critical > 0 or high > 0:
            blocking.append(
                DependencySecurityFinding(
                    dependency="production-dependencies",
                    detected_version=f"critical={critical},high={high}",
                    minimum_accepted_version="0 critical / 0 high",
                    severity="blocking",
                    advisory_reference="pnpm audit --prod --audit-level high",
                    required_remediation=(
                        "Fix via protected scaffolder dependency baseline; "
                        "do not silently upgrade during verification."
                    ),
                    message=(
                        f"Production dependency audit reported critical={critical} "
                        f"high={high} findings."
                    ),
                )
            )
        if moderate > 0 or low > 0:
            advisory_warnings = extract_nonblocking_audit_findings(sanitized_stdout)
            if result.stdout_log_path:
                stdout_log = self.workspace.path_build_logs(project_id) / Path(
                    result.stdout_log_path
                ).name
                if stdout_log.is_file():
                    with contextlib.suppress(OSError):
                        advisory_warnings = extract_nonblocking_audit_findings(
                            redact_secrets(stdout_log.read_text(encoding="utf-8"))
                        )
            if advisory_warnings:
                warnings.extend(advisory_warnings)
            else:
                warnings.append(
                    DependencySecurityFinding(
                        dependency="production-dependencies",
                        detected_version=f"moderate={moderate},low={low}",
                        minimum_accepted_version="recorded as warning",
                        severity="medium" if moderate else "low",
                        advisory_reference="pnpm audit --prod --audit-level high",
                        required_remediation=(
                            "Optional: review moderate/low findings in audit logs."
                        ),
                        message=(
                            f"Non-blocking audit findings: "
                            f"moderate={moderate} low={low}."
                        ),
                    )
                )

        # Non-zero exit with high/critical is expected; prefer parsed counts.
        # If JSON unparsable and exit failed without timeout, block.
        if (
            not timed_out
            and not result.succeeded
            and critical == 0
            and high == 0
            and counts.get("parse_error")
        ):
            blocking.append(
                DependencySecurityFinding(
                    dependency="pnpm-audit",
                    detected_version="unparseable",
                    minimum_accepted_version=MIN_NEXT_VERSION,
                    severity="blocking",
                    advisory_reference="pnpm audit --prod --audit-level high --json",
                    required_remediation="Inspect sanitized audit logs and re-run verification.",
                    message="Security audit failed and JSON output could not be parsed.",
                )
            )
            audit_ok = False
        elif (
            not timed_out
            and not result.succeeded
            and critical == 0
            and high == 0
            and moderate == 0
            and low == 0
        ):
            # pnpm audit exits non-zero when findings exist at configured level;
            # empty counts with failure still blocks to be safe.
            blocking.append(
                DependencySecurityFinding(
                    dependency="pnpm-audit",
                    detected_version=f"exit={result.exit_code}",
                    minimum_accepted_version=MIN_NEXT_VERSION,
                    severity="blocking",
                    advisory_reference="pnpm audit --prod --audit-level high --json",
                    required_remediation="Inspect sanitized audit logs and re-run verification.",
                    message="Security audit command failed without parseable severity counts.",
                )
            )
            audit_ok = False

        sec_report = DependencySecurityReport(
            project_id=project_id,
            package_name="next",
            declared_version=declared,
            resolved_version=resolved,
            minimum_accepted_version=MIN_NEXT_VERSION,
            template_version=TEMPLATE_VERSION,
            audit_command_result=result,
            critical_count=critical,
            high_count=high,
            moderate_count=moderate,
            low_count=low,
            blocking_findings=blocking,
            warning_findings=warnings,
            audit_log_path=result.stdout_log_path,
            policy_passed=True,
            audit_passed=audit_ok and not blocking,
            checked_at=utc_now(),
        )
        sec_report.recompute_passed()
        self.workspace.write_json(
            project_id,
            "reports/dependency-security-report.json",
            to_json_dict(sec_report),
        )
        report.dependency_security_report_path = "reports/dependency-security-report.json"

        if not sec_report.passed:
            report.blocking_stage = BuildStage.SECURITY_AUDIT
            report.failure = BuildFailure(
                stage=BuildStage.SECURITY_AUDIT,
                command_type=BuildCommandType.SECURITY_AUDIT,
                message=blocking[0].message if blocking else "Security audit failed",
                exit_code=result.exit_code,
                timed_out=result.timed_out,
                classification="security_audit",
            )
            logger.append(
                "build_stage_failed",
                metadata={
                    "stage": "security_audit",
                    "critical": critical,
                    "high": high,
                    "timed_out": timed_out,
                },
            )
            return False

        logger.append(
            "build_stage_completed",
            metadata={
                "stage": "security_audit",
                "critical": critical,
                "high": high,
                "moderate": moderate,
                "low": low,
                "duration_ms": result.duration_ms,
            },
        )
        return True

    def _run_command(
        self,
        command_type: BuildCommandType,
        stage: BuildStage,
        report: BuildReport,
        runner: SafeCommandRunner,
        logger: EventLogger,
        project_id: str,
        *,
        attr: str,
    ) -> bool:
        if command_type == BuildCommandType.INSTALL_DEPENDENCIES:
            logger.append(
                "dependency_install_started", metadata={"mode": "frozen_lockfile"}
            )
        result = runner.run(command_type)
        setattr(report, attr, result)
        self._attach_check(report, attr, result)
        if command_type == BuildCommandType.INSTALL_DEPENDENCIES:
            logger.append(
                "dependency_install_completed",
                metadata={"succeeded": result.succeeded, "exit_code": result.exit_code},
            )
        if not result.succeeded:
            report.blocking_stage = stage
            report.failure = BuildFailure(
                stage=stage,
                command_type=command_type,
                message=f"{command_type.value} failed",
                exit_code=result.exit_code,
                timed_out=result.timed_out,
            )
            logger.append(
                "build_stage_failed",
                metadata={
                    "stage": stage.value,
                    "exit_code": result.exit_code,
                    "timed_out": result.timed_out,
                },
            )
            return False
        logger.append(
            "build_stage_completed",
            metadata={"stage": stage.value, "duration_ms": result.duration_ms},
        )
        return True

    def _track_lockfile_in_manifest(self, project_id: str, lock_path: Path) -> None:
        # Match GeneratedAppWriter.sha256_of (text UTF-8) so CRLF platforms stay consistent.
        text = lock_path.read_text(encoding="utf-8")
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        meta = GeneratedAppFile(
            relative_path="pnpm-lock.yaml",
            category="lockfile",
            generated_by="pnpm",
            protected=True,
            content_sha256=digest,
            size_bytes=len(text.encode("utf-8")),
        )
        manifest = GeneratedAppManifest.model_validate(
            self.workspace.read_json(project_id, "reports/generated-app-manifest.json")
        )
        app = self.workspace.path_generated_app(project_id)
        pkg_path = app / "package.json"
        others = [
            f
            for f in manifest.files
            if f.relative_path not in {"pnpm-lock.yaml", "package.json"}
        ]
        others.append(meta)
        if pkg_path.is_file():
            pkg_text = pkg_path.read_text(encoding="utf-8")
            others.append(
                GeneratedAppFile(
                    relative_path="package.json",
                    category="config",
                    generated_by="scaffolder",
                    protected=True,
                    content_sha256=hashlib.sha256(pkg_text.encode("utf-8")).hexdigest(),
                    size_bytes=len(pkg_text.encode("utf-8")),
                )
            )
        manifest.files = others
        manifest.template_version = TEMPLATE_VERSION
        if "pnpm-lock.yaml" not in manifest.protected_files:
            manifest.protected_files = [*manifest.protected_files, "pnpm-lock.yaml"]
        manifest.updated_at = utc_now()
        self.workspace.write_json(
            project_id, "reports/generated-app-manifest.json", to_json_dict(manifest)
        )

    def _persist_policy_security_report(
        self,
        project_id: str,
        pkg: dict,
        security: object,
    ) -> None:
        from ai_frontend_builder.verification.dependency_security import (
            DependencySecurityPolicyResult,
        )

        assert isinstance(security, DependencySecurityPolicyResult)
        sec = DependencySecurityReport(
            project_id=project_id,
            package_name="next",
            declared_version=security.declared_next,
            resolved_version=security.resolved_next,
            minimum_accepted_version=MIN_NEXT_VERSION,
            template_version=security.template_version or TEMPLATE_VERSION,
            blocking_findings=list(security.findings),
            policy_passed=security.passed,
            audit_passed=False,
            passed=False,
            checked_at=utc_now(),
        )
        self.workspace.write_json(
            project_id,
            "reports/dependency-security-report.json",
            to_json_dict(sec),
        )

    def _invalidate_stale_build_evidence(self, project_id: str) -> None:
        """Mark prior BuildReport as failed evidence after security-policy rejection."""
        existing = load_build_report(self.workspace, project_id)
        if existing is None:
            return
        existing.succeeded = False
        existing.passed = False
        existing.blocking_stage = BuildStage.PREFLIGHT
        existing.failure = BuildFailure(
            stage=BuildStage.PREFLIGHT,
            message="Prior BuildReport invalidated by dependency security policy failure.",
            classification="evidence_invalidated",
        )
        self._persist(project_id, existing)

    def _attach_check(
        self, report: BuildReport, name: str, result: BuildCommandResult
    ) -> None:
        status = (
            BuildCheckStatus.PASSED if result.succeeded else BuildCheckStatus.FAILED
        )
        check = BuildCheck(
            name=name,
            command=[result.safe_display_command],
            status=status,
            exit_code=result.exit_code,
            duration_ms=result.duration_ms,
            stdout_excerpt=result.stdout_summary[:500],
            stderr_excerpt=result.stderr_summary[:500],
        )
        report.checks = [c for c in report.checks if c.name != name]
        report.checks.append(check)

    def _detect_environment(
        self, runner: SafeCommandRunner, pnpm_display: str
    ) -> BuildEnvironment:
        node_version = None
        pnpm_version = None
        try:
            node = subprocess.run(  # noqa: S603
                ["node", "--version"],
                capture_output=True,
                text=True,
                shell=False,
                timeout=30,
                check=False,
                env=runner._env_override,  # noqa: SLF001
            )
            if node.returncode == 0:
                node_version = node.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            node_version = None
        try:
            pnpm = runner.ensure_pnpm()
            argv = [pnpm.executable, *pnpm.prefix_args, "--version"]
            completed = subprocess.run(  # noqa: S603
                argv,
                capture_output=True,
                text=True,
                shell=False,
                timeout=60,
                check=False,
                cwd=str(runner.generated_app),
            )
            if completed.returncode == 0:
                pnpm_version = completed.stdout.strip().splitlines()[-1].strip()
        except (OSError, subprocess.TimeoutExpired, PnpmNotFoundError):
            pnpm_version = None
        return BuildEnvironment(
            node_version=node_version,
            pnpm_version=pnpm_version,
            pnpm_resolved_as=pnpm_display,
            platform=platform.platform(),
            cwd=str(runner.generated_app),
        )

    def _persist(self, project_id: str, report: BuildReport) -> None:
        report.sync_passed()
        self.workspace.write_json(
            project_id, "reports/build-report.json", to_json_dict(report)
        )


def load_build_report(workspace: WorkspaceManager, project_id: str) -> BuildReport | None:
    if not workspace.exists(project_id, "reports/build-report.json"):
        return None
    return BuildReport.model_validate(
        workspace.read_json(project_id, "reports/build-report.json")
    )


def load_static_report(
    workspace: WorkspaceManager, project_id: str
) -> StaticValidationReport | None:
    if not workspace.exists(project_id, "reports/static-validation.json"):
        return None
    return StaticValidationReport.model_validate(
        workspace.read_json(project_id, "reports/static-validation.json")
    )
