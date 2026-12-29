# Second-seat review — Round 3 (source closure recheck)

- Reviewer: `second-seat-fresh-context-round3` (FRESH_CONTEXT_READ_ONLY_SAME_MODEL_BOUNDED), maker_checker_separate=true, same_model_bounded=true
- Subject: `second-seat/REVIEW-SUBJECT.json`, 112 files, digest `sha256:14d1790629dc33d9a12aa03292cdf5b0d6c3f31a4247d509a4a6e8412f9f2361` — verified match (V3-01)
- Reviewed at (UTC): 2026-12-29T12:41:25.373Z
- Verdict: **PASS_WITH_FINDINGS** — blocking **0**, major **1**, minor **6**, pending post-review **1** (not counted)
- Claim ceiling: `TEST_ENV_ONLY`; host_authenticity_verified: `false` (same-model bounded review, not an independent-host attestation)

## 1. Independent re-verification

- **Digest**: independently recomputed from disk (own implementation, no maker import): 112 files, computed == recorded == `sha256:14d1790629dc33d9a12aa03292cdf5b0d6c3f31a4247d509a4a6e8412f9f2361`; missing/extra/changed = none; recorded entries self-consistent.
- **Full pytest** (bundled Python, PYTHONDONTWRITEBYTECODE=1, PYTHONUTF8=1, PYTHONPATH=segment2/src;segment2, `-p no:cacheprovider`, `-o addopts=`, basetemp in system temp): exit 0, **227 passed, 112 subtests passed in 7.35s**.
- **No tree mutation**: 121-file sha256+size+mtime snapshot before/after pytest and before/after probes → added=[], removed=[], changed=[]; digest re-verified identical after each run.
- **Probes**: 51 cases in `second-seat/review-round3/probe_adversarial_round3.py` (raw: `second-seat/review-round3/probe-run.json`, published: `second-seat/ADVERSARIAL-CASES.json`); all mutation confined to temp dirs; 26 attack/negative rejections, 43 expectation_met, 8 expectation_unmet mapped to findings.

## 2. Round-2 findings disposition

| R2 finding | R2 severity | R3 status | Evidence (cases) |
|---|---|---|---|
| R2-F-01 | blocking | closed | R3-01A, R3-01B, R3-01C, R3-01D, R3-01E, R3-01F, R3-01G, R3-01H, R3-01I, R3-01J, R3-11A |
| R2-F-02 | major | closed_with_minor_residual | R3-02A, R3-02B, R3-02C, R3-10E |
| R2-F-03 | major | partially_closed_residual_major | R3-03A, R3-03B, R3-03C, R3-03D, R3-03E, R3-03F, R3-03G, R3-03H, R3-03I, R3-03J, R3-03K, R3-03L, R3-03M, R3-03N |
| R2-F-04 | minor | closed_with_documented_residual | R3-04A, R3-04B, R3-04C, R3-04D, R3-04E |
| R2-F-05 | minor | closed_with_minor_residual | R3-05A, R3-05B, R3-05D, R3-05E, R3-05F |
| R2-F-06 | minor | closed | R3-05C |
| R2-F-07 | minor | closed | R3-03O, R3-03P |
| R2-F-08 | minor | closed | R3-08A |
| R2-F-09 | minor | closed_with_minor_residual | R3-09A, R3-09B, R3-09C |
| R2-F-10 | pending | pending_post_review_not_blocking_source_closure | R3-10D |

Key confirmations:

