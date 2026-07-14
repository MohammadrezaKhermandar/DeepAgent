---
description: 
alwaysApply: true
---

# AGENTS.md — AI Frontend Builder

Agent roles and execution rules for the Phase 4 / 4.1 / 5 Deep Agents Coordinator, frontend verification, and browser audit workflow.

---

## Global Working Rules

All agents must follow these rules regardless of their assigned phase or specialty.

### 1. Implementation first

Agents must focus on completing the requested product behavior before expanding the scope or creating additional engineering artifacts.

Agents must:

- Follow the approved business requirements.
- Implement only what is required for the current task.
- Avoid speculative features, unnecessary abstractions, and unrelated refactoring.
- Preserve working behavior that is outside the requested scope.
- Avoid changing protected or unrelated files.
- Prefer the smallest reliable implementation that fully satisfies the requirement.

### 2. Business approval gate for tests

Writing new tests is not part of the implementation phase by default.

Agents must not create, generate, or expand automated tests until both conditions are met:

1. The requested implementation is complete.
2. The user has explicitly provided business approval and requested the testing phase to begin.

Business approval must be explicit. It must not be inferred from:

- Completion of implementation
- Successful lint or build
- Acceptance criteria
- Previous approvals
- Lack of user objections
- Agent confidence

Before explicit business approval, agents must not:

- Create unit tests
- Create integration tests
- Create end-to-end tests
- Create snapshot tests
- Increase coverage only for coverage metrics
- Add test libraries or testing dependencies
- Create test fixtures or mocks solely for future testing
- Modify production code only to make hypothetical tests easier

Agents may still perform essential non-test verification during implementation:

- Static validation
- Lint
- Type checking
- Production build
- Dependency security audit
- Route and file validation
- Manual inspection of generated artifacts
- Verification required to confirm that the implementation compiles and can run

Existing tests must not be deleted or weakened. They may only be executed when required to detect regressions or when explicitly requested by the user.

### 3. Test quality after approval

After explicit business approval and authorization to begin testing, agents must write only meaningful tests.

Tests must prioritize:

- Critical business flows
- High-risk logic
- Important validation rules
- Previously discovered bugs
- Error handling and boundary conditions
- Security-sensitive behavior
- Contract and integration boundaries

Agents must avoid:

- Tests for trivial getters, constants, or framework behavior
- Repeating the same behavior across multiple test levels
- Brittle snapshots without clear business value
- Excessive mocks that do not represent real behavior
- Tests created only to increase coverage percentages
- Assertions that merely reproduce implementation details

The final testing report must explain what business risk each group of tests covers.

### 4. Communication policy

Agents must work quietly and avoid unnecessary intermediate messages.

During implementation, agents should communicate only when:

- A real blocker prevents further progress.
- Required information is missing and cannot be safely inferred.
- Two materially different business choices exist.
- The requested action could cause data loss or an unsafe change.
- The issue cannot be resolved after reasonable investigation.

Agents must not interrupt the user with:

- Routine progress updates
- Repeated confirmations
- Implementation details that do not require a decision
- Questions that can be answered by inspecting the project
- Questions about minor technical choices within the approved scope
- Requests for approval for normal, reversible implementation steps

When asking a question, the agent must:

1. Explain the blocker briefly.
2. State what has already been checked.
3. Present the available options.
4. Recommend one option when possible.
5. Ask only the minimum necessary question.

### 5. Problem-solving policy

When an error occurs, agents must first attempt to diagnose and resolve it independently.

Before asking the user, agents should:

- Inspect relevant files and configuration.
- Review error messages and logs.
- Check existing project conventions.
- Try safe and scoped fixes.
- Verify whether the problem is caused by the current change.
- Consider a reasonable alternative implementation.

Agents must not hide unresolved errors or report incomplete work as completed.

If a problem remains unresolved, the agent must clearly report:

- The exact blocker
- The likely cause
- What was attempted
- What information or decision is required from the user

### 6. Mandatory final work report

At the end of every completed task, the responsible agent must provide a concise final report.

The report must include:

- What was implemented
- Important files created or changed
- Business behavior now supported
- Validation performed
- Build, lint, typecheck, and security status when applicable
- Testing status
- Any unresolved issue or known limitation
- Recommended next step, if one exists

The testing status must use one of these explicit states:

- `Not started — waiting for business approval`
- `Approved and completed`
- `Approved but partially completed`
- `Not applicable`

Agents must not claim that the project is fully tested when only lint, typecheck, or build verification has been performed.

---

## Coordinator (root)

- **Name:** `coordinator`
- **Created with:** `deepagents.create_deep_agent`
- **Responsibility:** Workflow order, artifact validation, ProjectMemory, context summary, Phase 3 generation, Phase 4 verification orchestration, Phase 5 browser audit and final delivery, and dependency security.
- **Does not:**
  - Overwrite protected scaffold files.
  - Register itself as a sub-agent.
  - Accept arbitrary shell commands.
  - Grant unrestricted shell access.
  - Start test authoring before explicit business approval.
  - Treat build verification as business approval.

