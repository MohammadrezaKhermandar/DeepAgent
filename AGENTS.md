# AGENTS.md — AI Frontend Builder

Agent roles for the Phase 4 / 4.1 Deep Agents Coordinator + frontend verification.

## Coordinator (root)

- **Name:** `coordinator`
- **Created with:** `deepagents.create_deep_agent`
- **Responsibility:** Workflow order, artifact validation, ProjectMemory, context summary, Phase 3 generation, Phase 4 verification orchestration (including dependency security).
- **Does not:** Overwrite protected scaffold files; does not register itself as a sub-agent; does not accept arbitrary shell commands (Phase 4 uses `SafeCommandRunner` only).

## Specialist sub-agents

| Name | Phase role | Output |
|------|------------|--------|
| `product-analysis` | Specs (P2) | `specs/requirements.json`, `specs/pages.json` |
| `design-system` | Specs (P2) | `specs/design-tokens.json` |
| `color-branding` | Specs (P2) | `specs/branding.json` |
| `ui-components` | Specs (P2) | `specs/components.json` |
| `animation` | Specs (P2) | `specs/motion.json` |
| `frontend-developer` | Readiness (P2) + product files (P3) + **repairs (P4)** | `reports/frontend-readiness.json` + agent-owned `generated-app/**` |
| `code-review` | Spec review (P2) + **source review (P4)** | `reports/review-report.json` / `reports/source-review-report.json` |

## Phase 3 hybrid generation

1. **Deterministic scaffolder** owns protected framework files (`package.json`, `layout.tsx`, `globals.css`, …).
2. **frontend-developer** writes product pages/sections through `GeneratedAppWriter` tools only.
3. **Static validator** checks routes, RTL, tokens, hashes — **without** Node/pnpm.
4. Protected dependency baseline (`TEMPLATE_VERSION=4.1.0`): `next@15.5.18`, `react@19.0.0`, `react-dom@19.0.0`, `eslint-config-next@15.5.18` (exact pins only).

## Phase 4 verification (+ 4.1 security)

1. **SafeCommandRunner** runs allowlisted `pnpm` commands only (`install` / `security_audit` / `lint` / `typecheck` / `build`) with `shell=False`.
2. **Dependency security policy** rejects Next.js below `15.5.18` on the 15.x line, wildcards, `latest`, canaries, and package/lock mismatches (no silent upgrades).
3. **FrontendBuildService** creates/regenerates `pnpm-lock.yaml` when the template/package baseline drifts, installs with `--ignore-scripts`, runs `pnpm audit --prod --audit-level high --json`, then lint → typecheck → build.
4. High/critical production audit findings block final approval; moderate/low are warnings.
5. **SourceReviewService** delegates read-only source review to `code-review`.
6. **RepairService** delegates agent-owned repairs to `frontend-developer` (max **2** iterations). `package.json` remains protected.
7. **FinalizationService** writes final reports and updates ProjectMemory / Todo / Context Summary (security report path refs only — never full audit payloads).

## Phase boundaries

- **Phase 1–2:** Contracts, workspace, real Deep Agent orchestration, mocked specs.
- **Phase 3:** Generate multi-page Persian RTL Next.js sources under `generated-app/`.
- **Phase 4:** install, lint, typecheck, production build, source review, bounded repair.
- **Phase 4.1 (current hardening):** Next.js security baseline `15.5.18`, deterministic dependency policy, controlled production audit, evidence invalidation on template bumps.
- **Phase 5+:** visual review (not implemented).

Skills under `skills/` remain discoverable; do not hardcode skill names into Coordinator logic.

## Tooling policy

- Project tools → `WorkspaceManager`
- Generation tools → `GeneratedAppWriter` (generated-app only)
- Verification commands → `SafeCommandRunner` allowlist only
- Repair tools → agent-owned paths only (protected files rejected)
- Never grant unrestricted shell tools
- Never log API keys or full prompts