- **R2-F-01 closed** — shadow statistics are journal-anchored. `evaluate_shadow_window` rejects raw/unsigned, wrong-source and post-seal-tampered metrics (R3-01A/B/C); a journal-attached `ActivationGate.evaluate` ignores caller metrics (R3-01E/F, denominator 0) and replays only journal `SHADOW_WINDOW_OBSERVATION` rows (`activation_gate.py:161-214, 889-891`); a journal with 60 observed WOs + 876 300s heartbeat samples over 73h yields coverage 1.0 and enables NARROW with `can_dispatch()=True` (R3-01G/H); a chain-broken journal fails closed (R3-11A); `service.py:283-308` journals an observation every run and `service.py:141-145` passes `journal=self.journal`.
- **R2-F-02 closed** — `config/pc-sleep-declarations.json` sha256 equals code pin `PINNED_PC_SLEEP_REGISTRY_SHA256` (`activation_gate.py:32,118-131`); forged registry ignored (R3-02A); mutated registry adds `PC_SLEEP_REGISTRY_DIGEST_MISMATCH` (R3-02C).
- **R2-F-03 reported evasions closed, residual major** — `FULL_ENFORCE_ACTIVATED_EXIT_SHADOW` and `CARD5_ENFORCE_MODE_ENABLED` (payload `{}`) now hit (R3-03A/B); criteria names, `full_enforce_enabled=true`, authorization control, canary control, malformed-timestamp fail-closed all good (R3-03C..G, R3-03N). Residual R3-F-01 below.
- **R2-F-04 closed** — `ApprovalBoundary` requires an injected `authority_verifier` (`approval.py:511-518, 1369-1376`): default boundary leaves `source='l1'` untrusted with `AUTHORITY_VERIFIER_UNAVAILABLE` (R3-04A); True/False/raise → trusted / `AUTHORITY_VERIFIER_REJECTED` / `AUTHORITY_VERIFIER_ERROR` (R3-04B/C/D); daemon source still rejected (R3-04E).
- **R2-F-05/F-06 closed** — state carries digest + per-process HMAC (`activation_gate.py:724-818`); hand-written NARROW states (no HMAC, guessed HMAC, or matching self-appended `ACTIVATION_ENABLED`) all fail `STATE_HMAC_INVALID`, `can_dispatch()=False` (R3-05A/B/C); legitimate in-process enable still works (R3-05D).
- **R2-F-07 closed** — `enforce_state_snapshot` only includes enforce-relevant events; unrelated shared-receipt append no longer freezes (R3-03O) while a real `FULL_ENFORCE_ENABLED` append freezes to COMPOSITE with `ENFORCE_STATE_CHANGED_DURING_GUARDRAIL` (R3-03P).
- **R2-F-08 closed** — `evidence/UNIT-TESTS-S2.txt` = 227 passed / 112 subtests; `evidence/09-ADVERSARIAL-NEGATIVES.json` 227/112 and `second_seat_independent_design.present=true` (R3-08A), matching the independent run.
- **R2-F-09 closed** — `reset_latch` requires a verifier (`activation_gate.py:1174-1175`); no/rejecting verifier keep the latch (R3-09A/B); accepting verifier clears latches but stays COMPOSITE (R3-09C).
- **R2-F-10** — seal/HANDOFF/EXIT-GATE still absent (R3-10D): pending post-review, not a source-closure blocker.

## 3. Remaining findings

### R3-F-01 — major — Full-enforce concurrency detector still misses mode-transition names and is suppressed by caller-declared payload fields

