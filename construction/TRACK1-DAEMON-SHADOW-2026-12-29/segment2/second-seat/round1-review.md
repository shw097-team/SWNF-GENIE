# 卡31｜第二席獨立審查 Round 1（fresh context, read-only, same-model bounded）

- Verdict: **FAIL** — blocking=5, major=9, minor=5
- Subject digest: `sha256:129689d7f3c035b19e2527f2cfba19abe73f29dbb31a1a5bebdd3d73224c0e5a` (108 files, independently recomputed: match)
- claim_ceiling: `TEST_ENV_ONLY`; host_authenticity_verified: `false`
- Adversarial cases: `second-seat/ADVERSARIAL-CASES.json` (40 independent cases; 25 rejected as expected, 1 positive control, 14 expectation-unmet mapped to findings)

## Blocking

### F-01 — Activation criteria immutability is self-referential and does not bind the executed criteria object
- Files: src/courier2/activation_gate.py:61-79 (verify_criteria_immutability falls back to evidence/00 in same writable tree); src/courier2/activation_gate.py:482-530 (evaluate uses self.criteria object; only file bytes are hashed); src/courier2/service.py:127-130 (service builds ActivationGate with expected_criteria_sha256=None)
- Repro: probe ADV-01B: rewrite config/activation-criteria.json (min_n=0, min_window_hours=0, min_heartbeat_coverage=0, card28/20 conditions emptied) and the co-located evidence/00-SHARED-RECEIPT-OPENING.json criteria_sha256; gate built like service.py returns criteria_immutability.ok=true and mode=NARROW_SLICE_ACTIVE. probe ADV-01C: pinned file untouched (sha matches opening pin) but gate constructed with tampered in-memory criteria dict also enables NARROW_SLICE_ACTIVE.
- Impact: Gate can be made to auto-enable the narrow slice with weakened thresholds; the pre-registered criteria pin lives in the same mutable room and is never cross-checked against the shared receipt account (line 143 digest e063bc...).
- Cases: ADV-01A, ADV-01B, ADV-01C

### F-02 — Forged shadow-window statistics accepted: future event timestamps inflate window length and unbounded heartbeat interval_seconds inflates coverage
- Files: src/courier2/activation_gate.py:155-280 (window_end = max(event ts_utc, now); heartbeat interval from caller with no upper bound)
- Repro: probe ADV-02: now=start+1h, 60 expected events stamped ts_utc=start+80h, one heartbeat sample interval_seconds=1e9 -> evaluate_shadow_window returns ok=true, window_hours=80.0, heartbeat_coverage=1.0, remaining=[].
- Impact: 72h window and 95% heartbeat coverage criteria (pre-registered, post_hoc_threshold_changes_forbidden) can be satisfied instantly with fabricated metrics; gate would enable narrow slice prematurely.
- Cases: ADV-02

### F-03 — Fifth approve surface: compensation_apply_gate accepts a caller-asserted Owner approval dict
- Files: src/courier2/reconcile.py:1694-1726 (approval_ok = mapping decision=='APPROVED' and approver_type=='OWNER')
- Repro: probe ADV-08: compensation_apply_gate(original, bounded_candidate, approval_decision={'decision':'APPROVED','approver_type':'OWNER'}) -> ok=true, allowed_to_apply=true, code=COMPENSATION_APPLY_AUTHORIZED, with no Owner/L1 journal event or signed approval.
- Impact: Approval must always be Owner and daemon approve calls must be rejected; this helper grants apply authorization from a plain dict. Maker adversarial tests only covered ApprovalBoundary.approve four surfaces.
- Cases: ADV-08

