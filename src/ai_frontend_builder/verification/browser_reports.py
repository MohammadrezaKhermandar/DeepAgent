"""Parse Playwright raw JSON into Phase 5 browser audit contract models."""

from __future__ import annotations

import html
import re
from collections import Counter
from pathlib import Path
from typing import Any

from ai_frontend_builder.contracts.enums import ThemeName, ViewportName
from ai_frontend_builder.contracts.models import (
    AccessibilityFinding,
    AccessibilityReport,
    LayoutFinding,
    RuntimeIssue,
    RuntimeReport,
    ScreenshotEntry,
    ScreenshotManifest,
    SEOFinding,
    SEOReport,
    SkillExecutionRecord,
    VisualLayoutReport,
    utc_now,
)

BROWSER_REPORTS_PREFIX = "reports/browser/"
DEFAULT_VIEWPORTS: tuple[str, ...] = (
    ViewportName.MOBILE.value,
    ViewportName.TABLET.value,
    ViewportName.DESKTOP.value,
)
DEFAULT_THEMES: tuple[str, ...] = (ThemeName.LIGHT.value, ThemeName.DARK.value)

_ROUTE_SLUG_RE = re.compile(r"[^a-z0-9]+")


def expected_screenshot_count(
    routes: list[str],
    *,
    viewports: tuple[str, ...] = DEFAULT_VIEWPORTS,
    themes: tuple[str, ...] = DEFAULT_THEMES,
) -> int:
    return len(routes) * len(viewports) * len(themes)


def route_slug(route: str) -> str:
    normalized = route.strip("/")
    if not normalized:
        return "home"
    slug = _ROUTE_SLUG_RE.sub("_", normalized.lower()).strip("_")
    return slug or "home"


def assert_browser_relative_path(relative_path: str) -> str:
    rel = relative_path.replace("\\", "/").lstrip("/")
    if rel.startswith(BROWSER_REPORTS_PREFIX):
        rel = rel[len(BROWSER_REPORTS_PREFIX) :]
    if ".." in Path(rel).parts or rel.startswith("/"):
        raise ValueError(f"Screenshot path escapes reports/browser/: {relative_path}")
    if not rel.startswith("screenshots/"):
        rel = f"screenshots/{rel}"
    if ".." in Path(rel).parts:
        raise ValueError(f"Screenshot path escapes reports/browser/: {relative_path}")
    return rel


def parse_screenshot_raw(
    raw: dict[str, Any],
    *,
    project_id: str,
    run_id: str,
    manifest_routes: list[str],
    viewports: tuple[str, ...] = DEFAULT_VIEWPORTS,
    themes: tuple[str, ...] = DEFAULT_THEMES,
) -> ScreenshotManifest:
    screenshots: list[ScreenshotEntry] = []
    for item in raw.get("screenshots") or []:
        if not isinstance(item, dict):
            continue
        rel = assert_browser_relative_path(str(item.get("relative_path") or ""))
        screenshots.append(
            ScreenshotEntry(
                route=str(item.get("route") or "/"),
                route_slug=str(item.get("route_slug") or route_slug(str(item.get("route") or "/"))),
                viewport=str(item.get("viewport") or ViewportName.DESKTOP.value),
                theme=str(item.get("theme") or ThemeName.LIGHT.value),
                relative_path=rel,
                width=int(item.get("width") or 0),
                height=int(item.get("height") or 0),
                byte_size=int(item.get("byte_size") or 0),
                run_id=str(item.get("run_id") or run_id),
            )
        )

    expected = expected_screenshot_count(
        manifest_routes, viewports=viewports, themes=themes
    )
    manifest = ScreenshotManifest(
        project_id=project_id,
        run_id=run_id,
        expected_count=expected,
        screenshots=screenshots,
        created_at=utc_now(),
    )
    manifest.recompute()
    return manifest


