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
| `GeneratedFile` | Generated path metadata |
| `BuildCheck` / `BuildReport` | Deterministic validation results |
| `ReviewFinding` / `ReviewReport` | Structured code review |
| `ProjectMemory` / `ProjectSummary` | Stable memory and status |
| `FinalReport` | Terminal success/failure report |

## RequirementsSpec required fields

`product_name`, `product_type`, `language`, `direction`, `target_users`, `goals`, `pages`, `functional_requirements`, `non_functional_requirements`, `assumptions`, `open_questions`.

## PageSpec required fields

`id`, `route`, `title_fa`, `purpose`, `sections`, `components`, `responsive_behavior`, `empty_state`, `loading_state`, `error_state`.

## ReviewFinding required fields

`id`, `severity` (`blocking` \| `high` \| `medium` \| `low`), `category`, `file`, `message`, `suggested_fix`, `resolved`.

Unknown severity values are rejected.

## Persistence

All JSON artifacts are written as UTF-8 with `ensure_ascii=False` via atomic replace.

## Failure policy

Missing or invalid mandatory artifacts must fail clearly. The workflow must not continue silently with corrupted specs.
