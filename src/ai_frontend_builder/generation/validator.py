"""Deterministic static validation of generated-app (no Node/pnpm)."""

from __future__ import annotations

import re

from ai_frontend_builder.contracts.enums import ReviewSeverity
from ai_frontend_builder.contracts.models import (
    GeneratedAppManifest,
    GenerationPlan,
    StaticValidationFinding,
    StaticValidationReport,
)
from ai_frontend_builder.generation.writer import PROTECTED_FILES, GeneratedAppWriter

PHYSICAL_DIRECTION_RE = re.compile(
    r"\b(?:ml|mr|pl|pr|left|right|text-left|text-right|border-l|border-r|rounded-l|rounded-r)-"
)
PLACEHOLDER_RE = re.compile(r"\b(TODO|FIXME|TBD|placeholder|lorem ipsum)\b", re.I)
SECRET_RE = re.compile(r"(?i)(sk-[a-z0-9]{10,}|openai_api_key\s*=\s*['\"]?[a-z0-9])")
IMPORT_RE = re.compile(r"""from\s+['"]([^'"]+)['"]|import\s+['"]([^'"]+)['"]""")

CORE_TOKENS = (
    "--background",
    "--foreground",
    "--primary",
    "--card",
    "--muted",
    "--border",
    "--ring",
    "--radius",
)

DECLARED_PACKAGES = frozenset(
    {
        "next",
        "react",
        "react-dom",
        "next-themes",
        "class-variance-authority",
        "clsx",
        "tailwind-merge",
        "lucide-react",
        "@radix-ui/react-slot",
        "@radix-ui/react-separator",
        "@radix-ui/react-dropdown-menu",
        "@radix-ui/react-dialog",
        "@radix-ui/react-tooltip",
        "@fontsource-variable/vazirmatn",
    }
)


