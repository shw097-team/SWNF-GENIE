# ACCEPTANCE MATRIX — CARD5-GUARDRAIL-BINDING-2026-12-29

- passed: 20/20
- digest: `sha256:83042ff5e7cbe9ee537fc5a9f1fd4d1ae58609372e8a3ecbc8b9c2f03c6e27f7`

| ID | Check | Status | Evidence |
|---|---|---|---|
| AC-01 | Goal/Plan/TASKS/TASK-LIST and native goal created | PASS | `GOAL.md;PLAN.md;TASKS.tsv;TASK-LIST.md;evidence/acceptance/AES-CONTROL-PLANE.json` |
| AC-02 | Owner 2026-12-29 17:38 criterion adopted verbatim and appended via single governance entry | PASS | `policy/CRITERION-REVISION-FINAL.json;ledger/shared-receipt-criterion-append.json` |
| AC-03 | 116 denominator/exclusions reconciled; label mismatch disclosed; 197 rows = 191 concrete + 6 class-only | PASS | `scope/CARD5-116-RECONCILIATION.json` |
| AC-04 | Subject frozen before reconciliation; pre/post Card28 digests mechanical; change-zero chain actual | PASS | `scope/SUBJECT-RECONCILIATION-PRE-POST-CARD28.json;evidence/subject/CHANGE-ZERO-CHAIN-RECEIPT.json` |
| AC-05 | Six-state executor with criteria-as-code, three-power separation and five-state decision events | PASS | `implementation/card5enforce/executor.py;implementation/card5enforce/state_machine.py` |
| AC-06 | TOCTOU invalidation, idempotent execution, three-stage reconciliation, built-in expiry and Card31 +/-72h interlock | PASS | `tests/test_card5_enforce.py;evidence/fault-injection/FAULT-INJECTION-MATRIX.json` |
| AC-07 | Core rows frozen pre-construction; core 8 all four evidence levels | PASS | `scope/CORE-ROW-FREEZE.json;scope/CARD5-GUARDRAIL-BINDING-29.json` |
| AC-08 | All 29 guardrail rows BOUND with EXISTS/LIVE_PATH_TESTED/SABOTAGE_TESTED/NATURAL_TRIGGERED | PASS | `scope/CARD5-GUARDRAIL-BINDING-29.tsv` |
| AC-09 | Fault-injection matrix 9/9 green: gate crash/timeout/bad-output/missing-fields/heartbeat/digest/expiry/oscillation/denom-error | PASS | `evidence/fault-injection/FAULT-INJECTION-MATRIX.json` |
| AC-10 | Fake-bad per-segment injection leaks=0 with real-path deny events and pre-registration | PASS | `evidence/binding/FALSE-BAD-INJECTION.json` |
| AC-11 | Synthetic 300 enable rehearsal passes in isolation, origin-marked non-real, live denominator remains 116 | PASS | `evidence/synthetic-300/SYNTHETIC-300-REHEARSAL.json` |
| AC-12 | Three watcher first-tick three-piece: scheduler registration + consecutive scheduled ticks + restart persistence | PASS | `evidence/watcher/FIRST-TICK-THREE-PIECE.json` |
| AC-13 | Watcher heartbeats include work evidence (checks/denominator/digest); kill-watcher, peer dead-man and overdue RCA drills pass | PASS | `evidence/watcher/WATCHER-DRILLS.json;monitoring/heartbeats/` |
| AC-14 | Shared automation single point disposed by distinct Card30 scheduled tasks; no reuse of f3bd077c | PASS | `monitoring/WATCHER-REGISTRY.json;monitoring/SCHEDULER-REGISTRATION.json` |
| AC-15 | Shared receipt account append concurrency-safe with hash-chain verification; prefix unchanged | PASS | `evidence/acceptance/SHARED-RECEIPT-CONCURRENCY-DRILL.json;ledger/SHARED-RECEIPT-APPEND-SUMMARY.json` |
| AC-16 | Second-seat fresh-context raw recompute blocking=0; SAME_MODEL_BOUNDED disclosed | PASS | `second-seat/SECOND-SEAT-REVIEW.json;second-seat/RAW-RECOMPUTE.json` |
| AC-17 | Unit tests green; no skip | PASS | `evidence/acceptance/UNIT-TEST-RESULT.json` |
| AC-18 | No forbidden effects: full enforce off, auto_enable=false, no SUNF/ACC-2/Gen2/public/money/card31 merge | PASS | `EXIT-GATE.json` |
| AC-19 | Seal/readback/restore script and post-handoff seal step prepared | PASS | `seal/* (post-handoff)` |
| AC-20 | Verification harness and HANDOFF/CLOSEOUT disclose remaining blockers and next phase | PASS | `HANDOFF.md;CLOSEOUT.md;harness/verify_ticket.py` |
