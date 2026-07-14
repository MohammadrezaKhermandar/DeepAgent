# Agent Contracts

Structured artifacts are Pydantic v2 models with `extra="forbid"` and strict enums.

## Core models

| Model | Purpose |
|-------|---------|
| `ProjectRequest` | CLI/API input for a build |
| `ProjectMetadata` | Runtime project identity and phase |
| `TodoItem` / `TodoPlan` | Workflow checklist |
| `RequirementsSpec` | Product analysis output |
| `PageSpec` | Per-route specification |
| `DesignTokenSpec` | Design tokens / CSS variables |
| `BrandingSpec` | Brand voice and palette |
| `ComponentSpec` / `ComponentManifest` | Reusable UI inventory |
| `MotionSpec` | Animation definitions |
| `FrontendReadinessReport` | Phase 2 readiness |
| `GenerationPlan` / `RouteGenerationPlan` / `DependencySpec` | Phase 3 plan |
| `GeneratedAppManifest` / `GeneratedAppFile` / `GeneratedRoute` / `GeneratedComponent` | Phase 3 manifest |
| `StaticValidationFinding` / `StaticValidationReport` | Phase 3 static checks |
| `FrontendGenerationResult` | Phase 3 run result |
| `BuildCommandResult` / `BuildReport` / `BuildEnvironment` | Phase 4 command evidence |
| `SourceReviewFinding` / `SourceReviewReport` | Phase 4 source review (`review_kind=source_code`) |
| `RepairAction` / `RepairIteration` / `RepairReport` | Phase 4 repair loop |
| `FinalValidationReport` / `FinalReport` | Phase 4 finalization |
| `BrowserAuditReport` / `AccessibilityReport` / `SEOReport` / `VisualLayoutReport` / `RuntimeReport` / `ScreenshotManifest` | Phase 5 browser audit |
| `FinalQualityFinding` / `FinalQualityReviewReport` | Phase 5 read-only quality review |
| `FinalDeliveryReport` | Phase 5 delivery rollup |

## Phase 3 persistence paths

| Path | Contract |
|------|----------|
| `reports/generation-plan.json` | `GenerationPlan` |
| `reports/generated-app-manifest.json` | `GeneratedAppManifest` |
| `reports/static-validation.json` | `StaticValidationReport` |

## Phase 4 persistence paths

| Path | Contract |
|------|----------|
| `reports/build-report.json` | `BuildReport` |
| `reports/source-review-report.json` | `SourceReviewReport` |
| `reports/repair-report.json` | `RepairReport` |
| `reports/final-validation-report.json` | `FinalValidationReport` |
| `reports/build-logs/*.log` | sanitized command transcripts |

## Phase 5 persistence paths

| Path | Contract |
|------|----------|
| `reports/browser-audit-report.json` | `BrowserAuditReport` (rollup) |
| `reports/browser/screenshot-manifest.json` | `ScreenshotManifest` |
| `reports/browser/screenshots/**` | PNG screenshot matrix (route × viewport × theme) |
| `reports/browser/accessibility-report.json` | `AccessibilityReport` |
| `reports/browser/seo-report.json` | `SEOReport` |
| `reports/browser/visual-layout-report.json` | `VisualLayoutReport` |
| `reports/browser/runtime-report.json` | `RuntimeReport` |
| `reports/browser/gallery.html` | HTML screenshot gallery |
| `reports/browser/traces/**` | optional Playwright traces (`--keep-traces`) |
| `reports/final-quality-review.json` | `FinalQualityReviewReport` (`review_kind=final_quality`) |
| `reports/final-delivery-report.json` | `FinalDeliveryReport` |
| `reports/final-delivery-report.md` | human-readable delivery summary (same run) |

Phase 5 browser binaries, Playwright caches, and `reports/browser/` runtime output are workspace artifacts and must not be committed.

Agent-owned sources live under `generated-app/` and are tracked by manifest hashes (SHA-256).
`pnpm-lock.yaml` is owned by pnpm and hashed into the manifest after Phase 4.

## Phase 2 artifact → contract map

| Relative path | Contract |
|---------------|----------|
| `specs/requirements.json` | `RequirementsSpec` |
| `specs/pages.json` | `list[PageSpec]` |
| `specs/design-tokens.json` | `list[DesignTokenSpec]` |
| `specs/branding.json` | `BrandingSpec` |
| `specs/components.json` | `ComponentManifest` |
| `specs/motion.json` | `list[MotionSpec]` |
| `reports/frontend-readiness.json` | `FrontendReadinessReport` |
| `reports/review-report.json` | `ReviewReport` |

Specialists must persist validated artifacts via `write_project_artifact`; free-form chat alone is not accepted as stage completion.

## ProjectMemory (Phase 2 fields)

Stable orchestration state (not full transcripts):

- `project_id`, `thread_id`, `last_run_id`, `current_phase`
- `completed_agents`, `failed_agents`, `completed_artifacts`, `retry_counts`
- `stable_decisions`, `unresolved_questions`, artifact refs
- timestamps (`created_at`, `updated_at`)

Do **not** store API keys, full prompts, or full JSON artifact bodies in memory.

## RequirementsSpec required fields

`product_name`, `product_type`, `language`, `direction`, `target_users`, `goals`, `pages`, `functional_requirements`, `non_functional_requirements`, `assumptions`, `open_questions`.

## PageSpec required fields

`id`, `route`, `title_fa`, `purpose`, `sections`, `components`, `responsive_behavior`, `empty_state`, `loading_state`, `error_state`.

## ReviewFinding required fields

`id`, `severity` (`blocking` \| `high` \| `medium` \| `low`), `category`, `file`, `message`, `suggested_fix`, `resolved`.

Unknown severity values are rejected.

## Persistence

All JSON artifacts are written as UTF-8 with `ensure_ascii=False` via atomic replace.  
Writes are validated against the contract map **before** persistence.

## Failure policy

Missing or invalid mandatory artifacts must fail clearly. Downstream specialists must not run when required upstream artifacts are invalid.
