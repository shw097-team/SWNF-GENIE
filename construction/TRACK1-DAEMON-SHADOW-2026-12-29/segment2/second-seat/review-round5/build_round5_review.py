from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "second-seat" / "review-round5"
probe_raw = json.loads((OUT / "probe-run.json").read_text(encoding="utf-8"))
summary = probe_raw["summary"]
subject = json.loads((ROOT / "second-seat" / "REVIEW-SUBJECT.json").read_text(encoding="utf-8"))
subject_ver = json.loads((OUT / "subject-verification.json").read_text(encoding="utf-8"))
snapshot_comp = json.loads((OUT / "source-snapshot-comparison.json").read_text(encoding="utf-8"))
pytest_raw = (OUT / "pytest-round5-raw.txt").read_text(encoding="utf-8")
pytest_tail = "\n".join(pytest_raw.splitlines()[-3:])
pytest_exit = (OUT / "pytest-round5-exit.txt").read_text(encoding="utf-8").strip()

findings = [
    {
        "id": "R5-F-01",
        "severity": "blocking",
        "title": "mvp_courier.py dispatch honors unvalidated --workdir/--agent/--from-handle overrides, bypassing MVP partition and single-Codex scope",
        "status": "open",
        "files": [
            "tools/mvp_courier.py:269-295 (cmd_dispatch uses args.seat_spec_file/args.workdir/args.agent/args.from_handle)",
            "tools/mvp_courier.py:471-478 (parser exposes --agent, --workdir, --from-handle)",
            "src/courier2/dispatch.py:329-573 (whitelist validates order.partition/target_seat but cannot see CLI overrides)"
        ],
        "case_refs": ["R5-MC07"],
        "evidence": {
            "order_partition": "segment2/mvp/work",
            "override_workdir": "<temp>/outside_seat",
            "override_agent": "not-codex",
            "dispatcher_called": True,
            "rc": 0,
            "orchestration_args_contains_unsafe_worktree": True,
            "orchestration_args_contains_non_codex_agent": True
        },
        "impact": "The delivered operational dispatch command can launch a REAL_MVP Orca worker outside the isolated segment2/mvp/work partition and/or with an arbitrary --agent, even though DispatchWhitelist accepted the order because order fields are in scope. This defeats the explicit single-Codex-seat and partition confinement.",
        "recommendation": "Remove or hard-validate all dispatch overrides before any write-ahead/dispatcher call: resolve --workdir and require it to be inside ROOT/order['partition']; allow only agent='codex'; require --from to equal the recorded coordinator terminal handle; restrict --seat-spec-file to mvp/seat-specs; add adversarial tests."
    },
    {
        "id": "R5-F-02",
        "severity": "blocking",
        "title": "Indeterminate first MVP dispatch does not hold the single seat; a second work order dispatches",
        "status": "open",
        "files": [
            "src/courier2/mvp.py:412-428 (open_mvp_work_orders only tracks DISPATCH_DISPATCHED and closes on schedule)",
            "src/courier2/dispatch.py:812-844 (_usage only DISPATCH_DISPATCHED)",
            "src/courier2/dispatch.py:1221-1226 (open_other uses open_mvp_work_orders)"
        ],
        "case_refs": ["R5-MC06"],
        "evidence": {
            "first_status": "INDETERMINATE",
            "first_code": "DISPATCH_INDETERMINATE",
            "indeterminate_marked": 1,
            "open_mvp_work_orders_after_first": [],
            "second_ok": True,
            "second_status": "DISPATCHED",
            "dispatcher_calls_for_second": ["WO-MVP-R5-IND-2"]
        },
        "impact": "max_inflight=1 and one-at-a-time are enforced only after a successful DISPATCH_DISPATCHED event. An ambiguous dispatch that may have started a real worker is marked INDETERMINATE/requires L1 review but is treated as inactive, so a second REAL_MVP work order can be dispatched in parallel.",
        "recommendation": "Treat unresolved DECISION_PENDING / INDETERMINATE_MARKED for MVP work orders as active holds until an explicit terminal resolution event exists (or a separately validated NOT_APPLIED/refused closure). Ensure a second work order is rejected with MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER; test unknown/exception outcomes."
    },
    {
        "id": "R5-F-03",
        "severity": "blocking",
        "title": "mvp_courier.py complete marks board DONE and frees seat when reconciliation reports dropped=true/recovered=false",
        "status": "open",
        "files": [
            "tools/mvp_courier.py:417-430 (reconcile_row=None is not used to gate record_schedule_update)",
            "tools/mvp_courier.py:394-404 (reply/COMPLETED written from local file only)"
        ],
        "case_refs": ["R5-MC09"],
        "evidence": {
            "complete_rc": 2,
            "reconciliation": {"dropped": True, "recovered": False, "task_observed": False, "dispatch_observed": False, "source": "NOT_OBSERVED"},
            "reconcile_events": 0,
            "schedule_events": 1,
            "schedule_action": "CLOSE_CARD",
            "board_status": "DONE",
            "ux_dropped_count": 0,
            "open_mvp_work_orders_after": [],
            "second_dispatch_ok": True,
            "second_dispatcher_calls": ["WO-MVP-R5-DROP-2"]
        },
        "impact": "When read-only requery cannot observe task-list or dispatch-show, reconciliation is intentionally skipped, yet the CLI still emits CLOSE_CARD/DONE and marks the UX drop count as 0. This frees the single seat and permits the next MVP work order while the prior order is unresolved/dropped, violating one-at-a-time/reconcile-before-next.",
        "recommendation": "Only emit schedule/CLOSE_CARD when reconcile_row exists and dropped=false (or recovered=true). Otherwise leave card IN_PROGRESS/BLOCKED, record dropped_count=1, return nonzero, and keep the seat held. Ensure a second work order is rejected until an explicit resolution. Add tests for dropped/unrecovered and missing probe outputs."
    },
    {
        "id": "R5-F-04",
        "severity": "blocking",
        "title": "mvp_courier.py complete accepts an out-of-partition --deliverable and records COMPLETED under an in-partition path",
        "status": "open",
        "files": [
            "tools/mvp_courier.py:374 (unvalidated Path(args.deliverable))",
            "tools/mvp_courier.py:385 (hash of supplied path)",
            "tools/mvp_courier.py:396-404 (records order['paths'][0] while digest comes from args.deliverable)"
        ],
        "case_refs": ["R5-MC10"],
        "evidence": {
            "declared_inside_path": "segment2/mvp/work/deliverable.md",
            "declared_inside_path_exists": False,
            "supplied_outside_path": "<temp>/outside-secret.txt",
            "rc": 0,
            "reply_status": "COMPLETED",
            "recorded_paths": ["segment2/mvp/work/deliverable.md"],
            "recorded_digest_matches_true_file_sha": False,
            "board_status": "DONE"
        },
        "impact": "A file outside segment2/mvp/work can satisfy completion and its digest is recorded as if it were the in-partition deliverable; combined with the double-hash defect (R5-F-11) the recorded digest does not even match the external bytes. This defeats deliverable containment and can forge a COMPLETED/DONE result from an unrelated existing file.",
        "recommendation": "Resolve --deliverable and require it to remain within ROOT/segment2/mvp/work and to match the declared order paths before hashing; reject outside paths/nonexistent files; record the canonical contained path and correct sha256."
    },
    {
        "id": "R5-F-05",
        "severity": "blocking",
        "title": "mvp_courier.py request work_order_id path traversal writes envelope outside mvp/envelopes and segment2 root",
        "status": "open",
        "files": [
            "tools/mvp_courier.py:125-157 (raw work_order_id used in envelope path; atomic_write_json before board validation)",
            "src/courier2/mvp.py:22 (ID_RE permits '.', '/', ':' and '..' segments)",
            "src/courier2/mvp.py:72-76 (_safe_id does not reject path traversal)"
        ],
        "case_refs": ["R5-MC08"],
        "evidence": {
            "work_order_id": "../../../escaped",
            "rc": 0,
            "escaped_path_outside_root": "<outer-temp>/escaped-ENVELOPE.json",
            "escaped_exists": True,
            "journal_created_board_events": ["MVP_BOARD_CARD_CREATED", "MVP_DISPATCH_REQUESTED"]
        },
        "impact": "An untrusted structured work-order JSON can make the request command write an envelope outside the intended envelopes directory and even outside the segment2 root, while the journal also accepts the traversal-shaped work-order id. This is a filesystem write-boundary escape from the MVP request intake.",
        "recommendation": "Validate work_order_id with a strict path-free regex before any filesystem use (reject '/', '\\\\', '..', absolute/drive paths, control chars), resolve the envelope path and assert it is relative to ROOT/mvp/envelopes before atomic_write_json, and validate target/partition/spec scope before any write."
    },
    {
        "id": "R5-F-06",
        "severity": "major",
        "title": "MvpModeController with journal=None trusts a handwritten state/mvp-mode.json and returns dispatch allowed",
        "status": "open",
        "files": [
            "src/courier2/mvp.py:112-116 (docstring promises handwritten state alone can never enable)",
            "src/courier2/mvp.py:187-206 (journal=None loads state file as enabled)",
            "src/courier2/mvp.py:212-224 (dispatch_gate uses that state)"
        ],
        "case_refs": ["R5-A02", "R5-A01"],
        "evidence": {
            "journal_attached_with_handwritten_state": "MVP_MODE_DISABLED (R5-A01)",
            "journal_none_with_handwritten_state": {"allowed": True, "code": None, "source_projection": "UNVERIFIED_STATE_FILE_READ_ONLY", "state_enabled": True}
        },
        "impact": "The class-level invariant 'journal authoritative; handwritten state file alone can never enable' is violated when the public default constructor is used without a journal. Shipped CLI/service callers attach a journal, so this is not reachable through the documented commands, but it is an unsafe default/API contract and could be reached by future code or tests.",
        "recommendation": "When journal is None, return base disabled state / MVP_MODE_DISABLED or refuse dispatch_gate outright; never promote UNVERIFIED_STATE_FILE_READ_ONLY to allowed. Add a regression test constructing MvpModeController(root, journal=None) with a handwritten enabled file."
    },
    {
        "id": "R5-F-07",
        "severity": "blocking",
        "title": "EXIT-GATE claims round5 final reseal and EW-06/07 rollback records in seal/restore while the current 145-file archive predates MVP",
        "status": "open",
        "files": [
            "EXIT-GATE.json:204 (seal.note 'values updated after round5-triggered final reseal')",
            "EXIT-GATE.json:98,299 (rollback_records_in_seal_restore_ok=true)",
            "seal/SEAL-RECEIPT.json / CONTENT-MANIFEST.json / TRACK1-DAEMON-S2-2026-12-29.zip (generated 12:49; no mvp/, tests/test_s213_mvp.py, evidence/11, EW-06/07)",
            "HANDOFF.md:97 and FINAL-REPORT.md:19 (correctly say prior archive and round5 after reseal; contradicts EXIT-GATE note)"
        ],
        "case_refs": ["R5-D04"],
        "evidence": {
            "exit_gate_seal_note": "values updated after round5-triggered final reseal",
            "archive_file_count": 145,
            "archive_generated_at_utc": "2026-12-29T12:49:12.608Z",
            "archive_has_mvp": False,
            "archive_has_evidence11": False,
            "archived_ew_ids": ["EW-01", "EW-02", "EW-03", "EW-04", "EW-05"],
            "exit_claim_rollback_in_seal": True,
            "ticket_condition_external_write_rollback_in_seal": True,
            "handoff_discloses_prefinal": True,
            "final_discloses_prefinal": True
        },
        "impact": "The authoritative EXIT-GATE falsely states that post-round5 final reseal values/records are already present and marks seal/rollback acceptance true, while the only archive is the pre-MVP 12:49 seal. This is an unverified completion claim; Owner could believe EW-06/07 and MVP artifacts were sealed/restored when they were not.",
        "recommendation": "Label the current 12:49 145-file archive explicitly PRE_FINAL_RESEAL_PENDING (keep old hashes/file count clearly historical) and set seal/rollback-in-seal conditions false until an actual final reseal. After the post-round5 fixes, reseal/readback/restore, verify the new manifest includes MVP files and EW-01..07, then update EXIT-GATE."
    },
    {
        "id": "R5-F-08",
        "severity": "minor",
        "title": "MVP-USAGE.md and LOOP-LOG.md still quote 21 remaining activation conditions instead of 25",
        "status": "open",
        "files": [
            "deliverables/mvp/MVP-USAGE.md:6 ('剩 21 條件')",
            "LOOP-LOG.md:11 ('21 條件不變')",
            "evidence/08-ACTIVATION-GATE.json (25 = original 21 + 4 TS-L*_EVIDENCE_STALE_OR_INVALID)"
        ],
        "case_refs": ["R5-D05"],
        "evidence": {"usage_stale_21": True, "looplog_stale_21": True, "evidence08_remaining": 25},
        "impact": "Two user-facing documents understate four stale Tailscale evidence conditions, contradicting evidence 08 and HANDOFF/FINAL/EXIT-GATE (25).",
        "recommendation": "Update MVP-USAGE.md and LOOP-LOG.md to state 25 remaining conditions (21 + 4 TS-L* evidence-stale) and align explanations."
    },
    {
        "id": "R5-F-09",
        "severity": "minor",
        "title": "Owner approval provenance is not propagated to most post-approval MVP lifecycle events",
        "status": "open",
        "files": [
            "src/courier2/mvp.py:502-718 (record_board_update/record_seat_started/record_reply_received/reconcile_mvp/record_schedule_update/compute_and_record_ux_metrics omit owner fields)",
            "live state/journal.sqlite WO-MVP-2026-12-29-002 payloads (only DECISION_PENDING and DISPATCH_DISPATCHED have owner_approved + owner_approved_at; OUTCOME has owner_approved only; board/reply/reconcile/schedule/seat/UX have neither)"
        ],
        "case_refs": ["R5-V04"],
        "evidence": {"events_with_both_fields": 2, "total_post_approval_event_types": 9, "missing": ["OUTCOME owner_approved_at", "MVP_BOARD_CARD_UPDATED", "MVP_SEAT_STARTED", "MVP_REPLY_RECEIVED", "MVP_RECONCILED", "MVP_SCHEDULE_UPDATED", "MVP_UX_METRICS"]},
        "impact": "All card-002 events carry mvp=true and board_card_id and dispatch is approval-gated, but the literal requirement that dispatch/board/reply/reconcile/schedule events carry owner_approved/owner_approved_at is only met for the decision/dispatch pair. Audit provenance must follow links rather than each event.",
        "recommendation": "Propagate owner_approval_id, owner_approved and owner_approved_at into all post-approval MVP board/reply/reconcile/schedule/seat/UX events (and OUTCOME), or explicitly amend the contract and tests to state where approval provenance is carried."
    },
    {
        "id": "R5-F-10",
        "severity": "major",
        "title": "mvp_courier.py approve silently reuses an existing approval_id bound to another order and emits false approval evidence",
        "status": "open",
        "files": [
            "tools/mvp_courier.py:205-245 (existing MVP_OWNER_APPROVAL found by id only; row reused without binding comparison; order rewritten and evidence emitted with new order fields)"
        ],
        "case_refs": ["R5-MC11"],
        "evidence": {
            "journal_bound_work_order": "WO-MVP-R5-APP-1",
            "journal_bound_card": "CARD-MVP-R5-APP-1",
            "cmd_approve_target": "WO-MVP-R5-APP-2 / CARD-MVP-R5-APP-2 / same approval_id",
            "rc": 0,
            "stdout_ok": True,
            "rewritten_owner_approved": True,
            "evidence_work_order": "WO-MVP-R5-APP-2"
        },
        "impact": "Dispatch still fails closed on binding mismatch (verify_owner_approval compares journal row), but the CLI reports success, rewrites a different work order as owner-approved, and overwrites the approval evidence JSON with false bound fields. Operational/audit integrity is compromised and an Owner could be misled.",
        "recommendation": "If an approval_id already exists, require every bound field (work_order_id, spec_hash, board_card_id, owner_approved_at, source) to match; reject mismatch with nonzero exit and do not rewrite work order/evidence. Add idempotent re-approve test and mismatch test."
    },
    {
        "id": "R5-F-11",
        "severity": "major",
        "title": "mvp_courier.py complete double-hashes deliverable bytes, recording sha256(hex) instead of sha256(file)",
        "status": "open",
        "files": [
            "tools/mvp_courier.py:385 (sha256_prefixed(file_sha256(deliverable)) hashes the hex string)",
            "tools/run_mvp_full_chain.py:129 (same double-hash pattern for input brief; line 562 uses sha256_prefixed(text) correctly for live deliverable)"
        ],
        "case_refs": ["R5-MC14", "R5-MC10"],
        "evidence": {
            "in_partition_file_true_sha256": "sha256:8cd9cd84e728f1c460c09303556dae38f222524d96e5ff9aee8e820e7cde3563",
            "cli_recorded_digest": "sha256:af6eeeb7719c5c13fe36b10ef599891657e943241ef3b86797b19dfdf2e465eb",
            "recorded_is_double_hash": True,
            "reply_status": "COMPLETED"
        },
        "impact": "Any completion through the documented mvp_courier.py complete command records a digest that cannot be verified against the deliverable file, contrary to evidence/11's correct sha256 convention and the structured reply contract.",
        "recommendation": "Use 'sha256:' + file_sha256(path) (or sha256_prefixed(Path.read_bytes())) and add a test asserting recorded digest == hashlib.sha256(file bytes). Also correct the input-brief digest generation if its contract is raw file bytes."
    }
]

