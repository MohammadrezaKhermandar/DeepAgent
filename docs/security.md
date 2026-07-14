# Security

## Threat model (summary)

User briefs and generated repository files are **untrusted input**.

## Controls in Phase 1–2

- **Path confinement:** `WorkspaceManager` rejects `..`, absolute paths, and anything outside `workspace/<project-id>/`.
- **Project-scoped tools only:** Agents use `read/write/validate_project_artifact` etc.; absolute paths are rejected.
- **No unrestricted shell:** Deep Agents `execute` and raw filesystem tools are excluded via `HarnessProfile.excluded_tools`. Non-sandbox backends also refuse shell execution.
- **Atomic writes:** JSON/text written via temp file + `os.replace`.
- **Validate-before-write:** JSON artifacts must pass Pydantic contracts before persistence.
- **Secret redaction:** `EventLogger` redacts API keys, tokens, and prompt-like fields.
- **No key commit:** `.env` is gitignored; `.env.example` has empty key placeholders.
- **Checkpoints:** SQLite files stay under the project workspace; connections are opened/closed per run (no global DB singleton).

## Upcoming controls (Phase 4)

- `CommandRunner` allowlist: `pnpm install`, `pnpm lint`, `pnpm build`, `pnpm exec tsc --noEmit`, plus explicitly configured tests.
- Subprocess timeout, captured stdout/stderr, sanitized env, cwd restricted to `generated-app`.
- Repair loop hard-capped at 2 iterations.

## Operator guidance

- Never commit real `OPENAI_API_KEY` values.
- Prefer `--mock-model` for local demos and CI.
- Treat `workspace/` contents as disposable generated data.
- Do not run untrusted generated scripts outside the allowlisted CommandRunner (Phase 4).