def parse_accessibility_raw(
    raw: dict[str, Any],
    *,
    project_id: str,
    run_id: str,
    skill: SkillExecutionRecord | None = None,
) -> AccessibilityReport:
    findings: list[AccessibilityFinding] = []
    for item in raw.get("violations") or raw.get("findings") or []:
        if not isinstance(item, dict):
            continue
        impact = str(item.get("impact") or "moderate")
        findings.append(
            AccessibilityFinding(
                rule_id=str(item.get("rule_id") or item.get("id") or "unknown"),
                impact=impact,
                description=str(item.get("description") or ""),
                help_url=str(item.get("help_url") or item.get("helpUrl") or ""),
                route=str(item.get("route") or "/"),
                theme=str(item.get("theme") or ThemeName.LIGHT.value),
                nodes=[str(node) for node in (item.get("nodes") or [])],
                failure_summary=str(
                    item.get("failure_summary") or item.get("failureSummary") or ""
                ),
                suggested_repair=str(item.get("suggested_repair") or ""),
                repair_ownership=str(item.get("repair_ownership") or "agent"),
            )
        )

    report = AccessibilityReport(
        project_id=project_id,
        run_id=run_id,
        skill=skill,
        findings=findings,
        routes_checked=[str(r) for r in (raw.get("routes_checked") or [])],
        themes_checked=[str(t) for t in (raw.get("themes_checked") or [])],
        created_at=utc_now(),
    )
    report.recompute()
    return report


def parse_seo_raw(
    raw: dict[str, Any],
    *,
    project_id: str,
    run_id: str,
    manifest_routes: list[str],
    skill: SkillExecutionRecord | None = None,
) -> SEOReport:
    pages = [p for p in (raw.get("pages") or []) if isinstance(p, dict)]
    production_base_url = raw.get("production_base_url")
    if isinstance(production_base_url, str) and not production_base_url.strip():
        production_base_url = None

    findings: list[SEOFinding] = []
    titles: list[tuple[str, str]] = []

    for page in pages:
        route = str(page.get("route") or "/")
        title = page.get("title")
        description = page.get("description")
        if title is None or (isinstance(title, str) and not title.strip()):
            findings.append(
                SEOFinding(
                    id=f"missing-title:{route}",
                    route=route,
                    check="document_title",
                    severity="blocking",
                    message="Page is missing a document title.",
                    blocking=True,
                    suggested_repair="Add a unique <title> in page metadata.",
                    repair_ownership="agent",
                )
            )
        else:
            titles.append((route, str(title)))

        if description is None or (
            isinstance(description, str) and not str(description).strip()
        ):
            findings.append(
                SEOFinding(
                    id=f"missing-description:{route}",
                    route=route,
                    check="meta_description",
                    severity="high",
                    message="Page is missing a meta description.",
                    blocking=True,
                    suggested_repair="Add a concise meta description in page metadata.",
                    repair_ownership="agent",
                )
            )

        broken_links = page.get("broken_internal_links") or []
        if isinstance(broken_links, list):
            for href in broken_links:
                findings.append(
                    SEOFinding(
                        id=f"broken-link:{route}:{href}",
                        route=route,
                        check="internal_link",
                        severity="blocking",
                        message=f"Broken internal link: {href}",
                        blocking=True,
                        suggested_repair="Fix or remove the broken internal link.",
                        repair_ownership="agent",
                    )
                )

    title_values = [title for _, title in titles]
    duplicates = {title for title, count in Counter(title_values).items() if count > 1}
    for route, title in titles:
        if title in duplicates:
            findings.append(
                SEOFinding(
                    id=f"duplicate-title:{route}",
                    route=route,
                    check="document_title",
                    severity="high",
                    message=f'Duplicate document title "{title}" across routes.',
                    blocking=False,
                    suggested_repair="Use a unique title per route.",
                    repair_ownership="agent",
                )
            )

    routes_checked = [str(r) for r in (raw.get("routes_checked") or manifest_routes)]
    audited_routes = {str(p.get("route") or "/") for p in pages}
    for route in manifest_routes:
        if route not in audited_routes:
            findings.append(
                SEOFinding(
                    id=f"missing-route-audit:{route}",
                    route=route,
                    check="route_coverage",
                    severity="blocking",
                    message="Route missing from SEO audit coverage.",
                    blocking=True,
                    suggested_repair="Include the route in the browser SEO audit matrix.",
                    repair_ownership="agent",
                )
            )

    canonical_status = "deferred" if not production_base_url else "checked"

    report = SEOReport(
        project_id=project_id,
        run_id=run_id,
        skill=skill,
        findings=findings,
        routes_checked=routes_checked,
        canonical_status=canonical_status,
        production_base_url=production_base_url,
        created_at=utc_now(),
    )
    report.recompute()
    return report


