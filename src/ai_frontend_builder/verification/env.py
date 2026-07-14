"""Sanitize child-process environment for SafeCommandRunner."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping

# Names containing these substrings (case-insensitive) are never passed to Node.
_SECRET_NAME_PARTS = (
    "KEY",
    "TOKEN",
    "SECRET",
    "PASSWORD",
    "CREDENTIAL",
    "AUTH",
)

# Explicit allowlist of variables that may be forwarded (platform-aware).
_ALLOWED_EXACT = frozenset(
    {
        "PATH",
        "PATHEXT",
        "SYSTEMROOT",
        "SYSTEMDRIVE",
        "WINDIR",
        "COMSPEC",
        "TEMP",
        "TMP",
        "TMPDIR",
        "HOME",
        "USERPROFILE",
        "USERNAME",
        "USER",
        "LOGNAME",
        "LANG",
        "LC_ALL",
        "LC_CTYPE",
        "CI",
        "NO_COLOR",
        "TERM",
        "APPDATA",
        "LOCALAPPDATA",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "PROGRAMDATA",
        "OS",
        "NUMBER_OF_PROCESSORS",
        "PROCESSOR_ARCHITECTURE",
        "HOMEDRIVE",
        "HOMEPATH",
        # Node / corepack runtime
        "NODE_OPTIONS",
        "NODE_ENV",
        "COREPACK_ENABLE_AUTO_PIN",
        "COREPACK_HOME",
        "PNPM_HOME",
        # Phase 5 browser audit (preview + Playwright)
        "PLAYWRIGHT_BASE_URL",
        "AIFB_PREVIEW_BASE_URL",
        "AIFB_AUDIT_ROUTES",
        "AIFB_BROWSER_REPORT_DIR",
        "AIFB_HEADED",
        "AIFB_KEEP_TRACES",
        "AIFB_RUN_ID",
        "PLAYWRIGHT_BROWSERS_PATH",
        "PLAYWRIGHT_HTML_REPORT",
        "PLAYWRIGHT_DOWNLOAD_HOST",
        "PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD",
    }
)

_SECRET_VALUE_PATTERNS = (
    re.compile(r"(?i)(sk-[a-z0-9]{10,})"),
    re.compile(r"(?i)(api[_-]?key\s*[:=]\s*)([^\s]+)"),
    re.compile(r"(?i)(bearer\s+)([a-z0-9._\-]+)"),
    re.compile(r"(?i)(openai_api_key\s*[:=]\s*)([^\s]+)"),
)


def _name_looks_secret(name: str) -> bool:
    upper = name.upper()
    return any(part in upper for part in _SECRET_NAME_PARTS)


def sanitize_environment(
    source: Mapping[str, str] | None = None,
    *,
    extra_allow: frozenset[str] | None = None,
) -> dict[str, str]:
    """Return a minimal environment safe for Node/pnpm child processes."""
    env = dict(source if source is not None else os.environ)
    allowed = set(_ALLOWED_EXACT)
    if extra_allow:
        allowed.update(extra_allow)
    cleaned: dict[str, str] = {}
    for key, value in env.items():
        if _name_looks_secret(key):
            continue
        if key.upper() not in {a.upper() for a in allowed} and key not in allowed:
            # Allow PATH-like expansions that are explicitly named above only.
            continue
        cleaned[key] = value
    # Ensure PATH exists even if somehow missing.
    if "PATH" not in cleaned and "Path" in env:
        cleaned["PATH"] = env["Path"]
    return cleaned


def redact_secrets(text: str) -> str:
    """Redact secret-looking substrings from log text."""
    out = text
    for pattern in _SECRET_VALUE_PATTERNS:
        if pattern.groups >= 2:
            out = pattern.sub(lambda m: f"{m.group(1)}***REDACTED***", out)
        else:
            out = pattern.sub("***REDACTED***", out)
    # Also redact obvious env assignments for secret-named keys in free text.
    out = re.sub(
        r"(?i)\b([A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL|AUTH)[A-Z0-9_]*)\s*[:=]\s*\S+",
        r"\1=***REDACTED***",
        out,
    )
    return out