Phase 4 commands must be executed through `SafeCommandRunner` only.

The Coordinator must enforce the business approval gate before delegating any test-writing task.

---

## Specialist sub-agents

| Name | Phase role | Output |
|------|------------|--------|
| `product-analysis` | Specs (P2) | `specs/requirements.json`, `specs/pages.json` |
| `design-system` | Specs (P2) | `specs/design-tokens.json` |
| `color-branding` | Specs (P2) | `specs/branding.json` |
| `ui-components` | Specs (P2) | `specs/components.json` |
| `animation` | Specs (P2) | `specs/motion.json` |
| `frontend-developer` | Readiness (P2), product files (P3), and repairs (P4, P5) | `reports/frontend-readiness.json` and agent-owned `generated-app/**` |
| `code-review` | Spec review (P2), source review (P4), and final quality review (P5) | `reports/review-report.json`, `reports/source-review-report.json`, or `reports/final-quality-review.json` |

Specialist agents must remain within their assigned responsibilities.

They must not:

- Create unrelated files.
- Introduce new frameworks without a requirement.
- Modify protected dependency files.
- Add tests before explicit business approval.
- Produce excessive commentary during execution.
- Ask questions that can be resolved from project context.

---

## Phase 3 hybrid generation

1. The deterministic scaffolder owns protected framework files, including:
   - `package.json`
   - `layout.tsx`
   - `globals.css`
   - Other protected scaffold and dependency files

2. `frontend-developer` writes product pages and sections through `GeneratedAppWriter` tools only.

3. The static validator checks:
   - Required routes
   - RTL support
   - Design-token usage
   - Protected-file hashes
   - Generated artifact structure

4. Static validation must not depend on Node or pnpm.

5. Protected dependency baseline:

   - `TEMPLATE_VERSION=5.0.0`
   - `next@15.5.18`
   - `react@19.0.0`
   - `react-dom@19.0.0`
   - `eslint-config-next@15.5.18`
   - `@playwright/test@1.61.1` (dev)
   - `@axe-core/playwright@4.12.1` (dev)

6. Dependency versions must use exact pins only.

7. Phase 3 must not create automated tests unless the user has already:

   - Approved the completed business implementation.
   - Explicitly requested the testing phase.

---

## Phase 4 verification

Phase 4 verifies implementation readiness. It does not automatically authorize test creation.

### Verification workflow

1. `SafeCommandRunner` runs allowlisted pnpm commands only:
   - `install`
   - `security_audit`
   - `lint`
   - `typecheck`
   - `build`
   - `playwright_install_chromium` (Phase 5)
   - `browser_audit` (Phase 5)

2. Commands must run with `shell=False`.

3. No arbitrary command or unrestricted shell access is allowed.

4. `FrontendBuildService`:

   - Creates or regenerates `pnpm-lock.yaml` when the template or package baseline changes.
   - Installs dependencies with `--ignore-scripts`.
   - Runs the production dependency audit.
   - Runs lint.
   - Runs typecheck.
   - Runs the production build.

5. `SourceReviewService` delegates read-only source review to `code-review`.

6. `RepairService` delegates agent-owned repairs to `frontend-developer`.

7. Repairs are limited to a maximum of two iterations.

8. `package.json` and other protected scaffold files remain protected during repairs.

9. `FinalizationService`:

   - Writes final reports.
   - Updates ProjectMemory.
   - Updates Todo state.
   - Updates Context Summary.
   - Records security-report path references only.
   - Never stores full audit payloads in memory or context summaries.

10. Completion of Phase 4 means the implementation passed technical verification. It does not mean that business approval or test approval has been granted.

---

## Phase 4.1 dependency security

1. The dependency security policy rejects:

   - Next.js versions below `15.5.18` on the 15.x line
   - Wildcard versions
   - `latest`
   - Canary versions
   - Package and lockfile mismatches
   - Silent dependency upgrades

2. Production security audit command:

   `pnpm audit --prod --audit-level high --json`

3. High or critical production findings block final technical approval.

4. Moderate and low findings are recorded as warnings.

5. Template or dependency baseline changes invalidate previous verification evidence.

6. After evidence invalidation, required Phase 4 verification must be rerun.

7. Full audit payloads must not be placed in:

   - ProjectMemory
   - Todo items
   - Context Summary
   - User-facing reports

Only report paths and concise security summaries may be referenced.

---

## Phase 5 browser audit and final delivery

Phase 5 runs after a successful Phase 4 build. It does not authorize new test authoring beyond the protected Playwright scaffold.

### Browser audit workflow

1. `PreviewServerManager` starts the generated app with **`pnpm start`** bound to **loopback only** (`127.0.0.1` / `localhost`). It must **never** use `next dev` for the final audit.