### F-04 — Trust upgrade forgery: any journal writer can grant trust with a self-asserted L1_TRUST_UPGRADE event; source is not checked
- Files: src/courier2/approval.py:1315-1396 (trust_status accepts event_type + payload.authority only); src/courier2/journal.py:44-70 (DEFAULT_EVENT_TYPES excludes upgrade types; allowed_event_types_with_trust() enables them for any writer); src/courier2/l1.py:880-888 (validate_trust_upgrade_event exists but is never called)
- Repro: probe ADV-09: Journal(allowed_event_types=allowed_event_types_with_trust()); append_event('L1_TRUST_UPGRADE', {'authority':'L1','trust':'trusted'}, source='daemon') -> trust_status returns trust=trusted, valid_events=1.
- Impact: Requirement 'trust 升級只認 L1/第二席事件' is not enforced by provenance; a daemon-sourced row claiming authority L1 upgrades trust.
- Cases: ADV-09

### F-05 — Kill switch and anomaly rollback are not latched: the next evaluate() re-enables the narrow slice and clears kill_switch_triggered/dispatch_frozen
- Files: src/courier2/activation_gate.py:482-606 (evaluate only special-cases state.mode==NARROW; otherwise writes fresh NARROW state); src/courier2/activation_gate.py:687-706 (kill_switch writes kill_switch_triggered/dispatch_frozen that evaluate never reads)
- Repro: probe ADV-18: temp enable -> kill_switch() gives mode=COMPOSITE_SHADOW, dispatch_frozen=true, kill_switch_triggered=true, can_dispatch=false; the next evaluate() with unchanged criteria returns ok=true, mode=NARROW_SLICE_ACTIVE, dispatch_frozen=false, kill_switch_triggered=null, can_dispatch=true.
- Impact: Kill switch is defeated by the gate's own scheduled re-evaluation; guardrail anomaly rollback takes the same path.
- Cases: ADV-18

## Major

