# Security

## Threat model (summary)

User briefs and generated repository files are **untrusted input**.

## Controls in Phase 1

- **Path confinement:** `WorkspaceManager` rejects `..`, absolute paths, and anything outside `workspace/<project-id>/`.
- **Atomic writes:** JSON/text written via temp file + `os.replace`.
- **No shell:** helpers never use `shell=True`, `eval`, `exec`, or `os.system`.
- **Secret redaction:** `EventLogger` redacts API keys and similar fields.
- **No key commit:** `.env` is gitignored; `.env.example` has empty key placeholders.

## Upcoming controls (Phase 4)

- `CommandRunner` allowlist: `pnpm install`, `pnpm lint`, `pnpm build`, `pnpm exec tsc --noEmit`, plus explicitly configured tests.
- Subprocess timeout, captured stdout/stderr, sanitized env, cwd restricted to `generated-app`.
- Repair loop hard-capped at 2 iterations.
- Models never receive an unrestricted shell tool.

## Operator guidance

- Never commit real `OPENAI_API_KEY` values.
- Treat `workspace/` contents as disposable generated data.
- Do not run untrusted generated scripts outside the allowlisted CommandRunner.
