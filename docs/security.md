# Security

## Phase 3 controls

- **GeneratedAppWriter** confines writes to `workspace/<id>/generated-app/` only.
- Rejects absolute paths, `..`, `.git/`, `node_modules/`, `.next/`, binary/null content.
- Protected scaffold files cannot be overwritten by agent tools.
- No shell/execute tools exposed to agents (`HarnessProfile.excluded_tools`).
- Static validator rejects API-key-like patterns and secrets in generated source.
- Event logs never include full generated source content.

## Phase 4 / 4.1 controls

### SafeCommandRunner

- Agents never supply executable names or argv; only `BuildCommandType` enums.
- Allowlist includes `SECURITY_AUDIT` → exact argv
  `audit --prod --audit-level high --json` (no arbitrary audit flags).
- `subprocess.run(..., shell=False)` only — no `os.system`, `eval`, `cmd /c`, `powershell -Command`.
- cwd restricted to the active project's `generated-app/`.
- Absolute user-provided executables rejected; pnpm resolved via PATH / `corepack pnpm`.
- Child environment allowlist (PATH, TEMP, HOME/USERPROFILE, CI, NO_COLOR, …).
- Variables whose names contain KEY, TOKEN, SECRET, PASSWORD, CREDENTIAL, or AUTH are stripped.
- OpenAI credentials are never forwarded to Node/pnpm.
- stdout/stderr redacted before persistence; event metadata excludes full command output.
- Configurable timeout `AIFB_SECURITY_AUDIT_TIMEOUT_SECONDS` (default 180).

### Protected dependency baseline

- Why `next@15.2.4` was rejected: Next.js advisories covering `>=15.2.0 <15.5.18`
  (e.g. [GHSA-26hh-7cqf-hhc6](https://github.com/vercel/next.js/security/advisories/GHSA-26hh-7cqf-hhc6) /
  CVE-2026-45109 and related fixes shipped in [v15.5.18](https://github.com/vercel/next.js/releases/tag/v15.5.18)).
- Minimum accepted on the 15.x line: **`next@15.5.18`** (Phase 4.1 does **not** migrate to Next.js 16).
- Deterministic pins live in `generation/dependencies.py` (`TEMPLATE_VERSION=5.0.0`).
- `react` / `react-dom` remain exact `19.0.0` (compatible with official next@15.5.18 peers).
- `eslint-config-next` tracks Next at `15.5.18`.
- Agents never choose dependency versions; `frontend-developer` cannot modify `package.json`.

### Deterministic dependency security policy

Rejects at preflight (before lockfile/install):

- `next` below `15.5.18` within the 15.x line (covers `15.2.4` and `15.2.8`)
- wildcard versions (`*`)
- `latest` tags
- prerelease/canary versions (unless explicitly allowed; default denied)
- mismatches between declared `package.json` next and resolved `pnpm-lock.yaml` next

Findings include dependency, detected version, minimum accepted version, severity,
advisory reference, and required remediation (regenerate via protected scaffolder).

Verification **never** silently upgrades dependencies.

### Production audit

- Runs after install and before lint.
- High or critical production findings block approval.
- Moderate/low findings are recorded as warnings on `DependencySecurityReport`.
- Detailed sanitized output under `reports/build-logs/`; summary at
  `reports/dependency-security-report.json`.
- ProjectMemory stores **path refs only** — never the full audit payload.
- `pnpm audit` is not the only control; the minimum-version policy remains mandatory.

### Lockfile / package policy

- Forbidden lifecycle scripts (`preinstall`, `postinstall`, …).
- Wildcard dependency versions rejected.
- `pnpm-lock.yaml` may only be produced by pnpm (not agent writers).
- Installs use `--ignore-scripts` and `--frozen-lockfile` after lockfile exists.
- Template version / package.json drift invalidates prior lockfile + BuildReport evidence
  and forces lockfile regeneration.

### Repair ownership

- `frontend-developer` may only mutate agent-owned paths.
- Protected / lockfile paths raise `RepairOwnershipError`.
- Replacements require matching previous SHA-256 (stale hash rejected).
- Max two repair iterations; repeated unchanged findings stop the loop.

### Future advisory upgrades

1. Bump exact pins in `generation/dependencies.py`.
2. Increment `TEMPLATE_VERSION` and document why.
3. Regenerate apps via `NextProjectScaffolder` (not agent edits).
4. Let Phase 4 recreate `pnpm-lock.yaml` through allowlisted pnpm.
5. Re-run verification (policy + audit + lint/typecheck/build).
6. Re-run Phase 5 browser audit when template or agent-owned UI changes invalidate prior browser evidence.

## Phase 5 controls

### PreviewServerManager

- Production preview only: `pnpm start` after a successful `pnpm build`.
- Hostname restricted to `127.0.0.1` / `localhost`; non-local host bindings rejected.
- No public URLs, tunnels, or reverse-proxy exposure.
- Preview process always terminated after audit; logs sanitized and size-limited.
- **`next dev` is never used** for the final audit pipeline.

### SafeCommandRunner (Playwright extensions)

- `PLAYWRIGHT_INSTALL_CHROMIUM` → exact argv `exec playwright install chromium` (no extra packages or channels).
- `BROWSER_AUDIT` → exact argv `exec playwright test` (no arbitrary spec paths or flags from agents).
- `shell=False`; cwd = `generated-app/` only.
- Child environment allowlist extended for Phase 5 only:
  `PLAYWRIGHT_BASE_URL`, `AIFB_PREVIEW_BASE_URL`, `AIFB_AUDIT_ROUTES`, `AIFB_BROWSER_REPORT_DIR`,
  `AIFB_HEADED`, `AIFB_KEEP_TRACES`, `AIFB_RUN_ID`, `PLAYWRIGHT_BROWSERS_PATH`, `PLAYWRIGHT_HTML_REPORT`.
- Secret-bearing env vars still stripped; OpenAI credentials never forwarded to Node/pnpm/Playwright.

### Protected browser scaffold

- `playwright.config.ts` and `e2e/*` are protected (scaffolder-owned, exact pins).
- Agents cannot add dependencies or modify Playwright config via repair tools.
- `@playwright/test@1.61.1` and `@axe-core/playwright@4.12.1` are dev-only exact pins under `TEMPLATE_VERSION=5.0.0`.

### Artifacts and gitignore

- Browser outputs live under `workspace/*/reports/browser/` (screenshots, reports, gallery, traces).
- Playwright browser caches (`.playwright/`, `**/ms-playwright/`, `test-results/`, etc.) are gitignored.
- ProjectMemory and context summaries store **path refs only** — never full screenshot bytes or trace payloads.

### Claims agents must not make

- Full WCAG compliance (axe detects automatically testable issues only).
- SEO ranking guarantees or production canonical URLs without configured base URL.
- Pixel regression, Figma handoff, deploy, or public preview.