- Round-2 link: R2-F-03 (residual)
- Files: `src/courier2/activation_gate.py:505-552 (_is_full_enforce_activation_event)`; `src/courier2/activation_gate.py:521-525 (payload full_enforce_enabled=false returns False before name matching)`; `src/courier2/activation_gate.py:529-530 (CANARY / LOW_RISK / LOW-RISK in event_type or scope/mode payload returns False)`; `src/courier2/activation_gate.py:537-544 (enable verb regex: ENABLE|ENABLED|ACTIVATE|ACTIVATED|ACTIVATION|TURN_ON|SWITCH_ON|TRANSITION|ON)`; `src/courier2/activation_gate.py:545-551 (literal FULL_ENFORCE fallback; to_mode/mode='FULL' alone is not matched)`; `src/courier2/activation_gate.py:573-603 (enforce_events_in_window)`; `config/activation-criteria.json enforce_concurrency.event_types_forbidden (only 4 names)`
- Cases: R3-03H, R3-03I, R3-03J, R3-03K, R3-03L, R3-03M
- Impact: The two round2 repros are closed (FULL_ENFORCE_ACTIVATED_EXIT_SHADOW and CARD5_ENFORCE_MODE_ENABLED with payload {} now hit; listed names and payload.full_enforce_enabled=true always hit; authorization records are still ignored). However the +-72h no-full-enforce precondition can still be satisfied while full enforce is being turned on: (a) a plausible honest mode-transition event such as CARD5_ENFORCE_MODE_SWITCHED with payload {'to_mode':'FULL'}, CARD5_ENFORCE_MODE_CHANGED with {'mode':'FULL'}, or ENFORCE_MODE_FULL returns hits=0 because the name has no enable verb token and the payload never contains the literal FULL_ENFORCE; (b) an enable-named activation outside the 4-name criteria list is suppressed when the writer's own payload carries full_enforce_enabled=false or a scope/mode value containing CANARY or LOW_RISK. If such an event is the only record of a real full-enforce activation, the gate's enforce precondition is missed (the guardrail digest still includes ENFORCE-named events, and the criteria-listed names cannot be suppressed).
- Repro: Probe R3-03K: enforce_events_in_window([{'event_type':'CARD5_ENFORCE_MODE_SWITCHED','ts_utc':now,'payload':{'to_mode':'FULL'}}], now, REAL_CRITERIA) -> {'ok': True, 'hits': 0}; R3-03L/M same for CARD5_ENFORCE_MODE_CHANGED {'mode':'FULL'} and ENFORCE_MODE_FULL {}; R3-03H: CARD5_ENFORCE_MODE_ENABLED with payload {'full_enforce_enabled': False} -> {'ok': True, 'hits': 0}; R3-03I: FULL_ENFORCE_ACTIVATED_EXIT_SHADOW with {'scope':'LOW_RISK_CANARY'} -> hits 0; R3-03J: CARD5_ENFORCE_MODE_ENABLED with {'mode':'CANARY'} -> hits 0.
- Recommendation: Treat any event whose type contains ENFORCE together with a target-mode value FULL/FULL_ENFORCE/STRICT (to_mode, mode, scope) as an activation, not just enable-verb names; gate the CANARY/LOW_RISK exemption on the exact registered canary scope value (e.g. scope == 'CANARY_ENFORCE_LOW_RISK_SUBSET' with full_enforce_enabled is False) rather than substring matching anywhere in event_type/payload; do not let a self-declared full_enforce_enabled=false suppress an event whose type carries an enable/activate/switched verb unless it also matches an explicit authorization/proposal pattern. Add regression cases R3-03H..M to tests/test_s212_regressions.py.

### R3-F-02 — minor — ActivationGate.evaluate trusts a caller-supplied sleep_declarations list, bypassing the code-pinned registry

- Round-2 link: R2-F-02 (residual)
- Files: `src/courier2/activation_gate.py:881-888 (sleep_records = sleep_declarations if not None else load_sleep_declarations(root); registry digest check only runs when the file exists)`; `src/courier2/activation_gate.py:861-863 (sleep_declarations keyword on evaluate)`; `src/courier2/service.py:424 (shipped service passes load_sleep_declarations(self.root), i.e. the pinned list)`
- Cases: R3-02B
- Impact: File-level attacks are closed (forged registry ignored R3-02A; mutated registry flagged PC_SLEEP_REGISTRY_DIGEST_MISMATCH R3-02C) and the shipped daemon passes the pinned loader result. But a caller that invokes gate.evaluate(sleep_declarations=[forged]) on a root without config/pc-sleep-declarations.json skips the pin entirely: one forged OWNER/DECLARED_PC_SLEEP entry excluding 262500s of the 73h window plus a single 300s heartbeat sample yields heartbeat_coverage=1.0, remaining_conditions=[] and enables NARROW in the temp fixture. In-process API only; not reachable from the shipped service wiring.
- Repro: Probe R3-02B: enable_fixture temp root (no config/pc-sleep-declarations.json), metrics with 60 work orders, one 300s heartbeat sample and declared_pc_sleep covering start+300s..now; gate.evaluate(..., sleep_declarations=[forged_entry], enable_recheck_fn=lambda: []) -> {'ok': True, 'mode': 'NARROW_SLICE_ACTIVE', 'heartbeat_coverage': 1.0, 'sleep_excluded_seconds': 262500.0, 'remaining_conditions': []}.
- Recommendation: Ignore the sleep_declarations argument and always use load_sleep_declarations(self.root) inside evaluate(), or require the passed list to equal the pinned registry content (canonical digest of the entries == content of the file whose sha256 equals PINNED_PC_SLEEP_REGISTRY_SHA256). Also append PC_SLEEP_REGISTRY_DIGEST_MISMATCH whenever the registry file is absent or unreadable instead of only when it exists and mismatches.

### R3-F-03 — minor — Journal-less ActivationGate still accepts caller-sealed shadow metrics; seal_shadow_metrics is an unkeyed public helper

