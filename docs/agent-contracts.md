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
| `FrontendReadinessReport` | Phase 2 frontend-developer readiness (no Next.js) |
| `GeneratedFile` | Generated path metadata (Phase 3+) |
| `BuildCheck` / `BuildReport` | Deterministic validation results (Phase 4) |
| `ReviewFinding` / `ReviewReport` | Spec review (Phase 2) / code review (Phase 4) |
| `ProjectMemory` / `ProjectSummary` | Stable memory and status |
| `FinalReport` | Terminal success/failure report |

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
