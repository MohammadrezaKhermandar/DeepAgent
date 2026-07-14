# Architecture

## Overview

AI Frontend Builder is a Persian-first Deep Agent system that turns a natural-language brief into structured frontend specifications (Phase 2) and later a multi-page RTL Next.js application (Phase 3+).

```text
Brief → Workspace → TodoPlan → Product Analysis → Design/Branding (parallel when safe)
  → UI/Motion → Frontend readiness → Spec review → Context/Memory update → Run summary
```

Phase 2 stops before Next.js generation, package install, build, and source-code review.

## Package layout

```text
src/ai_frontend_builder/
  cli/            Typer + Rich CLI (build / resume / status)
  config/         pydantic-settings
  contracts/      Pydantic v2 models + enums
  filesystem/     WorkspaceManager + atomic JSON
  memory/         TodoPlan + ProjectMemory + SQLite CheckpointRepository
  context/        Concise Markdown context summary
  skills/         Discoverable SKILL.md loader
  tools/          Project-scoped tools + EventLogger + artifact contracts
  agents/         Registry, subagent builders, ScriptedChatModel, FakeAgentRunner
  coordinator/    CoordinatorService + system prompt (create_deep_agent)
  errors.py       Typed orchestration exceptions
```

## Phase 2 runtime layers

1. **CoordinatorService** — create/resume project runs, build the real Deep Agent graph, persist metadata, return `RunResult`.
2. **Coordinator Deep Agent** — `create_deep_agent(...)` with specialist `subagents=`, project tools, SQLite checkpointer.
3. **Specialists** — seven Deep Agents sub-agents invoked via the official `task` tool (`subagent_type=`).
4. **Persistence** — ProjectMemory, context summary, `memory/checkpoints.sqlite3`, thread/run IDs, `logs/events.jsonl`.
5. **Mock orchestration** — `ScriptedChatModel` per agent; tests never call OpenAI; E2E uses the real compiled graph.

## Delegation

- Specialists are registered as Deep Agents `SubAgent` dicts (`name`, `description`, `system_prompt`, `tools`, `model`).
- The Coordinator is **not** listed in `subagents=`.
- `design-system` and `color-branding` may be delegated in one Coordinator turn with two `task` tool calls (official parallel pattern). Todo updates after validation stay sequential to avoid plan write races.

## Checkpoints and resume

- Checkpointer: LangGraph `SqliteSaver` from `langgraph-checkpoint-sqlite`.
- Location: `workspace/<project-id>/memory/checkpoints.sqlite3`.
- Lifecycle: `CheckpointRepository` opens/closes the DB connection per run (no global singleton).
- `ProjectMemory.thread_id` is stable; resume reuses it and refuses to invent a new unrelated thread.
- Resume skips stages whose outputs still validate against Pydantic contracts.

## Memory layers

1. **Execution state** — phase, todo status (`plan/plan.json`) + events
2. **Project memory** — thread/run IDs, completed/failed agents, decisions, artifact refs (`memory/project-memory.json`)
3. **Context summary** — short Markdown with path references (`memory/context-summary.md`) — never full JSON bodies
4. **Conversation checkpoints** — LangGraph SQLite (not copied into ProjectMemory)

## Skills

Skills live in `skills/<name>/SKILL.md` with YAML frontmatter.  
`SkillLoader` discovers them at runtime; invalid skills are skipped with warnings.

## Phase status

| Concern | Status |
|---------|--------|
| Contracts / workspace / CLI | Done (Phase 1) |
| FakeAgentRunner fixture | Kept (compat) |
| `create_deep_agent` Coordinator | Done (Phase 2) |
| Specialist sub-agents + mock E2E | Done (Phase 2) |
| SQLite checkpoints + resume | Done (Phase 2) |
| Next.js generation | Phase 3 |
| Build + source review + repair | Phase 4 |
| Visual/a11y/SEO polish | Phase 5 |

## Configuration

- Model id: `OPENAI_MODEL` or `--model` (never hardcoded in agent construction)
- Real runs require `OPENAI_API_KEY` at runtime only
- Mock runs: `aifb build --mock-model` (scripted models, no network)
- Workspace root: `WORKSPACE_ROOT` / `--output-dir`
- Skills dir: `AIFB_SKILLS_DIR` (default repo `skills/`)