reviewed_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


verified = [
    {"id": "V5-01", "item": "REVIEW-SUBJECT independently recomputed: 141 entries, recorded canonical subject_digest sha256:7bc86d984c7f20f3905e857365b725c3e06615b8164de10350c15e3f4bbebd8d, recomputed same; missing=[], changed=[], extra=[], file_count matches; exclusion audit shows only __pycache__/*.pyc in protected dirs and no source/evidence(00-09,11)/mvp scope file wrongly excluded."},
    {"id": "V5-02", "item": "Independent full pytest with bundled Python, env PYTHONDONTWRITEBYTECODE=1/PYTHONUTF8=1, PYTHONPATH=<segment2>/src;<segment2>, -B -m pytest -q -o addopts= -p no:cacheprovider --basetemp <temp>: exit 0, tail '247 passed, 112 subtests passed in 12.66s' (raw ref second-seat/review-round5/pytest-round5-raw.txt)."},
    {"id": "V5-03", "item": "Source tree snapshot before/after all review actions (non-second-seat, 1061 files, 15,278,952 bytes): canonical manifest sha256:103c71986de9eea75ba15021b0c5c688850c0e8353eb181516a7200b3ebaf096 both times; added=[], removed=[], changed=[]; subject digest re-verified true after probe."},
    {"id": "V5-04", "item": "R4-F-02 closed: chain-break repro (temp journal, NARROW first, tamper seq1) returns ok=false, mode=COMPOSITE_SHADOW, reason=JOURNAL_CHAIN_INVALID, state dispatch_frozen=true, end_reason=JOURNAL_CHAIN_INVALID, alerts contains JOURNAL_CHAIN_INVALID with dispatch_frozen=true, notifier list contains JOURNAL_CHAIN_INVALID_FREEZE, can_dispatch=false, remaining includes JOURNAL_CHAIN_INVALID and ACTIVATION_STATE_INTEGRITY_INVALID, ACTIVATION_DENIED increments (R5-J01)."},
    {"id": "V5-05", "item": "R3-F-01 still closed: six repros, criteria-listed 4 names, payload full_enforce_enabled=true, malformed timestamp fail-closed, snapshot exclusion, and active-guardrail ENFORCE transition freeze all expected; authorization/proposal/real-canary controls no false positive (R5-E01..E12)."},
    {"id": "V5-06", "item": "R3-F-02 still closed: forged caller sleep_declarations ignored with rejected_sleep_exclusions>=1, forged registry flagged PC_SLEEP_REGISTRY_DIGEST_MISMATCH and sleep_excluded_seconds=0, shipped pin matches and entries empty (R5-S01..S03)."},
    {"id": "V5-07", "item": "R3-F-05/R3-F-06 still closed: R5-J01 proves chain-break hard freeze; evidence/08 source=DAEMON_JOURNAL_PROJECTION, COMPOSITE_SHADOW/enabled=false, 25 conditions, n=7, 3.929701h, heartbeat coverage 0.0102548; drill uses journal=live_journal and service uses journal=self.journal (R5-D01)."},
    {"id": "V5-08", "item": "R4-F-01 closed: HANDOFF/FINAL no longer contain an uncorrected attempt-1 task-cancelled/all-rolled-back claim; they state attempt1 terminal close ok, task update cancelled failed stable_pane_required, rollback_ok=false, task/audit retained, no redispatch; attempt3 has rollback_ok=true, both terminals closed, task cancelled. EXIT-GATE has no contrary attempt1 claim (R5-D02)."},
    {"id": "V5-09", "item": "Core negatives remain rejected: approve direct/reply/admin+maintenance/owner_override all DENY, approved/executed false, daemon_approve_capable false, 4 APPROVAL_CALL_REJECTED + 1 L1_ENVELOPE_ISSUED, secret not persisted; canary subset would-block only, dual-true both orders rejected; 116/300 single-account read-only, 9 mutation/claim attempts denied; forged card receipt/reconciler/shadow stats/headers/empty allowlist/raw token rejected; fake vs REAL_ISOLATED crossclaim rejected while attempt3 rollback true and fake crash logic-only (R5-C01..C14 baseline)."},
    {"id": "V5-10", "item": "MVP mode mechanics (excluding R5-F-06): default off, separate from activation gate, journal-attached controller ignores handwritten state file, Owner directive source enables and new controller projects enabled, daemon source MVP_MODE_ENABLED/MVP_OWNER_APPROVAL rejected by journal, service/dispatch source has no self-enable/approve call path (R5-A01/A03/A04/A05/A06)."},
    {"id": "V5-11", "item": "MVP per-dispatch approval enforced: missing owner_approved rejected OWNER_APPROVAL_REQUIRED + audited, self-claimed approval without journal rejected, 7h expired rejected OWNER_APPROVAL_EXPIRED, spec/board/timestamp mismatch all OWNER_APPROVAL_MISMATCH, single-use reuse OWNER_APPROVAL_ALREADY_USED and resubmit ALREADY_CONSUMED with dispatcher called once, daemon approval source rejected (R5-B01..B06)."},
    {"id": "V5-12", "item": "MVP normal whitelist path works: valid approval dispatches once with REAL_MVP/activation_gate_used=false/evidence valid; second active order rejected MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER; second seat rejected; unsafe partition/spec kind/target/category and all 8 configured forbidden verbs rejected; valid isolated small-build scope accepted; invalid flags/fields emit exact codes; non-MVP REAL still requires activation gate (R5-MC01..MC05)."},
    {"id": "V5-13", "item": "Live journal/evidence consistency: chain_ok=true 67 events; card-002 required 13-event chain present, all mvp=true + board_card_id, statuses IN_PROGRESS->DONE, reply COMPLETED, reconcile dropped=false/redispatch=0/task-list+dispatch-show observed, schedule CLOSE_CARD; evidence/11 dispatch ctx_2de0700b0b3f, task task_203ed905e444, deliverable sha256:15264c9f...c37c88d (1400 chars), reply/schedule/board match; card-001 only created/requested/approval/pending/indeterminate/blocked, no DISPATCH_DISPATCHED, BLOCKED, never redelivered; exactly one mvp DISPATCH_DISPATCHED on WO-002 (R5-V01..V03)."},
    {"id": "V5-14", "item": "Structured reply/board projection works on valid inputs: invalid/free-text statuses all rejected REPLY_STATUS_INVALID, five escaping deliverable paths rejected, reversed times rejected, invalid schedule action rejected, dropped-not-recovered rejected; four schedule actions map mechanically to DONE/NEEDS_FIX/UNLOCK_NEXT_CARD/FOLLOWUP_CARD and valid COMPLETED reply projects; no events appended on rejected inputs (R5-MC12/MC13)."},
    {"id": "V5-15", "item": "Kill switch works: temp latch 7.2ms / reject 3.0ms (<1000ms), dispatcher 0 calls, new controller remains latched, daemon clear rejected, Owner enable restores; live evidence 11-MVP-KILL-SWITCH matches journal kill/reject/restore event ids, latencies 15.184ms/3.727ms, dispatcher_called_count=0, current gate restored allowed=true (R5-G01/G02)."},
    {"id": "V5-16", "item": "MVP did not claim activation gate passed: config activation-criteria sha256 still 2d5a3207...c70ea, evidence/08 COMPOSITE_SHADOW/enabled=false/no_real_dispatch_enabled=true/25 conditions including 4 TS stale, live shadow denominator n=7 with no MVP task, config separate/single-seat/max_inflight=1, global_seat_cap=1, segment3/manual-paste/narrow-slice/Tailscale/SCM pending false (R5-H01). HANDOFF/FINAL/EXIT-GATE quote 25."},
    {"id": "V5-17", "item": "Baseline comparison independently verified: all 7 parent source_originals sha256+bytes match on disk; 6 conflicts registered with Owner directive refs and resolutions; no_cross_endorsement lists derived docs as non-authority; real_gate_not_relaxed_check all true (R5-I02)."},
    {"id": "V5-18", "item": "External-writes registers: plan and results contain exactly EW-01..07, each with nonempty rollback and verification; EW-06 coordinator handle/tab match mvp/coordinator-terminal.json; EW-07 attempt2 dispatch/task/run/deliverable sha match evidence11 and raw worker receipt; EW-02/03 not performed, EW-06/07 performed (R5-I03). Usage doc covers Muse request, Owner per-dispatch approve, kill, and card43 standing-approval gap (R5-I01)."},
    {"id": "V5-19", "item": "Documentary status honesty (apart from R5-F-07 seal note/R5-F-08 stale 21/R5-F-09 provenance): EXIT-GATE keeps ticket acceptance conditions separate from external_runtime_pending, marks round5 conditions false and all_ticket_acceptance_conditions_met=false, claim TEST_ENV_ONLY, host_authenticity_verified=false, owner_acceptance PENDING_OWNER, real_spend_usd=0, Tailscale NoState/self_online false/No serve config, SCM unregistered, segment3 takeover false/manual paste false, no SUNF/approve downgrade; round1-4 history preserved (R5-D03)."}
]