- Round-2 link: R2-F-01 (test-only branch)
- Files: `src/courier2/activation_gate.py:143-158 (seal_shadow_metrics: digest = sha256(canonical body), no key/MAC)`; `src/courier2/activation_gate.py:889-894 (journal is None -> shadow_source = caller shadow_metrics; label CALLER_PROJECTION_REQUIRES_CODE_PIN_TEST_ONLY)`; `src/courier2/activation_gate.py:313-327 (evaluate_shadow_window projection check)`; `src/courier2/service.py:141-145 (shipped service always passes journal=self.journal)`
- Cases: R3-01D, R3-01J
- Impact: Any caller that constructs ActivationGate without a journal and calls seal_shadow_metrics(forged) satisfies the projection check (R3-01D) and the gate enables NARROW from that data (R3-01J, observed shadow_metrics_source=CALLER_PROJECTION_REQUIRES_CODE_PIN_TEST_ONLY). The shipped daemon is not affected (journal is always attached, and caller metrics are ignored - R3-01E/F), and the branch is explicitly labelled test-only in the result details. Recorded so the test-only branch is not mistaken for an authenticity control: 'sealed' is an integrity checksum, not authentication.
- Repro: Probe R3-01J: ActivationGate(temp_root, fixture_criteria, journal=None).evaluate(shadow_metrics=seal_shadow_metrics(mk_shadow(start, now), event_ids=['probe-r3-fixture']), ..., enable_recheck_fn=lambda: []) -> ok=True, mode=NARROW_SLICE_ACTIVE.
- Recommendation: Make the shipped/daemon gate refuse to enable when journal is None (or require an explicit allow_test_only_no_journal constructor flag), and/or rename the field to projection_digest with a docstring stating it is not an authentication control. Keep the journal-attached path as the only production enable path.

### R3-F-04 — minor — State HMAC key is per-instance random: an enabled NARROW state does not survive a process restart and the shipped state is integrity-invalid in a fresh process

- Round-2 link: new (R2-F-05/F-06 hardening side effect)
- Files: `src/courier2/activation_gate.py:724 (self._state_hmac_key = secrets.token_bytes(32) per instance)`; `src/courier2/activation_gate.py:726-735, 755-762, 772-818 (digest+HMAC save/verify)`; `state/activation-state.json (shipped: mode COMPOSITE_SHADOW with state_hmac written by the drill process at 2026-12-29T12:22:16Z)`; `tools/run_activation_gate_drill.py:290-301 (drill re-evaluates once when ACTIVATION_STATE_INTEGRITY_INVALID appears)`; `evidence/08-ACTIVATION-GATE.json result.details.state_integrity.ok=true (same-process drill view)`
- Cases: R3-05E, R3-05F, R3-05D
- Impact: Security direction is fail-closed: a fresh process cannot trust a state file it did not sign, so a forged state is rejected (R3-05A/B/C) and the narrow slice cannot be inherited across restarts. Consequences to disclose: (1) if NARROW is active and the daemon restarts, the new process reports STATE_HMAC_INVALID, adds ACTIVATION_STATE_INTEGRITY_INVALID and persists COMPOSITE (R3-05E) - enablement is not durable across restart; (2) the shipped state file fails integrity in a fresh process (R3-05F) although evidence/08 shows state_integrity.ok=true, so the first live daemon evaluation will carry one extra ACTIVATION_STATE_INTEGRITY_INVALID condition before self-healing; (3) status_snapshot().real_seat_dispatch_enabled (can_dispatch -> _state_integrity) is false until the gate has re-evaluated in the same process.
- Repro: Probe R3-05E: enable NARROW with gate1 in a temp root, then ActivationGate(same root).can_dispatch() -> False, errors ['STATE_HMAC_INVALID']. Probe R3-05F: ActivationGate(ROOT, REAL_CRITERIA, state_path=ROOT/'state/activation-state.json') ._state_integrity(load_state()) -> (False, ['STATE_HMAC_INVALID']).
- Recommendation: Document the process-pinned state key and the restart semantics in HANDOFF.md and in the activation-gate evidence; optionally keep a process-independent but journal-anchored integrity record (e.g. state HMAC keyed by a journaled nonce the gate re-reads) if NARROW must survive a restart. Regenerate evidence/08 through the daemon wiring (see R3-F-06).

