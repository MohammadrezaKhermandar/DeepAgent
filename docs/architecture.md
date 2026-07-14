# Architecture

## Phase 3 hybrid generation

```text
Validated Phase 2 specs
  → GenerationPlan (template_version=5.0.0)
  → NextProjectScaffolder (protected files, exact deps)
  → create_deep_agent + task(frontend-developer)
  → GeneratedAppWriter tools
  → GeneratedAppManifest
  → StaticGeneratedAppValidator (no Node)
```

### Protected (deterministic)

`package.json`, `tsconfig.json`, `next.config.ts`, `postcss.config.mjs`, `eslint.config.mjs`,
`components.json`, `src/app/layout.tsx`, `src/app/globals.css`, `src/lib/utils.ts`,
`src/components/theme-provider.tsx`, `src/components/ui/direction.tsx`,
`playwright.config.ts`, `e2e/routes.ts`, `e2e/visual.spec.ts`, `e2e/accessibility.spec.ts`,
`e2e/seo.spec.ts`, `e2e/runtime.spec.ts`

`pnpm-lock.yaml` is created only by pnpm in Phase 4 and is treated as protected thereafter.

Protected dependency compatibility set (exact pins, no `*` / `latest`):

- `next@15.5.18`, `react@19.0.0`, `react-dom@19.0.0`, `eslint-config-next@15.5.18`
- `@playwright/test@1.61.1`, `@axe-core/playwright@4.12.1` (dev)
- `TEMPLATE_VERSION=5.0.0` (Phase 5 adds protected Playwright + axe browser audit scaffold)

### Agent-owned

Route pages, loading/error states, section components under `src/components/sections/`,
manifest registration via generation tools.

## Phase 4 verification (+ 4.1)

```text
Static validation + package.json policy + dependency security policy
  → SafeCommandRunner allowlist
      install --lockfile-only (create or regenerate on template/package drift)
      install --frozen-lockfile --ignore-scripts
      audit --prod --audit-level high --json
      lint → typecheck → build
  → BuildReport + DependencySecurityReport + reports/build-logs/*
  → create_deep_agent + task(code-review)  [read-only]
  → SourceReviewReport
  → optional repair loop (≤2) via task(frontend-developer)
  → re-validate + rebuild + re-review
  → FinalValidationReport
```

### SafeCommandRunner

- Closed enum `BuildCommandType` → exact argv arrays (no agent-supplied commands).
- Includes `SECURITY_AUDIT` mapped to
  `pnpm audit --prod --audit-level high --json`.
- Phase 5 adds `PLAYWRIGHT_INSTALL_CHROMIUM` and `BROWSER_AUDIT`.
- `shell=False`, cwd = `generated-app/` only.
- On Windows, resolves via `node …/corepack.js pnpm` rather than `.cmd` shims.
- Sanitized environment (no KEY/TOKEN/SECRET/PASSWORD/CREDENTIAL/AUTH vars).
- Phase 5 extends the child env allowlist with `PLAYWRIGHT_*` and `AIFB_*` audit variables only.
- Configurable timeouts; timed-out processes terminated.
- Full sanitized logs under `reports/build-logs/`; summaries size-limited in memory.

### Resume invalidation

Evidence uses file hashes + command success + template version, not Todo status alone:

- failed lint → resume at lint
- missing/failed security audit → resume at security_audit
- repair changed sources → lint/typecheck/build stale
- package.json / lockfile / `TEMPLATE_VERSION` change → lockfile + install stale
- dependency security policy failure invalidates prior successful BuildReport
- stale or failed browser audit → re-run Phase 5 audit on finalize

## Phase 5 browser audit and final delivery

```text
BUILD succeeded (Phase 4 evidence fresh)
  → PreviewServerManager (127.0.0.1 only, pnpm start — never next dev)
  → PLAYWRIGHT_INSTALL_CHROMIUM (if needed)
  → BROWSER_AUDIT (pnpm exec playwright test)
  → parse raw results → reports/browser/*
  → SkillLoader: accessibility + seo (runtime-discovered at audit/finalize call sites)
  → axe / SEO / layout / runtime gates
  → BrowserAuditReport + gallery.html
  → FinalQualityReview via task(code-review) [read-only]
  → optional Phase 5 repair (≤2) via task(frontend-developer)
  → re-audit if repairs changed agent-owned UI
  → FinalDeliveryReport (.json + .md)
```

### PreviewServerManager

- Spawns `pnpm start` with hostname restricted to `127.0.0.1` / `localhost`.
- Rejects non-local host bindings.
- Health-checks the production server before Playwright runs.
- Always terminated after audit (success or failure).
- **Does not** use `next dev` for the final audit pipeline.

### Skills (Phase 5)

- `SkillLoader` discovers `skills/<name>/SKILL.md` without hardcoding names in Coordinator core.
- `accessibility` and `seo` are loaded at browser audit / finalize call sites.
- Execution records attach to `AccessibilityReport`, `SEOReport`, and `BrowserAuditReport`.
- Skills inform review context; they do not replace deterministic axe/Playwright checks.

### Browser artifacts

Under `reports/browser/` (gitignored in workspaces):

- `screenshot-manifest.json`, `screenshots/**`
- `accessibility-report.json`, `seo-report.json`
- `visual-layout-report.json`, `runtime-report.json`
- `gallery.html`, optional `traces/`, `playwright-report/`, `test-results/`

Summary rollup: `reports/browser-audit-report.json`  
Quality: `reports/final-quality-review.json`  
Delivery: `reports/final-delivery-report.json`, `reports/final-delivery-report.md`

## Limitations

- Phase 5 does not claim full WCAG compliance (axe is automated-only).
- Phase 5 does not claim SEO ranking; canonical URLs deferred without production base URL.
- No pixel-regression baselines, Figma sync, public preview URLs, deploy, or video capture.
- Phase 4.1 does not migrate to Next.js 16 or auto-update dependencies.
- Real build and browser audit require Node + pnpm (or `corepack pnpm` fallback) and Chromium for non-fake runs.

## Memory / events

Phase 4 events include `verification_started`, `pnpm_detected`, `lockfile_created`,
`dependency_install_*`, `security_audit_*` / `build_stage_*`, `source_review_*`, `repair_*`,
`final_validation_completed`, `verification_completed` / `verification_failed`.

Phase 5 adds preview lifecycle, `playwright_install_*`, `browser_audit_*`, `skill_executed`,
`final_quality_review_*`, `phase5_repair_*`, `final_delivery_completed` / `final_delivery_failed`.

ProjectMemory stores artifact path refs (including `dependency_security_report`, `browser_audit_report`,
`final_quality_review`, `final_delivery_report`) only.
