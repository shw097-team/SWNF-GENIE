# Consumer Citation Format — TRACK1 / WO-CITATION-V1

Baseline: `baseline-v1.1` | pack digest `sha256:80472a081d961ea1f811ca2cc6c3e2aa1e59f8737e355a82b20b812dbc343a89`
Accepted citation digests: `v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5` or `sha256:80472a081d961ea1f811ca2cc6c3e2aa1e59f8737e355a82b20b812dbc343a89`.

Inline citation: `[C11-xxxxxxxxxxxx|locator|baseline-v1.1|v1:sha256:7394...full...]`

Work order / design header MUST include:
- `baseline_version=baseline-v1.1`
- `version_digest=...`
- `concept_id=C11-...` (or inline citations)
- `locator=<primary_item_id>:<primary_line>`
- `claim_ceiling=TEST_ENV_ONLY`

Forbidden as normative: direct source-mine paths, discussion drafts, loser terms / sealed aliases, out-of-baseline concepts, wrong digest, empty citation slots.
Source mine trace only via `PROVENANCE_CHANNEL + TRACE-ID`.