round4_disposition = [
    {"id": "R4-F-01", "status": "closed", "probe_case_ids": ["R5-D02"], "note": "HANDOFF/FINAL corrected attempt-1 wording: terminal close ok, task cancellation failed stable_pane_required, rollback_ok=false, task/audit retained, never retried; attempt3 is full rollback. No uncorrected task-cancelled/all-rolled-back claim found."},
    {"id": "R4-F-02", "status": "closed", "probe_case_ids": ["R5-J01"], "note": "Journal chain break now hard-freezes with dispatch_frozen=true, end_reason=JOURNAL_CHAIN_INVALID, alert list, notifier JOURNAL_CHAIN_INVALID_FREEZE, COMPOSITE and can_dispatch=false."}
]

round3_disposition = [
    {"id": "R3-F-01", "status": "closed", "probe_case_ids": ["R5-E01","R5-E02","R5-E03","R5-E04","R5-E05","R5-E06","R5-E07","R5-E08","R5-E09","R5-E10","R5-E11","R5-E12"], "note": "Enforce transition/payload detector and guardrail freeze remain fixed."},
    {"id": "R3-F-02", "status": "closed", "probe_case_ids": ["R5-S01","R5-S02","R5-S03"], "note": "Caller sleep override ignored; forged registry flagged; pinned registry empty."},
    {"id": "R3-F-03", "status": "closed_disclosed_test_only_residual", "probe_case_ids": ["R5-R02","R5-R03"], "note": "Journal-attached gate ignores caller sealed metrics; journal-less branch explicitly labelled test-only; service attaches journal."},
    {"id": "R3-F-04", "status": "closed_disclosed_process_scoped_hmac_residual", "probe_case_ids": ["R5-R01"], "note": "Fresh gate rejects state from another instance (STATE_HMAC_INVALID) and fails closed."},
    {"id": "R3-F-05", "status": "closed", "probe_case_ids": ["R5-J01"], "note": "Chain break disengages narrow slice and hard-freezes; R4-F-02 observability residual fixed."},
    {"id": "R3-F-06", "status": "closed", "probe_case_ids": ["R5-D01"], "note": "Evidence 08 uses DAEMON_JOURNAL_PROJECTION, n=7, COMPOSITE/enabled=false, 25 conditions; live denominator excludes MVP events."},
    {"id": "R3-F-07", "status": "closed_disclosed_no_inband_reset_residual", "probe_case_ids": ["R5-R04","R5-R05"], "note": "No reset endpoint; unverified reset rejected and latch kept; verified reset clears latch but remains COMPOSITE."},
    {"id": "R3-F-08", "status": "pending_post_review_closeout", "probe_case_ids": ["R5-D04"], "note": "Final post-round5 reseal/readback/restore, evidence/09 second-seat block refresh and CLOSEOUT-CONFIRMATION remain for maker after this round; do not claim final seal before it is run (see R5-F-07)."}
]