class StaticGeneratedAppValidator:
    def __init__(self, writer: GeneratedAppWriter) -> None:
        self.writer = writer

    def validate(
        self,
        *,
        project_id: str,
        plan: GenerationPlan,
        manifest: GeneratedAppManifest,
    ) -> StaticValidationReport:
        findings: list[StaticValidationFinding] = []
        files = set(self.writer.list_files())

        for protected in PROTECTED_FILES:
            if protected not in files:
                findings.append(
                    self._finding(
                        "missing-protected",
                        ReviewSeverity.BLOCKING,
                        "scaffold",
                        protected,
                        f"Missing protected file: {protected}",
                        "Re-run deterministic scaffolder.",
                    )
                )

        layout = self._safe_read("src/app/layout.tsx")
        if layout:
            if 'lang="fa"' not in layout and "lang='fa'" not in layout:
                findings.append(
                    self._finding(
                        "lang-fa",
                        ReviewSeverity.BLOCKING,
                        "rtl",
                        "src/app/layout.tsx",
                        "Root layout missing lang=\"fa\".",
                        "Set html lang=\"fa\".",
                    )
                )
            if 'dir="rtl"' not in layout and "dir='rtl'" not in layout:
                findings.append(
                    self._finding(
                        "dir-rtl",
                        ReviewSeverity.BLOCKING,
                        "rtl",
                        "src/app/layout.tsx",
                        "Root layout missing dir=\"rtl\".",
                        "Set html dir=\"rtl\".",
                    )
                )
            if "DirectionProvider" not in layout:
                findings.append(
                    self._finding(
                        "direction-provider",
                        ReviewSeverity.BLOCKING,
                        "rtl",
                        "src/app/layout.tsx",
                        "DirectionProvider is not configured.",
                        "Wrap body content with DirectionProvider.",
                    )
                )
            if "ThemeProvider" not in layout:
                findings.append(
                    self._finding(
                        "theme-provider",
                        ReviewSeverity.BLOCKING,
                        "theme",
                        "src/app/layout.tsx",
                        "ThemeProvider is not configured.",
                        "Wrap app with ThemeProvider from next-themes.",
                    )
                )

        if "src/components/theme-toggle.tsx" not in files:
            findings.append(
                self._finding(
                    "theme-toggle",
                    ReviewSeverity.BLOCKING,
                    "theme",
                    "src/components/theme-toggle.tsx",
                    "Theme toggle file is missing.",
                    "Add an accessible ThemeToggle component.",
                )
            )

        globals_css = self._safe_read("src/app/globals.css")
        if globals_css:
            for token in CORE_TOKENS:
                if token not in globals_css:
                    findings.append(
                        self._finding(
                            f"token-{token}",
                            ReviewSeverity.BLOCKING,
                            "tokens",
                            "src/app/globals.css",
                            f"Missing semantic token {token}.",
                            f"Define {token} in :root and .dark.",
                        )
                    )
            if ".dark" not in globals_css:
                findings.append(
                    self._finding(
                        "dark-tokens",
                        ReviewSeverity.BLOCKING,
                        "tokens",
                        "src/app/globals.css",
                        "Dark theme tokens (.dark) are missing.",
                        "Add .dark token overrides.",
                    )
                )

        pkg = self._safe_read("package.json")
        if pkg:
            if "preinstall" in pkg or "postinstall" in pkg:
                findings.append(
                    self._finding(
                        "install-hooks",
                        ReviewSeverity.BLOCKING,
                        "package",
                        "package.json",
                        "package.json must not contain install hooks.",
                        "Remove preinstall/postinstall scripts.",
                    )
                )
            if re.search(r'":\s*"\*"', pkg):
                findings.append(
                    self._finding(
                        "wildcard-deps",
                        ReviewSeverity.BLOCKING,
                        "package",
                        "package.json",
                        "Wildcard dependency versions are not allowed.",
                        "Pin exact compatible versions.",
                    )
                )
            for script in ("dev", "build", "start", "lint", "typecheck"):
                if f'"{script}"' not in pkg:
                    findings.append(
                        self._finding(
                            f"script-{script}",
                            ReviewSeverity.BLOCKING,
                            "package",
                            "package.json",
                            f"Missing required script: {script}",
                            f"Add scripts.{script}.",
                        )
                    )

        for route in plan.routes:
            if route.source_file not in files:
                findings.append(
                    self._finding(
                        f"route-{route.page_id}",
                        ReviewSeverity.BLOCKING,
                        "routes",
                        route.source_file,
                        f"Missing page for route {route.route}",
                        "Generate the App Router page file.",
                    )
                )
            else:
                content = self._safe_read(route.source_file) or ""
                if content.count("\n") > 250:
                    findings.append(
                        self._finding(
                            f"giant-{route.page_id}",
                            ReviewSeverity.HIGH,
                            "structure",
                            route.source_file,
                            "Page file is excessively large; prefer composition.",
                            "Split into reusable sections/components.",
                        )
                    )
                if route.loading_file and route.loading_file not in files:
                    findings.append(
                        self._finding(
                            f"loading-{route.page_id}",
                            ReviewSeverity.MEDIUM,
                            "states",
                            route.loading_file or "",
                            f"Missing loading state for {route.route}",
                            "Add loading.tsx beside the page.",
                        )
                    )

        manifest_paths = {f.relative_path: f for f in manifest.files}
        for path, entry in manifest_paths.items():
            if path not in files:
                findings.append(
                    self._finding(
                        f"manifest-missing-{path}",
                        ReviewSeverity.BLOCKING,
                        "manifest",
                        path,
                        "Manifest lists a file that does not exist.",
                        "Regenerate or remove stale manifest entry.",
                    )
                )
                continue
            actual = self.writer.sha256_of(path)
            if actual != entry.content_sha256:
                findings.append(
                    self._finding(
                        f"hash-mismatch-{path}",
                        ReviewSeverity.BLOCKING,
                        "manifest",
                        path,
                        "Manifest hash does not match file contents.",
                        "Re-register the file in the manifest.",
                    )
                )

        for path in files:
            if not path.endswith((".tsx", ".ts", ".css", ".md")):
                continue
            content = self._safe_read(path) or ""
            if not content.strip():
                findings.append(
                    self._finding(
                        f"empty-{path}",
                        ReviewSeverity.BLOCKING,
                        "content",
                        path,
                        "Generated file is empty.",
                        "Write meaningful content.",
                    )
                )
            if PLACEHOLDER_RE.search(content):
                findings.append(
                    self._finding(
                        f"placeholder-{path}",
                        ReviewSeverity.BLOCKING,
                        "content",
                        path,
                        "Placeholder / Lorem Ipsum content detected.",
                        "Replace with Persian product content.",
                    )
                )
            if SECRET_RE.search(content):
                findings.append(
                    self._finding(
                        f"secret-{path}",
                        ReviewSeverity.BLOCKING,
                        "security",
                        path,
                        "API-key-like secret content detected.",
                        "Remove secrets from generated source.",
                    )
                )
            if path.endswith((".tsx", ".css")) and PHYSICAL_DIRECTION_RE.search(content):
                findings.append(
                    self._finding(
                        f"physical-dir-{path}",
                        ReviewSeverity.HIGH,
                        "rtl",
                        path,
                        "Suspicious physical-direction Tailwind/CSS classes.",
                        "Prefer logical classes (ms/me/ps/pe/start/end).",
                    )
                )
            if path.endswith((".ts", ".tsx")):
                findings.extend(self._import_findings(path, content, files))

        nav = self._safe_read("src/lib/navigation.ts") or ""
        for route in plan.routes:
            quoted = f'"{route.route}"'
            if (
                route.route != "/"
                and route.route not in nav
                and quoted not in nav
                and f"'{route.route}'" not in nav
            ):
                findings.append(
                    self._finding(
                        f"nav-{route.page_id}",
                        ReviewSeverity.BLOCKING,
                        "navigation",
                        "src/lib/navigation.ts",
                        f"Navigation missing route {route.route}",
                        "Register the route in navigation.ts.",
                    )
                )

        report = StaticValidationReport(project_id=project_id, findings=findings)
        report.recompute_blocking()
        return report

    def _import_findings(
        self, path: str, content: str, files: set[str]
    ) -> list[StaticValidationFinding]:
        findings: list[StaticValidationFinding] = []
        for match in IMPORT_RE.finditer(content):
            spec = match.group(1) or match.group(2)
            if not spec:
                continue
            if spec.startswith("@/"):
                rel = "src/" + spec[2:]
                candidates = [rel, f"{rel}.ts", f"{rel}.tsx", f"{rel}/index.ts", f"{rel}/index.tsx"]
                if not any(c in files or c.replace("src/", "") in files for c in candidates):
                    # Also accept as directory imports that exist as files with extension strip
                    stem_hits = any(
                        f.startswith(rel) or f.startswith(rel + ".") for f in files
                    )
                    if not stem_hits:
                        findings.append(
                            self._finding(
                                f"import-{path}-{spec}",
                                ReviewSeverity.BLOCKING,
                                "imports",
                                path,
                                f"Missing local import target: {spec}",
                                "Create the referenced module or fix the import.",
                            )
                        )
            elif spec.startswith("."):
                continue
            else:
                root_pkg = spec if not spec.startswith("@") else "/".join(spec.split("/")[:2])
                bare = spec.split("/")[0]
                if (
                    root_pkg not in DECLARED_PACKAGES
                    and bare not in DECLARED_PACKAGES
                    and not spec.startswith("node:")
                    and spec not in {"path", "url", "fs"}
                ):
                    findings.append(
                        self._finding(
                            f"undeclared-{path}-{spec}",
                            ReviewSeverity.HIGH,
                            "imports",
                            path,
                            f"Undeclared external import: {spec}",
                            "Add dependency in scaffolder package.json set.",
                        )
                    )
        return findings

    def _safe_read(self, relative: str) -> str | None:
        try:
            return self.writer.read_text(relative)
        except Exception:  # noqa: BLE001
            return None

    @staticmethod
    def _finding(
        finding_id: str,
        severity: ReviewSeverity,
        category: str,
        relative_path: str,
        message: str,
        suggested_fix: str,
    ) -> StaticValidationFinding:
        return StaticValidationFinding(
            id=finding_id,
            severity=severity,
            category=category,
            relative_path=relative_path,
            message=message,
            suggested_fix=suggested_fix,
        )