def parse_layout_raw(
    raw: dict[str, Any],
    *,
    project_id: str,
    run_id: str,
) -> VisualLayoutReport:
    findings: list[LayoutFinding] = []
    for item in raw.get("checks") or raw.get("findings") or []:
        if not isinstance(item, dict):
            continue
        route = str(item.get("route") or "/")
        viewport = str(item.get("viewport") or ViewportName.DESKTOP.value)
        theme = str(item.get("theme") or ThemeName.LIGHT.value)
        prefix = f"{route}:{viewport}:{theme}"

        if item.get("horizontal_overflow") is True:
            findings.append(
                LayoutFinding(
                    id=f"overflow:{prefix}",
                    route=route,
                    viewport=viewport,
                    theme=theme,
                    check="horizontal_overflow",
                    severity="blocking",
                    message="Horizontal overflow detected.",
                    blocking=True,
                    repairable=True,
                    suggested_repair="Remove horizontal overflow at this viewport.",
                )
            )

        lang = str(item.get("lang") or "")
        if lang and lang != "fa":
            findings.append(
                LayoutFinding(
                    id=f"lang:{prefix}",
                    route=route,
                    viewport=viewport,
                    theme=theme,
                    check="document_lang",
                    severity="blocking",
                    message=f'Expected lang="fa"; found lang="{lang}".',
                    blocking=True,
                    repairable=True,
                    suggested_repair='Set lang="fa" on the document element.',
                )
            )

        direction = str(item.get("dir") or "")
        if direction and direction != "rtl":
            findings.append(
                LayoutFinding(
                    id=f"dir:{prefix}",
                    route=route,
                    viewport=viewport,
                    theme=theme,
                    check="document_dir",
                    severity="blocking",
                    message=f'Expected dir="rtl"; found dir="{direction}".',
                    blocking=True,
                    repairable=True,
                    suggested_repair='Set dir="rtl" on the document element.',
                )
            )

        if item.get("has_h1") is False:
            findings.append(
                LayoutFinding(
                    id=f"missing-h1:{prefix}",
                    route=route,
                    viewport=viewport,
                    theme=theme,
                    check="heading_h1",
                    severity="blocking",
                    message="Page is missing an h1 element.",
                    blocking=True,
                    repairable=True,
                    suggested_repair="Add exactly one h1 per page.",
                )
            )

        if item.get("theme_toggle_ok") is False:
            findings.append(
                LayoutFinding(
                    id=f"theme-toggle:{prefix}",
                    route=route,
                    viewport=viewport,
                    theme=theme,
                    check="theme_toggle",
                    severity="blocking",
                    message="Theme toggle is missing or not functional.",
                    blocking=True,
                    repairable=True,
                    suggested_repair="Ensure the theme toggle switches light/dark modes.",
                )
            )

        if item.get("reduced_motion_ok") is False:
            findings.append(
                LayoutFinding(
                    id=f"reduced-motion:{prefix}",
                    route=route,
                    viewport=viewport,
                    theme=theme,
                    check="reduced_motion",
                    severity="blocking",
                    message="Reduced-motion preference was not honored.",
                    blocking=True,
                    repairable=True,
                    suggested_repair="Respect prefers-reduced-motion in animations.",
                )
            )

        for nested in item.get("findings") or []:
            if not isinstance(nested, dict):
                continue
            findings.append(
                LayoutFinding(
                    id=str(nested.get("id") or f"layout:{prefix}"),
                    route=route,
                    viewport=viewport,
                    theme=theme,
                    check=str(nested.get("check") or "layout"),
                    severity=str(nested.get("severity") or "blocking"),
                    message=str(nested.get("message") or ""),
                    blocking=bool(nested.get("blocking", True)),
                    repairable=bool(nested.get("repairable", True)),
                    suggested_repair=str(nested.get("suggested_repair") or ""),
                )
            )

    report = VisualLayoutReport(
        project_id=project_id,
        run_id=run_id,
        findings=findings,
        routes_checked=[str(r) for r in (raw.get("routes_checked") or [])],
        created_at=utc_now(),
    )
    report.recompute()
    return report


