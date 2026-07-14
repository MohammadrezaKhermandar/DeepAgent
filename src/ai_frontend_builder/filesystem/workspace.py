"""Secure project workspace management."""

from __future__ import annotations

import re
import secrets
from pathlib import Path
from typing import Any

from ai_frontend_builder.filesystem.atomic import read_json, write_json_atomic, write_text_atomic

PROJECT_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{2,63}$")

WORKSPACE_SUBDIRS = (
    "input",
    "plan",
    "specs",
    "memory",
    "generated-app",
    "reports",
    "logs",
)


class WorkspaceError(Exception):
    """Raised for invalid project ids or path security violations."""


class WorkspaceManager:
    """Manages isolated project workspaces under a single root.

    All reads/writes are confined to ``workspace_root / project_id``.
    Path traversal and out-of-workspace writes are rejected.
    """

    def __init__(self, workspace_root: Path | str) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def normalize_project_id(project_id: str) -> str:
        normalized = project_id.strip().lower().replace("_", "-").replace(" ", "-")
        if not PROJECT_ID_PATTERN.fullmatch(normalized):
            raise WorkspaceError(
                f"Invalid project id '{project_id}'. "
                "Expected pattern: ^[a-z0-9][a-z0-9-]{2,63}$"
            )
        return normalized

    @staticmethod
    def generate_project_id(prefix: str = "proj") -> str:
        suffix = secrets.token_hex(4)
        candidate = f"{prefix}-{suffix}"
        return WorkspaceManager.normalize_project_id(candidate)

    def project_root(self, project_id: str) -> Path:
        pid = self.normalize_project_id(project_id)
        root = (self.workspace_root / pid).resolve()
        self._assert_under_workspace(root)
        return root

    def create_project(self, project_id: str | None = None, project_name: str | None = None) -> str:
        if project_id:
            pid = self.normalize_project_id(project_id)
        elif project_name:
            slug = re.sub(r"[^a-z0-9-]+", "-", project_name.strip().lower())
            slug = slug.strip("-") or "proj"
            pid = self.generate_project_id(slug[:24])
        else:
            pid = self.generate_project_id()

        root = self.project_root(pid)
        if root.exists() and any(root.iterdir()):
            raise WorkspaceError(f"Project workspace already exists: {pid}")

        root.mkdir(parents=True, exist_ok=True)
        for subdir in WORKSPACE_SUBDIRS:
            (root / subdir).mkdir(parents=True, exist_ok=True)
        return pid

    def resolve_path(self, project_id: str, relative: str | Path) -> Path:
        """Resolve a relative path inside the project; reject traversal."""
        pid = self.normalize_project_id(project_id)
        rel = Path(relative)
        if rel.is_absolute():
            raise WorkspaceError("Absolute paths are not allowed inside a project workspace.")
        if ".." in rel.parts:
            raise WorkspaceError(f"Path traversal rejected: {relative}")

        root = self.project_root(pid)
        candidate = (root / rel).resolve()
        self._assert_under_project(root, candidate)
        return candidate

    def path_brief(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "input/brief.md")

    def path_plan(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "plan/plan.json")

    def path_requirements(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "specs/requirements.json")

    def path_pages(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "specs/pages.json")

    def path_design_tokens(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "specs/design-tokens.json")

    def path_branding(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "specs/branding.json")

    def path_components(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "specs/components.json")

    def path_motion(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "specs/motion.json")

    def path_project_memory(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "memory/project-memory.json")

    def path_context_summary(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "memory/context-summary.md")

    def path_generated_app(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "generated-app")

    def path_build_report(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "reports/build-report.json")

    def path_source_review_report(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "reports/source-review-report.json")

    def path_repair_report(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "reports/repair-report.json")

    def path_final_validation_report(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "reports/final-validation-report.json")

    def path_build_logs(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "reports/build-logs")

    def path_review_report(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "reports/review-report.json")

    def path_frontend_readiness(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "reports/frontend-readiness.json")

    def path_final_report(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "reports/final-report.md")

    def path_events_log(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "logs/events.jsonl")

    def path_checkpoints(self, project_id: str) -> Path:
        return self.resolve_path(project_id, "memory/checkpoints.sqlite3")

    def write_text(self, project_id: str, relative: str | Path, content: str) -> Path:
        path = self.resolve_path(project_id, relative)
        write_text_atomic(path, content)
        return path

    def read_text(self, project_id: str, relative: str | Path) -> str:
        path = self.resolve_path(project_id, relative)
        if not path.is_file():
            raise WorkspaceError(f"File not found: {relative}")
        return path.read_text(encoding="utf-8")

    def write_json(self, project_id: str, relative: str | Path, data: Any) -> Path:
        path = self.resolve_path(project_id, relative)
        write_json_atomic(path, data)
        return path

    def read_json(self, project_id: str, relative: str | Path) -> Any:
        path = self.resolve_path(project_id, relative)
        if not path.is_file():
            raise WorkspaceError(f"File not found: {relative}")
        return read_json(path)

    def exists(self, project_id: str, relative: str | Path) -> bool:
        try:
            return self.resolve_path(project_id, relative).exists()
        except WorkspaceError:
            return False

    def list_artifact_status(self, project_id: str) -> dict[str, bool]:
        mapping = {
            "brief": "input/brief.md",
            "plan": "plan/plan.json",
            "requirements": "specs/requirements.json",
            "pages": "specs/pages.json",
            "design_tokens": "specs/design-tokens.json",
            "branding": "specs/branding.json",
            "components": "specs/components.json",
            "motion": "specs/motion.json",
            "project_memory": "memory/project-memory.json",
            "context_summary": "memory/context-summary.md",
            "frontend_readiness": "reports/frontend-readiness.json",
            "build_report": "reports/build-report.json",
            "review_report": "reports/review-report.json",
            "source_review_report": "reports/source-review-report.json",
            "repair_report": "reports/repair-report.json",
            "final_validation_report": "reports/final-validation-report.json",
            "final_report": "reports/final-report.md",
            "checkpoints": "memory/checkpoints.sqlite3",
        }
        return {name: self.exists(project_id, rel) for name, rel in mapping.items()}

    def _assert_under_workspace(self, path: Path) -> None:
        try:
            path.relative_to(self.workspace_root)
        except ValueError as exc:
            raise WorkspaceError(
                f"Path escapes workspace root: {path} not under {self.workspace_root}"
            ) from exc

    def _assert_under_project(self, project_root: Path, path: Path) -> None:
        try:
            path.relative_to(project_root)
        except ValueError as exc:
            raise WorkspaceError(
                f"Path escapes project workspace: {path} not under {project_root}"
            ) from exc
        self._assert_under_workspace(path)
