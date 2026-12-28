# C2 reference — Seat 2 manifest lookup (real file, not an excerpt)

Target file (read-only):

`<AES_WORKSPACE>\fleet\seat2-claude-code\MANIFEST.sha256`

Claim C2 is true iff the manifest contains **both** of these relative paths:

- `first-show-2026-12-28/FOUR-TESTS-RECEIPT.json`
- `countersigns/P0-R7-R2-COUNTERSIGN-2026-12-28.json`

Use Grep on the target file. Do not infer from the existence of the files on disk.
