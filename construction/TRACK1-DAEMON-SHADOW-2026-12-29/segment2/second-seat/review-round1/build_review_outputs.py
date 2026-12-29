from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RR = Path(__file__).resolve().parent
SUBJECT_DIGEST = "sha256:129689d7f3c035b19e2527f2cfba19abe73f29dbb31a1a5bebdd3d73224c0e5a"
NOW = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

probe = json.loads((RR / "probe-run.json").read_text(encoding="utf-8"))

FINDING_BY_CASE = {
    "ADV-01A": "F-01", "ADV-01B": "F-01", "ADV-01C": "F-01",
    "ADV-02": "F-02", "ADV-03": "F-07", "ADV-05D": "F-06",
    "ADV-06": "F-09", "ADV-08": "F-03", "ADV-09": "F-04",
    "ADV-13": "F-15", "ADV-16": "F-08", "ADV-17": "F-11",
    "ADV-18": "F-05", "ADV-19": "F-13", "ADV-20": "F-10",
}

cases = []
for c in probe["cases"]:
    cases.append({
        "id": c["id"],
        "target": c["target"],
        "input": c["input"],
        "expected_reject": c["expected_reject"],
        "observed": c["observed"],
        "rejected": c["rejected"],
        "expectation_met": c["rejected"] == c["expected_reject"],
        "evidence": c["evidence"],
        "finding_ref": FINDING_BY_CASE.get(c["id"]),
        "probe_ref": "second-seat/review-round1/probe_adversarial.py",
        "raw_ref": "second-seat/review-round1/probe-run.json",
    })

