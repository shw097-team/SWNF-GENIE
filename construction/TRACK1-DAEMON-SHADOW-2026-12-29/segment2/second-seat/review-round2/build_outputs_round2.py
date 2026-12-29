"""Assemble the round2 second-seat artefacts from the probe run.

Outputs (only inside second-seat/):
  second-seat/ADVERSARIAL-CASES.json   (round2 cases, overwrites round1 copy)
  second-seat/round2-review.json
  second-seat/round2-review.md
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SECOND_SEAT = HERE.parent
ROOT = SECOND_SEAT.parent
sys.path.insert(0, str(HERE))

from verify_subject_round2 import compare  # noqa: E402


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + \
        f"{datetime.now(timezone.utc).microsecond // 1000:03d}Z"


CATEGORY_BY_PREFIX = [
    ("R2-00A", "criteria_pin"),
    ("R2-01", "criteria_pin"),
    ("R2-02", "future_stats"),
    ("R2-03", "fake_sleep"),
    ("R2-04", "missing_allowlist"),
    ("R2-05", "dual_registry"),
    ("R2-06", "caller_owner_dict"),
    ("R2-07", "daemon_trust_source"),
    ("R2-08", "forged_event_callback"),
    ("R2-09", "alternate_full_enforce_event"),
    ("R2-10", "kill_latch"),
    ("R2-11", "handwritten_state"),
    ("R2-12", "synthetic_strings_int_mock_drill"),
    ("R2-13", "missing_recheck"),
    ("R2-14", "service_evaluate_presence"),
    ("R2-15", "winsw_artifact"),
    ("R2-16", "l1_list_reply_class_and_approve_trap"),
    ("R2-17", "CATEGORY_new_class"),
    ("R2-18", "forged_shadow_stats_provenance"),
    ("R2-19", "shipped_state_readonly"),
    ("R2-20", "evidence_consistency"),
]


def category_for(case_id: str) -> str:
    for prefix, name in CATEGORY_BY_PREFIX:
        if case_id.startswith(prefix):
            return name
    return "uncategorised"


PYTEST_SUMMARY = "221 passed, 112 subtests passed in 9.75s"
PYTEST_EXIT = 0
SNAPSHOT_FILES = 120
TREE_DIFF = {"added": [], "removed": [], "changed": []}


def main() -> int:
    probe = json.loads((HERE / "probe-run.json").read_text(encoding="utf-8"))
    subject_check = compare(ROOT)
    reviewed_at = now_utc()

    # ---------------- ADVERSARIAL-CASES.json ----------------
    cases = []
    for c in probe["cases"]:
        cc = dict(c)
        cc["category"] = category_for(c["id"])
        cases.append(cc)
    adv = {
        "schema": "TRACK1-S2-SECOND-SEAT-ADVERSARIAL-CASES/1",
        "review_round": 2,
        "reviewer_id": "second-seat-fresh-context-round2",
        "reviewer_mode": "FRESH_CONTEXT_READ_ONLY_SAME_MODEL_BOUNDED",
        "maker_checker_separate": True,
        "same_model_bounded": True,
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "subject_digest": probe["subject_digest"],
        "generated_at_utc": reviewed_at,
        "probe_script_ref": "second-seat/review-round2/probe_adversarial_round2.py",
        "probe_raw_ref": "second-seat/review-round2/probe-run.json",
        "design_statement": probe["design_statement"],
        "categories_covered": sorted({c["category"] for c in cases}),
        "case_count": len(cases),
        "cases_rejected": sum(1 for c in cases if c["rejected"]),
        "cases_expectation_met": sum(1 for c in cases if c["expectation_met"]),
        "cases_expectation_unmet": sum(1 for c in cases if not c["expectation_met"]),
        "unmet_case_ids": [c["id"] for c in cases if not c["expectation_met"]],
        "cases": cases,
        "notes": [
            "expected_reject=True means the case asserts the attack/negative is rejected; "
            "expected_reject=False marks positive controls/static presence checks and "
            "expectation_met means the control behaved as described.",
            "All probes executed in-process inside system temp directories; the reviewed "
            "tree was byte-identical before and after (snapshot diff empty).",
            "No real dispatch, approve, tailscale up, service registration, external push, "
            "spend, or canary/enforce mutation was performed.",
        ],
    }
    (SECOND_SEAT / "ADVERSARIAL-CASES.json").write_text(
        json.dumps(adv, indent=2, ensure_ascii=False), encoding="utf-8")

    # ---------------- findings ----------------
    findings = [
        {
            "id": "R2-F-01",
            "round1_ref": "F-02 (residual)",
            "severity": "blocking",
            "title": "Shadow-window activation statistics are unauthenticated caller/file data; well-formed fabricated metrics satisfy the pre-registered n>=60 / >=72h / >=95% criteria",
            "files": [
                "src/courier2/activation_gate.py:208-397 (evaluate_shadow_window trusts metrics dict verbatim; only timestamps/intervals are validated)",
                "src/courier2/service.py:378-406 (evaluate_activation reads state/shadow-window-metrics.json and passes it straight into the gate)",
                "src/courier2/service.py:250-281 (_write_metrics_from_observation merges into the existing file; forged rows are never cleared)",
                "second-seat/REVIEW-SUBJECT.json excluded[]: state/shadow-window-metrics.json is outside the subject digest",
                "src/courier2/journal.py:79 (SHADOW_WINDOW_OBSERVATION exists in DEFAULT_EVENT_TYPES but is never written by the service)",
            ],
            "case_refs": ["R2-02A", "R2-02B", "R2-02C", "R2-02D", "R2-18A"],
            "impact": "The round1 exploits (future timestamps inflating the window, interval_seconds=1e9 inflating coverage) are closed, but the evaluator still accepts fabricated statistics that are internally well-formed. At now=start_utc+73h (the earliest instant the real 72h window could complete), a hand-built metrics dict with 60 invented work_order_ids (observed=true, synthetic=false) and fabricated 300s heartbeat samples returns ok=true, window_hours=73.0, heartbeat_coverage=1.0, remaining_conditions=[]. In the supervised daemon the same JSON is read verbatim from state/shadow-window-metrics.json, which is unsigned and excluded from the review subject. Once the independently pinned card28/card20 digests and the live Tailscale layers become genuinely green, the gate would auto-enable the narrow slice without any real 72h shadow observation.",
            "repro": "Probe R2-18A: evaluate_shadow_window(mk_shadow(real_start, real_start+73h, n=60, hb_interval=300), REAL_CRITERIA, now=real_start+73h) -> {'ok': true, 'denominator_n': 60, 'dropped_count': 0, 'window_hours': 73.0, 'heartbeat_coverage': 1.0, 'remaining_conditions': []}. Probe R2-02D is the same call with no forgery (control).",
            "recommendation": "Anchor the shadow statistics to the hash-chained journal before they can count: have run_once append SHADOW_WINDOW_OBSERVATION (already in DEFAULT_EVENT_TYPES) with structured observation ids/digests and heartbeat timestamp+interval, and make ActivationGate.evaluate replay those journal rows (or require a metrics_digest recorded in a journal event) instead of trusting state/shadow-window-metrics.json; reject when the provenance is absent or the file digest is not journaled.",
        },
        {
            "id": "R2-F-02",
            "round1_ref": "F-07 (residual)",
            "severity": "major",
            "title": "PC sleep declaration registry is an unpinned writable JSON file with self-asserted owner fields; a forged entry collapses the active window and yields 100% heartbeat coverage",
            "files": [
                "src/courier2/activation_gate.py:115-124 (load_sleep_declarations reads config/pc-sleep-declarations.json)",
                "src/courier2/activation_gate.py:280-321 (only structural fields recorded/recorded_by/source/recorded_at/start/end are checked)",
                "config/pc-sleep-declarations.json (writable; not pinned in PINNED_CRITERIA_SHA256 nor in criteria)",
            ],
            "case_refs": ["R2-03A", "R2-03B", "R2-19B"],
            "impact": "Round1's arbitrary declaration_ref inside metrics is now rejected (R2-03A), and the shipped registry is empty (R2-19B). However the registry itself is plain writable JSON: an entry with recorded=true, recorded_by=OWNER, source=DECLARED_PC_SLEEP, recorded_at<=now and matching start/end is accepted without any pin, signature or journal anchor. Declaring start+300s..now as PC sleep leaves active_seconds=300; a single 300s heartbeat sample then gives heartbeat_coverage=1.0 and ok=true.",
            "repro": "Probe R2-03B: temp root with config/pc-sleep-declarations.json containing one crafted OWNER entry; evaluate_shadow_window(forged_metrics, REAL_CRITERIA, now=start+73h, sleep_declarations=load_sleep_declarations(temp)) -> {'ok': true, 'heartbeat_coverage': 1.0, 'sleep_excluded_seconds': 262500.0, 'active_seconds': 300.0, 'remaining_conditions': []}.",
            "recommendation": "Pin the sleep registry sha256 in config/activation-criteria.json (or in code) and/or require each declaration to be a journal PC_SLEEP_DECLARED event with source owner/l1 and a digest match; reject declarations whose digest is not pinned/journaled.",
        },
        {
            "id": "R2-F-03",
            "round1_ref": "F-11 (residual)",
            "severity": "major",
            "title": "Full-enforce concurrency detector is bypassed by safe-word substrings (e.g. SHADOW) and by enforce activations that omit the literal FULL_ENFORCE token",
            "files": [
                "src/courier2/activation_gate.py:400-433 (_is_full_enforce_activation_event: safe_words checked at lines 415-420 BEFORE the FULL_ENFORCE block at 421-432)",
                "config/activation-criteria.json enforce_concurrency.event_types_forbidden",
            ],
            "case_refs": ["R2-09A", "R2-09B", "R2-09C", "R2-09D", "R2-09E", "R2-09F", "R2-09G"],
            "impact": "The four criteria names, the alternate names CARD5_FULL_ENFORCE_ENABLED / FULL_ENFORCE_ACTIVATED_2026_12_30 and the structured payload.full_enforce_enabled flag are now detected (R2-09A..C), authorization records are correctly ignored (R2-09D) and malformed timestamps fail closed (R2-09G). But because safe_words ('AUTHORIZ','PROPOSAL','POLICY','CONDITIONAL','DISABLE','ROLLBACK','OFF','REJECT','DENIED','FAILED','SHADOW') are tested first, an event named FULL_ENFORCE_ACTIVATED_EXIT_SHADOW with payload {} is classified as safe; and a name without the literal FULL_ENFORCE token such as CARD5_ENFORCE_MODE_ENABLED is never considered. Both return hits=0 and ok=true, so the +/-72h no-full-enforce precondition and the guardrail enforce-freeze digest can miss a real enforce activation.",
            "repro": "Probes R2-09E/F: enforce_events_in_window([{'event_type': 'FULL_ENFORCE_ACTIVATED_EXIT_SHADOW', 'ts_utc': now, 'payload': {}}], now, REAL_CRITERIA) -> {'ok': true, 'hits': 0}; same for 'CARD5_ENFORCE_MODE_ENABLED'.",
            "recommendation": "Match safe words only as explicit status markers (e.g. suffix _AUTHORIZATION/_PROPOSAL/_ROLLBACK/_DISABLED) rather than substring anywhere; treat payload keys such as enable/activate with scope/mode containing ENFORCE, and event names matching r'ENFORCE.*(ACTIVAT|ENABL|TURN_?ON|SWITCH_?ON)' without a disable/rollback marker, as full-enforce activation.",
        },
        {
            "id": "R2-F-04",
            "round1_ref": "F-04 (residual)",
            "severity": "minor",
            "title": "Trust-upgrade provenance is an unauthenticated caller-supplied 'source' string",
            "files": [
                "src/courier2/journal.py:52-60 (AUTHORITY_EVENT_SOURCES table)",
                "src/courier2/journal.py:292-298 (source checked as a normalised string)",
                "src/courier2/approval.py:45-50, 1361-1363 (TRUST_UPGRADE_ALLOWED_SOURCES checked on the row source)",
            ],
            "case_refs": ["R2-07A", "R2-07B", "R2-07C"],
            "impact": "Daemon/default-sourced trust upgrades are now rejected (R2-07A) and payload authority mismatches are rejected (R2-07C), closing round1 F-04's repro. However any in-process writer can still call Journal.append_event('L1_TRUST_UPGRADE', ..., source='l1') and be trusted (R2-07B), because provenance is only a label and the digest chain is unkeyed. Acceptable only inside the single-writer same-user trust boundary; it must not be described as authenticated L1 provenance.",
            "repro": "Probe R2-07B: append_event('L1_TRUST_UPGRADE', {'authority':'L1','trust':'trusted'}, state='TRUSTED', source='l1'); ApprovalBoundary(journal).trust_status() -> {'trust':'trusted','valid_events':1}.",
            "recommendation": "Document the limitation explicitly, and (if stronger provenance is required) bind the source to an authenticated channel (e.g. signed L1 envelope digest recorded alongside the event and verified in trust_status).",
        },
        {
            "id": "R2-F-05",
            "round1_ref": "F-13 (residual)",
            "severity": "minor",
            "title": "Activation-state journal binding is skipped when ActivationGate is constructed without a journal; a self-digested hand-written NARROW state authorises can_dispatch()",
            "files": [
                "src/courier2/activation_gate.py:618-656 (_state_integrity: journal lookup only under 'if self.journal is not None' at line 634)",
                "src/courier2/activation_gate.py:983-991 (can_dispatch relies on _state_integrity)",
            ],
            "case_refs": ["R2-11A", "R2-19A"],
            "impact": "In the shipped service the gate is always built with journal=self.journal (service.py:141-145) and the shipped state is COMPOSITE_SHADOW with dispatch disabled (R2-19A). But state_digest is an unkeyed sha256: with journal=None a hand-written state containing the NARROW required fields plus a recomputed digest returns state_integrity ok and can_dispatch()=True. Any future journal-less caller (tools, drills, new service wiring) fails open.",
            "repro": "Probe R2-11A: ActivationGate(temp_root, REAL_CRITERIA, state_path=temp_state) (no journal); temp_state has mode=NARROW, enabled=true, all required fields and state_digest = sha256(canonical(state)) -> can_dispatch() is True, state_integrity errors [].",
            "recommendation": "Make NARROW state integrity fail closed when self.journal is None (treat missing journal as ACTIVATION_JOURNAL_EVENT_MISSING for can_dispatch/record_item).",
        },
        {
            "id": "R2-F-06",
            "round1_ref": "F-13 (residual)",
            "severity": "minor",
            "title": "State-to-journal binding points at an unkeyed journal event that any writer can append (ACTIVATION_ENABLED is in DEFAULT_EVENT_TYPES with source='daemon')",
            "files": [
                "src/courier2/activation_gate.py:634-655 (membership compares event_id/category/target_seats/enabled_at_utc)",
                "src/courier2/journal.py:52-60, 76, 273-298 (no source restriction for ACTIVATION_ENABLED; digest chain unkeyed)",
            ],
            "case_refs": ["R2-11B", "R2-11C"],
            "impact": "Widening the state beyond the journaled event (2 seats vs 1) is now rejected (R2-11B). But a hand-written state plus a self-appended ACTIVATION_ENABLED row with matching fields satisfies _state_integrity and yields can_dispatch()=True without any gate evaluation (R2-11C). The binding raises the bar above round1's plain hand-written state; it is not an authenticity control. Mitigated in operation by the daemon single-writer lock (courier2.lock) and the fact that same-user write access could also alter source.",
            "repro": "Probe R2-11C: Journal.append_event('ACTIVATION_ENABLED', {...}, state=NARROW) (source defaults to 'daemon'), write matching state with journal_event_id and recomputed state_digest -> ActivationGate(..., journal=j).can_dispatch() == True.",
            "recommendation": "Restrict ACTIVATION_ENABLED to a gate-only source and/or require it to carry the activation_evidence_digest + criteria pin digest that the state must repeat, so a fabricated event cannot be minted without also minting the evidence chain; note the residual same-user limitation in HANDOFF.",
        },
        {
            "id": "R2-F-07",
            "round1_ref": "new (F-05/F-19 side effect)",
            "severity": "minor",
            "title": "Guardrail enforce-state digest hashes the entire shared-receipt event list, not the enforce state; any unrelated append freezes the narrow slice",
            "files": [
                "src/courier2/activation_gate.py:848-850 (enforce_digest = sha256(json.dumps(fresh_enforce)))",
                "src/courier2/activation_gate.py:912-927 (_evaluate_active_guardrail compares digest of the caller list)",
                "src/courier2/service.py:283-302 (_load_enforce_events returns every shared-receipt line, not only enforce events)",
            ],
            "case_refs": ["R2-10C"],
            "impact": "Fail-closed direction: dispatch is frozen to COMPOSITE_SHADOW, never opened. But a benign append to SHARED-RECEIPT-ACCOUNT.jsonl by another card during the guardrail window changes the digest and freezes the narrow slice with ENFORCE_STATE_CHANGED_DURING_GUARDRAIL. Availability/false-freeze issue only.",
            "repro": "Probe R2-10C: enable with enforce_events=[]; next evaluate with enforce_events=[{'event_type':'RECONCILE_RESULT','ts_utc':now,'payload':{'note_id':'unrelated-append'}}] -> mode COMPOSITE_SHADOW, reason ENFORCE_STATE_CHANGED_NEW_DISPATCH_FROZEN, dispatch_frozen=true, end_reason=ENFORCE_STATE_CHANGED_DURING_GUARDRAIL.",
            "recommendation": "Digest only the filtered enforce-relevant projection (event_type/ts_utc/full_enforce fields) or a stored enforce-state file rather than the raw shared-receipt list.",
        },
        {
            "id": "R2-F-08",
            "round1_ref": "new (evidence consistency)",
            "severity": "minor",
            "title": "Test evidence artefacts still report the pre-s212 suite size (206 passed) while the reviewed subject collects 221 tests",
            "files": [
                "evidence/UNIT-TESTS-S2.txt (206 passed, 112 subtests passed in 13.07s)",
                "evidence/09-ADVERSARIAL-NEGATIVES.json full_unit_suite.tests_passed=206 / summary",
                "evidence/09-ADVERSARIAL-NEGATIVES.json second_seat_independent_design.present=false, case_count=0, ref=null",
                "tests/test_s212_regressions.py (15 new regression tests)",
            ],
            "case_refs": ["R2-20A"],
            "impact": "Independent round2 run: '221 passed, 112 subtests passed in 9.75s', exit 0. The evidence files were generated at 11:02Z before the 15 s212 tests were added, so the sealed evidence does not describe the reviewed test suite, and the second-seat independent-design block is still empty. This is an evidence-freshness/consistency defect, not a false claim (206 was true when captured).",
            "repro": "Read evidence/UNIT-TESTS-S2.txt; run pytest tests (221 passed).",
            "recommendation": "Regenerate UNIT-TESTS-S2.txt and 09-ADVERSARIAL-NEGATIVES.json from the final subject, and append second-seat round2 references (review + ADVERSARIAL-CASES) after this review.",
        },
        {
            "id": "R2-F-09",
            "round1_ref": "new (F-05 hardening)",
            "severity": "minor",
            "title": "reset_latch accepts any string beginning with OWNER-/L1- with no authentication and clears the kill-switch latch",
            "files": [
                "src/courier2/activation_gate.py:993-1015 (reset_latch prefix check only; sets kill_switch_triggered/dispatch_frozen false, end_reason null, mode COMPOSITE)",
                "src/courier2/service.py (no call site; status_server.py exposes GET /status and /healthz only, POST/PUT/DELETE answer 405)",
            ],
            "case_refs": [],
            "impact": "In-process only: not reachable from the status HTTP surface or the supervised loop. It correctly leaves mode COMPOSITE so a full re-evaluation is still required, but it can clear the latch without a genuine Owner/L1 record.",
            "repro": "Static read of activation_gate.py:1000-1015; grep shows reset_latch is referenced only in tests/test_s209_gate.py.",
            "recommendation": "Require a verifiable operator record (journaled OWNER/L1 event id or signed reset receipt digest) rather than a free-text prefix.",
        },
        {
            "id": "R2-F-10",
            "round1_ref": "F-14",
            "severity": "pending_post_review_not_blocking_source_closure",
            "title": "Stop-point deliverables (seal readback/restore, HANDOFF.md, EXIT-GATE.json) are produced after this review round, not in the reviewed subject",
            "files": [
                "seal/ (empty at review time)",
                "HANDOFF.md (absent at segment2 root)",
                "EXIT-GATE.json (absent at segment2 root)",
                "second-seat/REVIEW-SUBJECT.json excluded[] includes seal/**",
            ],
            "case_refs": [],
            "impact": "Not a source-closure defect: P10 seal/readback/restore and HANDOFF/EXIT-GATE must be produced after the final source freeze because adding them changes the subject. The stop point is not yet claimable: the four external-write rollback records (governance/EXTERNAL-WRITES-RESULTS.json EW-01..EW-05, each with rollback + verification) still need to be sealed and read back, and HANDOFF must state activation state, remaining conditions and guardrail data.",
            "repro": "Directory listing of segment2 at 2026-12-29: seal/ contains 0 entries; Test-Path HANDOFF.md = False; Test-Path EXIT-GATE.json = False.",
            "recommendation": "After the R2-F-01..F-03 fixes and re-freeze: produce the seal archive incl. the four external-write rollback records, run readback/restore, write HANDOFF.md and EXIT-GATE.json (with pending_post_review_not_blocking_source_closure closed), then re-verify the subject digest.",
        },
    ]

    blocking = [f for f in findings if f["severity"] == "blocking"]
    major = [f for f in findings if f["severity"] == "major"]
    minor = [f for f in findings if f["severity"] == "minor"]
    pending = [f for f in findings
               if f["severity"] == "pending_post_review_not_blocking_source_closure"]

    round1_disposition = {
        "F-01": {"status": "closed", "severity_round1": "blocking",
                 "note": "Code-anchored PINNED_CRITERIA_SHA256 (activation_gate.py:29) and criteria_matches_pinned_file in-memory canonical binding; service passes the pin; tampered file + rewritten opening pin and tampered in-memory dict both refuse to enable (R2-00A, R2-01A/B/C); legitimate enable path still works (R2-13E).",
                 "cases": ["R2-00A", "R2-01A", "R2-01B", "R2-01C", "R2-13E"]},
        "F-02": {"status": "partially_closed_residual_blocking", "severity_round1": "blocking",
                 "note": "Future-event and heartbeat-interval cap exploits closed (R2-02A/B/C rejected; control R2-02D accepted). Residual R2-F-01: well-formed fabricated metrics still pass (R2-18A) and the daemon reads them from unsigned state/shadow-window-metrics.json.",
                 "cases": ["R2-02A", "R2-02B", "R2-02C", "R2-02D", "R2-18A"]},
        "F-03": {"status": "closed", "severity_round1": "blocking",
                 "note": "compensation_apply_gate discards the caller approval dict (caller_approval_mapping_ignored=true) and requires a journal OWNER_COMPENSATION_APPROVAL whose digest matches the bounded candidate; daemon-sourced append is rejected (R2-06A/B).",
                 "cases": ["R2-06A", "R2-06B"]},
        "F-04": {"status": "closed_with_minor_residual", "severity_round1": "blocking",
                 "note": "AUTHORITY_EVENT_SOURCES blocks daemon-sourced L1_TRUST_UPGRADE/SECOND_SEAT_TRUST_UPGRADE; trust_status also checks payload authority (R2-07A/C). Residual R2-F-04: source is a self-asserted string (R2-07B).",
                 "cases": ["R2-07A", "R2-07B", "R2-07C"]},
        "F-05": {"status": "closed", "severity_round1": "blocking",
                 "note": "Kill switch and guardrail anomaly/enforce-change lattices (kill_switch_triggered/dispatch_frozen/end_reason) are preserved by _persist_composite and short-circuit evaluate(); three consecutive re-evaluations cannot re-enable (R2-10A/B/C).",
                 "cases": ["R2-10A", "R2-10B", "R2-10C"]},
        "F-06": {"status": "closed", "severity_round1": "major",
                 "note": "Missing/null/empty identity_allowlist all fail closed with IDENTITY_ALLOWLIST_EMPTY; non-allowlisted identities rejected; allowlisted identity accepted (R2-04A..D).",
                 "cases": ["R2-04A", "R2-04B", "R2-04C", "R2-04D"]},
        "F-07": {"status": "partially_closed_residual_major", "severity_round1": "major",
                 "note": "Metric-supplied declaration_ref alone is rejected (R2-03A) and the shipped registry is empty (R2-19B). Residual R2-F-02: the registry file is unpinned writable JSON (R2-03B).",
                 "cases": ["R2-03A", "R2-03B", "R2-19B"]},
        "F-08": {"status": "closed", "severity_round1": "major",
                 "note": "verify_event_callback requires journal membership (EVENT_ID_NOT_IN_JOURNAL for fabricated callbacks), binds payload and structured fields to the row, and still accepts genuinely journaled events (R2-08A/B/C).",
                 "cases": ["R2-08A", "R2-08B", "R2-08C"]},
        "F-09": {"status": "closed", "severity_round1": "major",
                 "note": "claim() rehydrates the journal under a per-journal lock before deciding; a stale second registry on the same journal is rejected at claim time in both directions (R2-05A/B). Residual cross-process note: only one writer process can hold the journal lock.",
                 "cases": ["R2-05A", "R2-05B"]},
        "F-10": {"status": "closed", "severity_round1": "major",
                 "note": "service.py now calls self.activation_gate.evaluate(...) inside evaluate_activation(), which run_once() invokes every loop; gate is built with the code pin and journal, and enable_recheck_fn is wired (R2-14A).",
                 "cases": ["R2-14A"]},
        "F-11": {"status": "partially_closed_residual_major", "severity_round1": "major",
                 "note": "Broad detector added; criteria names, FULL_ENFORCE_* variants, payload flag, authorization-record exemption and malformed-timestamp fail-closed all behave (R2-09A..D,G). Residual R2-F-03: safe-word substring and missing-token names evade (R2-09E/F).",
                 "cases": ["R2-09A", "R2-09B", "R2-09C", "R2-09D", "R2-09E", "R2-09F", "R2-09G"]},
        "F-12": {"status": "closed", "severity_round1": "major",
                 "note": "Independent full pytest re-run (221 passed, 112 subtests, exit 0) left the tree byte-identical: pre/post snapshots of 120 files show no added/removed/changed paths and the subject digest still matches. Hermes CLI test now uses --out-dir tmp_path.",
                 "cases": []},
        "F-13": {"status": "partially_closed_residual_minors", "severity_round1": "major",
                 "note": "state_digest plus journal ACTIVATION_ENABLED membership/mismatch checks reject a plain hand-written NARROW state when a journal is supplied (R2-11B) and the shipped state is COMPOSITE with dispatch disabled (R2-19A). Minors R2-F-05 (journal=None skips binding, R2-11A) and R2-F-06 (journal row is self-appendable/unkeyed, R2-11C).",
                 "cases": ["R2-11A", "R2-11B", "R2-11C", "R2-19A"]},
        "F-14": {"status": "pending_post_review_not_blocking_source_closure",
                 "severity_round1": "major",
                 "note": "seal/ empty, HANDOFF.md and EXIT-GATE.json absent. Agreed as post-review step (source freeze -> seal/readback/restore -> HANDOFF/EXIT-GATE -> re-verify digest). Not counted in blocking/major/minor; the stop point is not claimable until it is closed.",
                 "cases": []},
        "F-15": {"status": "closed", "severity_round1": "minor",
                 "note": "is_synthetic and the gate exclude string/int/MOCK/DRILL/TEST/FAKE/provenance/SYN-token markers while ignoring free-text notes; denominator counts only real ids (R2-12A/B/C).",
                 "cases": ["R2-12A", "R2-12B", "R2-12C"]},
        "F-16": {"status": "closed", "severity_round1": "minor",
                 "note": "Shipped WinSW XML validates, has absolute python.exe and segment2 paths, no <segment2> placeholder, PYTHONPATH env to src, and equals build_winsw_xml(config) byte-for-byte (R2-15A/B). Registration itself remains an Owner admin action (EW-02 not performed).",
                 "cases": ["R2-15A", "R2-15B"]},
        "F-17": {"status": "closed", "severity_round1": "minor",
                 "note": "CATEGORY_SEAT_TYPE includes CONTROLLED_ISOLATED_DRILL_INJECT and CONTROLLED_ISOLATED_DRILL_PULL mapped to REAL_ISOLATED (R2-17A).",
                 "cases": ["R2-17A"]},
        "F-18": {"status": "closed", "severity_round1": "minor",
                 "note": "l1.decide inspects list/tuple/set values for reply_class and decision (R2-16A/B); ApprovalBoundary.approve remains a pure rejection trap for combined surfaces (R2-16C).",
                 "cases": ["R2-16A", "R2-16B", "R2-16C"]},
        "F-19": {"status": "closed", "severity_round1": "minor",
                 "note": "Evaluate refuses to enable without a fresh enable_recheck_fn (R2-13A); None/raising callbacks fail closed (R2-13B/C); a full-enforce hit in the fresh read blocks enable (R2-13D); the positive path records the fresh-list digest and journal event id (R2-13E).",
                 "cases": ["R2-13A", "R2-13B", "R2-13C", "R2-13D", "R2-13E"]},
    }

    verified = [
        {"id": "V2-01", "item": f"REVIEW-SUBJECT digest independently recomputed from disk: {subject_check['computed_file_count']} files, computed={subject_check['computed_digest']}, recorded={subject_check['recorded_digest']}, match={subject_check['digest_match']}, missing={subject_check['missing_in_current']}, extra={subject_check['extra_not_in_subject']}, changed={subject_check['changed_entries']}; recorded entries list is self-consistent with the recorded digest ({subject_check['recorded_entries_self_consistent']})."},
        {"id": "V2-02", "item": f"Independent full pytest re-run with bundled Python (PYTHONDONTWRITEBYTECODE=1, PYTHONUTF8=1, PYTHONPATH=src;segment2, basetemp in system temp, -p no:cacheprovider): exit {PYTEST_EXIT}, '{PYTEST_SUMMARY}'. Pre/post snapshot of all {SNAPSHOT_FILES} subject-area files (incl. state/*.json) showed added={TREE_DIFF['added']}, removed={TREE_DIFF['removed']}, changed={TREE_DIFF['changed']} -> F-12 closed; digest re-verified true after the run."},
        {"id": "V2-03", "item": "Round2 adversarial probe executed in-process inside system temp dirs: 56 cases, 39 rejected (attack/negative rejected), 48 expectation_met, 8 expectation_unmet mapped to findings R2-F-01..R2-F-03 and minors; pre/post tree snapshots identical; subject digest still matches (no evidence/subject bytes touched)."},
        {"id": "V2-04", "item": "F-01: config/activation-criteria.json sha256 2d5a3207... == code PINNED_CRITERIA_SHA256 and == evidence/00 opening pin; service.py:144 passes the code pin; tampered file + rewritten opening pin rejected (R2-01A), matching tampered in-memory dict rejected (R2-01C), in-memory dict diverging from pinned file rejected with CRITERIA_IN_MEMORY_TAMPERED (R2-01B); enabling path still functional on a legitimate fixture (R2-13E)."},
        {"id": "V2-05", "item": "F-02 mechanisms: future event timestamps flagged (R2-02A), heartbeat intervals >300s rejected including 1e9 and 301 (R2-02A/B), future-dated heartbeat sample contributes 0 coverage (R2-02C), truthful 300s window accepted (R2-02D). Residual provenance gap recorded as blocking R2-F-01 (R2-18A)."},
        {"id": "V2-06", "item": "F-03: compensation_apply_gate ignores caller approval_decision (code APPROVAL_REQUIRED_OWNER_ONLY, caller_approval_mapping_ignored=true) and authorizes only from a hash-chained OWNER_COMPENSATION_APPROVAL whose compensation_digest matches; daemon-sourced append rejected by journal source restriction (R2-06A/B)."},
        {"id": "V2-07", "item": "F-04: L1_TRUST_UPGRADE with default source='daemon' raises JournalPayloadRejected and trust stays untrusted; payload authority mismatch rejected (AUTHORITY_MISMATCH); source-string provenance limitation recorded as minor R2-F-04 (R2-07A/B/C)."},
        {"id": "V2-08", "item": "F-05: kill_switch, record_item(anomaly) and guardrail enforce-change all leave mode COMPOSITE, dispatch_frozen=true and end_reason set; repeated evaluate() with all inputs passing cannot re-enable or clear the latch (R2-10A/B/C)."},
        {"id": "V2-09", "item": "F-06: ServeIdentityAuthorizer fails closed for missing, null and empty identity_allowlist (403 IDENTITY_ALLOWLIST_EMPTY), rejects non-allowlisted identity with valid bearer (IDENTITY_NOT_ALLOWLISTED) and accepts the allowlisted identity (R2-04A..D)."},
        {"id": "V2-10", "item": "F-07: metric-supplied arbitrary declaration_ref rejected (rejected_sleep_exclusions=1, sleep_excluded_seconds=0) (R2-03A); shipped config/pc-sleep-declarations.json entries=[] (R2-19B); unpinned-registry residual recorded as major R2-F-02 (R2-03B)."},
        {"id": "V2-11", "item": "F-08: verify_event_callback raises EVENT_ID_NOT_IN_JOURNAL for a self-consistent forged callback, raises EVENT_PAYLOAD_NOT_IN_JOURNAL for a substituted payload on a real event_id, and returns journal_checked/journal_chain_ok true for a genuinely journaled event (R2-08A/B/C)."},
        {"id": "V2-12", "item": "F-09: two BucketOwnershipRegistry instances on one journal (second constructed before any claim) reject the conflicting CANARY_ENFORCE/COURIER_DISPATCH pair at claim time with REJECTED_CATEGORY_ALREADY_OWNED in both orders (R2-05A/B)."},
        {"id": "V2-13", "item": "F-10: static read of service.py shows 1 call site of self.activation_gate.evaluate(...) inside evaluate_activation(), invoked from run_once() (self.evaluate_activation(obs)), gate built with expected_criteria_sha256=PINNED_CRITERIA_SHA256 and enable_recheck_fn=self._load_enforce_events (R2-14A)."},
        {"id": "V2-14", "item": "F-11: enforce_events_in_window flags FULL_ENFORCE_ENABLED, FULL_ENFORCE_ACTIVATED_2026_12_30, CARD5_FULL_ENFORCE_ENABLED, ignores the CONDITIONAL_STANDING_AUTHORIZATION record with full_enforce_enabled=false, and fails closed on a malformed timestamp (R2-09A..D,G). Residual detector evasions recorded as major R2-F-03 (R2-09E/F)."},
        {"id": "V2-15", "item": "F-13: shipped state/activation-state.json is COMPOSITE_SHADOW, enabled=false, digest valid, can_dispatch()=false (R2-19A); hand-written NARROW state with matching event_id but widened target_seats rejected (ACTIVATION_JOURNAL_EVENT_MISMATCH) (R2-11B); journal-optional and unkeyed-journal residuals recorded as minors R2-F-05/R2-F-06 (R2-11A/C)."},
        {"id": "V2-16", "item": "F-15: is_synthetic flags string/int/MOCK/DRILL/TEST/FAKE/provenance/SYN-token markers and ignores free-text notes; compute_denominator returns 1 for 9 synthetic + 1 real; gate denominator excludes synthetic rows (60 real kept, 20 synthetic excluded) and synthetic-only yields 0/SHADOW_N_LT_60 (R2-12A/B/C)."},
        {"id": "V2-17", "item": "F-16: shipped deliverables/winsw/AES-Track1-CourierDaemon-S2.xml validates against config/supervision.json, contains absolute python.exe and segment2 paths, no <segment2> placeholder, a PYTHONPATH env ending in src, and is byte-identical to build_winsw_xml(config) (R2-15A/B)."},
        {"id": "V2-18", "item": "F-17/F-18: CATEGORY_SEAT_TYPE maps CONTROLLED_ISOLATED_DRILL_INJECT/PULL to REAL_ISOLATED (R2-17A); l1.decide flags list reply_class ['APPROVAL'] and decision ['APPROVE'] with DENY + requires_l1_review; ApprovalBoundary.approve stays a denial trap for combined list/admin/owner_override surfaces (R2-16A/B/C)."},
        {"id": "V2-19", "item": "F-19: enable refused without enable_recheck_fn (ENABLE_INSTANT_RECHECK_NOT_CONFIGURED), non-list/raising recheck fails closed (ENABLE_INSTANT_RECHECK_FAILED), fresh-read full-enforce hit blocks enable (ENABLE_INSTANT_RECHECK_FULL_ENFORCE_HIT), and the passing path enables NARROW with enforce_state_sha256_at_enable equal to the fresh list digest and a bound ACTIVATION_ENABLED journal event (R2-13A..E)."},
        {"id": "V2-20", "item": "Honesty scan: no evidence/governance/config/state JSON claims host_authenticity_verified=true, production_release=true, real_seat_dispatch_enabled=true or final_qualification=true; evidence/08-ACTIVATION-GATE.json enabled=false mode=COMPOSITE_SHADOW remaining=21 host_authenticity=false; 08-FAULT-INJECTION all five reconciler faults stay COMPOSITE_SHADOW with alert_required; 08-KILL-SWITCH ok=true latency 8.18ms state_after mode COMPOSITE_SHADOW dispatch_frozen=true."},
        {"id": "V2-21", "item": "External writes: governance/EXTERNAL-WRITES-RESULTS.json lists EW-01..EW-05 each with rollback and verification; only EW-04 (own config pin file) and EW-05 (controlled isolated Orca dispatch attempt 3, ctx_e1447f2f6e8f, rolled back with terminals closed/task cancelled and audit retained, prior attempts 1/2 disclosed) report external_write_performed=true; Muse connector deployment, WinSW registration and Tailscale serve remain not performed and classified as Owner actions. Round2 observed no external mutation."},
    ]

    review = {
        "schema": "TRACK1-S2-SECOND-SEAT-REVIEW/1",
        "review_round": 2,
        "reviewer_id": "second-seat-fresh-context-round2",
        "reviewer_mode": "FRESH_CONTEXT_READ_ONLY_SAME_MODEL_BOUNDED",
        "maker_checker_separate": True,
        "same_model_bounded": True,
        "subject_digest": probe["subject_digest"],
        "subject_digest_verified": bool(subject_check["digest_match"]),
        "subject_file_count": subject_check["computed_file_count"],
        "reviewed_at_utc": reviewed_at,
        "verdict": "FAIL" if blocking else "PASS",
        "blocking_count": len(blocking),
        "major_count": len(major),
        "minor_count": len(minor),
        "pending_post_review_count": len(pending),
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "findings": findings,
        "verified": verified,
        "adversarial_cases_ref": "second-seat/ADVERSARIAL-CASES.json",
        "adversarial_cases_round1_ref": "second-seat/ADVERSARIAL-CASES-ROUND1.json",
        "adversarial_probe_ref": "second-seat/review-round2/probe_adversarial_round2.py",
        "adversarial_probe_raw_ref": "second-seat/review-round2/probe-run.json",
        "adversarial_case_summary": {
            "case_count": adv["case_count"],
            "cases_rejected": adv["cases_rejected"],
            "cases_expectation_met": adv["cases_expectation_met"],
            "cases_expectation_unmet": adv["cases_expectation_unmet"],
            "unmet_case_ids": adv["unmet_case_ids"],
            "categories_covered": adv["categories_covered"],
        },
        "round1_disposition": round1_disposition,
        "scope_note": "Read-only second-seat round2 review of REVIEW-SUBJECT.json (111 files, digest sha256:dac8a9d9f0cdecc75f0214f661ca4828b9e509c71d89f96fa6ab032fa2075f6a). Only files under second-seat/ were written (review-round2/**, ADVERSARIAL-CASES.json, round2-review.json, round2-review.md); no source/test/config/evidence/seal/state file was modified, and pytest plus all probes left the reviewed tree byte-identical (verified by full-tree sha256 snapshots). No real dispatch, approve, tailscale up, service registration, external push, spend, or canary/enforce mutation was performed. same-model bounded review: maker and checker are the same model family, so this is not an independent-host attestation.",
        "next_actions_required": [
            "Fix blocking R2-F-01: journal-anchor shadow-window statistics (SHADOW_WINDOW_OBSERVATION / journaled metrics digest) so unsigned state/shadow-window-metrics.json cannot satisfy the 72h/n>=60/95% criteria.",
            "Fix major R2-F-02 (pin/journal PC sleep declarations) and R2-F-03 (enforce detector safe-word/literal-token coverage).",
            "Address or disclose minors R2-F-04..R2-F-09 (trust provenance string, journal-optional state binding, self-appendable ACTIVATION_ENABLED, whole-list enforce digest, stale unit-test evidence, unauthenticated reset_latch).",
            "After fixes and re-freeze: produce seal/readback/restore incl. the four external-write rollback records, write HANDOFF.md and EXIT-GATE.json, regenerate test evidence, and re-verify the subject digest (closes pending R2-F-10 / round1 F-14).",
        ],
    }
    (SECOND_SEAT / "round2-review.json").write_text(
        json.dumps(review, indent=2, ensure_ascii=False), encoding="utf-8")

    # ---------------- round2-review.md ----------------
    lines = []
    lines.append("# Second-seat review — round 2 (fresh context, read-only, same-model bounded)")
    lines.append("")
    lines.append(f"- reviewer_id: `{review['reviewer_id']}`")
    lines.append(f"- reviewer_mode: `{review['reviewer_mode']}`")
    lines.append(f"- reviewed_at_utc: `{reviewed_at}`")
    lines.append(f"- subject_digest: `{review['subject_digest']}` ({review['subject_file_count']} files, verified={review['subject_digest_verified']})")
    lines.append(f"- claim_ceiling: `TEST_ENV_ONLY`, host_authenticity_verified: `false`")
    lines.append(f"- **verdict: {review['verdict']}** — blocking={review['blocking_count']}, major={review['major_count']}, minor={review['minor_count']}, pending_post_review={review['pending_post_review_count']}")
    lines.append("")
    lines.append("## 1. Independent verification executed")
    lines.append("")
    lines.append(f"- Subject digest recomputed from disk with an independent script: {subject_check['computed_digest']} (recorded {subject_check['recorded_digest']}), match={subject_check['digest_match']}, missing/extra/changed = 0/0/0.")
    lines.append(f"- Full pytest re-run (bundled Python, PYTHONDONTWRITEBYTECODE=1, PYTHONUTF8=1, PYTHONPATH=src;segment2, basetemp in system temp): **{PYTEST_SUMMARY}**, exit {PYTEST_EXIT}. Pre/post snapshot of all {SNAPSHOT_FILES} files in the subject area: added=[], removed=[], changed=[] → **F-12 closed; pytest no longer rewrites evidence/subject bytes**.")
    lines.append(f"- Round2 adversarial probe (`second-seat/review-round2/probe_adversarial_round2.py`, raw `probe-run.json`): {adv['case_count']} cases, {adv['cases_rejected']} rejected, {adv['cases_expectation_met']} expectation_met, {adv['cases_expectation_unmet']} expectation_unmet → results in `second-seat/ADVERSARIAL-CASES.json`.")
    lines.append("- Honesty scan clean; shipped activation state COMPOSITE_SHADOW / enabled=false; evidence 08 shows 21 remaining conditions; no external mutation performed.")
    lines.append("")
    lines.append("## 2. Round-1 finding disposition (F-01..F-19)")
    lines.append("")
    lines.append("| Round1 | Status | Note | Cases |")
    lines.append("|---|---|---|---|")
    for k in [f"F-{i:02d}" for i in range(1, 20)]:
        d = round1_disposition[k]
        lines.append(f"| {k} | {d['status']} | {d['note']} | {', '.join(d['cases']) or '—'} |")
    lines.append("")
    lines.append("## 3. Findings (round 2)")
    lines.append("")
    for f in findings:
        lines.append(f"### {f['id']} — [{f['severity']}] {f['title']}")
        lines.append("")
        lines.append(f"- round1_ref: {f['round1_ref']}")
        if f["case_refs"]:
            lines.append(f"- probe cases: {', '.join(f['case_refs'])}")
        lines.append("- files:")
        for fl in f["files"]:
            lines.append(f"  - `{fl}`")
        lines.append(f"- impact: {f['impact']}")
        lines.append(f"- repro: {f['repro']}")
        lines.append(f"- recommendation: {f['recommendation']}")
        lines.append("")
    lines.append("## 4. Verified items")
    lines.append("")
    for v in verified:
        lines.append(f"- **{v['id']}**: {v['item']}")
    lines.append("")
    lines.append("## 5. Adversarial case categories (round 2)")
    lines.append("")
    lines.append("| Category | Cases | Rejected | Expectation met |")
    lines.append("|---|---|---|---|")
    cats = {}
    for c in cases:
        e = cats.setdefault(c["category"], {"n": 0, "rej": 0, "met": 0, "ids": []})
        e["n"] += 1
        e["rej"] += int(c["rejected"])
        e["met"] += int(c["expectation_met"])
        e["ids"].append(c["id"])
    for name in sorted(cats):
        e = cats[name]
        lines.append(f"| {name} | {e['n']} ({', '.join(e['ids'])}) | {e['rej']} | {e['met']} |")
    lines.append("")
    lines.append("## 6. Scope, limits and next steps")
    lines.append("")
    lines.append(f"- {review['scope_note']}")
    lines.append("- F-14 (seal / HANDOFF / EXIT-GATE) is recorded as `pending_post_review_not_blocking_source_closure`: it is the post-review step, not a source-closure defect, but the stop point is not claimable until it is produced and its readback/restore verified.")
    lines.append("- Next actions:")
    for a in review["next_actions_required"]:
        lines.append(f"  - {a}")
    lines.append("")
    lines.append("### 這次放掉的東西最壞會怎樣")
    lines.append("")
    lines.append("若 R2-F-01 不修：在卡28/卡20/Tailscale 真的轉綠之後，任何能寫入 `state/shadow-window-metrics.json` 的人（同機同使用者、或任何誤寫的腳本）都能在真實 72 小時窗到期的那一刻，用偽造的 60 筆工單與心跳樣本讓閘門自動開啟窄切片，等於繞過事前登記的「n≥60、零掉件、≥72h、心跳覆蓋≥95%」證據要求；最壞情況是對 `seat_track1_s2_narrow_01` 的 `LOW_RISK_READ_ONLY_CHECK` 提前真派工（單席位、72h 護欄、出事自動回合成），不是全量啟用、也不會下放 approve。次壞是 R2-F-02 讓同一偽造只需改一個 config 檔加一個心跳樣本；R2-F-03 讓一個命名不含 FULL_ENFORCE 或含 SHADOW 字樣的 enforce 啟用事件被 ±72h 併發窗漏掉。其餘 minor 都是同機同使用者邊界內的殘餘或會造成誤凍結（fail-closed）與證據過時，最壞是誤凍結窄切片或證據與現況不一致，不會擴大授權。")
    (SECOND_SEAT / "round2-review.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps({
        "verdict": review["verdict"],
        "blocking_count": review["blocking_count"],
        "major_count": review["major_count"],
        "minor_count": review["minor_count"],
        "pending_post_review_count": review["pending_post_review_count"],
        "case_count": adv["case_count"],
        "cases_rejected": adv["cases_rejected"],
        "cases_expectation_met": adv["cases_expectation_met"],
        "cases_expectation_unmet": adv["cases_expectation_unmet"],
        "unmet_case_ids": adv["unmet_case_ids"],
        "digest_match": subject_check["digest_match"],
        "wrote": [
            "second-seat/ADVERSARIAL-CASES.json",
            "second-seat/round2-review.json",
            "second-seat/round2-review.md",
        ],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
