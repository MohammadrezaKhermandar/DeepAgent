"""Strict GeneratedAppWriter — writes only under generated-app/."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from ai_frontend_builder.filesystem.atomic import write_text_atomic
from ai_frontend_builder.filesystem.workspace import WorkspaceError, WorkspaceManager

ALLOWED_EXTENSIONS = frozenset({".ts", ".tsx", ".js", ".mjs", ".json", ".css", ".md", ".svg"})
FORBIDDEN_SEGMENTS = frozenset({".git", "node_modules", ".next"})
PROTECTED_FILES = frozenset(
    {
        "package.json",
        "tsconfig.json",
        "next.config.ts",
        "postcss.config.mjs",
        "eslint.config.mjs",
        "components.json",
        "playwright.config.ts",
        "e2e/routes.ts",
        "e2e/visual.spec.ts",
        "e2e/accessibility.spec.ts",
        "e2e/seo.spec.ts",
        "e2e/runtime.spec.ts",
        "src/app/layout.tsx",
        "src/app/globals.css",
        "src/lib/utils.ts",
        "src/components/theme-provider.tsx",
        "src/components/ui/direction.tsx",
    }
)

# Created only by pnpm during Phase 4; never writable by agents.
PNPM_LOCKFILE = "pnpm-lock.yaml"

RELATIVE_PATH_RE = re.compile(r"^[A-Za-z0-9_./@\-\[\]]+$")


@dataclass(frozen=True)
class WrittenFileMeta:
    relative_path: str
    content_sha256: str
    size_bytes: int
    protected: bool


class GeneratedAppWriterError(WorkspaceError):
    """Raised for generated-app path / content policy violations."""


class GeneratedAppWriter:
    """Confine all generation writes to ``workspace/<id>/generated-app/``."""

    def __init__(self, workspace: WorkspaceManager, project_id: str) -> None:
        self.workspace = workspace
        self.project_id = WorkspaceManager.normalize_project_id(project_id)
        self.root = self.workspace.path_generated_app(self.project_id)
        self.root.mkdir(parents=True, exist_ok=True)

    def normalize(self, relative: str) -> str:
        path = relative.replace("\\", "/").strip()
        while path.startswith("./"):
            path = path[2:]
        path = path.lstrip("/")
        if path.startswith("generated-app/"):
            path = path[len("generated-app/") :]
        return path

    def resolve(self, relative: str) -> Path:
        rel = self.normalize(relative)
        if not rel:
            raise GeneratedAppWriterError("Empty generated-app relative path.")
        if Path(rel).is_absolute() or rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
            raise GeneratedAppWriterError("Absolute paths are not allowed in generated-app.")
        parts = Path(rel).parts
        if ".." in parts:
            raise GeneratedAppWriterError(f"Path traversal rejected: {relative}")
        if any(part in FORBIDDEN_SEGMENTS for part in parts):
            raise GeneratedAppWriterError(f"Forbidden directory segment in path: {relative}")
        if not RELATIVE_PATH_RE.fullmatch(rel.replace("[", "x").replace("]", "x")):
            # Allow [id] dynamic segments by softening check: re-check without brackets
            soft = rel.replace("[", "").replace("]", "")
            if not re.fullmatch(r"^[A-Za-z0-9_./@\-]+$", soft):
                raise GeneratedAppWriterError(f"Unsafe generated path characters: {relative}")
        candidate = (self.root / rel).resolve()
        try:
            candidate.relative_to(self.root.resolve())
        except ValueError as exc:
            raise GeneratedAppWriterError(
                f"Path escapes generated-app: {relative}"
            ) from exc
        if candidate.is_symlink():
            raise GeneratedAppWriterError(f"Symlink targets are not allowed: {relative}")
        return candidate

    def is_protected(self, relative: str) -> bool:
        rel = self.normalize(relative)
        return rel in PROTECTED_FILES or rel == PNPM_LOCKFILE

    def write_text(
        self,
        relative: str,
        content: str,
        *,
        allow_protected: bool = False,
        generated_by: str = "scaffolder",
    ) -> WrittenFileMeta:
        rel = self.normalize(relative)
        if rel == PNPM_LOCKFILE and not allow_protected:
            raise GeneratedAppWriterError(
                "pnpm-lock.yaml may only be created by pnpm, not by agent tools."
            )
        if self.is_protected(rel) and not allow_protected:
            raise GeneratedAppWriterError(
                f"Protected file cannot be overwritten by agent tools: {rel}"
            )
        suffix = Path(rel).suffix.lower()
        if suffix not in ALLOWED_EXTENSIONS:
            raise GeneratedAppWriterError(
                f"Disallowed file extension '{suffix}' for Phase 3. "
                f"Allowed: {sorted(ALLOWED_EXTENSIONS)}"
            )
        if "\x00" in content:
            raise GeneratedAppWriterError("Binary/null content is not allowed in Phase 3.")
        path = self.resolve(rel)
        write_text_atomic(path, content)
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        return WrittenFileMeta(
            relative_path=rel,
            content_sha256=digest,
            size_bytes=len(content.encode("utf-8")),
            protected=self.is_protected(rel),
        )

    def read_text(self, relative: str) -> str:
        path = self.resolve(relative)
        if not path.is_file():
            raise GeneratedAppWriterError(f"Generated file not found: {relative}")
        return path.read_text(encoding="utf-8")

    def exists(self, relative: str) -> bool:
        try:
            return self.resolve(relative).is_file()
        except GeneratedAppWriterError:
            return False

    def list_files(self) -> list[str]:
        files: list[str] = []
        root = self.root.resolve()
        if not root.exists():
            return files
        for path in sorted(root.rglob("*")):
            if path.is_file():
                rel = path.relative_to(root).as_posix()
                files.append(rel)
        return files

    def sha256_of(self, relative: str) -> str:
        content = self.read_text(relative)
        return hashlib.sha256(content.encode("utf-8")).hexdigest()
