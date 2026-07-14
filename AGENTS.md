# AGENTS.md — AI Frontend Builder

Agent roles for the Phase 3 Deep Agents Coordinator + frontend generation.

## Coordinator (root)

- **Name:** `coordinator`
- **Created with:** `deepagents.create_deep_agent`
- **Responsibility:** Workflow order, artifact validation, ProjectMemory, context summary, Phase 3 generation orchestration.
- **Does not:** Overwrite protected scaffold files; does not run pnpm/Node; does not register itself as a sub-agent.

## Specialist sub-agents

| Name | Phase 3 role | Output |
|------|----------------|--------|
| `product-analysis` | Specs (if needed) | `specs/requirements.json`, `specs/pages.json` |
| `design-system` | Specs | `specs/design-tokens.json` |
| `color-branding` | Specs | `specs/branding.json` |
| `ui-components` | Specs | `specs/components.json` |
| `animation` | Specs | `specs/motion.json` |
| `frontend-developer` | Readiness (P2) + **Next.js product files (P3)** via generation tools | `reports/frontend-readiness.json` + `generated-app/**` (agent-owned) |
| `code-review` | Spec review (P2); source review is Phase 4 | `reports/review-report.json` |

## Phase 3 hybrid generation

1. **Deterministic scaffolder** owns protected framework files (`package.json`, `layout.tsx`, `globals.css`, …).
2. **frontend-developer** writes product pages/sections through `GeneratedAppWriter` tools only.
3. **Static validator** checks routes, RTL, tokens, hashes — **without** Node/pnpm.

## Phase boundaries

- **Phase 1–2:** Contracts, workspace, real Deep Agent orchestration, mocked specs.
- **Phase 3 (current):** Generate multi-page Persian RTL Next.js sources under `generated-app/`.
- **Phase 4+:** install, lint, typecheck, build, source repair.

Skills under `skills/` remain discoverable; do not hardcode skill names into Coordinator logic.

## Tooling policy

- Project tools → `WorkspaceManager`
- Generation tools → `GeneratedAppWriter` (generated-app only)
- Never grant unrestricted shell tools
- Never log API keys or full prompts
