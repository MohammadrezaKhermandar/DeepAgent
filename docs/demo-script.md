# Demo Script — Phase 4.1

## Prerequisites

```bash
uv sync --extra dev
node --version
pnpm --version   # or: corepack pnpm --version
```

## 1. Generate the Persian RTL application

```bash
uv run aifb build --mock-model --project-name demo-fa --brief-file tests/fixtures/brief_fa.md --skip-verification
```

Confirm `generated-app/package.json` declares `next` **15.5.18** and
`aifb.templateVersion` **4.1.0**.

## 2. Show generated routes

```bash
# layout RTL
type workspace\demo-fa\generated-app\src\app\layout.tsx
# routes
dir workspace\demo-fa\generated-app\src\app
```

Confirm `lang="fa"` / `dir="rtl"`, home + about pages, and
`reports/static-validation.json` passed.

## 3. Run real verification

```bash
uv run aifb verify demo-fa --mock-model
```

Order: lockfile → install → **security audit** → lint → typecheck → build → source review.

## 4. Show dependency security + build success

```bash
type workspace\demo-fa\reports\dependency-security-report.json
type workspace\demo-fa\reports\build-report.json
dir workspace\demo-fa\reports\build-logs
```

Confirm:

- declared/resolved Next.js `15.5.18`
- audit `critical_count` / `high_count` are `0`
- install, lint, typecheck, and build `succeeded: true`

## 5. Show SourceReviewReport

```bash
type workspace\demo-fa\reports\source-review-report.json
```

## 6. Final status

```bash
uv run aifb status demo-fa
```

Status must show install/audit/lint/typecheck/build, source review, repair iteration,
and report paths — **without** calling a model or spawning Node/pnpm/audit.

## Automated equivalent

```bash
uv run pytest -m frontend_integration -vv
uv run pytest -q
uv run ruff check .
```
