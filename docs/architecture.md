# Architecture

## Phase 3 hybrid generation

```text
Validated Phase 2 specs
  → GenerationPlan (template_version=4.1.0)
  → NextProjectScaffolder (protected files, exact deps)
  → create_deep_agent + task(frontend-developer)
  → GeneratedAppWriter tools
  → GeneratedAppManifest
  → StaticGeneratedAppValidator (no Node)
```

### Protected (deterministic)

`package.json`, `tsconfig.json`, `next.config.ts`, `postcss.config.mjs`, `eslint.config.mjs`,
`components.json`, `src/app/layout.tsx`, `src/app/globals.css`, `src/lib/utils.ts`,
`src/components/theme-provider.tsx`, `src/components/ui/direction.tsx`

`pnpm-lock.yaml` is created only by pnpm in Phase 4 and is treated as protected thereafter.

Protected dependency compatibility set (exact pins, no `*` / `latest`):

- `next@15.5.18`, `react@19.0.0`, `react-dom@19.0.0`, `eslint-config-next@15.5.18`
- `TEMPLATE_VERSION=4.1.0` (raised from the prior 15.2.4 baseline for May 2026 advisories)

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
- `shell=False`, cwd = `generated-app/` only.
- On Windows, resolves via `node …/corepack.js pnpm` rather than `.cmd` shims.
- Sanitized environment (no KEY/TOKEN/SECRET/PASSWORD/CREDENTIAL/AUTH vars).
- Configurable timeouts; timed-out processes terminated.
- Full sanitized logs under `reports/build-logs/`; summaries size-limited in memory.

### Resume invalidation

Evidence uses file hashes + command success + template version, not Todo status alone:

- failed lint → resume at lint
- missing/failed security audit → resume at security_audit
- repair changed sources → lint/typecheck/build stale
- package.json / lockfile / `TEMPLATE_VERSION` change → lockfile + install stale
- dependency security policy failure invalidates prior successful BuildReport

## Limitations

- Phase 4 does not run browser preview, Playwright, Lighthouse, axe, Figma, or deploy.
- Phase 4.1 does not migrate to Next.js 16 or auto-update dependencies.
- Real build requires Node + pnpm (or `corepack pnpm` fallback).

## Memory / events

Phase 4 events include `verification_started`, `pnpm_detected`, `lockfile_created`,
`dependency_install_*`, `security_audit_*` / `build_stage_*`, `source_review_*`, `repair_*`,
`final_validation_completed`, `verification_completed` / `verification_failed`.

ProjectMemory stores artifact path refs (including `dependency_security_report`) only.
