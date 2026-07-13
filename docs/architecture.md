# Architecture

## Overview

AI Frontend Builder is a Persian-first Deep Agent system that turns a natural-language brief into a multi-page RTL Next.js application through a staged specialist workflow.

```text
Brief → Workspace → TodoPlan → Product Analysis → Design/Branding
  → UI/Motion → Frontend Developer → Validate → Code Review → Repair(≤2) → Final Report
```

## Package layout

```text
src/ai_frontend_builder/
  cli/            Typer + Rich CLI
  config/         pydantic-settings
  contracts/      Pydantic v2 models + enums
  filesystem/     WorkspaceManager + atomic JSON
  memory/         TodoPlan + ProjectMemory
  context/        Concise Markdown context summary
  skills/         Discoverable SKILL.md loader
  tools/          EventLogger (no unrestricted shell)
  agents/         Registry + FakeAgentRunner
  coordinator/    Phase 2 create_deep_agent home
```

## Memory layers

1. **Execution state** — phase, todo status, retries (in `plan/plan.json` + events)
2. **Project memory** — stable decisions and artifact refs (`memory/project-memory.json`)
3. **Context summary** — short Markdown for future agents (`memory/context-summary.md`)

Large outputs are stored as artifacts and referenced by path.

## Skills

Skills live in `skills/<name>/SKILL.md` with YAML frontmatter (`name`, `description`, `version`, `tags`).  
`SkillLoader` discovers them at runtime; invalid skills are skipped with warnings.

## Phase 1 vs later

| Concern | Phase 1 | Later |
|---------|---------|-------|
| Contracts / workspace / CLI | Done | — |
| FakeAgentRunner mock init | Done | — |
| `create_deep_agent` Coordinator | — | Phase 2 |
| Next.js generation | — | Phase 3 |
| Build + review + repair | — | Phase 4 |
| Visual/a11y/SEO polish | — | Phase 5 |

## Configuration

- Model id: `OPENAI_MODEL` or `--model` (never hardcoded in agent construction)
- Workspace root: `WORKSPACE_ROOT` / `--output-dir`
- Skills dir: `AIFB_SKILLS_DIR` (default repo `skills/`)
