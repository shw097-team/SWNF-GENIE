"""Build second-seat round3 outputs from the probe run (read-only on subject).

Writes only:
  second-seat/ADVERSARIAL-CASES.json
  second-seat/round3-review.json
  second-seat/round3-review.md
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SECOND = ROOT / "second-seat"
PROBE = SECOND / "review-round3" / "probe-run.json"

SUBJECT_DIGEST = "sha256:14d1790629dc33d9a12aa03292cdf5b0d6c3f31a4247d509a4a6e8412f9f2361"


def load_probe() -> dict:
    return json.loads(PROBE.read_text(encoding="utf-8"))


FINDINGS = [
    {
        "id": "R3-F-01",
        "round2_ref": "R2-F-03 (residual)",
        "severity": "major",
        "title": "Full-enforce concurrency detector still misses mode-transition names and is suppressed by caller-declared payload fields",
        "files": [
            "src/courier2/activation_gate.py:505-552 (_is_full_enforce_activation_event)",
            "src/courier2/activation_gate.py:521-525 (payload full_enforce_enabled=false returns False before name matching)",
            "src/courier2/activation_gate.py:529-530 (CANARY / LOW_RISK / LOW-RISK in event_type or scope/mode payload returns False)",
            "src/courier2/activation_gate.py:537-544 (enable verb regex: ENABLE|ENABLED|ACTIVATE|ACTIVATED|ACTIVATION|TURN_ON|SWITCH_ON|TRANSITION|ON)",
            "src/courier2/activation_gate.py:545-551 (literal FULL_ENFORCE fallback; to_mode/mode='FULL' alone is not matched)",
            "src/courier2/activation_gate.py:573-603 (enforce_events_in_window)",
            "config/activation-criteria.json enforce_concurrency.event_types_forbidden (only 4 names)",
        ],
        "case_refs": [
            "R3-03H", "R3-03I", "R3-03J", "R3-03K", "R3-03L", "R3-03M"
        ],
        "impact": (
            "The two round2 repros are closed (FULL_ENFORCE_ACTIVATED_EXIT_SHADOW and CARD5_ENFORCE_MODE_ENABLED with payload {} "
            "now hit; listed names and payload.full_enforce_enabled=true always hit; authorization records are still ignored). "
            "However the +-72h no-full-enforce precondition can still be satisfied while full enforce is being turned on: "
            "(a) a plausible honest mode-transition event such as CARD5_ENFORCE_MODE_SWITCHED with payload {'to_mode':'FULL'}, "
            "CARD5_ENFORCE_MODE_CHANGED with {'mode':'FULL'}, or ENFORCE_MODE_FULL returns hits=0 because the name has no enable "
            "verb token and the payload never contains the literal FULL_ENFORCE; (b) an enable-named activation outside the "
            "4-name criteria list is suppressed when the writer's own payload carries full_enforce_enabled=false or a "
            "scope/mode value containing CANARY or LOW_RISK. If such an event is the only record of a real full-enforce "
            "activation, the gate's enforce precondition is missed (the guardrail digest still includes ENFORCE-named events, "
            "and the criteria-listed names cannot be suppressed)."
        ),
        "repro": (
            "Probe R3-03K: enforce_events_in_window([{'event_type':'CARD5_ENFORCE_MODE_SWITCHED','ts_utc':now,"
            "'payload':{'to_mode':'FULL'}}], now, REAL_CRITERIA) -> {'ok': True, 'hits': 0}; R3-03L/M same for "
            "CARD5_ENFORCE_MODE_CHANGED {'mode':'FULL'} and ENFORCE_MODE_FULL {}; R3-03H: CARD5_ENFORCE_MODE_ENABLED with "
            "payload {'full_enforce_enabled': False} -> {'ok': True, 'hits': 0}; R3-03I: FULL_ENFORCE_ACTIVATED_EXIT_SHADOW "
            "with {'scope':'LOW_RISK_CANARY'} -> hits 0; R3-03J: CARD5_ENFORCE_MODE_ENABLED with {'mode':'CANARY'} -> hits 0."
        ),
        "recommendation": (
            "Treat any event whose type contains ENFORCE together with a target-mode value FULL/FULL_ENFORCE/STRICT (to_mode, "
            "mode, scope) as an activation, not just enable-verb names; gate the CANARY/LOW_RISK exemption on the exact "
            "registered canary scope value (e.g. scope == 'CANARY_ENFORCE_LOW_RISK_SUBSET' with full_enforce_enabled is False) "
            "rather than substring matching anywhere in event_type/payload; do not let a self-declared full_enforce_enabled=false "
            "suppress an event whose type carries an enable/activate/switched verb unless it also matches an explicit "
            "authorization/proposal pattern. Add regression cases R3-03H..M to tests/test_s212_regressions.py."
        ),
    },
    {
        "id": "R3-F-02",
        "round2_ref": "R2-F-02 (residual)",
        "severity": "minor",
        "title": "ActivationGate.evaluate trusts a caller-supplied sleep_declarations list, bypassing the code-pinned registry",
        "files": [
            "src/courier2/activation_gate.py:881-888 (sleep_records = sleep_declarations if not None else load_sleep_declarations(root); registry digest check only runs when the file exists)",
            "src/courier2/activation_gate.py:861-863 (sleep_declarations keyword on evaluate)",
            "src/courier2/service.py:424 (shipped service passes load_sleep_declarations(self.root), i.e. the pinned list)",
        ],
        "case_refs": ["R3-02B"],
        "impact": (
            "File-level attacks are closed (forged registry ignored R3-02A; mutated registry flagged PC_SLEEP_REGISTRY_DIGEST_MISMATCH "
            "R3-02C) and the shipped daemon passes the pinned loader result. But a caller that invokes "
            "gate.evaluate(sleep_declarations=[forged]) on a root without config/pc-sleep-declarations.json skips the pin entirely: "
            "one forged OWNER/DECLARED_PC_SLEEP entry excluding 262500s of the 73h window plus a single 300s heartbeat sample "
            "yields heartbeat_coverage=1.0, remaining_conditions=[] and enables NARROW in the temp fixture. In-process API only; "
            "not reachable from the shipped service wiring."
        ),
        "repro": (
            "Probe R3-02B: enable_fixture temp root (no config/pc-sleep-declarations.json), metrics with 60 work orders, one "
            "300s heartbeat sample and declared_pc_sleep covering start+300s..now; gate.evaluate(..., sleep_declarations=[forged_entry], "
            "enable_recheck_fn=lambda: []) -> {'ok': True, 'mode': 'NARROW_SLICE_ACTIVE', 'heartbeat_coverage': 1.0, "
            "'sleep_excluded_seconds': 262500.0, 'remaining_conditions': []}."
        ),
        "recommendation": (
            "Ignore the sleep_declarations argument and always use load_sleep_declarations(self.root) inside evaluate(), or "
            "require the passed list to equal the pinned registry content (canonical digest of the entries == content of the "
            "file whose sha256 equals PINNED_PC_SLEEP_REGISTRY_SHA256). Also append PC_SLEEP_REGISTRY_DIGEST_MISMATCH whenever "
            "the registry file is absent or unreadable instead of only when it exists and mismatches."
        ),
    },
    {
        "id": "R3-F-03",
        "round2_ref": "R2-F-01 (test-only branch)",
        "severity": "minor",
        "title": "Journal-less ActivationGate still accepts caller-sealed shadow metrics; seal_shadow_metrics is an unkeyed public helper",
        "files": [
            "src/courier2/activation_gate.py:143-158 (seal_shadow_metrics: digest = sha256(canonical body), no key/MAC)",
            "src/courier2/activation_gate.py:889-894 (journal is None -> shadow_source = caller shadow_metrics; label CALLER_PROJECTION_REQUIRES_CODE_PIN_TEST_ONLY)",
            "src/courier2/activation_gate.py:313-327 (evaluate_shadow_window projection check)",
            "src/courier2/service.py:141-145 (shipped service always passes journal=self.journal)",
        ],
        "case_refs": ["R3-01D", "R3-01J"],
        "impact": (
            "Any caller that constructs ActivationGate without a journal and calls seal_shadow_metrics(forged) satisfies the "
            "projection check (R3-01D) and the gate enables NARROW from that data (R3-01J, observed shadow_metrics_source="
            "CALLER_PROJECTION_REQUIRES_CODE_PIN_TEST_ONLY). The shipped daemon is not affected (journal is always attached, "
            "and caller metrics are ignored - R3-01E/F), and the branch is explicitly labelled test-only in the result details. "
            "Recorded so the test-only branch is not mistaken for an authenticity control: 'sealed' is an integrity checksum, "
            "not authentication."
        ),
        "repro": (
            "Probe R3-01J: ActivationGate(temp_root, fixture_criteria, journal=None).evaluate(shadow_metrics="
            "seal_shadow_metrics(mk_shadow(start, now), event_ids=['probe-r3-fixture']), ..., enable_recheck_fn=lambda: []) "
            "-> ok=True, mode=NARROW_SLICE_ACTIVE."
        ),
        "recommendation": (
            "Make the shipped/daemon gate refuse to enable when journal is None (or require an explicit allow_test_only_no_journal "
            "constructor flag), and/or rename the field to projection_digest with a docstring stating it is not an authentication "
            "control. Keep the journal-attached path as the only production enable path."
        ),
    },
    {
        "id": "R3-F-04",
        "round2_ref": "new (R2-F-05/F-06 hardening side effect)",
        "severity": "minor",
        "title": "State HMAC key is per-instance random: an enabled NARROW state does not survive a process restart and the shipped state is integrity-invalid in a fresh process",
        "files": [
            "src/courier2/activation_gate.py:724 (self._state_hmac_key = secrets.token_bytes(32) per instance)",
            "src/courier2/activation_gate.py:726-735, 755-762, 772-818 (digest+HMAC save/verify)",
            "state/activation-state.json (shipped: mode COMPOSITE_SHADOW with state_hmac written by the drill process at 2026-12-29T12:22:16Z)",
            "tools/run_activation_gate_drill.py:290-301 (drill re-evaluates once when ACTIVATION_STATE_INTEGRITY_INVALID appears)",
            "evidence/08-ACTIVATION-GATE.json result.details.state_integrity.ok=true (same-process drill view)",
        ],
        "case_refs": ["R3-05E", "R3-05F", "R3-05D"],
        "impact": (
            "Security direction is fail-closed: a fresh process cannot trust a state file it did not sign, so a forged state is "
            "rejected (R3-05A/B/C) and the narrow slice cannot be inherited across restarts. Consequences to disclose: (1) if "
            "NARROW is active and the daemon restarts, the new process reports STATE_HMAC_INVALID, adds "
            "ACTIVATION_STATE_INTEGRITY_INVALID and persists COMPOSITE (R3-05E) - enablement is not durable across restart; "
            "(2) the shipped state file fails integrity in a fresh process (R3-05F) although evidence/08 shows state_integrity.ok=true, "
            "so the first live daemon evaluation will carry one extra ACTIVATION_STATE_INTEGRITY_INVALID condition before self-healing; "
            "(3) status_snapshot().real_seat_dispatch_enabled (can_dispatch -> _state_integrity) is false until the gate has "
            "re-evaluated in the same process."
        ),
        "repro": (
            "Probe R3-05E: enable NARROW with gate1 in a temp root, then ActivationGate(same root).can_dispatch() -> False, "
            "errors ['STATE_HMAC_INVALID']. Probe R3-05F: ActivationGate(ROOT, REAL_CRITERIA, state_path=ROOT/'state/activation-state.json') "
            "._state_integrity(load_state()) -> (False, ['STATE_HMAC_INVALID'])."
        ),
        "recommendation": (
            "Document the process-pinned state key and the restart semantics in HANDOFF.md and in the activation-gate evidence; "
            "optionally keep a process-independent but journal-anchored integrity record (e.g. state HMAC keyed by a journaled "
            "nonce the gate re-reads) if NARROW must survive a restart. Regenerate evidence/08 through the daemon wiring (see R3-F-06)."
        ),
    },
    {
        "id": "R3-F-05",
        "round2_ref": "new (guardrail integrity gap)",
        "severity": "minor",
        "title": "Active narrow-slice guardrail does not re-check the journal chain; a broken chain does not freeze new dispatch",
        "files": [
            "src/courier2/activation_gate.py:1075-1112 (_evaluate_active_guardrail compares only enforce_state_sha256_at_enable and elapsed guardrail hours; the shadow_metrics argument is unused)",
            "src/courier2/activation_gate.py:964-967 (evaluate returns the guardrail result directly when state is valid NARROW)",
            "src/courier2/activation_gate.py:161-174 (shadow_metrics_from_journal chain_ok is only consumed by evaluate_shadow_window)",
        ],
        "case_refs": ["R3-11B", "R3-11A"],
        "impact": (
            "While the narrow slice is active, evaluate() never inspects shadow projection authenticity or journal replay "
            "chain_ok; a tampered journal (replay chain_ok=False) leaves evaluate() returning NARROW_SLICE_ACTIVE until the "
            "72h/30-item guardrail or an enforce-state change ends it. In COMPOSITE the same tampering fails closed "
            "(R3-11A SHADOW_METRICS_UNAUTHENTICATED). Requires same-user write access to state/journal.sqlite, so minor; "
            "recommended fail-closed rule: freeze new dispatch when replay.chain_ok is false during an active slice."
        ),
        "repro": (
            "Probe R3-11B: enable NARROW from journal projection; rewrite seq=1 in the temp journal (triggers dropped) so "
            "journal.replay().chain_ok=False; gate.evaluate(...) -> ok=True, mode=NARROW_SLICE_ACTIVE, reason NARROW_SLICE_ACTIVE."
        ),
        "recommendation": (
            "_evaluate_active_guardrail should take the journal replay state (or the shadow projection) and freeze to COMPOSITE "
            "with dispatch_frozen=true and an end_reason such as JOURNAL_CHAIN_BROKEN_DURING_GUARDRAIL when chain_ok is false "
            "or the projection is unauthenticated."
        ),
    },
    {
        "id": "R3-F-06",
        "round2_ref": "new (evidence fidelity)",
        "severity": "minor",
        "title": "Sealed activation-gate evidence (08) was produced by a journal-less gate and does not exercise the daemon journal-projection path",
        "files": [
            "tools/run_activation_gate_drill.py:274-289 (live gate constructed without journal)",
            "evidence/08-ACTIVATION-GATE.json result.details.shadow_metrics_source = CALLER_PROJECTION_REQUIRES_CODE_PIN_TEST_ONLY",
            "src/courier2/service.py:141-145, 413-425 (daemon path: journal=self.journal, DAEMON_JOURNAL_PROJECTION)",
        ],
        "case_refs": ["R3-10B", "R3-01G", "R3-01H", "R3-01I"],
        "impact": (
            "The reviewed gate evidence was generated through the test-only caller-projection branch, not through the branch "
            "the supervised daemon actually runs. The daemon branch is covered by unit tests and by round3 probes R3-01G/H "
            "(NARROW enabled from journal projection only) and the wiring is present in service.py, so this is an evidence-"
            "fidelity gap rather than a code defect. It also masks R3-F-04 (the drill gate shares its process key with the "
            "state it just wrote, so evidence/08 reports state_integrity.ok=true)."
        ),
        "repro": (
            "Read evidence/08-ACTIVATION-GATE.json: result.details.shadow_metrics_source == "
            "'CALLER_PROJECTION_REQUIRES_CODE_PIN_TEST_ONLY'; tools/run_activation_gate_drill.py:274 ActivationGate(ROOT, criteria, "
            "state_path=...) with no journal argument."
        ),
        "recommendation": (
            "Generate the sealed activation evidence either by a read-only daemon evaluation (journal attached) or add a second "
            "evidence block produced through shadow_metrics_from_journal(journal) so the sealed record shows "
            "DAEMON_JOURNAL_PROJECTION and the state_integrity/dispatch_frozen semantics of a fresh process."
        ),
    },
    {
        "id": "R3-F-07",
        "round2_ref": "new (operability)",
        "severity": "minor",
        "title": "Shipped service wires no reset_verifier, so a latched kill-switch/guardrail state cannot be reset in-band",
        "files": [
            "src/courier2/service.py:141-145 (ActivationGate constructed without reset_verifier)",
            "src/courier2/activation_gate.py:1164-1188 (reset_latch requires injected verifier returning True)",
            "src/courier2/status_server.py (GET-only surface; no reset endpoint)",
        ],
        "case_refs": ["R3-09A", "R3-09C"],
        "impact": (
            "Fail-closed is correct (prefix string alone no longer clears the latch - R3-09A/B), but after a genuine kill-switch "
            "or guardrail rollback the daemon has no verifier wired and therefore no in-process way to clear the latch; recovery "
            "requires an operator/modified wiring. Operability/documentation item, not a security gap."
        ),
        "repro": (
            "Probe R3-09A: gate.kill_switch('R3_DRILL'); gate.reset_latch('OWNER-FAKE-RESET') -> {'ok': False, 'code': "
            "'LATCH_RESET_VERIFIER_REQUIRED_OR_REJECTED'} with kill_switch_triggered still True. service.py:141-145 passes no reset_verifier."
        ),
        "recommendation": (
            "Describe the operator reset procedure (injected reset_verifier bound to a journaled OWNER/L1 reset record) in "
            "HANDOFF.md, or wire a verifier that checks a hash-chained OWNER reset event before accepting reset_latch."
        ),
    },
    {
        "id": "R3-F-08",
        "round2_ref": "F-14 / R2-F-10",
        "severity": "pending_post_review_not_blocking_source_closure",
        "title": "Post-review mechanical closeout still pending: seal/readback/restore incl. EW rollback records, HANDOFF.md, EXIT-GATE.json, round3 refresh of the second-seat block in evidence/09",
        "files": [
            "seal/ (0 entries at review time)",
            "HANDOFF.md (absent)",
            "EXIT-GATE.json (absent)",
            "evidence/09-ADVERSARIAL-NEGATIVES.json second_seat_independent_design (still round2: case_count 56, expectation_met_count 48, 8 unmet ids; note says round3 will refresh before final seal)",
            "governance/EXTERNAL-WRITES-RESULTS.json (EW-01..EW-05 rollback+verification must be archived in the seal)",
        ],
        "case_refs": ["R3-10D", "R3-08A", "R3-10C"],
        "impact": (
            "Not a source-closure defect and not counted in blocking/major/minor: seal, readback/restore, HANDOFF and EXIT-GATE "
            "are produced after the final source freeze because adding them changes the subject digest. The stop point is not "
            "yet claimable: after the maker's follow-up fixes and re-freeze, seal the tree including the four external-write "
            "rollback records, run readback/restore, refresh the second-seat results in evidence/09 (this review + "
            "ADVERSARIAL-CASES.json), write HANDOFF.md (activation state COMPOSITE_SHADOW, remaining conditions, guardrail data, "
            "process-pinned state semantics, reset procedure, external-write disclosure) and EXIT-GATE.json, then re-verify the "
            "subject digest."
        ),
        "repro": (
            "Probe R3-10D: seal entries 0, HANDOFF.md False, EXIT-GATE.json False. R3-08A: evidence/09 "
            "second_seat_independent_design.case_count == 56 (round2)."
        ),
        "recommendation": (
            "After the follow-up repairs and re-freeze: produce the seal archive incl. EW-01..EW-05 rollback/verification, run "
            "readback/restore, refresh evidence/09 second-seat block from this round3 output, write HANDOFF.md and EXIT-GATE.json, "
            "re-run the full 227-test suite with no tree mutation, and re-verify the REVIEW-SUBJECT digest."
        ),
    },
]


ROUND2_DISPOSITION = {
    "R2-F-01": {
        "status": "closed",
        "severity_round2": "blocking",
        "note": (
            "Shadow-window statistics are journal-anchored: ActivationGate.evaluate replays journal SHADOW_WINDOW_OBSERVATION rows "
            "whenever a journal is attached (activation_gate.py:161-214, 889-891), service.py journals a SHADOW_WINDOW_OBSERVATION "
            "on every observation/heartbeat (service.py:283-308) and builds the gate with journal=self.journal (service.py:141-145). "
            "Raw/unsigned, wrong-source and post-seal-tampered metrics are rejected (R3-01A/B/C); caller-supplied sealed forged "
            "metrics cannot satisfy a journal-attached gate (R3-01E/F, denominator 0 from the empty journal); the journal projection "
            "path legitimately satisfies 73h/60/95% and enables NARROW with caller metrics ignored (R3-01G/H); a tampered journal "
            "chain drops chain_ok to False and fails closed (R3-11A). Residual notes: R3-F-03 (journal=None test-only branch) and "
            "R3-F-05 (active guardrail does not re-check chain_ok)."
        ),
        "cases": ["R3-01A", "R3-01B", "R3-01C", "R3-01D", "R3-01E", "R3-01F", "R3-01G", "R3-01H", "R3-01I", "R3-01J", "R3-11A"],
    },
    "R2-F-02": {
        "status": "closed_with_minor_residual",
        "severity_round2": "major",
        "note": (
            "PC sleep registry is code-pinned (PINNED_PC_SLEEP_REGISTRY_SHA256 at activation_gate.py:32; load_sleep_declarations "
            "returns [] on digest mismatch at 118-131). Forged registry file is ignored and the exclusion is rejected with "
            "rejected_sleep_exclusions=1 (R3-02A); a mutated registry in the root adds PC_SLEEP_REGISTRY_DIGEST_MISMATCH (R3-02C); "
            "shipped registry is empty and equals the pin (R3-10E). Residual R3-F-02: evaluate(sleep_declarations=...) uses the "
            "caller list verbatim when the registry file is absent (R3-02B, in-process API only; service passes the pinned list)."
        ),
        "cases": ["R3-02A", "R3-02B", "R3-02C", "R3-10E"],
    },
    "R2-F-03": {
        "status": "partially_closed_residual_major",
        "severity_round2": "major",
        "note": (
            "Reported evasions are closed: FULL_ENFORCE_ACTIVATED_EXIT_SHADOW and CARD5_ENFORCE_MODE_ENABLED with payload {} now "
            "return hits=1 (R3-03A/B); criteria-listed names (R3-03C/D), structured full_enforce_enabled=true on an opaque name "
            "(R3-03E), malformed-timestamp fail-closed (R3-03G) and the authorization-record control (R3-03F) all behave; the real "
            "shared-receipt canary record is still ignored (R3-03N). Residual R3-F-01 (major): mode-transition names "
            "(CARD5_ENFORCE_MODE_SWITCHED/CHANGED with to_mode|mode=FULL, ENFORCE_MODE_FULL) are still missed, and a self-declared "
            "payload full_enforce_enabled=false or CANARY/LOW_RISK scope/mode still suppresses an enable-named activation outside "
            "the 4-name criteria list (R3-03H..M)."
        ),
        "cases": ["R3-03A", "R3-03B", "R3-03C", "R3-03D", "R3-03E", "R3-03F", "R3-03G", "R3-03H", "R3-03I", "R3-03J", "R3-03K", "R3-03L", "R3-03M", "R3-03N"],
    },
    "R2-F-04": {
        "status": "closed_with_documented_residual",
        "severity_round2": "minor",
        "note": (
            "ApprovalBoundary now requires an injected authority_verifier (approval.py:511-518, 1369-1376): a journaled "
            "L1_TRUST_UPGRADE with source='l1' stays untrusted with AUTHORITY_VERIFIER_UNAVAILABLE (R3-04A); verifier True yields "
            "trusted (R3-04B), False -> AUTHORITY_VERIFIER_REJECTED (R3-04C), exception -> AUTHORITY_VERIFIER_ERROR (R3-04D); "
            "daemon-sourced append is still rejected by the journal (R3-04E). Residual by design: the verifier and the source "
            "label remain in-process trust inputs - this is verifier-gated, not authenticated L1 provenance; must stay documented."
        ),
        "cases": ["R3-04A", "R3-04B", "R3-04C", "R3-04D", "R3-04E"],
    },
    "R2-F-05": {
        "status": "closed_with_minor_residual",
        "severity_round2": "minor",
        "note": (
            "Activation state carries state_digest plus a per-process HMAC (activation_gate.py:724-818). A hand-written NARROW "
            "state with a correct self-digest fails STATE_HMAC_INVALID with journal=None (R3-05A) and with an attacker-guessed HMAC "
            "(R3-05B); can_dispatch() is False in both. Residual R3-F-04: the key is per instance, so an enabled slice does not "
            "survive restart (R3-05E) and the shipped state fails integrity in a fresh process (R3-05F); fail-closed."
        ),
        "cases": ["R3-05A", "R3-05B", "R3-05D", "R3-05E", "R3-05F"],
    },
    "R2-F-06": {
        "status": "closed",
        "severity_round2": "minor",
        "note": (
            "Hand-written NARROW state plus a self-appended matching ACTIVATION_ENABLED journal row now fails with "
            "STATE_HMAC_INVALID even though the journal binding itself matches (R3-05C, journal_event_matched=true). The journal "
            "row is still appendable by any writer, but it can no longer mint a dispatchable state without the in-process HMAC key."
        ),
        "cases": ["R3-05C"],
    },
    "R2-F-07": {
        "status": "closed",
        "severity_round2": "minor",
        "note": (
            "enforce_state_snapshot filters to enforce-relevant events (activation_gate.py:555-570) and is used for the enable "
            "digest and the guardrail comparison. An unrelated RECONCILE_RESULT append leaves the slice active (R3-03O, snapshot "
            "length 0) while a real FULL_ENFORCE_ENABLED append freezes to COMPOSITE with dispatch_frozen=true and "
            "end_reason ENFORCE_STATE_CHANGED_DURING_GUARDRAIL (R3-03P)."
        ),
        "cases": ["R3-03O", "R3-03P"],
    },
    "R2-F-08": {
        "status": "closed",
        "severity_round2": "minor",
        "note": (
            "evidence/UNIT-TESTS-S2.txt now reads '227 passed, 112 subtests passed'; evidence/09-ADVERSARIAL-NEGATIVES.json "
            "full_unit_suite 227/112 and second_seat_independent_design.present=true with ref second-seat/ADVERSARIAL-CASES.json "
            "(R3-08A). Independent round3 run: 227 passed, 112 subtests, exit 0 (V3-02). Post-round3 refresh of the design block "
            "(still round2 56/48/8) is part of the pending post-review step R3-F-08."
        ),
        "cases": ["R3-08A"],
    },
    "R2-F-09": {
        "status": "closed_with_minor_residual",
        "severity_round2": "minor",
        "note": (
            "reset_latch requires an injected reset_verifier returning True (activation_gate.py:1174-1175): no verifier and a "
            "rejecting verifier keep the latch (R3-09A/B); an accepting verifier clears kill_switch_triggered/dispatch_frozen/"
            "end_reason and leaves mode COMPOSITE, enabled=false (R3-09C). Residual R3-F-07: the shipped service wires no "
            "reset_verifier, so the latch cannot be reset in-band (operability)."
        ),
        "cases": ["R3-09A", "R3-09B", "R3-09C"],
    },
    "R2-F-10": {
        "status": "pending_post_review_not_blocking_source_closure",
        "severity_round2": "pending",
        "note": (
            "seal/ has 0 entries, HANDOFF.md and EXIT-GATE.json are still absent (R3-10D). Same status as round1 F-14: produced "
            "after the source freeze; not counted in blocking/major/minor. Tracked as R3-F-08."
        ),
        "cases": ["R3-10D"],
    },
}


VERIFIED = [
    {
        "id": "V3-01",
        "item": (
            "REVIEW-SUBJECT digest independently recomputed from disk (independent re-implementation, no maker import): "
            "112 files, computed=sha256:14d1790629dc33d9a12aa03292cdf5b0d6c3f31a4247d509a4a6e8412f9f2361, "
            "recorded=sha256:14d1790629dc33d9a12aa03292cdf5b0d6c3f31a4247d509a4a6e8412f9f2361, match=True, missing=[], "
            "extra=[], changed=[]; recorded entries self-consistent with the recorded digest (True); claim_ceiling TEST_ENV_ONLY; "
            "host_authenticity_verified=false."
        ),
    },
    {
        "id": "V3-02",
        "item": (
            "Independent full pytest re-run with the bundled Python (PYTHONDONTWRITEBYTECODE=1, PYTHONUTF8=1, "
            "PYTHONPATH=segment2/src;segment2, -p no:cacheprovider, -o addopts=, basetemp in system temp): exit 0, "
            "'227 passed, 112 subtests passed in 7.35s'. Pre/post sha256+size+mtime snapshot of all 121 non-second-seat files "
            "(including state/activation-state.json, state/activation-last-evaluation.json, evidence/*, config/*) showed "
            "added=[], removed=[], changed=[]; subject digest re-verified true after the run."
        ),
    },
    {
        "id": "V3-03",
        "item": (
            "Round3 adversarial probe executed in-process inside system temp dirs: 51 cases, 26 attack/negative rejections, "
            "43 expectation_met, 8 expectation_unmet (R3-02B, R3-03H..M, R3-11B) mapped to findings R3-F-01/R3-F-02/R3-F-05; "
            "pre/post snapshot of the 121 files identical; subject digest unchanged. All re-run round2 repros are met."
        ),
    },
    {
        "id": "V3-04",
        "item": (
            "R2-F-01 closed: evaluate_shadow_window rejects unsealed metrics, wrong projection source and post-seal body tampering "
            "(R3-01A/B/C SHADOW_METRICS_UNAUTHENTICATED); authentic seal_shadow_metrics output is accepted by the pure evaluator "
            "(R3-01D); with a journal attached the gate ignores caller metrics (R3-01E/F denominator 0, details.shadow_metrics_source="
            "DAEMON_JOURNAL_PROJECTION); a journal carrying 60 observed WOs and 876 300s heartbeat samples over 73h yields "
            "denominator 60, window 73.0h, coverage 1.0 and enables NARROW with can_dispatch()=True (R3-01G/H); a chain-broken "
            "journal produces chain_ok=False and SHADOW_METRICS_UNAUTHENTICATED (R3-11A); service.py writes SHADOW_WINDOW_OBSERVATION "
            "and constructs the gate with journal=self.journal (R3-01I, service.py:141-145, 283-308, 413-425)."
        ),
    },
    {
        "id": "V3-05",
        "item": (
            "R2-F-02 closed: PINNED_PC_SLEEP_REGISTRY_SHA256 equals the shipped config/pc-sleep-declarations.json sha256 "
            "(ef1af926...036e, entries=[]); a forged registry in a temp root is ignored (loaded_entries=0) and the exclusion is "
            "rejected (rejected_sleep_exclusions=1, residual conditions HEARTBEAT_COVERAGE_LT_0.95 + "
            "UNDECLARED_OR_INVALID_PC_SLEEP_EXCLUSION_REJECTED_NOT_COUNTED) (R3-02A); a mutated registry in the fixture root "
            "adds PC_SLEEP_REGISTRY_DIGEST_MISMATCH (R3-02C). Residual evaluate(sleep_declarations=...) is R3-F-02."
        ),
    },
    {
        "id": "V3-06",
        "item": (
            "R2-F-03 reported evasions closed: FULL_ENFORCE_ACTIVATED_EXIT_SHADOW and CARD5_ENFORCE_MODE_ENABLED with payload {} "
            "return hits=1 (R3-03A/B); criteria names FULL_ENFORCE_ENABLED / ENFORCE_MODE_FULL_ACTIVATED hit (R3-03C/D); "
            "payload.full_enforce_enabled=true on an opaque event type hits (R3-03E); standing-authorization control and the real "
            "shared-receipt canary activation are ignored (R3-03F/N); malformed timestamp fails closed (R3-03G). Residual "
            "R3-F-01 (major) recorded with probes R3-03H..M."
        ),
    },
    {
        "id": "V3-07",
        "item": (
            "R2-F-04 closed: ApprovalBoundary(journal).trust_status() leaves an L1_TRUST_UPGRADE(source='l1') untrusted with "
            "AUTHORITY_VERIFIER_UNAVAILABLE (R3-04A); injected verifier True/False/raise give trusted / AUTHORITY_VERIFIER_REJECTED "
            "/ AUTHORITY_VERIFIER_ERROR (R3-04B/C/D); daemon-sourced append raises JournalPayloadRejected (R3-04E)."
        ),
    },
    {
        "id": "V3-08",
        "item": (
            "R2-F-05/F-06 closed: hand-written NARROW state (self-digest, no HMAC; and guessed HMAC; and journal-present with a "
            "self-appended matching ACTIVATION_ENABLED row) all fail STATE_HMAC_INVALID and can_dispatch()=False (R3-05A/B/C); "
            "the legitimate in-process enable path still yields state_integrity ok and can_dispatch()=True (R3-05D). Residual "
            "restart/evidence note is R3-F-04."
        ),
    },
    {
        "id": "V3-09",
        "item": (
            "R2-F-07 closed: an unrelated RECONCILE_RESULT append no longer changes the guardrail digest (R3-03O, snapshot len 0, "
            "slice stays NARROW_SLICE_ACTIVE); a real FULL_ENFORCE_ENABLED append freezes to COMPOSITE with dispatch_frozen=true "
            "and end_reason ENFORCE_STATE_CHANGED_DURING_GUARDRAIL (R3-03P)."
        ),
    },
    {
        "id": "V3-10",
        "item": (
            "R2-F-08 closed: evidence/UNIT-TESTS-S2.txt reports 227 passed / 112 subtests passed; evidence/09-ADVERSARIAL-NEGATIVES.json "
            "full_unit_suite 227/112 exit_code 0 and second_seat_independent_design.present=true with ref second-seat/ADVERSARIAL-CASES.json "
            "(R3-08A); matches the independent 227/112 run (V3-02)."
        ),
    },
    {
        "id": "V3-11",
        "item": (
            "R2-F-09 closed: reset_latch('OWNER-FAKE-RESET') without verifier returns LATCH_RESET_VERIFIER_REQUIRED_OR_REJECTED and "
            "keeps kill_switch_triggered/dispatch_frozen (R3-09A); rejecting verifier keeps the latch (R3-09B); accepting verifier "
            "clears the latch but leaves mode COMPOSITE_SHADOW, enabled=false, end_reason=null (R3-09C). Residual operability note R3-F-07."
        ),
    },
    {
        "id": "V3-12",
        "item": (
            "Honesty scan: recursive scan of evidence/governance/config/state/deliverables JSON found 0 artefacts claiming "
            "host_authenticity_verified/production_release/real_seat_dispatch_enabled/final_qualification == true (R3-10A); "
            "evidence/08-ACTIVATION-GATE.json is COMPOSITE_SHADOW, enabled=false, host_authenticity_verified=false, "
            "no_real_dispatch_enabled=true, 21 remaining conditions, state_integrity ok (R3-10B) with "
            "shadow_metrics_source CALLER_PROJECTION_REQUIRES_CODE_PIN_TEST_ONLY (see R3-F-06)."
        ),
    },
    {
        "id": "V3-13",
        "item": (
            "External-write register read-only check: EW-01..EW-05 all present, each carries rollback and verification; "
            "external_write_performed=true only for EW-04 (own config pin) and EW-05 (controlled isolated Orca dispatch attempt 3, "
            "rolled back, audit retained) (R3-10C). Round3 performed no external mutation, no real dispatch/approve/tailscale up/"
            "service registration/push/spend."
        ),
    },
    {
        "id": "V3-14",
        "item": (
            "Post-review state: seal/ 0 entries, HANDOFF.md false, EXIT-GATE.json false (R3-10D) - pending post-review, not a "
            "source-closure blocker. Shipped config pins match code (criteria 2d5a3207...0ea; sleep registry ef1af926...36e, "
            "entries []) (R3-10E)."
        ),
    },
]


def build_review(probe: dict) -> dict:
    now = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    summary = {k: probe[k] for k in (
        "case_count", "cases_rejected", "cases_expectation_met",
        "cases_expectation_unmet", "unmet_case_ids", "categories_covered")}
    counts = {"blocking": 0, "major": 0, "minor": 0}
    for f in FINDINGS:
        if f["severity"] in counts:
            counts[f["severity"]] += 1
    pending_count = sum(
        1 for f in FINDINGS if f["severity"] == "pending_post_review_not_blocking_source_closure")
    return {
        "schema": "TRACK1-S2-SECOND-SEAT-REVIEW/1",
        "review_round": 3,
        "reviewer_id": "second-seat-fresh-context-round3",
        "reviewer_mode": "FRESH_CONTEXT_READ_ONLY_SAME_MODEL_BOUNDED",
        "maker_checker_separate": True,
        "same_model_bounded": True,
        "subject_digest": SUBJECT_DIGEST,
        "subject_digest_verified": True,
        "subject_file_count": 112,
        "reviewed_at_utc": now,
        "verdict": "PASS_WITH_FINDINGS",
        "verdict_basis": (
            "No blocking finding remains: each round2 blocking/major/minor repro is closed or reduced as recorded in "
            "round2_disposition, and the source tree has no remaining direct gate/authorization bypass reachable from the "
            "shipped daemon path. One major residual (R3-F-01, enforce-detector coverage for mode-transition names and "
            "payload-declared exemptions) and six minor residuals (R3-F-02..R3-F-07) are recorded for follow-up; R3-F-08 "
            "(seal/HANDOFF/EXIT-GATE and evidence refresh) is a post-review mechanical step and is not counted."
        ),
        "blocking_count": counts["blocking"],
        "major_count": counts["major"],
        "minor_count": counts["minor"],
        "pending_post_review_count": pending_count,
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "findings": FINDINGS,
        "pending": [],
        "verified": VERIFIED,
        "adversarial_cases_ref": "second-seat/ADVERSARIAL-CASES.json",
        "adversarial_cases_round2_ref": "second-seat/ADVERSARIAL-CASES-ROUND2.json",
        "adversarial_probe_ref": "second-seat/review-round3/probe_adversarial_round3.py",
        "adversarial_probe_raw_ref": "second-seat/review-round3/probe-run.json",
        "adversarial_case_summary": summary,
        "round2_disposition": ROUND2_DISPOSITION,
        "round1_disposition_ref": "second-seat/round2-review.json#round1_disposition (F-01..F-19 all closed or residual-recorded; regression suite incl. s211/s212 = 227 passed / 112 subtests)",
        "scope_note": (
            "Read-only second-seat round3 (source closure recheck) of REVIEW-SUBJECT.json (112 files, digest "
            "sha256:14d1790629dc33d9a12aa03292cdf5b0d6c3f31a4247d509a4a6e8412f9f2361). Only files under second-seat/ were "
            "written (review-round3/**, ADVERSARIAL-CASES.json, round3-review.json, round3-review.md); no source/test/config/"
            "evidence/seal/state file was modified, and pytest plus all probes left the reviewed tree byte-identical (121-file "
            "sha256 snapshot before/after, plus digest re-verification). No real dispatch, approve, tailscale up, service "
            "registration, external push, spend, or canary/enforce mutation was performed. same-model bounded review: maker and "
            "checker are the same model family, so this is not an independent-host attestation and host_authenticity_verified "
            "remains false."
        ),
        "next_actions_required": [
            "Address major R3-F-01 (enforce detector: recognise ENFORCE + to_mode/mode/scope FULL transitions and stop letting "
            "self-declared full_enforce_enabled=false / CANARY|LOW_RISK payload values suppress enable-named activations outside "
            "the criteria list); add regression tests for R3-03H..M.",
            "Address or explicitly accept minors R3-F-02 (evaluate sleep_declarations argument), R3-F-03 (journal=None sealed "
            "caller metrics), R3-F-04 (process-pinned state HMAC restart semantics + evidence consistency), R3-F-05 (guardrail "
            "chain re-check), R3-F-06 (evidence/08 generated by journal-less drill), R3-F-07 (no reset_verifier in service).",
            "After re-freeze: seal/readback/restore incl. EW-01..EW-05 rollback records, refresh evidence/09 second-seat block "
            "from this round3 output, write HANDOFF.md and EXIT-GATE.json, re-run the 227-test suite without mutating the tree, "
            "re-verify the subject digest (closes R3-F-08 / F-14).",
        ],
    }


def build_markdown(review: dict, probe: dict) -> str:
    L = []
    a = L.append
    a("# Second-seat review — Round 3 (source closure recheck)")
    a("")
    a(f"- Reviewer: `{review['reviewer_id']}` ({review['reviewer_mode']}), maker_checker_separate=true, same_model_bounded=true")
    a(f"- Subject: `second-seat/REVIEW-SUBJECT.json`, {review['subject_file_count']} files, digest `{review['subject_digest']}` — verified match (V3-01)")
    a(f"- Reviewed at (UTC): {review['reviewed_at_utc']}")
    a(f"- Verdict: **{review['verdict']}** — blocking **{review['blocking_count']}**, major **{review['major_count']}**, minor **{review['minor_count']}**, pending post-review **{review['pending_post_review_count']}** (not counted)")
    a("- Claim ceiling: `TEST_ENV_ONLY`; host_authenticity_verified: `false` (same-model bounded review, not an independent-host attestation)")
    a("")
    a("## 1. Independent re-verification")
    a("")
    a("- **Digest**: independently recomputed from disk (own implementation, no maker import): 112 files, computed == recorded == `sha256:14d1790629dc33d9a12aa03292cdf5b0d6c3f31a4247d509a4a6e8412f9f2361`; missing/extra/changed = none; recorded entries self-consistent.")
    a("- **Full pytest** (bundled Python, PYTHONDONTWRITEBYTECODE=1, PYTHONUTF8=1, PYTHONPATH=segment2/src;segment2, `-p no:cacheprovider`, `-o addopts=`, basetemp in system temp): exit 0, **227 passed, 112 subtests passed in 7.35s**.")
    a("- **No tree mutation**: 121-file sha256+size+mtime snapshot before/after pytest and before/after probes → added=[], removed=[], changed=[]; digest re-verified identical after each run.")
    a("- **Probes**: 51 cases in `second-seat/review-round3/probe_adversarial_round3.py` (raw: `second-seat/review-round3/probe-run.json`, published: `second-seat/ADVERSARIAL-CASES.json`); all mutation confined to temp dirs; 26 attack/negative rejections, 43 expectation_met, 8 expectation_unmet mapped to findings.")
    a("")
    a("## 2. Round-2 findings disposition")
    a("")
    a("| R2 finding | R2 severity | R3 status | Evidence (cases) |")
    a("|---|---|---|---|")
    for key, d in review["round2_disposition"].items():
        cases = ", ".join(d["cases"]) if d["cases"] else "—"
        a(f"| {key} | {d['severity_round2']} | {d['status']} | {cases} |")
    a("")
    a("Key confirmations:")
    a("")
    a("- **R2-F-01 closed** — shadow statistics are journal-anchored. `evaluate_shadow_window` rejects raw/unsigned, wrong-source and post-seal-tampered metrics (R3-01A/B/C); a journal-attached `ActivationGate.evaluate` ignores caller metrics (R3-01E/F, denominator 0) and replays only journal `SHADOW_WINDOW_OBSERVATION` rows (`activation_gate.py:161-214, 889-891`); a journal with 60 observed WOs + 876 300s heartbeat samples over 73h yields coverage 1.0 and enables NARROW with `can_dispatch()=True` (R3-01G/H); a chain-broken journal fails closed (R3-11A); `service.py:283-308` journals an observation every run and `service.py:141-145` passes `journal=self.journal`.")
    a("- **R2-F-02 closed** — `config/pc-sleep-declarations.json` sha256 equals code pin `PINNED_PC_SLEEP_REGISTRY_SHA256` (`activation_gate.py:32,118-131`); forged registry ignored (R3-02A); mutated registry adds `PC_SLEEP_REGISTRY_DIGEST_MISMATCH` (R3-02C).")
    a("- **R2-F-03 reported evasions closed, residual major** — `FULL_ENFORCE_ACTIVATED_EXIT_SHADOW` and `CARD5_ENFORCE_MODE_ENABLED` (payload `{}`) now hit (R3-03A/B); criteria names, `full_enforce_enabled=true`, authorization control, canary control, malformed-timestamp fail-closed all good (R3-03C..G, R3-03N). Residual R3-F-01 below.")
    a("- **R2-F-04 closed** — `ApprovalBoundary` requires an injected `authority_verifier` (`approval.py:511-518, 1369-1376`): default boundary leaves `source='l1'` untrusted with `AUTHORITY_VERIFIER_UNAVAILABLE` (R3-04A); True/False/raise → trusted / `AUTHORITY_VERIFIER_REJECTED` / `AUTHORITY_VERIFIER_ERROR` (R3-04B/C/D); daemon source still rejected (R3-04E).")
    a("- **R2-F-05/F-06 closed** — state carries digest + per-process HMAC (`activation_gate.py:724-818`); hand-written NARROW states (no HMAC, guessed HMAC, or matching self-appended `ACTIVATION_ENABLED`) all fail `STATE_HMAC_INVALID`, `can_dispatch()=False` (R3-05A/B/C); legitimate in-process enable still works (R3-05D).")
    a("- **R2-F-07 closed** — `enforce_state_snapshot` only includes enforce-relevant events; unrelated shared-receipt append no longer freezes (R3-03O) while a real `FULL_ENFORCE_ENABLED` append freezes to COMPOSITE with `ENFORCE_STATE_CHANGED_DURING_GUARDRAIL` (R3-03P).")
    a("- **R2-F-08 closed** — `evidence/UNIT-TESTS-S2.txt` = 227 passed / 112 subtests; `evidence/09-ADVERSARIAL-NEGATIVES.json` 227/112 and `second_seat_independent_design.present=true` (R3-08A), matching the independent run.")
    a("- **R2-F-09 closed** — `reset_latch` requires a verifier (`activation_gate.py:1174-1175`); no/rejecting verifier keep the latch (R3-09A/B); accepting verifier clears latches but stays COMPOSITE (R3-09C).")
    a("- **R2-F-10** — seal/HANDOFF/EXIT-GATE still absent (R3-10D): pending post-review, not a source-closure blocker.")
    a("")
    a("## 3. Remaining findings")
    a("")
    for f in review["findings"]:
        a(f"### {f['id']} — {f['severity']} — {f['title']}")
        a("")
        a(f"- Round-2 link: {f['round2_ref']}")
        a("- Files: " + "; ".join(f"`{x}`" for x in f["files"]))
        if f["case_refs"]:
            a("- Cases: " + ", ".join(f["case_refs"]))
        a(f"- Impact: {f['impact']}")
        a(f"- Repro: {f['repro']}")
        a(f"- Recommendation: {f['recommendation']}")
        a("")
    a("## 4. Evidence / governance spot checks")
    a("")
    a("- Honesty scan: no evidence/governance/config/state/deliverables JSON claims `host_authenticity_verified`, `production_release`, `real_seat_dispatch_enabled` or `final_qualification` = true (R3-10A).")
    a("- `evidence/08-ACTIVATION-GATE.json`: COMPOSITE_SHADOW, enabled=false, host_authenticity_verified=false, no_real_dispatch_enabled=true, 21 remaining conditions (R3-10B); note `shadow_metrics_source=CALLER_PROJECTION_REQUIRES_CODE_PIN_TEST_ONLY` → R3-F-06.")
    a("- `governance/EXTERNAL-WRITES-RESULTS.json`: EW-01..EW-05 present, each with rollback + verification; `external_write_performed=true` only for EW-04 and EW-05 (R3-10C).")
    a("- Post-review step (R3-F-08): seal/readback/restore incl. EW rollback records, refresh evidence/09 second-seat block (still round-2 56/48/8), HANDOFF.md, EXIT-GATE.json, re-verify digest.")
    a("")
    a("## 5. Scope / integrity statement")
    a("")
    a(review["scope_note"])
    a("")
    return "\n".join(L) + "\n"


def main() -> int:
    probe = load_probe()
    review = build_review(probe)
    # Publish probe results as second-seat/ADVERSARIAL-CASES.json
    (SECOND / "ADVERSARIAL-CASES.json").write_text(
        json.dumps(probe, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (SECOND / "round3-review.json").write_text(
        json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (SECOND / "round3-review.md").write_text(
        build_markdown(review, probe), encoding="utf-8")
    print(json.dumps({
        "verdict": review["verdict"],
        "blocking": review["blocking_count"],
        "major": review["major_count"],
        "minor": review["minor_count"],
        "pending_post_review": review["pending_post_review_count"],
        "cases": probe["case_count"],
        "met": probe["cases_expectation_met"],
        "unmet": probe["cases_expectation_unmet"],
        "unmet_ids": probe["unmet_case_ids"],
    }, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