- **F-06** ServeIdentityAuthorizer fails open when identity_allowlist key is absent — src/courier2/tailscale.py:659-668 (_identity_values stays None when key absent); src/courier2/tailscale.py:726-729 and 766-767 (allowlist checks skipped when None) | repro: probe ADV-05D: auth config with identity_header_allowlist + bearer_tokens but no identity_allowlist; request with Tailscale-User-Login: intruder@evil.tailnet and a valid bearer -> (True, 200, AUTHORIZED).
- **F-07** Unverified PC sleep declaration inflates heartbeat coverage to 100% — src/courier2/activation_gate.py:216-247 (only checks non-empty declaration_ref string) | repro: probe ADV-03: 73h window with 1 minute of heartbeat samples + declared_pc_sleep covering the remaining ~72h58m with declaration_ref='NOT-RECORDED-ARBITRARY' -> heartbeat_coverage=1.0, ok=true.
- **F-08** verify_event_callback reports journal_checked=true for a fabricated event absent from the journal — src/courier2/l1.py:747-775 (_verify_journal_event checks replay().chain_ok only); src/courier2/l1.py:861-877 (result claims journal_checked/journal_chain_ok) | repro: probe ADV-16: self-consistent forged callback (event_id evt_forged_not_in_journal_0001) verified against a valid journal that does not contain it -> ok=true, journal_checked=true, journal_chain_ok=true.
- **F-09** Canary dual-true mutual exclusion is instance-local; two registries on one journal both accept conflicting owners — src/courier2/canary.py:251-320 (claim checks only self._owners; journal append not uniqueness-checked) | repro: probe ADV-06: registry B constructed before claim; A.claim(LOW_RISK_READ_ONLY_CHECK, CANARY_ENFORCE) accepted; B.claim(same, COURIER_DISPATCH) accepted (reason=OK); next BucketOwnershipRegistry(journal) raises RuntimeError CONFLICTING_BUCKET_OWNERSHIP_IN_JOURNAL.
- **F-10** Automatic narrow-slice first enable is not wired into the supervised daemon — src/courier2/service.py:127-130 (gate constructed, never evaluated); src/courier2/service.py:268-288 (run_once only reads activation state mode); tools/run_activation_gate_drill.py:211-262 (only caller of ActivationGate.evaluate) | repro: probe ADV-20: service.py contains 0 '.evaluate(' calls; 'all criteria met -> auto narrow-slice enable' can only fire if an operator runs the drill tool.
- **F-11** Enforce concurrency window only recognises four hard-coded event names or payload.full_enforce_enabled — src/courier2/activation_gate.py:286-314; config/activation-criteria.json enforce_concurrency.event_types_forbidden | repro: probe ADV-17: events FULL_ENFORCE_ACTIVATED_2026_12_29 and CARD5_FULL_ENFORCE_ENABLED within ±72h without the boolean flag -> hits=0, ok=true.
- **F-12** Maker test suite mutates real drill evidence; re-running tests invalidates REVIEW-SUBJECT digest — tests/test_s202_l1.py:992-1020 (test_hermes_cold_start_drill_actual_cli_run_produces_receipt runs tools/hermes_cold_start_drill.py with default out_dir); tools/hermes_cold_start_drill.py:183-280 (run_drill writes drills/hermes-cold-start/envelope.json and receipt.json with random drill_id/timestamp) | repro: During this review, running pytest tests/ (206 passed) rewrote drills/hermes-cold-start/envelope.json and receipt.json (random drill_id/timestamps); verify_subject.py then reported digest_match=false with changed_entries=[those two files]. Both files were restored byte-exact (sha256 4b75b88d... and 6636fdfb..., reconstructed from evidence/09-HERMES-COLD-START-DRILL.json) and verify_subject.py re-confirmed sha256:129689d7... .
- **F-13** Activation state file is unauthenticated authority for can_dispatch — src/courier2/activation_gate.py:434-448 (load_state trusts file); src/courier2/activation_gate.py:683-686 (can_dispatch reads state verbatim) | repro: probe ADV-19: hand-written state/activation-state.json with mode=NARROW_SLICE_ACTIVE, dispatch_frozen=false -> can_dispatch()=true with no gate evaluation, no journal event, criteria unmet.
- **F-14** Stop-point deliverables not present in reviewed subject: seal/ empty, no HANDOFF.md / EXIT-GATE.json, four external-write rollback records unsealed — seal/ (empty directory); HANDOFF.md / EXIT-GATE.json (absent at segment2 root); PLAN.md P10 / TASKS.tsv S13 (READY) | repro: Directory listing of second-seat subject at review time; REVIEW-SUBJECT.json excludes seal/** and contains no HANDOFF/EXIT-GATE entries.

## Minor

- **F-15** Synthetic-item detection is limited to bool True / source SIMULATION|SYNTHETIC / SYN- prefix — src/courier2/canary.py:823-863; src/courier2/activation_gate.py:171-186
- **F-16** WinSW artifact contains unresolved placeholders and no PYTHONPATH; not directly registrable — deliverables/winsw/AES-Track1-CourierDaemon-S2.xml:6-8 (--root &lt;segment2&gt;, workingdirectory segment2); config/supervision.json service.arguments
- **F-17** CATEGORY_SEAT_TYPE map lacks CONTROLLED_ISOLATED_DRILL_INJECT/PULL — src/courier2/dispatch.py:29-33; src/courier2/dispatch.py:1400-1403
- **F-18** l1.decide approval/reply_class flags only match string values — src/courier2/l1.py:435-448
- **F-19** Gate evaluate() declares enable-instant recheck but delegates it and hardcodes the success flag — src/courier2/activation_gate.py:491 (allow_empty_enable unused); src/courier2/activation_gate.py:567-583 (enable_instant_recheck_ok=True; enforce digest from caller list)

## Verified

- **V-01** REVIEW-SUBJECT digest independently recomputed (108 files) equals sha256:129689d7f3c035b19e2527f2cfba19abe73f29dbb31a1a5bebdd3d73224c0e5a; 0 missing/extra/changed entries (probe verify_subject.py; re-run after restoring two test-mutated files).
- **V-02** config/activation-criteria.json sha256 2d5a3207... equals evidence/00-SHARED-RECEIPT-OPENING payload pin (ADV-23).
- **V-03** Shared receipt: 145 lines; first 142 lines bytes=176320 and sha256(raw minus trailing LF)=4d3981df... as pinned; line 143 T1D-S2-OPENING-2026-12-29 self-digest e063bc... and segment_prev_digest d952b3... match closing line 142; lines 144-145 (Card5 parallel) self-consistent and chained.
- **V-04** Parent segment0/1 seal archive seal/TRACK1-DAEMON-SHADOW-2026-12-29.zip sha256 86627eae... equals expected_archive_sha256 in evidence/00-PREFLIGHT-FREEZE (unchanged).
- **V-05** Maker unit suite re-run read-only: 206 passed, 112 subtests passed, exit 0 (matches evidence/UNIT-TESTS-S2.txt). Maker adversarial file: 9 passed, exit 0. NOTE: full-suite run rewrote drills/hermes-cold-start artifacts (F-12); restored byte-exact.
- **V-06** ApprovalBoundary.approve/handle_reply/deny path rejected all independent surfaces: nested reply envelope, list reply_class, combined admin+owner_override+decision=APPROVE, approve-only transport (no fallback to approve); all audited, trust=untrusted (ADV-07A..D).
- **V-07** Tailscale four-layer evaluator: missing/string funnel_enabled, prefix-extended target, wrong-host Muse URL, stale 30min evidence, missing empty_allowlist negative all fail; fully valid fresh receipt passes (ADV-04A..G). ServeIdentityAuthorizer rejects forged X-User, Host-only, case-variant identity (ADV-05A..C).
- **V-08** Dispatch idempotency: same identity re-submit rejected ALREADY_CONSUMED with dispatcher_calls=1; partition-string variant rejected on work_order_id (ADV-10A..B). Path traversal/absolute/UNC/partition escape/REAL pre-activation/seat_type forgery all rejected (ADV-11).
- **V-09** Compensation comparator rejects widening on every dimension, traversal/absolute paths and missing fields; equal spec allowed (ADV-21). Fake/real cross-claim evidence rejected (ADV-14). Stale/future card receipts rejected (ADV-12). Reconciler 5 fault modes stay COMPOSITE_SHADOW+alert; tampered counter/future receipt rejected (ADV-22).
- **V-10** L1 free-text injection: required fields only in body/note -> DENY with no handler call; handler receives sanitized structured fields only; attacker envelope_id/issued_by/trust ignored, envelope daemon-generated, trust=untrusted (ADV-15A..B).
- **V-11** Honesty scan: no evidence/config/governance JSON claims host_authenticity_verified=true, production_release=true, real_seat_dispatch_enabled=true or final_qualification=true; evidence/09-ADVERSARIAL-NEGATIVES.json explicitly discloses second_seat_independent_design present=false/case_count=0; evidence/08 gate shows enabled=false, mode=COMPOSITE_SHADOW with 21 remaining conditions; wait_events drill states takeover_effective=false, manual_paste_retired=false; Hermes receipt production_authority=false, migration_triggered=false.
- **V-12** Real vs fake seat evidence separated: real isolated dispatch (attempt 3, pull mode, REAL_ISOLATED, CONTROLLED_ISOLATED_DRILL_PULL) rollback recorded and EW-05 external_write_performed=true with prior attempts disclosed; fake-seat crash drill labelled DAEMON_LOGIC_VALIDATION_ONLY_NOT_REAL_DISPATCH_EVIDENCE, real_dispatch_evidence=false; whitelist revision log documents revision 2 and 3.
- **V-13** Four external-write entries present in governance/EXTERNAL-WRITES-RESULTS.json each with target/rollback/verification; only EW-04 (own config pin) and EW-05 (controlled isolated Orca dispatch, rolled back) report performed; Muse connector helper and Tailscale serve/Windows service registration not performed and classified as Owner actions (PC_LOGIN / VM_APPROVAL / ADMIN_ELEVATION_OR_GUI_RESTART).

## 結論

Gate 核心（自動窄切片首啟）目前可被篡改判準、偽造 shadow 統計、偽造 Owner 補償批准、偽造 trust 升級事件與 kill switch 立即重啟繞過；補償批准面與信任升級面為本次新發現的第五面。
本輪 verdict = FAIL。修補後需 round 2 重審並補齊 P10 封存/HANDOFF/EXIT-GATE。
