# SWNF-GENIE

> Public, sanitized reference export of the Owner-authorized
> `SWNF-GENIE-L1L2-L3-FLEET-2026-12-28-01` construction ticket.
>
> **Claim ceiling: `TEST_ENV_ONLY`** · `host_authenticity_verified=false` ·
> `owner_acceptance=ACCEPTED_BY_OWNER_2026-12-29` · Owner accepted closure on
> 2026-12-29 (TEST_ENV_ONLY; not formal qualification or production/public release).

## What this is

This repository is a reference package for the **thin** SWNF GENIE L1/L2 layer and
the L3 fleet basics: L3 fleet formation first (Seat 2 checker plus Seat 3 OpenCode
standby), then a **thin** L2 dispatcher/label layer, then a **thin** L1 single-entry
rule and a deletable coordination-ledger projection. It is **not** a runtime, daemon,
auto-room engine, memory truth, second ledger, or a complete GENIE fleet.

The main evidence is under `construction/SWNF-GENIE-L1L2-L3-FLEET-2026-12-28-01/`:
`GOAL.md`, `PLAN.md`, `TASKS.tsv`, `TASK-LIST.md`, `HANDOFF.md`, `CLOSEOUT.md`,
`evidence/T00`–`T11`, `seal/`, and residual records. Fleet artifacts are under
`fleet/l1l2-lite/` and `fleet/seat3-opencode/`.

## How to run (portable tests)

Use Python 3.12+ (standard library only) from the repository root:

```powershell
python -B -m unittest -v fleet/l1l2-lite/tests/test_l1l2.py
python -B -m unittest -v construction/SWNF-GENIE-L1L2-L3-FLEET-2026-12-28-01/tests/test_checker_common.py
python -B -m unittest -v construction/SWNF-GENIE-L1L2-L3-FLEET-2026-12-28-01/tests/test_residual_append_package.py
python -B -m unittest -v construction/SWNF-GENIE-L1L2-L3-FLEET-2026-12-28-01/tests/test_t00_readback_consistency.py
python -B -m unittest -v construction/SWNF-GENIE-L1L2-L3-FLEET-2026-12-28-01/tests/test_public_export_scanner.py
python -B -m unittest -v construction/SWNF-GENIE-L1L2-L3-FLEET-2026-12-28-01/tests/test_seal_manifest_binding.py
python -B -m unittest -v construction/SWNF-GENIE-L1L2-L3-FLEET-2026-12-28-01/tests/test_review_subject_zero_byte.py
```

`vendor/.../node_modules` is intentionally absent from this public export. Vendor
toolchains are pinned by `package.json` / `package-lock.json` and the recorded
lockfile hashes; the public clone does not run the OpenCode/Seat 3 effective-config
validator or OMP headless trial because those require separately installed vendor
binaries. For OMP/Seat 3, follow the pinned versions in the corresponding README
and receipts; **trial pass does not mean enabled**.

## Honest status / unenabled or unverified

- `formal_l2_use_enabled=false`: OMP was an isolated wiring trial only; it is not an
  enabled L2 scheduler.
- Seat 3 is **standby only** (`STANDBY_NO_DISPATCH`); its T6 takeover was a
  controlled fault-injection trial, not organic failover.
- The L1/L2 **bodies** (shared memory, auto rooming, presentation UI, authoritative
  ledger) are not built here. L2 only dispatches; completion remains with the AES
  ledger plus Seat 2.
- Checker judgments are `SAME_MODEL_BOUNDED` (fresh context and/or different
  harness, not a different model family).
- P1 was still `HOLD_PARTIAL_CONVERGENCE_DELIVERY` with unresolved external review
  and Gate A conditions at the last evidenced recheck. Global residual append is
  gated; this public export does not claim P1 or AES-body convergence.
- Owner accepted this ticket's TEST_ENV_ONLY closure on 2026-12-29
  (`control/OWNER-ACCEPTANCE-2026-12-29.json`); this repository and its
  constructors do not self-sign any formal qualification, production/public
  release, or additional acceptance.

## Sanitization and evidence integrity

This is a **sanitized derived export**, not a byte-identical copy of private local
evidence. Local absolute paths, user/profile/runtime identifiers, credentials,
`node_modules`, DB files, session state, and `seal/` worktrees are excluded.
See `EXPORT-NOTE.md`, `EXCLUDED-MANIFEST.json`, `PUBLIC-MANIFEST.json`,
`PUBLIC-MANIFEST.sha256`, and `PUBLIC-SECRET-SCAN.json`.

Historical SHA-256 values recorded inside receipts/seal files refer to the raw
private artifacts. For the files in this repository, use `PUBLIC-MANIFEST.json`
(`public_sha256`) as the authoritative public byte bindings. No credential or
API key is present; `{env:OPENCODE_API_KEY}` is an environment placeholder.

Repository: `https://github.com/shw097-team/SWNF-GENIE`