def parse_runtime_raw(
    raw: dict[str, Any],
    *,
    project_id: str,
    run_id: str,
) -> RuntimeReport:
    def _issues(key: str, kind: str) -> list[RuntimeIssue]:
        items: list[RuntimeIssue] = []
        for item in raw.get(key) or []:
            if not isinstance(item, dict):
                continue
            items.append(
                RuntimeIssue(
                    kind=kind,
                    route=str(item.get("route") or "/"),
                    theme=str(item.get("theme") or ""),
                    message=str(item.get("message") or ""),
                    url=str(item.get("url") or ""),
                    severity=str(item.get("severity") or "blocking"),
                )
            )
        return items

    report = RuntimeReport(
        project_id=project_id,
        run_id=run_id,
        console_errors=_issues("console_errors", "console_error"),
        page_errors=_issues("page_errors", "page_error"),
        failed_requests=_issues("failed_requests", "failed_request"),
        created_at=utc_now(),
    )
    report.recompute()
    return report


def normalize_screenshot_raw(data: Any, *, run_id: str = "latest") -> dict[str, Any]:
    if isinstance(data, list):
        routes = sorted(
            {str(item.get("route") or "/") for item in data if isinstance(item, dict)}
        )
        return {
            "screenshots": [item for item in data if isinstance(item, dict)],
            "routes": routes,
            "run_id": run_id,
        }
    return data if isinstance(data, dict) else {}


def normalize_accessibility_raw(data: Any) -> dict[str, Any]:
    if not isinstance(data, list):
        return data if isinstance(data, dict) else {}
    violations: list[dict[str, Any]] = []
    routes_checked: list[str] = []
    themes_checked: list[str] = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        route = str(entry.get("route") or "/")
        theme = str(entry.get("theme") or ThemeName.LIGHT.value)
        routes_checked.append(route)
        themes_checked.append(theme)
        for violation in entry.get("violations") or []:
            if not isinstance(violation, dict):
                continue
            nodes = violation.get("nodes") or []
            violations.append(
                {
                    "rule_id": violation.get("id") or violation.get("rule_id"),
                    "impact": violation.get("impact") or "moderate",
                    "description": violation.get("description") or "",
                    "help_url": violation.get("helpUrl") or violation.get("help_url") or "",
                    "route": route,
                    "theme": theme,
                    "nodes": [
                        str(node.get("html") if isinstance(node, dict) else node)
                        for node in nodes
                    ],
                    "failure_summary": (
                        (
                            nodes[0].get("failureSummary")
                            if nodes and isinstance(nodes[0], dict)
                            else ""
                        )
                        or violation.get("failure_summary")
                        or ""
                    ),
                }
            )
    return {
        "violations": violations,
        "routes_checked": sorted(set(routes_checked)),
        "themes_checked": sorted(set(themes_checked)),
    }


def normalize_seo_raw(data: Any) -> dict[str, Any]:
    if not isinstance(data, list):
        return data if isinstance(data, dict) else {}
    pages: list[dict[str, Any]] = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        internal_links = entry.get("internalLinks") or entry.get("internal_links") or []
        pages.append(
            {
                "route": entry.get("route"),
                "title": entry.get("title"),
                "description": entry.get("metaDescription") or entry.get("description"),
                "canonical": entry.get("canonical"),
                "internal_links": internal_links,
                "broken_internal_links": entry.get("broken_internal_links") or [],
                "sitemap_routes": entry.get("sitemap_routes") or [],
            }
        )
    routes_checked = sorted(
        {str(page.get("route") or "/") for page in pages if isinstance(page, dict)}
    )
    return {
        "pages": pages,
        "routes_checked": routes_checked,
        "production_base_url": None,
    }


