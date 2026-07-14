# Security

## Phase 3 controls

- **GeneratedAppWriter** confines writes to `workspace/<id>/generated-app/` only.
- Rejects absolute paths, `..`, `.git/`, `node_modules/`, `.next/`, binary/null content.
- Protected scaffold files cannot be overwritten by agent tools.
- No shell/execute tools exposed to agents (`HarnessProfile.excluded_tools`).
- Static validator rejects API-key-like patterns and secrets in generated source.
- Event logs never include full generated source content.

Phase 3 does not execute `pnpm`, `npm`, Node, or shell install/build commands.