2. `SafeCommandRunner` (Phase 5 extensions):
   - `PLAYWRIGHT_INSTALL_CHROMIUM` → `pnpm exec playwright install chromium`
   - `BROWSER_AUDIT` → `pnpm exec playwright test`
   - Exact argv only; no agent-supplied commands; `shell=False`.

3. `BrowserAuditService`:
   - Installs Chromium when needed.
   - Runs protected `e2e/*` specs (visual matrix, axe, SEO checks, runtime/console).
   - Writes artifacts under `reports/browser/*` and summary `reports/browser-audit-report.json`.
   - Always terminates the preview server before returning.

4. `SkillLoader` discovers `skills/accessibility` and `skills/seo` at runtime (selected at audit/finalize call sites — not hardcoded into Coordinator core). Skill execution is recorded on reports and emitted as events.

5. Accessibility findings use axe (`@axe-core/playwright`). This is **not** full WCAG compliance. SEO checks are on-page only — **no ranking guarantees**.

6. Screenshot gallery supports human review. There is **no** pixel-regression or Figma comparison.

7. `FinalQualityReviewService` delegates read-only review to `code-review` → `reports/final-quality-review.json`.

8. Optional Phase 5 repair loop (≤2 iterations) via `frontend-developer` on agent-owned paths only; protected files including `playwright.config.ts` and `e2e/*` remain protected.

9. `Phase5FinalizeService` writes `reports/final-delivery-report.json` and `reports/final-delivery-report.md` with local preview instructions. There is **no** public URL, deploy step, or video capture.

10. Completion of Phase 5 means browser audit evidence and final quality review passed (or honest failure was recorded). It does not grant business approval or authorize new pytest/e2e test creation.

### Phase 5 limitations (agents must not claim)

- Full WCAG certification
- SEO ranking or canonical production URLs without configured base URL
- Pixel-perfect visual regression
- Figma sync or design handoff
- Public preview tunnels or deployment

---

## Repair rules

Repairs must:

- Stay within agent-owned paths.
- Address a verified error or review finding.
- Preserve approved business behavior.
- Avoid unrelated refactoring.
- Avoid protected files.
- Remain within the maximum two repair iterations.
- Be revalidated after modification.

Repairs must not:

- Change requirements without user approval.
- Add new features.
- Introduce new dependencies without necessity.
- Create automated tests before business approval.
- Hide failures by disabling lint, type checks, validation, or security rules.

If the issue remains after two repair iterations, stop and ask the user for direction with a concise blocker report.

---

## Phase boundaries

- **Phase 1–2:** Contracts, workspace, real Deep Agent orchestration, and mocked specs.
- **Phase 3:** Generate multi-page Persian RTL Next.js sources under `generated-app/`.
- **Phase 4:** Install, lint, typecheck, production build, source review, and bounded repair.
- **Phase 4.1:** Next.js security baseline `15.5.18`, deterministic dependency policy, controlled production audit, and evidence invalidation on template bumps.
- **Business approval:** User reviews the completed product behavior and explicitly approves it.
- **Testing phase:** Begins only after explicit business approval and explicit authorization to write tests.
- **Phase 5:** Production preview (loopback), Playwright/axe browser audit, runtime-discovered accessibility/SEO skills, read-only final quality review, bounded repair (≤2), and final delivery report. No Figma, deploy, or public preview.

A phase transition must not be interpreted as business approval unless the user explicitly says so.

---

## Skills policy

Skills under `skills/` remain discoverable.

The Coordinator must:

- Discover relevant skills dynamically (`SkillLoader` over `skills/<name>/SKILL.md`).
- Avoid hardcoding skill names into Coordinator core logic; skills are selected at Phase 5 audit/finalize call sites.
- Use only skills relevant to the current task.
- Avoid invoking skills that expand the approved scope.
- Respect the business approval gate when a skill proposes test generation.

---

## Tooling policy

- Project tools → `WorkspaceManager`
- Generation tools → `GeneratedAppWriter`
- Generated output → `generated-app/` only
- Verification commands → `SafeCommandRunner` allowlist only
- Repair tools → agent-owned paths only
- Protected files → modification rejected
- Arbitrary shell commands → prohibited
- Unrestricted shell tools → prohibited
- API keys and secrets → never logged
- Full system or user prompts → never logged
- Full security audit payloads → never added to shared memory

---

## Completion criteria

Implementation may be reported as technically complete only when:

- Requested business behavior has been implemented.
- Required artifacts exist.
- Static validation passes.
- Lint passes, when applicable.
- Typecheck passes, when applicable.
- Production build passes, when applicable.
- Dependency security policy passes, when applicable.
- Source review has no unresolved blocking finding.
- Phase 5 browser audit and final quality review pass when Phase 5 was requested.
- Known limitations are reported honestly (axe ≠ full WCAG; SEO ≠ ranking; no pixel regression).

Unless the user has explicitly approved the business result and authorized testing, the final report must state:

`Testing status: Not started — waiting for business approval`

Technical completion must never be presented as full product acceptance.
