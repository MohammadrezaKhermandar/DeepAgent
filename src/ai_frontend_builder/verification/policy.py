"""Package.json / lockfile policy checks for Phase 4."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ai_frontend_builder.errors import BuildPipelineError

FORBIDDEN_LIFECYCLE_SCRIPTS = frozenset(
    {
        "preinstall",
        "postinstall",
        "preuninstall",
        "postuninstall",
        "prepare",
        "prepublish",
        "preprepare",
        "postprepare",
    }
)

REQUIRED_SCRIPTS = ("dev", "build", "start", "lint", "typecheck")


def load_package_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise BuildPipelineError(f"Missing package.json at {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BuildPipelineError(f"Invalid package.json: {exc}") from exc
    if not isinstance(data, dict):
        raise BuildPipelineError("package.json must be a JSON object.")
    return data


def validate_package_json_policy(data: dict[str, Any]) -> None:
    scripts = data.get("scripts") or {}
    if not isinstance(scripts, dict):
        raise BuildPipelineError("package.json scripts must be an object.")
    for name in FORBIDDEN_LIFECYCLE_SCRIPTS:
        if name in scripts:
            raise BuildPipelineError(
                f"package.json lifecycle hook '{name}' is forbidden in Phase 4. "
                "Remove install hooks from the deterministic scaffolder template."
            )
    for name in REQUIRED_SCRIPTS:
        if name not in scripts:
            raise BuildPipelineError(f"package.json missing required script '{name}'.")

    for section in ("dependencies", "devDependencies"):
        deps = data.get(section) or {}
        if not isinstance(deps, dict):
            raise BuildPipelineError(f"package.json {section} must be an object.")
        for pkg, version in deps.items():
            if version == "*" or (isinstance(version, str) and "*" in version):
                raise BuildPipelineError(
                    f"Wildcard dependency rejected: {section}.{pkg}={version!r}"
                )

    pm = data.get("packageManager")
    if not isinstance(pm, str) or not pm.startswith("pnpm@"):
        raise BuildPipelineError(
            "package.json must declare packageManager starting with 'pnpm@'."
        )
