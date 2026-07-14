# Demo Script — Phase 3

```bash
uv sync --extra dev
uv run aifb build --mock-model --project-name demo-fa --brief-file tests/fixtures/brief_fa.md
```

Show:

- `workspace/demo-fa/generated-app/src/app/layout.tsx` (`lang="fa"` / `dir="rtl"`)
- `src/app/page.tsx` and `src/app/about/page.tsx`
- `reports/generated-app-manifest.json`
- `reports/static-validation.json` (passed)
- emphasize: no `pnpm install` yet (Phase 4)

```bash
uv run aifb status demo-fa
uv run pytest -q
```