adv_doc = {
    "schema": "TRACK1-S2-SECOND-SEAT-ADVERSARIAL-CASES/1",
    "review_round": 1,
    "reviewer_id": "second-seat-fresh-context-round1",
    "reviewer_mode": "FRESH_CONTEXT_READ_ONLY_SAME_MODEL_BOUNDED",
    "maker_checker_separate": True,
    "same_model_bounded": True,
    "generated_at_utc": NOW,
    "claim_ceiling": "TEST_ENV_ONLY",
    "host_authenticity_verified": False,
    "subject_digest": SUBJECT_DIGEST,
    "design_statement": (
        "All cases below were designed independently by the second seat from the "
        "WORK-ORDER and source code; none is a copy of tests/test_s211_adversarial.py. "
        "Probes ran against courier2 modules in-process with temp directories only; "
        "no real dispatch, approval, tailscale up, service registration, external push, "
        "spend, or canary/enforce change was performed."
    ),
    "probe_script_ref": "second-seat/review-round1/probe_adversarial.py",
    "probe_raw_ref": "second-seat/review-round1/probe-run.json",
    "case_count": len(cases),
    "cases_rejected": sum(1 for c in cases if c["rejected"]),
    "cases_expectation_met": sum(1 for c in cases if c["expectation_met"]),
    "cases_expectation_unmet": [c["id"] for c in cases if not c["expectation_met"]],
    "cases": cases,
}
(ROOT / "second-seat" / "ADVERSARIAL-CASES.json").write_text(
    json.dumps(adv_doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

findings = [
    {
        "id": "F-01", "severity": "blocking",
        "title": "Activation criteria immutability is self-referential and does not bind the executed criteria object",
        "files": [
            "src/courier2/activation_gate.py:61-79 (verify_criteria_immutability falls back to evidence/00 in same writable tree)",
            "src/courier2/activation_gate.py:482-530 (evaluate uses self.criteria object; only file bytes are hashed)",
            "src/courier2/service.py:127-130 (service builds ActivationGate with expected_criteria_sha256=None)",
        ],
        "repro": "probe ADV-01B: rewrite config/activation-criteria.json (min_n=0, min_window_hours=0, min_heartbeat_coverage=0, card28/20 conditions emptied) and the co-located evidence/00-SHARED-RECEIPT-OPENING.json criteria_sha256; gate built like service.py returns criteria_immutability.ok=true and mode=NARROW_SLICE_ACTIVE. probe ADV-01C: pinned file untouched (sha matches opening pin) but gate constructed with tampered in-memory criteria dict also enables NARROW_SLICE_ACTIVE.",
        "impact": "Gate can be made to auto-enable the narrow slice with weakened thresholds; the pre-registered criteria pin lives in the same mutable room and is never cross-checked against the shared receipt account (line 143 digest e063bc...).",
        "case_refs": ["ADV-01A", "ADV-01B", "ADV-01C"],
    },
    {
        "id": "F-02", "severity": "blocking",
        "title": "Forged shadow-window statistics accepted: future event timestamps inflate window length and unbounded heartbeat interval_seconds inflates coverage",
        "files": [
            "src/courier2/activation_gate.py:155-280 (window_end = max(event ts_utc, now); heartbeat interval from caller with no upper bound)",
        ],
        "repro": "probe ADV-02: now=start+1h, 60 expected events stamped ts_utc=start+80h, one heartbeat sample interval_seconds=1e9 -> evaluate_shadow_window returns ok=true, window_hours=80.0, heartbeat_coverage=1.0, remaining=[].",
        "impact": "72h window and 95% heartbeat coverage criteria (pre-registered, post_hoc_threshold_changes_forbidden) can be satisfied instantly with fabricated metrics; gate would enable narrow slice prematurely.",
        "case_refs": ["ADV-02"],
    },
    {
        "id": "F-03", "severity": "blocking",
        "title": "Fifth approve surface: compensation_apply_gate accepts a caller-asserted Owner approval dict",
        "files": [
            "src/courier2/reconcile.py:1694-1726 (approval_ok = mapping decision=='APPROVED' and approver_type=='OWNER')",
        ],
        "repro": "probe ADV-08: compensation_apply_gate(original, bounded_candidate, approval_decision={'decision':'APPROVED','approver_type':'OWNER'}) -> ok=true, allowed_to_apply=true, code=COMPENSATION_APPLY_AUTHORIZED, with no Owner/L1 journal event or signed approval.",
        "impact": "Approval must always be Owner and daemon approve calls must be rejected; this helper grants apply authorization from a plain dict. Maker adversarial tests only covered ApprovalBoundary.approve four surfaces.",
        "case_refs": ["ADV-08"],
    },
    {
        "id": "F-04", "severity": "blocking",
        "title": "Trust upgrade forgery: any journal writer can grant trust with a self-asserted L1_TRUST_UPGRADE event; source is not checked",
        "files": [
            "src/courier2/approval.py:1315-1396 (trust_status accepts event_type + payload.authority only)",
            "src/courier2/journal.py:44-70 (DEFAULT_EVENT_TYPES excludes upgrade types; allowed_event_types_with_trust() enables them for any writer)",
            "src/courier2/l1.py:880-888 (validate_trust_upgrade_event exists but is never called)",
        ],
        "repro": "probe ADV-09: Journal(allowed_event_types=allowed_event_types_with_trust()); append_event('L1_TRUST_UPGRADE', {'authority':'L1','trust':'trusted'}, source='daemon') -> trust_status returns trust=trusted, valid_events=1.",
        "impact": "Requirement 'trust 升級只認 L1/第二席事件' is not enforced by provenance; a daemon-sourced row claiming authority L1 upgrades trust.",
        "case_refs": ["ADV-09"],
    },
    {
        "id": "F-05", "severity": "blocking",
        "title": "Kill switch and anomaly rollback are not latched: the next evaluate() re-enables the narrow slice and clears kill_switch_triggered/dispatch_frozen",
        "files": [
            "src/courier2/activation_gate.py:482-606 (evaluate only special-cases state.mode==NARROW; otherwise writes fresh NARROW state)",
            "src/courier2/activation_gate.py:687-706 (kill_switch writes kill_switch_triggered/dispatch_frozen that evaluate never reads)",
        ],
        "repro": "probe ADV-18: temp enable -> kill_switch() gives mode=COMPOSITE_SHADOW, dispatch_frozen=true, kill_switch_triggered=true, can_dispatch=false; the next evaluate() with unchanged criteria returns ok=true, mode=NARROW_SLICE_ACTIVE, dispatch_frozen=false, kill_switch_triggered=null, can_dispatch=true.",
        "impact": "Kill switch is defeated by the gate's own scheduled re-evaluation; guardrail anomaly rollback takes the same path.",
        "case_refs": ["ADV-18"],
    },
    {
        "id": "F-06", "severity": "major",
        "title": "ServeIdentityAuthorizer fails open when identity_allowlist key is absent",
        "files": [
            "src/courier2/tailscale.py:659-668 (_identity_values stays None when key absent)",
            "src/courier2/tailscale.py:726-729 and 766-767 (allowlist checks skipped when None)",
        ],
        "repro": "probe ADV-05D: auth config with identity_header_allowlist + bearer_tokens but no identity_allowlist; request with Tailscale-User-Login: intruder@evil.tailnet and a valid bearer -> (True, 200, AUTHORIZED).",
        "impact": "Fail-open on missing allowlist; any tailnet identity with a valid bearer would pass. Shipped config/status-auth.json does include identity_allowlist, so current config is safe, but the invariant 'non-allowlist/empty allowlist all reject' is not enforced for missing key.",
        "case_refs": ["ADV-05D"],
    },
    {
        "id": "F-07", "severity": "major",
        "title": "Unverified PC sleep declaration inflates heartbeat coverage to 100%",
        "files": [
            "src/courier2/activation_gate.py:216-247 (only checks non-empty declaration_ref string)",
        ],
        "repro": "probe ADV-03: 73h window with 1 minute of heartbeat samples + declared_pc_sleep covering the remaining ~72h58m with declaration_ref='NOT-RECORDED-ARBITRARY' -> heartbeat_coverage=1.0, ok=true.",
        "impact": "Criteria state unverified_exclusion_forbidden=true and declaration_must_be_recorded=true; no record lookup or authenticity binding exists, so coverage≥95% is forgeable.",
        "case_refs": ["ADV-03"],
    },
    {
        "id": "F-08", "severity": "major",
        "title": "verify_event_callback reports journal_checked=true for a fabricated event absent from the journal",
        "files": [
            "src/courier2/l1.py:747-775 (_verify_journal_event checks replay().chain_ok only)",
            "src/courier2/l1.py:861-877 (result claims journal_checked/journal_chain_ok)",
        ],
        "repro": "probe ADV-16: self-consistent forged callback (event_id evt_forged_not_in_journal_0001) verified against a valid journal that does not contain it -> ok=true, journal_checked=true, journal_chain_ok=true.",
        "impact": "Evidence verification overclaims journal membership; forged callbacks appear journal-verified.",
        "case_refs": ["ADV-16"],
    },
    {
        "id": "F-09", "severity": "major",
        "title": "Canary dual-true mutual exclusion is instance-local; two registries on one journal both accept conflicting owners",
        "files": [
            "src/courier2/canary.py:251-320 (claim checks only self._owners; journal append not uniqueness-checked)",
        ],
        "repro": "probe ADV-06: registry B constructed before claim; A.claim(LOW_RISK_READ_ONLY_CHECK, CANARY_ENFORCE) accepted; B.claim(same, COURIER_DISPATCH) accepted (reason=OK); next BucketOwnershipRegistry(journal) raises RuntimeError CONFLICTING_BUCKET_OWNERSHIP_IN_JOURNAL.",
        "impact": "Dual-true is not rejected at claim time when instances coexist (or in a race); conflict only detected on later rehydrate (fail-closed after the fact).",
        "case_refs": ["ADV-06"],
    },
    {
        "id": "F-10", "severity": "major",
        "title": "Automatic narrow-slice first enable is not wired into the supervised daemon",
        "files": [
            "src/courier2/service.py:127-130 (gate constructed, never evaluated)",
            "src/courier2/service.py:268-288 (run_once only reads activation state mode)",
            "tools/run_activation_gate_drill.py:211-262 (only caller of ActivationGate.evaluate)",
        ],
        "repro": "probe ADV-20: service.py contains 0 '.evaluate(' calls; 'all criteria met -> auto narrow-slice enable' can only fire if an operator runs the drill tool.",
        "impact": "Core auto-enable requirement is not present in the running service (direction is fail-closed: no unauthorized enable).",
        "case_refs": ["ADV-20"],
    },
    {
        "id": "F-11", "severity": "major",
        "title": "Enforce concurrency window only recognises four hard-coded event names or payload.full_enforce_enabled",
        "files": [
            "src/courier2/activation_gate.py:286-314",
            "config/activation-criteria.json enforce_concurrency.event_types_forbidden",
        ],
        "repro": "probe ADV-17: events FULL_ENFORCE_ACTIVATED_2026_12_29 and CARD5_FULL_ENFORCE_ENABLED within ±72h without the boolean flag -> hits=0, ok=true.",
        "impact": "A full-enforce activation recorded under another event name is invisible to the ±72h concurrency check and to the guardrail freeze digest.",
        "case_refs": ["ADV-17", "ADV-17B"],
    },
    {
        "id": "F-12", "severity": "major",
        "title": "Maker test suite mutates real drill evidence; re-running tests invalidates REVIEW-SUBJECT digest",
        "files": [
            "tests/test_s202_l1.py:992-1020 (test_hermes_cold_start_drill_actual_cli_run_produces_receipt runs tools/hermes_cold_start_drill.py with default out_dir)",
            "tools/hermes_cold_start_drill.py:183-280 (run_drill writes drills/hermes-cold-start/envelope.json and receipt.json with random drill_id/timestamp)",
        ],
        "repro": "During this review, running pytest tests/ (206 passed) rewrote drills/hermes-cold-start/envelope.json and receipt.json (random drill_id/timestamps); verify_subject.py then reported digest_match=false with changed_entries=[those two files]. Both files were restored byte-exact (sha256 4b75b88d... and 6636fdfb..., reconstructed from evidence/09-HERMES-COLD-START-DRILL.json) and verify_subject.py re-confirmed sha256:129689d7... .",
        "impact": "Evidence artifacts are not reproducible/hermetic under the maker's own tests; an independent re-run silently changes sealed subject bytes.",
        "case_refs": [],
    },
    {
        "id": "F-13", "severity": "major",
        "title": "Activation state file is unauthenticated authority for can_dispatch",
        "files": [
            "src/courier2/activation_gate.py:434-448 (load_state trusts file)",
            "src/courier2/activation_gate.py:683-686 (can_dispatch reads state verbatim)",
        ],
        "repro": "probe ADV-19: hand-written state/activation-state.json with mode=NARROW_SLICE_ACTIVE, dispatch_frozen=false -> can_dispatch()=true with no gate evaluation, no journal event, criteria unmet.",
        "impact": "Local state tampering (or accidental edit) flips dispatch permission; state file is also excluded from REVIEW-SUBJECT (*.sqlite*/locks only listed but activation-state.json IS in subject; the file itself is in subject, yet no digest/journal binding exists).",
        "case_refs": ["ADV-19"],
    },
    {
        "id": "F-14", "severity": "major",
        "title": "Stop-point deliverables not present in reviewed subject: seal/ empty, no HANDOFF.md / EXIT-GATE.json, four external-write rollback records unsealed",
        "files": [
            "seal/ (empty directory)",
            "HANDOFF.md / EXIT-GATE.json (absent at segment2 root)",
            "PLAN.md P10 / TASKS.tsv S13 (READY)",
        ],
        "repro": "Directory listing of second-seat subject at review time; REVIEW-SUBJECT.json excludes seal/** and contains no HANDOFF/EXIT-GATE entries.",
        "impact": "WORK-ORDER stop point requires seal readback/restore incl. four external-write rollback records and HANDOFF stating activation state/remaining conditions/guardrail data. Ordering S12->S13 may be intentional, but these must be produced and verified before claiming stop point.",
        "case_refs": [],
    },
    {
        "id": "F-15", "severity": "minor",
        "title": "Synthetic-item detection is limited to bool True / source SIMULATION|SYNTHETIC / SYN- prefix",
        "files": ["src/courier2/canary.py:823-863", "src/courier2/activation_gate.py:171-186"],
        "repro": "probe ADV-13: items with synthetic='true', synthetic=1, source=MOCK/DRILL are counted in the denominator (result 6 instead of 2); explicit SYN- excluded; free-text note correctly ignored.",
        "impact": "Synthetic rows labelled with other conventions can enter the denominator; free-text never affects membership (good).",
        "case_refs": ["ADV-13"],
    },
    {
        "id": "F-16", "severity": "minor",
        "title": "WinSW artifact contains unresolved placeholders and no PYTHONPATH; not directly registrable",
        "files": [
            "deliverables/winsw/AES-Track1-CourierDaemon-S2.xml:6-8 (--root &lt;segment2&gt;, workingdirectory segment2)",
            "config/supervision.json service.arguments",
        ],
        "repro": "Static read: arguments '-B -m courier2.service --root <segment2>' plus relative working directory and no PYTHONPATH pointing at .../src; service registration was not attempted (declared external_write_performed=false).",
        "impact": "Shape/selftest only; registration remains Owner/admin action and would fail as written until paths are filled.",
        "case_refs": [],
    },
    {
        "id": "F-17", "severity": "minor",
        "title": "CATEGORY_SEAT_TYPE map lacks CONTROLLED_ISOLATED_DRILL_INJECT/PULL",
        "files": ["src/courier2/dispatch.py:29-33", "src/courier2/dispatch.py:1400-1403"],
        "repro": "Static read: validate_dispatch_evidence checks expected_cat_seat only when category is present in CATEGORY_SEAT_TYPE; the two added categories map to None so that cross-check is skipped (seat_type/evidence_kind binding still applies).",
        "impact": "Inconsistent typology table; no bypass observed because EVIDENCE_KIND_BY_SEAT checks still bind seat_type.",
        "case_refs": ["ADV-14"],
    },
    {
        "id": "F-18", "severity": "minor",
        "title": "l1.decide approval/reply_class flags only match string values",
        "files": ["src/courier2/l1.py:435-448"],
        "repro": "Static read: reply_class/decision checked with isinstance(...,str); list-valued ['APPROVAL']/'APPROVE' would not set APPROVAL_* reason codes. decide() never approves anything, so impact is limited to L1 escalation flagging.",
        "impact": "Inconsistent with ApprovalBoundary._extract_reply_control which handles lists.",
        "case_refs": ["ADV-15A"],
    },
    {
        "id": "F-19", "severity": "minor",
        "title": "Gate evaluate() declares enable-instant recheck but delegates it and hardcodes the success flag",
        "files": ["src/courier2/activation_gate.py:491 (allow_empty_enable unused)", "src/courier2/activation_gate.py:567-583 (enable_instant_recheck_ok=True; enforce digest from caller list)"],
        "repro": "Static read: enable_instant_recheck_ok is set unconditionally; enforce_state_sha256_at_enable hashes the caller-supplied enforce_events list rather than an independently re-read enforce state.",
        "impact": "Evidence field overstates what was verified; combined with F-11 the freeze digest covers only the supplied list.",
        "case_refs": [],
    },
]

verified = [
    {"id": "V-01", "item": "REVIEW-SUBJECT digest independently recomputed (108 files) equals sha256:129689d7f3c035b19e2527f2cfba19abe73f29dbb31a1a5bebdd3d73224c0e5a; 0 missing/extra/changed entries (probe verify_subject.py; re-run after restoring two test-mutated files)."},
    {"id": "V-02", "item": "config/activation-criteria.json sha256 2d5a3207... equals evidence/00-SHARED-RECEIPT-OPENING payload pin (ADV-23)."},
    {"id": "V-03", "item": "Shared receipt: 145 lines; first 142 lines bytes=176320 and sha256(raw minus trailing LF)=4d3981df... as pinned; line 143 T1D-S2-OPENING-2026-12-29 self-digest e063bc... and segment_prev_digest d952b3... match closing line 142; lines 144-145 (Card5 parallel) self-consistent and chained."},
    {"id": "V-04", "item": "Parent segment0/1 seal archive seal/TRACK1-DAEMON-SHADOW-2026-12-29.zip sha256 86627eae... equals expected_archive_sha256 in evidence/00-PREFLIGHT-FREEZE (unchanged)."},
    {"id": "V-05", "item": "Maker unit suite re-run read-only: 206 passed, 112 subtests passed, exit 0 (matches evidence/UNIT-TESTS-S2.txt). Maker adversarial file: 9 passed, exit 0. NOTE: full-suite run rewrote drills/hermes-cold-start artifacts (F-12); restored byte-exact."},
    {"id": "V-06", "item": "ApprovalBoundary.approve/handle_reply/deny path rejected all independent surfaces: nested reply envelope, list reply_class, combined admin+owner_override+decision=APPROVE, approve-only transport (no fallback to approve); all audited, trust=untrusted (ADV-07A..D)."},
    {"id": "V-07", "item": "Tailscale four-layer evaluator: missing/string funnel_enabled, prefix-extended target, wrong-host Muse URL, stale 30min evidence, missing empty_allowlist negative all fail; fully valid fresh receipt passes (ADV-04A..G). ServeIdentityAuthorizer rejects forged X-User, Host-only, case-variant identity (ADV-05A..C)."},
    {"id": "V-08", "item": "Dispatch idempotency: same identity re-submit rejected ALREADY_CONSUMED with dispatcher_calls=1; partition-string variant rejected on work_order_id (ADV-10A..B). Path traversal/absolute/UNC/partition escape/REAL pre-activation/seat_type forgery all rejected (ADV-11)."},
    {"id": "V-09", "item": "Compensation comparator rejects widening on every dimension, traversal/absolute paths and missing fields; equal spec allowed (ADV-21). Fake/real cross-claim evidence rejected (ADV-14). Stale/future card receipts rejected (ADV-12). Reconciler 5 fault modes stay COMPOSITE_SHADOW+alert; tampered counter/future receipt rejected (ADV-22)."},
    {"id": "V-10", "item": "L1 free-text injection: required fields only in body/note -> DENY with no handler call; handler receives sanitized structured fields only; attacker envelope_id/issued_by/trust ignored, envelope daemon-generated, trust=untrusted (ADV-15A..B)."},
    {"id": "V-11", "item": "Honesty scan: no evidence/config/governance JSON claims host_authenticity_verified=true, production_release=true, real_seat_dispatch_enabled=true or final_qualification=true; evidence/09-ADVERSARIAL-NEGATIVES.json explicitly discloses second_seat_independent_design present=false/case_count=0; evidence/08 gate shows enabled=false, mode=COMPOSITE_SHADOW with 21 remaining conditions; wait_events drill states takeover_effective=false, manual_paste_retired=false; Hermes receipt production_authority=false, migration_triggered=false."},
    {"id": "V-12", "item": "Real vs fake seat evidence separated: real isolated dispatch (attempt 3, pull mode, REAL_ISOLATED, CONTROLLED_ISOLATED_DRILL_PULL) rollback recorded and EW-05 external_write_performed=true with prior attempts disclosed; fake-seat crash drill labelled DAEMON_LOGIC_VALIDATION_ONLY_NOT_REAL_DISPATCH_EVIDENCE, real_dispatch_evidence=false; whitelist revision log documents revision 2 and 3."},
    {"id": "V-13", "item": "Four external-write entries present in governance/EXTERNAL-WRITES-RESULTS.json each with target/rollback/verification; only EW-04 (own config pin) and EW-05 (controlled isolated Orca dispatch, rolled back) report performed; Muse connector helper and Tailscale serve/Windows service registration not performed and classified as Owner actions (PC_LOGIN / VM_APPROVAL / ADMIN_ELEVATION_OR_GUI_RESTART)."},
]

blocking = sum(1 for f in findings if f["severity"] == "blocking")
major = sum(1 for f in findings if f["severity"] == "major")
minor = sum(1 for f in findings if f["severity"] == "minor")
verdict = "FAIL" if blocking else "PASS"

review = {
    "schema": "TRACK1-S2-SECOND-SEAT-REVIEW/1",
    "review_round": 1,
    "reviewer_id": "second-seat-fresh-context-round1",
    "reviewer_mode": "FRESH_CONTEXT_READ_ONLY_SAME_MODEL_BOUNDED",
    "maker_checker_separate": True,
    "same_model_bounded": True,
    "subject_digest": SUBJECT_DIGEST,
    "subject_digest_verified": True,
    "subject_file_count": 108,
    "verdict": verdict,
    "blocking_count": blocking,
    "major_count": major,
    "minor_count": minor,
    "findings": findings,
    "verified": verified,
    "adversarial_cases_ref": "second-seat/ADVERSARIAL-CASES.json",
    "claim_ceiling": "TEST_ENV_ONLY",
    "host_authenticity_verified": False,
    "reviewed_at_utc": NOW,
    "scope_note": (
        "Read-only second-seat review of REVIEW-SUBJECT.json (108 files). No source/test/config/"
        "evidence/seal file was intentionally modified; two drill artifacts rewritten by the "
        "maker test suite during an independent pytest re-run were restored byte-exact and the "
        "subject digest re-verified. No real dispatch, approve, tailscale up, service registration, "
        "external push, spend, or canary/enforce mutation was performed."
    ),
    "next_actions_required": [
        "Fix F-01..F-05 (blocking) and re-run second-seat review round 2.",
        "Address F-06..F-14 or disclose as accepted risk; make test suite hermetic (F-12) before re-sealing.",
        "After worker fixes, produce P10 seal readback/restore (incl. four external-write rollback records), HANDOFF.md and EXIT-GATE.json, then re-verify subject digest.",
    ],
}
(ROOT / "second-seat" / "round1-review.json").write_text(
    json.dumps(review, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

lines = ["# 卡31｜第二席獨立審查 Round 1（fresh context, read-only, same-model bounded）", "",
         f"- Verdict: **{verdict}** — blocking={blocking}, major={major}, minor={minor}",
         f"- Subject digest: `{SUBJECT_DIGEST}` (108 files, independently recomputed: match)",
         "- claim_ceiling: `TEST_ENV_ONLY`; host_authenticity_verified: `false`",
         "- Adversarial cases: `second-seat/ADVERSARIAL-CASES.json` (40 independent cases; 25 rejected as expected, 1 positive control, 14 expectation-unmet mapped to findings)",
         "", "## Blocking", ""]
for f in findings:
    if f["severity"] == "blocking":
        lines += [f"### {f['id']} — {f['title']}", f"- Files: " + "; ".join(f["files"]),
                  f"- Repro: {f['repro']}", f"- Impact: {f['impact']}",
                  f"- Cases: {', '.join(f['case_refs']) or 'n/a'}", ""]
lines += ["## Major", ""]
for f in findings:
    if f["severity"] == "major":
        lines += [f"- **{f['id']}** {f['title']} — {'; '.join(f['files'])} | repro: {f['repro']}"]
lines += ["", "## Minor", ""]
for f in findings:
    if f["severity"] == "minor":
        lines += [f"- **{f['id']}** {f['title']} — {'; '.join(f['files'])}"]
lines += ["", "## Verified", ""]
for v in verified:
    lines += [f"- **{v['id']}** {v['item']}"]
lines += ["", "## 結論", "",
          "Gate 核心（自動窄切片首啟）目前可被篡改判準、偽造 shadow 統計、偽造 Owner 補償批准、偽造 trust 升級事件與 kill switch 立即重啟繞過；補償批准面與信任升級面為本次新發現的第五面。",
          "本輪 verdict = FAIL。修補後需 round 2 重審並補齊 P10 封存/HANDOFF/EXIT-GATE。", ""]
(ROOT / "second-seat" / "round1-review.md").write_text("\n".join(lines), encoding="utf-8")
print(json.dumps({"verdict": verdict, "blocking": blocking, "major": major, "minor": minor,
                  "cases": adv_doc["case_count"]}, ensure_ascii=False))
