# Architecture

## Phase 3 hybrid generation

```text
Validated Phase 2 specs
  → GenerationPlan
  → NextProjectScaffolder (protected files)
  → create_deep_agent + task(frontend-developer)
  → GeneratedAppWriter tools
  → GeneratedAppManifest
  → StaticGeneratedAppValidator (no Node)
```

### Protected (deterministic)

`package.json`, `tsconfig.json`, `next.config.ts`, `postcss.config.mjs`, `eslint.config.mjs`,
`components.json`, `src/app/layout.tsx`, `src/app/globals.css`, `src/lib/utils.ts`,
`src/components/theme-provider.tsx`, `src/components/ui/direction.tsx`

### Agent-owned

Route pages, loading/error states, section components under `src/components/sections/`,
manifest registration via generation tools.

### Package compatibility set

Pinned in `generation/dependencies.py` (Next 15.2.x, React 19, Tailwind 4, next-themes,
Radix primitives, `@fontsource-variable/vazirmatn`). No `*` versions. No install hooks.

## Limitations

- Phase 3 writes source only.
- Phase 3 does **not** install dependencies or claim the app compiles.
- Build validation is Phase 4.

## Memory / events

Generation events: `generation_started`, `scaffold_created`, `frontend_generation_delegated`,
`generated_file_written`, `manifest_created`, `static_validation_*`, `generation_completed`.

Resume reuses `ProjectMemory.thread_id` and regenerates missing agent-owned files.
