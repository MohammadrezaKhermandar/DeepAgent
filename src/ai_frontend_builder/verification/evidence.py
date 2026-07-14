"""Evidence resume helpers — keep security_audit resume logic simple."""

from __future__ import annotations

import hashlib
from pathlib import Path

from ai_frontend_builder.contracts.enums import BuildStage
from ai_frontend_builder.contracts.models import BuildReport, GeneratedAppManifest
from ai_frontend_builder.filesystem.workspace import WorkspaceManager
from ai_frontend_builder.generation.dependencies import TEMPLATE_VERSION


def _sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def determine_resume_stage(
    workspace: WorkspaceManager,
    project_id: str,
    *,
    previous: BuildReport | None,
) -> BuildStage:
    """Pick the earliest stage that must re-run based on persisted evidence."""
    pid = WorkspaceManager.normalize_project_id(project_id)
    app = workspace.path_generated_app(pid)
    pkg_hash = _sha256_file(app / "package.json")
    lock_hash = _sha256_file(app / "pnpm-lock.yaml")

    manifest: GeneratedAppManifest | None = None
    if workspace.exists(pid, "reports/generated-app-manifest.json"):
        try:
            manifest = GeneratedAppManifest.model_validate(
                workspace.read_json(pid, "reports/generated-app-manifest.json")
            )
        except Exception:  # noqa: BLE001
            manifest = None

    if previous is None:
        return BuildStage.LOCKFILE

    if manifest is not None and manifest.template_version != TEMPLATE_VERSION:
        return BuildStage.LOCKFILE

    lock_entry = None
    pkg_entry = None
    if manifest:
        lock_entry = next(
            (f for f in manifest.files if f.relative_path == "pnpm-lock.yaml"), None
        )
        pkg_entry = next(
            (f for f in manifest.files if f.relative_path == "package.json"), None
        )
    if lock_hash is None:
        return BuildStage.LOCKFILE
    if lock_entry and lock_entry.content_sha256 != lock_hash:
        return BuildStage.LOCKFILE
    if pkg_hash is None:
        return BuildStage.LOCKFILE
    if pkg_entry and pkg_entry.content_sha256 != pkg_hash:
        return BuildStage.LOCKFILE

    if previous.failure and previous.failure.classification in {
        "preflight",
        "evidence_invalidated",
    }:
        return BuildStage.LOCKFILE
    if previous.succeeded is False and previous.blocking_stage == BuildStage.PREFLIGHT:
        return BuildStage.LOCKFILE

    if previous.install is None or not previous.install.succeeded:
        return BuildStage.INSTALL

    if previous.security_audit is None or previous.blocking_stage == BuildStage.SECURITY_AUDIT:
        return BuildStage.SECURITY_AUDIT
    if not previous.security_audit.succeeded and (
        previous.build is None or not previous.build.succeeded
    ):
        return BuildStage.SECURITY_AUDIT

    if previous.lint is None or not previous.lint.succeeded:
        return BuildStage.LINT
    if previous.typecheck is None or not previous.typecheck.succeeded:
        return BuildStage.TYPECHECK
    if previous.build is None or not previous.build.succeeded:
        return BuildStage.BUILD

    if manifest and _manifest_sources_changed(app, manifest):
        return BuildStage.LINT

    return BuildStage.SOURCE_REVIEW


def _manifest_sources_changed(app: Path, manifest: GeneratedAppManifest) -> bool:
    for entry in manifest.files:
        if entry.relative_path in {"pnpm-lock.yaml"}:
            continue
        path = app / entry.relative_path
        if not path.is_file():
            return True
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != entry.content_sha256:
            return True
    return False