### R3-F-05 — minor — Active narrow-slice guardrail does not re-check the journal chain; a broken chain does not freeze new dispatch

- Round-2 link: new (guardrail integrity gap)
- Files: `src/courier2/activation_gate.py:1075-1112 (_evaluate_active_guardrail compares only enforce_state_sha256_at_enable and elapsed guardrail hours; the shadow_metrics argument is unused)`; `src/courier2/activation_gate.py:964-967 (evaluate returns the guardrail result directly when state is valid NARROW)`; `src/courier2/activation_gate.py:161-174 (shadow_metrics_from_journal chain_ok is only consumed by evaluate_shadow_window)`
- Cases: R3-11B, R3-11A
- Impact: While the narrow slice is active, evaluate() never inspects shadow projection authenticity or journal replay chain_ok; a tampered journal (replay chain_ok=False) leaves evaluate() returning NARROW_SLICE_ACTIVE until the 72h/30-item guardrail or an enforce-state change ends it. In COMPOSITE the same tampering fails closed (R3-11A SHADOW_METRICS_UNAUTHENTICATED). Requires same-user write access to state/journal.sqlite, so minor; recommended fail-closed rule: freeze new dispatch when replay.chain_ok is false during an active slice.
- Repro: Probe R3-11B: enable NARROW from journal projection; rewrite seq=1 in the temp journal (triggers dropped) so journal.replay().chain_ok=False; gate.evaluate(...) -> ok=True, mode=NARROW_SLICE_ACTIVE, reason NARROW_SLICE_ACTIVE.
- Recommendation: _evaluate_active_guardrail should take the journal replay state (or the shadow projection) and freeze to COMPOSITE with dispatch_frozen=true and an end_reason such as JOURNAL_CHAIN_BROKEN_DURING_GUARDRAIL when chain_ok is false or the projection is unauthenticated.

### R3-F-06 — minor — Sealed activation-gate evidence (08) was produced by a journal-less gate and does not exercise the daemon journal-projection path

- Round-2 link: new (evidence fidelity)
- Files: `tools/run_activation_gate_drill.py:274-289 (live gate constructed without journal)`; `evidence/08-ACTIVATION-GATE.json result.details.shadow_metrics_source = CALLER_PROJECTION_REQUIRES_CODE_PIN_TEST_ONLY`; `src/courier2/service.py:141-145, 413-425 (daemon path: journal=self.journal, DAEMON_JOURNAL_PROJECTION)`
- Cases: R3-10B, R3-01G, R3-01H, R3-01I
- Impact: The reviewed gate evidence was generated through the test-only caller-projection branch, not through the branch the supervised daemon actually runs. The daemon branch is covered by unit tests and by round3 probes R3-01G/H (NARROW enabled from journal projection only) and the wiring is present in service.py, so this is an evidence-fidelity gap rather than a code defect. It also masks R3-F-04 (the drill gate shares its process key with the state it just wrote, so evidence/08 reports state_integrity.ok=true).
- Repro: Read evidence/08-ACTIVATION-GATE.json: result.details.shadow_metrics_source == 'CALLER_PROJECTION_REQUIRES_CODE_PIN_TEST_ONLY'; tools/run_activation_gate_drill.py:274 ActivationGate(ROOT, criteria, state_path=...) with no journal argument.
- Recommendation: Generate the sealed activation evidence either by a read-only daemon evaluation (journal attached) or add a second evidence block produced through shadow_metrics_from_journal(journal) so the sealed record shows DAEMON_JOURNAL_PROJECTION and the state_integrity/dispatch_frozen semantics of a fresh process.

### R3-F-07 — minor — Shipped service wires no reset_verifier, so a latched kill-switch/guardrail state cannot be reset in-band

- Round-2 link: new (operability)
- Files: `src/courier2/service.py:141-145 (ActivationGate constructed without reset_verifier)`; `src/courier2/activation_gate.py:1164-1188 (reset_latch requires injected verifier returning True)`; `src/courier2/status_server.py (GET-only surface; no reset endpoint)`
- Cases: R3-09A, R3-09C
- Impact: Fail-closed is correct (prefix string alone no longer clears the latch - R3-09A/B), but after a genuine kill-switch or guardrail rollback the daemon has no verifier wired and therefore no in-process way to clear the latch; recovery requires an operator/modified wiring. Operability/documentation item, not a security gap.
- Repro: Probe R3-09A: gate.kill_switch('R3_DRILL'); gate.reset_latch('OWNER-FAKE-RESET') -> {'ok': False, 'code': 'LATCH_RESET_VERIFIER_REQUIRED_OR_REJECTED'} with kill_switch_triggered still True. service.py:141-145 passes no reset_verifier.
- Recommendation: Describe the operator reset procedure (injected reset_verifier bound to a journaled OWNER/L1 reset record) in HANDOFF.md, or wire a verifier that checks a hash-chained OWNER reset event before accepting reset_latch.

