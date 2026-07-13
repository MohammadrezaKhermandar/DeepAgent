# AGENTS.md — AI Frontend Builder

This document describes agent roles for contributors and future Deep Agents wiring.

## Coordinator (root)

- **Name:** `coordinator`
- **Responsibility:** Own workflow order, artifact validation, repair budget (max 2), final report.
- **Does not:** Generate full page trees itself; delegates to specialists.

## Specialist sub-agents

| Name | Input | Output artifact |
|------|--------|-----------------|
| `product-analysis` | Brief + metadata | `specs/requirements.json`, `specs/pages.json` |
| `design-system` | Approved requirements | `specs/design-tokens.json` |
| `color-branding` | Requirements + tokens | `specs/branding.json` |
| `ui-components` | Specs + branding | `specs/components.json` |
| `animation` | Components + pages | `specs/motion.json` |
| `frontend-developer` | All approved specs | `generated-app/` |
| `code-review` | App + build report | `reports/review-report.json` |

## Phase boundaries

- **Phase 1 (current):** Registry metadata + `FakeAgentRunner` only. No `create_deep_agent` invoke.
- **Phase 2:** Wire `deepagents.create_deep_agent` with real `subagents=` specs from `agents/registry.py`.
- Skills under `skills/` are discoverable; do not hardcode skill names into Coordinator logic.

## Tooling policy

- Deterministic helpers are allowed for filesystem, JSON, validation, and builds.
- Never grant unrestricted shell tools to every sub-agent.
- Never log API keys or full hidden system prompts in CLI output.