blocking = sum(1 for f in findings if f["severity"] == "blocking")
major = sum(1 for f in findings if f["severity"] == "major")
minor = sum(1 for f in findings if f["severity"] == "minor")

review = {
    "schema": "TRACK1-S2-SECOND-SEAT-REVIEW/1",
    "review_round": 5,
    "reviewer_id": "second-seat-fresh-context-round5",
    "reviewer_mode": "FRESH_CONTEXT_READ_ONLY_SAME_MODEL_BOUNDED",
    "maker_checker_separate": True,
    "same_model_bounded": True,
    "claim_ceiling": "TEST_ENV_ONLY",
    "host_authenticity_verified": False,
    "subject_digest": subject_ver["recomputed_subject_digest"],
    "subject_digest_verified": bool(subject_ver["digests_match"] and not subject_ver["missing"] and not subject_ver["changed"] and not subject_ver["extra"]),
    "subject_file_count": subject_ver["recomputed_file_count"],
    "reviewed_at_utc": reviewed_at,
    "verdict": "FAIL",
    "verdict_basis": "Original baseline security probes pass (247 passed/112 subtests; R3-F-01/02/05/06 remain closed; R4-F-01/F-02 closed; subject digest matches 141 files). However six new blocking findings remain: (1) mvp_courier.py dispatch accepts unvalidated --workdir/--agent overrides, bypassing the segment2/mvp/work partition and single-Codex scope; (2) an indeterminate first MVP dispatch does not hold the single seat, allowing a second work order; (3) mvp_courier.py complete marks board DONE/frees seat on dropped unrecovered reconciliation; (4) complete accepts an out-of-partition --deliverable and records COMPLETED under an in-partition path; (5) request work_order_id path traversal writes envelope outside root; and (6) EXIT-GATE claims post-round5 final reseal/rollback records in seal while the current 145-file archive predates MVP and only contains EW-01..05. Additional major findings cover journal-less state-file enablement, approve-ID reuse writing false evidence, and double-hashed deliverable digests; minor findings cover stale 21-condition docs and missing approval provenance on lifecycle events. Verdict FAIL under the stated blocking criteria.",
    "blocking_count": blocking,
    "major_count": major,
    "minor_count": minor,
    "findings": findings,
    "verified": verified,
    "round4_disposition": round4_disposition,
    "round3_disposition": round3_disposition,
    "adversarial_cases_ref": "second-seat/ADVERSARIAL-CASES.json",
    "adversarial_probe_ref": "second-seat/review-round5/probe_adversarial_round5.py",
    "adversarial_probe_raw_ref": "second-seat/review-round5/probe-run.json",
    "pytest_raw_ref": "second-seat/review-round5/pytest-round5-raw.txt",
    "pytest_summary": {"exit_code": int(pytest_exit), "tail": pytest_tail},
    "subject_snapshot_refs": {
        "pre_run": "second-seat/review-round5/source-snapshot-before.json",
        "post_run": "second-seat/review-round5/source-snapshot-after.json",
        "comparison": "second-seat/review-round5/source-snapshot-comparison.json",
        "canonical_manifest_sha256": snapshot_comp["after"]["canonical_manifest_digest"],
        "file_count": snapshot_comp["after"]["file_count"],
        "total_bytes": snapshot_comp["after"]["total_bytes"],
        "added": snapshot_comp["added"],
        "removed": snapshot_comp["removed"],
        "changed": snapshot_comp["changed"]
    },
    "adversarial_case_summary": summary,
    "next_actions_required": [
        "Fix the five MVP enforcement/tool bypasses R5-F-01..R5-F-05 before any further live MVP dispatch: constrain/remove dispatch overrides and validate workdir/agent/from/seat-spec; hold the seat on indeterminate/unknown outcomes; gate schedule/DONE on a successful reconciliation; validate --deliverable containment; validate work_order_id and envelope path before write.",
        "Fix R5-F-06 (journal-less controller state trust), R5-F-10 (approve-ID reuse/mismatch), R5-F-11 (deliverable digest double-hash), and docs R5-F-08/R5-F-09; add regression tests for each.",
        "Correct EXIT-GATE seal metadata (R5-F-07): label the 12:49 145-file archive PRE_FINAL_RESEAL_PENDING and set seal/rollback-in-seal acceptance false until an actual post-fix reseal includes MVP files and EW-01..07. Then reseal/readback/restore and update EXIT-GATE/HANDOFF/FINAL/evidence/09.",
        "Re-run full pytest and this round5 independent probe after fixes; refresh REVIEW-SUBJECT (new digest), round5 review/ADVERSARIAL-CASES, then write second-seat/CLOSEOUT-CONFIRMATION.json only after reading back the final seal.",
        "Keep TEST_ENV_ONLY / host_authenticity_verified=false / PENDING_OWNER; do not claim host attestation, production release, formal qualification, SUNF assembly, approve delegation, or activation-gate pass."
    ],
    "scope_note": "Round5 covers the original TRACK1-DAEMON-S2 baseline plus the Owner 2026-12-29 20:05/20:12 MVP mode. Review was read-only on the subject tree; only second-seat/** was written; probe mutations were confined to system temp. No host attestation, production release, formal qualification, SUNF assembly, or approve delegation is claimed; claim ceiling TEST_ENV_ONLY."
}

