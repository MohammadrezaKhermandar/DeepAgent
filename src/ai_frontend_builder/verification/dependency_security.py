"""Deterministic dependency security policy for Phase 4.1."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ai_frontend_builder.contracts.models import DependencySecurityFinding
from ai_frontend_builder.errors import BuildPipelineError
from ai_frontend_builder.generation.dependencies import MIN_NEXT_VERSION, TEMPLATE_VERSION

NEXT_ADVISORY_REFERENCE = (
    "GHSA-26hh-7cqf-hhc6 (CVE-2026-45109); "
    "https://github.com/vercel/next.js/releases/tag/v15.5.18"
)

REMEDIATE_VIA_SCAFFOLDER = (
    "Regenerate package.json via the protected NextProjectScaffolder "
    "(TEMPLATE_VERSION bump). Do not let frontend-developer edit package.json."
)

_PRERELEASE_MARKERS = ("-canary", "-rc", "-beta", "-alpha", "-next", "-experimental")
_VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:[-+].*)?$")
_LOCK_NEXT_RE = re.compile(
    r"(?:^|\n)\s*(?:next@|'/next@|\"next@)([^:\s\"']+)",
    re.MULTILINE,
)
_LOCK_SNAPSHOT_RE = re.compile(
    r"(?:^|\n)(?: {2})?next(?:@[\w.+\-]+)?:\s*\n(?: {4})?version:\s*['\"]?([\w.+\-]+)",
    re.MULTILINE,
)


@dataclass
class DependencySecurityPolicyResult:
    passed: bool = True
    declared_next: str | None = None
    resolved_next: str | None = None
    template_version: str | None = None
    findings: list[DependencySecurityFinding] = field(default_factory=list)

    def fail(self, finding: DependencySecurityFinding) -> None:
        self.passed = False
        self.findings.append(finding)


def parse_semver_tuple(version: str) -> tuple[int, int, int] | None:
    match = _VERSION_RE.match(version.strip())
    if not match:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def is_prerelease(version: str) -> bool:
    lower = version.lower()
    return any(marker in lower for marker in _PRERELEASE_MARKERS) or (
        "+" not in version and "-" in version and not version.endswith("-")
    )


def version_below_minimum(version: str, minimum: str = MIN_NEXT_VERSION) -> bool:
    parsed = parse_semver_tuple(version)
    min_parsed = parse_semver_tuple(minimum)
    if parsed is None or min_parsed is None:
        return True
    return parsed < min_parsed


def extract_template_version(package_data: dict[str, Any]) -> str | None:
    aifb = package_data.get("aifb")
    if isinstance(aifb, dict):
        value = aifb.get("templateVersion")
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def extract_declared_next(package_data: dict[str, Any]) -> str | None:
    for section in ("dependencies", "devDependencies"):
        deps = package_data.get(section) or {}
        if isinstance(deps, dict) and "next" in deps:
            value = deps["next"]
            if isinstance(value, str):
                return value.strip()
    return None


def extract_resolved_next(lockfile_text: str) -> str | None:
    """Best-effort parse of next version from pnpm-lock.yaml without PyYAML."""
    # Prefer explicit version: fields under a next package snapshot.
    snapshots = _LOCK_SNAPSHOT_RE.findall(lockfile_text)
    if snapshots:
        # Prefer exact MIN / highest stable looking first occurrence of importers dep.
        for snap in snapshots:
            if not is_prerelease(snap):
                return snap
        return snapshots[0]

    matches = _LOCK_NEXT_RE.findall(lockfile_text)
    for match in matches:
        cleaned = match.strip().strip("'\"")
        if cleaned and cleaned[0].isdigit():
            return cleaned
    return None


def _finding(
    *,
    dependency: str,
    detected: str,
    minimum: str,
    severity: str,
    advisory: str,
    message: str,
) -> DependencySecurityFinding:
    return DependencySecurityFinding(
        dependency=dependency,
        detected_version=detected,
        minimum_accepted_version=minimum,
        severity=severity,
        advisory_reference=advisory,
        required_remediation=REMEDIATE_VIA_SCAFFOLDER,
        message=message,
    )


def evaluate_next_version_string(
    version: str,
    *,
    allow_prerelease: bool = False,
    minimum: str = MIN_NEXT_VERSION,
) -> DependencySecurityFinding | None:
    if version == "*" or "*" in version:
        return _finding(
            dependency="next",
            detected=version,
            minimum=minimum,
            severity="blocking",
            advisory=NEXT_ADVISORY_REFERENCE,
            message=f"Wildcard Next.js version rejected: {version!r}",
        )
    if version.lower() == "latest":
        return _finding(
            dependency="next",
            detected=version,
            minimum=minimum,
            severity="blocking",
            advisory=NEXT_ADVISORY_REFERENCE,
            message="Tag 'latest' is rejected; pin an exact Next.js version.",
        )
    if not allow_prerelease and is_prerelease(version):
        return _finding(
            dependency="next",
            detected=version,
            minimum=minimum,
            severity="blocking",
            advisory=NEXT_ADVISORY_REFERENCE,
            message=f"Prerelease/canary Next.js version rejected: {version!r}",
        )

    parsed = parse_semver_tuple(version)
    if parsed is None:
        return _finding(
            dependency="next",
            detected=version,
            minimum=minimum,
            severity="blocking",
            advisory=NEXT_ADVISORY_REFERENCE,
            message=f"Unparseable Next.js version rejected: {version!r}",
        )

    major, _minor, _patch = parsed
    if major == 15 and version_below_minimum(version, minimum):
        return _finding(
            dependency="next",
            detected=version,
            minimum=minimum,
            severity="blocking",
            advisory=NEXT_ADVISORY_REFERENCE,
            message=(
                f"next@{version} is below the Phase 4.1 baseline next@{minimum} "
                "(advisory range includes >=15.2.0 <15.5.18)."
            ),
        )
    if major < 15:
        return _finding(
            dependency="next",
            detected=version,
            minimum=minimum,
            severity="blocking",
            advisory=NEXT_ADVISORY_REFERENCE,
            message=f"next@{version} is below the supported Next.js 15 security baseline.",
        )
    if major >= 16:
        return _finding(
            dependency="next",
            detected=version,
            minimum=minimum,
            severity="blocking",
            advisory=NEXT_ADVISORY_REFERENCE,
            message=(
                f"next@{version} is Next.js 16+; Phase 4.1 hardening stays on the "
                f"15.x line with minimum {minimum}."
            ),
        )
    return None


def evaluate_dependency_security(
    package_data: dict[str, Any],
    *,
    lockfile_path: Path | None = None,
    lockfile_text: str | None = None,
    expected_template_version: str = TEMPLATE_VERSION,
    allow_prerelease: bool = False,
    minimum_next: str = MIN_NEXT_VERSION,
) -> DependencySecurityPolicyResult:
    """Evaluate package.json (+ optional lockfile) against the security baseline."""
    result = DependencySecurityPolicyResult()
    result.template_version = extract_template_version(package_data)
    result.declared_next = extract_declared_next(package_data)

    # Reject wildcards / latest / canary across all declared deps.
    for section in ("dependencies", "devDependencies"):
        deps = package_data.get(section) or {}
        if not isinstance(deps, dict):
            continue
        for name, version in deps.items():
            if not isinstance(version, str):
                result.fail(
                    _finding(
                        dependency=str(name),
                        detected=repr(version),
                        minimum=minimum_next if name == "next" else "",
                        severity="blocking",
                        advisory=NEXT_ADVISORY_REFERENCE if name == "next" else "n/a",
                        message=f"Non-string dependency version for {name}.",
                    )
                )
                continue
            if version == "*" or "*" in version:
                result.fail(
                    _finding(
                        dependency=str(name),
                        detected=version,
                        minimum=minimum_next if name == "next" else "",
                        severity="blocking",
                        advisory=NEXT_ADVISORY_REFERENCE if name == "next" else "n/a",
                        message=f"Wildcard version rejected: {section}.{name}={version!r}",
                    )
                )
            elif version.lower() == "latest":
                result.fail(
                    _finding(
                        dependency=str(name),
                        detected=version,
                        minimum=minimum_next if name == "next" else "",
                        severity="blocking",
                        advisory=NEXT_ADVISORY_REFERENCE if name == "next" else "n/a",
                        message=f"Tag 'latest' rejected: {section}.{name}",
                    )
                )
            elif name == "next":
                next_finding = evaluate_next_version_string(
                    version,
                    allow_prerelease=allow_prerelease,
                    minimum=minimum_next,
                )
                if next_finding is not None:
                    result.fail(next_finding)
            elif not allow_prerelease and is_prerelease(version):
                # Only hard-block prereleases for next in Phase 4.1; other packages warn via policy.
                pass

    if result.declared_next is None:
        result.fail(
            _finding(
                dependency="next",
                detected="(missing)",
                minimum=minimum_next,
                severity="blocking",
                advisory=NEXT_ADVISORY_REFERENCE,
                message="package.json must declare an exact next dependency.",
            )
        )

    text = lockfile_text
    if text is None and lockfile_path is not None and lockfile_path.is_file():
        text = lockfile_path.read_text(encoding="utf-8")
    if text is not None:
        result.resolved_next = extract_resolved_next(text)
        if result.declared_next and result.resolved_next:
            declared_clean = result.declared_next.lstrip("v")
            resolved_clean = result.resolved_next.lstrip("v")
            if declared_clean != resolved_clean:
                result.fail(
                    _finding(
                        dependency="next",
                        detected=f"declared={declared_clean} resolved={resolved_clean}",
                        minimum=minimum_next,
                        severity="blocking",
                        advisory=NEXT_ADVISORY_REFERENCE,
                        message=(
                            "package.json/next and pnpm-lock.yaml next versions mismatch. "
                            "Regenerate the lockfile via SafeCommandRunner INSTALL_LOCKFILE."
                        ),
                    )
                )
            else:
                resolved_finding = evaluate_next_version_string(
                    resolved_clean,
                    allow_prerelease=allow_prerelease,
                    minimum=minimum_next,
                )
                if resolved_finding is not None:
                    result.fail(resolved_finding)

    if (
        result.template_version is not None
        and result.template_version != expected_template_version
    ):
        result.fail(
            _finding(
                dependency="aifb.templateVersion",
                detected=result.template_version,
                minimum=expected_template_version,
                severity="blocking",
                advisory=NEXT_ADVISORY_REFERENCE,
                message=(
                    f"Template version {result.template_version!r} is stale; "
                    f"current TEMPLATE_VERSION is {expected_template_version!r}. "
                    "Regenerate the protected scaffold and invalidate prior BuildReport evidence."
                ),
            )
        )

    return result


def require_dependency_security(
    package_data: dict[str, Any],
    *,
    lockfile_path: Path | None = None,
    expected_template_version: str = TEMPLATE_VERSION,
) -> DependencySecurityPolicyResult:
    """Raise BuildPipelineError when the dependency security policy fails."""
    result = evaluate_dependency_security(
        package_data,
        lockfile_path=lockfile_path,
        expected_template_version=expected_template_version,
    )
    if not result.passed:
        details = "; ".join(f.message or f.detected_version for f in result.findings)
        raise BuildPipelineError(
            f"Dependency security policy failed: {details}"
        )
    return result


def parse_pnpm_audit_json(payload: str | dict[str, Any]) -> dict[str, int]:
    """Extract vulnerability severity counts from pnpm audit --json output."""
    data: dict[str, Any]
    if isinstance(payload, str):
        text = payload.strip()
        if not text:
            return {"critical": 0, "high": 0, "moderate": 0, "low": 0}
        # pnpm may emit multiple JSON objects; take the last complete object.
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            last_obj: dict[str, Any] | None = None
            decoder = json.JSONDecoder()
            idx = 0
            while idx < len(text):
                while idx < len(text) and text[idx].isspace():
                    idx += 1
                if idx >= len(text):
                    break
                try:
                    obj, end = decoder.raw_decode(text, idx)
                except json.JSONDecodeError:
                    break
                if isinstance(obj, dict):
                    last_obj = obj
                idx = end
            if last_obj is None:
                return {"critical": 0, "high": 0, "moderate": 0, "low": 0, "parse_error": 1}
            data = last_obj
    else:
        data = payload

    meta = data.get("metadata") if isinstance(data, dict) else None
    vulns = {}
    if isinstance(meta, dict):
        vulns = meta.get("vulnerabilities") or {}
    if not isinstance(vulns, dict):
        vulns = {}
    return {
        "critical": int(vulns.get("critical") or 0),
        "high": int(vulns.get("high") or 0),
        "moderate": int(vulns.get("moderate") or 0),
        "low": int(vulns.get("low") or 0),
    }


def extract_nonblocking_audit_findings(
    payload: str | dict[str, Any],
) -> list[DependencySecurityFinding]:
    """Map moderate/low pnpm advisories to warning findings (package + GHSA/CVE)."""
    data: dict[str, Any]
    if isinstance(payload, str):
        counts = parse_pnpm_audit_json(payload)
        if counts.get("parse_error"):
            return []
        try:
            data = json.loads(payload.strip())
        except json.JSONDecodeError:
            # Reuse count parser's multi-object logic by accepting empty.
            decoder = json.JSONDecoder()
            text = payload.strip()
            last_obj: dict[str, Any] | None = None
            idx = 0
            while idx < len(text):
                while idx < len(text) and text[idx].isspace():
                    idx += 1
                if idx >= len(text):
                    break
                try:
                    obj, end = decoder.raw_decode(text, idx)
                except json.JSONDecodeError:
                    break
                if isinstance(obj, dict):
                    last_obj = obj
                idx = end
            if last_obj is None:
                return []
            data = last_obj
    else:
        data = payload

    advisories = data.get("advisories") if isinstance(data, dict) else None
    if not isinstance(advisories, dict):
        return []

    findings: list[DependencySecurityFinding] = []
    for advisory in advisories.values():
        if not isinstance(advisory, dict):
            continue
        severity = str(advisory.get("severity") or "").lower()
        if severity not in {"moderate", "low"}:
            continue
        module = str(advisory.get("module_name") or "unknown")
        versions = ""
        findings_list = advisory.get("findings") or []
        if isinstance(findings_list, list) and findings_list:
            first = findings_list[0]
            if isinstance(first, dict):
                versions = str(first.get("version") or "")
                paths = first.get("paths") or []
                path_hint = paths[0] if isinstance(paths, list) and paths else ""
            else:
                path_hint = ""
        else:
            path_hint = ""
        ghsa = str(advisory.get("github_advisory_id") or "")
        cves = advisory.get("cves") or []
        cve = cves[0] if isinstance(cves, list) and cves else ""
        title = str(advisory.get("title") or "advisory")
        url = str(advisory.get("url") or ghsa)
        findings.append(
            DependencySecurityFinding(
                dependency=module,
                detected_version=versions or "unknown",
                minimum_accepted_version=str(
                    advisory.get("patched_versions") or "see advisory"
                ),
                severity="medium" if severity == "moderate" else "low",
                advisory_reference=ghsa or url or title,
                required_remediation=(
                    "Documented warning only. Prefer Next.js upstream resolution "
                    "for transitive deps; do not agent-patch package.json."
                ),
                message=(
                    f"{title} ({ghsa or 'advisory'}"
                    f"{f', {cve}' if cve else ''})"
                    f"{f' via {path_hint}' if path_hint else ''}."
                ),
            )
        )
    return findings
