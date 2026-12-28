# Export note — sanitized public derivative

- Source snapshot: `SWNF-GENIE-L1L2-L3-FLEET-2026-12-28-01` (private workspace).
- Claim ceiling: `TEST_ENV_ONLY`; `host_authenticity_verified=false`; not PASS/CLOSED.
- Transformation: text/JSON/JSONL path placeholders such as `<HOME>`,
  `<AES_WORKSPACE>`, `<E12_WORKSPACE>`, `<PYTHON>`, `<SYSTEM_POWERSHELL>` and
  `<PROGRAM_FILES>`; key-based redaction of local runtime/session identifiers to
  `<REDACTED_LOCAL_RUNTIME_ID>`.
- Historical receipt/seal digests in copied evidence refer to the raw private
  source bytes. `PUBLIC-MANIFEST.json` records both `raw_sha256` (provenance) and
  `public_sha256` (this export) for derived files.
- Excluded: `node_modules`, runtime caches, databases, local agent profiles
  (`claude-config*`, `sessions`, `.key`/`.pem`), `_mocktest`, seal git worktrees,
  seal archives/logs, and duplicate review subject snapshots.
- Vendor pins retained as `package.json` / `package-lock.json`; binaries are not
  redistributed in this repository.
- No secrets, tokens, API keys, or credential file content are included. A full
  public secret/local-path scan is written to `PUBLIC-SECRET-SCAN.json`.
