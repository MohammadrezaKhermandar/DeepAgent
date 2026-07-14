# AGENTS.md — AI Frontend Builder

This document describes agent roles for the Phase 2 Deep Agents Coordinator.

## Coordinator (root)

- **Name:** `coordinator`
- **Created with:** `deepagents.create_deep_agent`
- **Responsibility:** Own workflow order, artifact validation, ProjectMemory, context summary, run summary.
- **Does not:** Generate Next.js source (Phase 3); does not register itself as a sub-agent.
- **Tools:** Project-scoped tools only (`read/write/validate_project_artifact`, todo/memory/context/events) + `task` for delegation.
- **Built-ins excluded:** `execute`, filesystem tools (`ls`/`read_file`/`write_file`/…), and `write_todos` via `HarnessProfile.excluded_tools`.

## Specialist sub-agents

Registered through `subagents=` on `create_deep_agent` (seven specialists; Coordinator excluded).

| Name | Input | Output artifact (Phase 2) |
|------|--------|-----------------|
| `product-analysis` | `input/brief.md` | `specs/requirements.json`, `specs/pages.json` |
| `design-system` | requirements + pages | `specs/design-tokens.json` |
| `color-branding` | brief + requirements | `specs/branding.json` |
| `ui-components` | specs + branding | `specs/components.json` |
| `animation` | pages + tokens + branding + components | `specs/motion.json` |
| `frontend-developer` | all specs | `reports/frontend-readiness.json` (no Next.js yet) |
| `code-review` | specs + readiness | `reports/review-report.json` (spec review only) |

## Phase boundaries

- **Phase 1:** Registry metadata + `FakeAgentRunner` (kept for lightweight unit fixtures).
- **Phase 2 (current):** Real `create_deep_agent`, specialist sub-agents, SQLite checkpoints, resume, scripted mock E2E.
- **Phase 3+:** Next.js generation, build, source review, repair.

Skills under `skills/` remain discoverable; do not hardcode skill names into Coordinator logic.

## Tooling policy

- Every project tool operates through `WorkspaceManager` with relative paths only.
- Never grant unrestricted shell tools to agents.
- Never log API keys or full hidden system prompts in CLI output.
