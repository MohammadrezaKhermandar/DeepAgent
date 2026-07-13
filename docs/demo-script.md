# Demo Script (screen recording)

Target length: ~3–4 minutes. Phase 1 scope.

## Setup (off-camera)

```bash
uv sync --extra dev
```

## Scene 1 — Introduce the project (20s)

- Open `README.md`.
- State: Persian-first Deep Agent that builds RTL Next.js apps from a brief.
- Note: this recording shows Phase 1 scaffold + mock run.

## Scene 2 — Help and skills (30s)

```bash
uv run aifb --help
uv run aifb skills list
```

- Point out `accessibility` and `seo` appearing from discovery (not hardcoded).

## Scene 3 — Mock build (60s)

```bash
uv run aifb build --mock-model --project-name demo-fa --brief-file tests/fixtures/brief_fa.md
```

- Show Rich status panel (agent, phase, todo progress, output path).

## Scene 4 — Artifacts (60s)

- Open `workspace/demo-fa/plan/plan.json`.
- Open `workspace/demo-fa/specs/requirements.json` (Persian RTL fields).
- Open `workspace/demo-fa/memory/project-memory.json`.
- Open `workspace/demo-fa/memory/context-summary.md`.

## Scene 5 — Status + tests (40s)

```bash
uv run aifb status demo-fa
uv run pytest -q
```

## Closing (15s)

- Summarize Phase 1 done; Phase 2 will wire real Deep Agents Coordinator and sub-agents.