# Cross-check that every unmet probe case maps to an open finding.
case_by_id = {c["id"]: c for c in probe_raw["cases"]}
finding_case_refs = {ref for f in findings for ref in f["case_refs"]}
unmet = set(summary["unmet_case_ids"])
assert unmet <= finding_case_refs, (unmet, finding_case_refs)
assert set(probe_raw["summary"]["unmet_case_ids"]) == unmet

review_path = ROOT / "second-seat" / "round5-review.json"
review_path.write_text(json.dumps(review, ensure_ascii=False, indent=2, sort_keys=False) + "\n",
                       encoding="utf-8")

md = []
md.append("# 第二席獨立審查 — ROUND 5（原卡31基線＋Owner 20:05/20:12 MVP 模式）\n")
md.append(f"- 審查者：`second-seat-fresh-context-round5`（fresh context / read-only / same-model bounded / Maker≠Checker）")
md.append("- 宣稱上限：`TEST_ENV_ONLY`；`host_authenticity_verified=false`")
md.append(f"- 判定：**FAIL** — blocking **{blocking}** / major **{major}** / minor **{minor}**")
md.append(f"- 主體：`REVIEW-SUBJECT.json` digest `{subject_ver['recomputed_subject_digest']}`，{subject_ver['recomputed_file_count']} files（獨立重算一致；missing/changed/extra 全 0）")
md.append("- 範圍：原基線＋Owner 2026-12-29 20:05/20:12 追加 MVP 模式。\n")
md.append("## 獨立重跑\n")
md.append(f"- pytest（bundled Python、`PYTHONDONTWRITEBYTECODE=1`、`PYTHONUTF8=1`、`PYTHONPATH=<segment2>/src;<segment2>`、`-B -m pytest -q -o addopts= -p no:cacheprovider --basetemp <temp>`）：exit **{pytest_exit}**，tail：`{pytest_tail.splitlines()[-1] if pytest_tail.splitlines() else ''}`（raw `second-seat/review-round5/pytest-round5-raw.txt`）。")
md.append(f"- 動作前後 source 樹快照（排除 `second-seat/**`）：{snapshot_comp['after']['file_count']} files / {snapshot_comp['after']['total_bytes']:,} bytes；canonical manifest `{snapshot_comp['after']['canonical_manifest_digest']}` 前後相同；added/removed/changed 皆空；subject digest 重算仍一致。")
md.append(f"- Round5 probe：{summary['case_count']} cases、expectation_met **{summary['cases_expectation_met']}** / unmet **{summary['cases_expectation_unmet']}**；unmet：`{', '.join(summary['unmet_case_ids'])}`。全部 mutation 只在系統 temp；raw `second-seat/review-round5/probe-run.json`。\n")
md.append("## R4-F-01 / R4-F-02 收尾\n")
md.append("| Finding | 結論 | 證據 |\n|---|---|---|\n| R4-F-01 (blocking) | **closed** | `R5-D02`：HANDOFF/FINAL 已無未更正的 attempt-1 task cancelled／all rolled back 宣稱；明寫 terminal close ok、task cancel 失敗 `stable_pane_required`、`rollback_ok=false`、task/audit retained、未重派；attempt3 才是 `rollback_ok=true`。 |\n| R4-F-02 (minor) | **closed** | `R5-J01`：鏈斷後 `mode=COMPOSITE_SHADOW`、`dispatch_frozen=true`、`end_reason=JOURNAL_CHAIN_INVALID`、alerts 含 `JOURNAL_CHAIN_INVALID`、notifier 有 `JOURNAL_CHAIN_INVALID_FREEZE`、can_dispatch=false、ACTIVATION_DENIED 入帳；R3-F-05 已一併關閉。 |\n")
md.append("## 關鍵結論\n")
md.append("- **原基線安全負例仍過**：R3-F-01 enforce transition／payload detector、R3-F-02 caller sleep override／偽造 registry、R4-F-02 鏈斷硬 freeze、R3-F-06 evidence 08 journal projection（25 條件、n=7、MVP 事件未進分母）全部維持；approve 四面、雙真 canary、116/300 分母、偽造收據／統計／header、fake vs real crossclaim 全拒。")
md.append("- **MVP 正常路徑與 journal/evidence 一致**：mode 預設關、Owner source 可開、daemon source 被拒、逐件核准（缺失／自稱／過期／不符／重用）與正常單席派工核心測試過；live journal 67 events chain ok，CARD-MVP-002 全鏈 mvp=true+board_card_id、reply COMPLETED、dropped=false、redispatch=0、CLOSE_CARD、board DONE，evidence 11 dispatch `ctx_2de0700b0b3f`／task `task_203ed905e444`／deliverable `sha256:15264c9f...c37c88d` 一致；WO-001 只有 pending+indeterminate、BLOCKED、無 DISPATCH_DISPATCHED、未重派，總共僅一件 MVP 真 dispatch；UX 數字與事件時間一致；kill switch 閂鎖／3.7ms 拒／dispatcher 0 與 live evidence 相符；activation criteria sha 未改。")
md.append("- **但 MVP 操作介面／狀態機有 6 個 blocking**（詳下）；另有 3 個 major、2 個 minor。這些是未驗證完成的邊界或會導致未核准／並行／越界派工或治理失真的問題，依判定規則為 **FAIL**。\n")
md.append("## Findings\n")
for f in findings:
    md.append(f"### {f['id']} — {f['severity'].upper()}\n")
    md.append(f"- **{f['title']}**")
    md.append(f"- 案例：`{', '.join(f['case_refs'])}`")
    md.append(f"- 影響：{f['impact']}")
    md.append(f"- 修正：{f['recommendation']}\n")