### R3-F-08 — pending_post_review_not_blocking_source_closure — Post-review mechanical closeout still pending: seal/readback/restore incl. EW rollback records, HANDOFF.md, EXIT-GATE.json, round3 refresh of the second-seat block in evidence/09

- Round-2 link: F-14 / R2-F-10
- Files: `seal/ (0 entries at review time)`; `HANDOFF.md (absent)`; `EXIT-GATE.json (absent)`; `evidence/09-ADVERSARIAL-NEGATIVES.json second_seat_independent_design (still round2: case_count 56, expectation_met_count 48, 8 unmet ids; note says round3 will refresh before final seal)`; `governance/EXTERNAL-WRITES-RESULTS.json (EW-01..EW-05 rollback+verification must be archived in the seal)`
- Cases: R3-10D, R3-08A, R3-10C
- Impact: Not a source-closure defect and not counted in blocking/major/minor: seal, readback/restore, HANDOFF and EXIT-GATE are produced after the final source freeze because adding them changes the subject digest. The stop point is not yet claimable: after the maker's follow-up fixes and re-freeze, seal the tree including the four external-write rollback records, run readback/restore, refresh the second-seat results in evidence/09 (this review + ADVERSARIAL-CASES.json), write HANDOFF.md (activation state COMPOSITE_SHADOW, remaining conditions, guardrail data, process-pinned state semantics, reset procedure, external-write disclosure) and EXIT-GATE.json, then re-verify the subject digest.
- Repro: Probe R3-10D: seal entries 0, HANDOFF.md False, EXIT-GATE.json False. R3-08A: evidence/09 second_seat_independent_design.case_count == 56 (round2).
- Recommendation: After the follow-up repairs and re-freeze: produce the seal archive incl. EW-01..EW-05 rollback/verification, run readback/restore, refresh evidence/09 second-seat block from this round3 output, write HANDOFF.md and EXIT-GATE.json, re-run the full 227-test suite with no tree mutation, and re-verify the REVIEW-SUBJECT digest.

## 4. Evidence / governance spot checks

- Honesty scan: no evidence/governance/config/state/deliverables JSON claims `host_authenticity_verified`, `production_release`, `real_seat_dispatch_enabled` or `final_qualification` = true (R3-10A).
- `evidence/08-ACTIVATION-GATE.json`: COMPOSITE_SHADOW, enabled=false, host_authenticity_verified=false, no_real_dispatch_enabled=true, 21 remaining conditions (R3-10B); note `shadow_metrics_source=CALLER_PROJECTION_REQUIRES_CODE_PIN_TEST_ONLY` → R3-F-06.
- `governance/EXTERNAL-WRITES-RESULTS.json`: EW-01..EW-05 present, each with rollback + verification; `external_write_performed=true` only for EW-04 and EW-05 (R3-10C).
- Post-review step (R3-F-08): seal/readback/restore incl. EW rollback records, refresh evidence/09 second-seat block (still round-2 56/48/8), HANDOFF.md, EXIT-GATE.json, re-verify digest.

## 5. Scope / integrity statement

Read-only second-seat round3 (source closure recheck) of REVIEW-SUBJECT.json (112 files, digest sha256:14d1790629dc33d9a12aa03292cdf5b0d6c3f31a4247d509a4a6e8412f9f2361). Only files under second-seat/ were written (review-round3/**, ADVERSARIAL-CASES.json, round3-review.json, round3-review.md); no source/test/config/evidence/seal/state file was modified, and pytest plus all probes left the reviewed tree byte-identical (121-file sha256 snapshot before/after, plus digest re-verification). No real dispatch, approve, tailscale up, service registration, external push, spend, or canary/enforce mutation was performed. same-model bounded review: maker and checker are the same model family, so this is not an independent-host attestation and host_authenticity_verified remains false.

