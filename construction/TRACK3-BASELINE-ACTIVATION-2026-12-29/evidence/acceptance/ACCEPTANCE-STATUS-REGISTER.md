# Acceptance status authority register — baseline-v1.1

- Current acceptance: **OWNER_ACCEPTED** (2026-12-29T08:47:57+08:00; receipt `evidence/post-acceptance/OWNER-ACCEPTANCE-RECEIPT.json`).
- Pack digest: `sha256:80472a081d961ea1f811ca2cc6c3e2aa1e59f8737e355a82b20b812dbc343a89`; manifest sha256 `dcc90b0d2624438b9245ff48e3c693f6bca6550d0d0e27a016f1ed9fc6eadf1a`.
- **Stale status warning**: baseline-v1.1 `PACK-DIGEST.json` / `BASELINE-MANIFEST.json` / `VERSION.json` still contain pre-acceptance pending strings; those bytes are frozen and **not modified**. Use this register + Owner acceptance receipt for current status lookup.
- Citation surface: 306 adopted concepts; 21 conflicts resolved; 172,411 PROVENANCE_ONLY forbidden as normative spec; WO-CITATION-V1 required (baseline_version + version_digest + concept_id + locator + claim_ceiling).
- Query entry: `python query_baseline_status.py status | concept <id-or-name> | conflict <id-or-topic>` in this directory.
- Authority does NOT extend to S3 global pass, Gen2, enforce, SUNF assembly, external publication, spend, credentials, or off-disk write.