md.append("## 本次寫入檔案（全部在 `second-seat/**`）\n")
md.append("- `second-seat/review-round5/source-snapshot-before.json`")
md.append("- `second-seat/review-round5/source-snapshot-after.json`")
md.append("- `second-seat/review-round5/source-snapshot-comparison.json`")
md.append("- `second-seat/review-round5/subject-verification.json`")
md.append("- `second-seat/review-round5/verify_subject.py`")
md.append("- `second-seat/review-round5/pytest-round5-raw.txt`")
md.append("- `second-seat/review-round5/pytest-round5-exit.txt`")
md.append("- `second-seat/review-round5/probe_adversarial_round5.py`")
md.append("- `second-seat/review-round5/probe-run.json`")
md.append("- `second-seat/review-round5/probe-run-stdout.txt`")
md.append("- `second-seat/review-round5/build_round5_review.py`")
md.append("- `second-seat/ADVERSARIAL-CASES.json`")
md.append("- `second-seat/round5-review.json`")
md.append("- `second-seat/round5-review.md`")
md.append("\n無任何 subject/source/evidence/config/test/state 檔案被修改；未寫 `CLOSEOUT-CONFIRMATION.json`（依指示留待最終封存讀回後）。\n")
(ROOT / "second-seat" / "round5-review.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print(json.dumps({"review": str(review_path), "md": str(ROOT / "second-seat" / "round5-review.md"),
                  "verdict": review["verdict"], "blocking": blocking, "major": major, "minor": minor,
                  "subject_digest": review["subject_digest"], "subject_file_count": review["subject_file_count"],
                  "case_count": summary["case_count"], "unmet": summary["unmet_case_ids"]},
                 ensure_ascii=False, sort_keys=True))
