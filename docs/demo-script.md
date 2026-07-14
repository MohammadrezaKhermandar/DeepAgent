# Demo Script (screen recording)

Target length: ~4–5 minutes. Phase 2 scope (real Deep Agent graph, mock models, no Next.js).

## Setup (off-camera)

```bash
uv sync --extra dev
```

## Scene 1 — Introduce the project (20s)

- Open `README.md`.
- State: Persian-first Deep Agent that builds RTL Next.js specs (and later apps) from a brief.
- Note: this recording shows Phase 2 — real Coordinator + sub-agents with scripted models.

## Scene 2 — Help and skills (30s)

```bash
uv run aifb --help
uv run aifb skills list
```

## Scene 3 — Mock build on the real graph (70s)

```bash
uv run aifb build --mock-model --project-name demo-fa --brief-file tests/fixtures/brief_fa.md
```

- Show Rich status panel (phase, todo progress, abbreviated thread/run, output path).
- Emphasize: no `OPENAI_API_KEY` required; still a real compiled Deep Agent graph.

## Scene 4 — Artifacts (70s)

- Open `workspace/demo-fa/plan/plan.json`.
- Open `workspace/demo-fa/specs/requirements.json` (Persian RTL fields).
- Open `workspace/demo-fa/reports/frontend-readiness.json`.
- Open `workspace/demo-fa/memory/project-memory.json` (show `thread_id`).
- Open `workspace/demo-fa/memory/context-summary.md` (paths, not full JSON).
- Point at `memory/checkpoints.sqlite3`.

## Scene 5 — Status, resume, tests (50s)

```bash
uv run aifb status demo-fa
uv run aifb resume demo-fa --mock-model
uv run pytest -q
```

## Closing (15s)

- Phase 2 done: real delegation, checkpoints, resume.
- Phase 3 will generate the Next.js application from these specs.
