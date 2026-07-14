"""Closed command allowlist for Phase 4 — no agent-supplied argv."""

from __future__ import annotations

from ai_frontend_builder.contracts.enums import BuildCommandType

# Maps enum → exact argv *after* the resolved pnpm executable prefix.
COMMAND_ARGV: dict[BuildCommandType, tuple[str, ...]] = {
    BuildCommandType.INSTALL_LOCKFILE: (
        "install",
        "--lockfile-only",
        "--ignore-scripts",
    ),
    BuildCommandType.INSTALL_DEPENDENCIES: (
        "install",
        "--frozen-lockfile",
        "--ignore-scripts",
    ),
    BuildCommandType.SECURITY_AUDIT: (
        "audit",
        "--prod",
        "--audit-level",
        "high",
        "--json",
    ),
    BuildCommandType.LINT: ("lint",),
    BuildCommandType.TYPECHECK: ("typecheck",),
    BuildCommandType.BUILD: ("build",),
    BuildCommandType.PLAYWRIGHT_INSTALL_CHROMIUM: (
        "exec",
        "playwright",
        "install",
        "chromium",
    ),
    BuildCommandType.BROWSER_AUDIT: ("exec", "playwright", "test"),
}

SAFE_DISPLAY: dict[BuildCommandType, str] = {
    BuildCommandType.INSTALL_LOCKFILE: "pnpm install --lockfile-only --ignore-scripts",
    BuildCommandType.INSTALL_DEPENDENCIES: "pnpm install --frozen-lockfile --ignore-scripts",
    BuildCommandType.SECURITY_AUDIT: "pnpm audit --prod --audit-level high --json",
    BuildCommandType.LINT: "pnpm lint",
    BuildCommandType.TYPECHECK: "pnpm typecheck",
    BuildCommandType.BUILD: "pnpm build",
    BuildCommandType.PLAYWRIGHT_INSTALL_CHROMIUM: "pnpm exec playwright install chromium",
    BuildCommandType.BROWSER_AUDIT: "pnpm exec playwright test",
}

LOG_BASENAME: dict[BuildCommandType, str] = {
    BuildCommandType.INSTALL_LOCKFILE: "install-lockfile",
    BuildCommandType.INSTALL_DEPENDENCIES: "install",
    BuildCommandType.SECURITY_AUDIT: "security-audit",
    BuildCommandType.LINT: "lint",
    BuildCommandType.TYPECHECK: "typecheck",
    BuildCommandType.BUILD: "build",
    BuildCommandType.PLAYWRIGHT_INSTALL_CHROMIUM: "playwright-install",
    BuildCommandType.BROWSER_AUDIT: "browser-audit",
}


def argv_for(command_type: BuildCommandType) -> tuple[str, ...]:
    try:
        return COMMAND_ARGV[command_type]
    except KeyError as exc:
        raise ValueError(f"Unknown build command type: {command_type!r}") from exc


def safe_display(command_type: BuildCommandType) -> str:
    return SAFE_DISPLAY[command_type]