def normalize_layout_raw(data: Any) -> dict[str, Any]:
    if not isinstance(data, list):
        return data if isinstance(data, dict) else {}
    checks: list[dict[str, Any]] = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        h1_count = entry.get("h1Count")
        if h1_count is None:
            h1_count = entry.get("h1_count")
        theme_toggle_ok = entry.get("theme_toggle_ok")
        if theme_toggle_ok is None:
            present = entry.get("themeTogglePresent")
            # Reachability is the blocking contract; switch verification is advisory.
            if present is not None:
                theme_toggle_ok = bool(present)
            else:
                works = entry.get("themeSwitchWorks")
                if works is not None:
                    theme_toggle_ok = bool(works)
        reduced_motion_ok = entry.get("reduced_motion_ok")
        if reduced_motion_ok is None and entry.get("reducedMotionLoaded") is not None:
            reduced_motion_ok = bool(entry.get("reducedMotionLoaded"))
        checks.append(
            {
                "route": entry.get("route"),
                "viewport": entry.get("viewport"),
                "theme": entry.get("theme"),
                "lang": entry.get("lang"),
                "dir": entry.get("dir"),
                "has_h1": entry.get("has_h1")
                if entry.get("has_h1") is not None
                else (int(h1_count or 0) > 0),
                "horizontal_overflow": entry.get("horizontal_overflow")
                if entry.get("horizontal_overflow") is not None
                else entry.get("horizontalOverflow"),
                "theme_toggle_ok": theme_toggle_ok,
                "reduced_motion_ok": reduced_motion_ok,
            }
        )
    routes_checked = sorted(
        {str(check.get("route") or "/") for check in checks if isinstance(check, dict)}
    )
    return {"checks": checks, "routes_checked": routes_checked}


def normalize_runtime_raw(data: Any) -> dict[str, Any]:
    if not isinstance(data, list):
        return data if isinstance(data, dict) else {}
    console_errors: list[dict[str, str]] = []
    page_errors: list[dict[str, str]] = []
    failed_requests: list[dict[str, str]] = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        route = str(entry.get("route") or "/")
        theme = str(entry.get("theme") or "")
        for item in entry.get("consoleErrors") or entry.get("console_errors") or []:
            if not isinstance(item, dict):
                continue
            console_errors.append(
                {
                    "route": route,
                    "theme": theme,
                    "message": str(item.get("message") or ""),
                    "severity": "blocking",
                }
            )
        for item in entry.get("pageErrors") or entry.get("page_errors") or []:
            if not isinstance(item, dict):
                continue
            page_errors.append(
                {
                    "route": route,
                    "theme": theme,
                    "message": str(item.get("message") or ""),
                    "severity": "blocking",
                }
            )
        for item in entry.get("failedRequests") or entry.get("failed_requests") or []:
            if not isinstance(item, dict):
                continue
            failed_requests.append(
                {
                    "route": route,
                    "theme": theme,
                    "message": str(
                        item.get("failureText")
                        or item.get("message")
                        or item.get("url")
                        or ""
                    ),
                    "url": str(item.get("url") or ""),
                    "severity": "blocking",
                }
            )
    return {
        "console_errors": console_errors,
        "page_errors": page_errors,
        "failed_requests": failed_requests,
    }


def build_gallery_html(manifest: ScreenshotManifest) -> str:
    rows: list[str] = []
    for shot in manifest.screenshots:
        src = html.escape(f"{BROWSER_REPORTS_PREFIX}{shot.relative_path}")
        caption = html.escape(f"{shot.route} · {shot.viewport} · {shot.theme}")
        rows.append(
            f"""<figure class="shot">
  <img src="{src}" alt="{caption}" loading="lazy" />
  <figcaption>{caption}</figcaption>
</figure>"""
        )
    body = "\n".join(rows) if rows else "<p>No screenshots captured.</p>"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Browser Screenshot Gallery</title>
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 1.5rem; }}
    .grid {{
      display: grid; gap: 1rem;
      grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
    }}
    figure {{ margin: 0; border: 1px solid #ddd; border-radius: 8px; overflow: hidden; }}
    img {{ width: 100%; display: block; background: #f5f5f5; }}
    figcaption {{ padding: 0.5rem 0.75rem; font-size: 0.875rem; }}
  </style>
</head>
<body>
  <h1>Browser Screenshot Gallery</h1>
  <p>Run <code>{html.escape(manifest.run_id)}</code>
     · {len(manifest.screenshots)} / {manifest.expected_count} captures</p>
  <div class="grid">
{body}
  </div>
</body>
</html>
"""
