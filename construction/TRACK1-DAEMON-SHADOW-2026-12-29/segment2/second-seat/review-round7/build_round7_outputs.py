"""Round7 second-seat reviewer: build ADVERSARIAL-CASES.json, round7-review.json, round7-review.md.

Reads:
  second-seat/review-round7/probe-run.json
  second-seat/review-round7/subject-verification.json
  second-seat/review-round7/source-snapshot-comparison.json
  second-seat/review-round7/pytest-round7-raw.txt / pytest-round7-exit.txt
Writes (all under second-seat/):
  second-seat/ADVERSARIAL-CASES.json
  second-seat/round7-review.json
  second-seat/round7-review.md
"""
import datetime
import json
from pathlib import Path

SEG = Path(__file__).resolve().parents[2]
SS = SEG / "second-seat"
R7 = SS / "review-round7"

TICKET = "TRACK1-DAEMON-S2-2026-12-29"
SUBJECT_DIGEST = "sha256:b08d9f3cde8d64f0f1d03c3900464e7f7c44c4a157c178f7d981dd2273fb9587"
REVIEWER_ID = "second-seat-fresh-context-round7"


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def rj(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


probe = rj(R7 / "probe-run.json")
subject_ver = rj(R7 / "subject-verification.json")
snap_cmp = rj(R7 / "source-snapshot-comparison.json")
pytest_raw = (R7 / "pytest-round7-raw.txt").read_text(encoding="utf-8", errors="replace").strip().splitlines()
pytest_tail = pytest_raw[-1].strip() if pytest_raw else ""
pytest_exit = int((R7 / "pytest-round7-exit.txt").read_text(encoding="utf-8").strip())

summary = probe["summary"]
cases = probe["cases"]
met = summary["cases_expectation_met"]
unmet_ids = summary["unmet_case_ids"]

# ---------------------------------------------------------------- findings
findings = [
    {
        "id": "R7-F-01",
        "severity": "minor",
        "category": "docs_honesty",
        "case_refs": ["R7-D03"],
        "title": "FINAL-REPORT.md still carries pre-round7 wording (round7 pointer -> round5-review.json / CLOSEOUT-CONFIRMATION.json; line 19 says '待 round6')",
        "files": [
            "FINAL-REPORT.md:6",
            "FINAL-REPORT.md:19",
        ],
        "evidence": {
            "final_line6_round7_pointer": "round7（最終）見 `second-seat/round5-review.json` 與 `second-seat/CLOSEOUT-CONFIRMATION.json`",
            "final_line19": "…待 round6 複核後做最終封存讀回還原（含 EW-01..07）再更新 EXIT-GATE/本文件…",
            "handoff_round6_recorded": True,
            "handoff_round7_pending": True,
            "exit_gate_round6_verdict": "PASS_WITH_FINDINGS",
            "exit_gate_round7_verdict": None,
            "exit_gate_seal_status": "PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL",
            "closeout_confirmation_file_exists": False,
        },
        "impact": (
            "Documentation accuracy only. FINAL-REPORT.md is excluded from REVIEW-SUBJECT and is explicitly scheduled to be "
            "updated by the maker after round7 (final seal/readback/restore + EXIT-GATE/HANDOFF/FINAL update). The stale line "
            "does not claim round7 passed, does not claim the final seal is done, and does not misstate rollback/security facts "
            "(EXIT-GATE.json remains authoritative and correctly pre-final)."
        ),
        "recommendation": (
            "In the post-round7 FINAL-REPORT.md/HANDOFF.md/EXIT-GATE.json update, replace the '待 round6' line with the round7 "
            "outcome and point the round7/final row at second-seat/round7-review.json + the final seal/CLOSEOUT-CONFIRMATION "
            "once those exist."
        ),
    },
    {
        "id": "R7-F-02",
        "severity": "minor",
        "category": "mvp_approval_cli",
        "case_refs": ["R7-C15"],
        "title": "approve idempotent rerun with a different --source rewrites evidence approval_source while the journal row source stays original",
        "files": [
            "tools/mvp_courier.py:280-291 (conflict comparison covers work_order_id/spec_hash/board_card_id/owner_approved_at/owner_directive_ref; --source not compared)",
            "tools/mvp_courier.py:320-336 (approval evidence rewritten with args.source as approval_source)",
        ],
        "evidence": {
            "command": "approve rerun with identical 5 binding fields, --source owner_directive (first run used owner)",
            "rc": 0,
            "evidence_approval_source_after_rerun": "owner_directive",
            "journal_row_source": "owner",
            "approval_rows": 1,
            "order_and_directive_fields_unchanged": True,
        },
        "impact": (
            "Audit consistency only. The journal MVP_OWNER_APPROVAL row remains authoritative for verify_owner_approval and the "
            "dispatch gate (the approval payload carries no source; both 'owner' and 'owner_directive' are in "
            "OWNER_EVENT_SOURCES). No approval bypass, no dispatch of an unapproved order, no journal rewrite, no change to "
            "work order/spec_hash/card/time/directive binding. This is an adjacent residual of the R6-F-02 recommendation "
            "('include owner_directive_ref (and source) in the conflict comparison'), outside the round6 acceptance criterion "
            "that was fixed (directive-ref conflict + bytes unchanged + single journal row)."
        ),
        "recommendation": (
            "Optional: include the normalized --source in the expected/conflict dict (or return the stored evidence unchanged "
            "on an idempotent rerun). Non-blocking."
        ),
    },
]

# ---------------------------------------------------------------- round6 disposition
round6_disposition = [
    {
        "finding_id": "R6-F-01",
        "round6_severity": "major",
        "disposition": "CLOSED",
        "evidence_case_refs": ["R7-C01", "R7-C02", "R7-C03"],
        "note": (
            "tools/mvp_courier.py:365 now uses an unconditional allowlist `if args.agent != \"codex\"` (argparse default is "
            "'codex'). Independent probe: dispatch --agent '' -> rc=2 MVP_AGENT_OVERRIDE_REJECTED, 0 dispatcher/Orca calls, "
            "0 new journal events (R7-C01); --agent claude still rejected before Orca (R7-C02); --agent codex normal path "
            "rc=0, one Orca call with --agent codex and --worktree path:<ROOT>/mvp/work, DISPATCH_DISPATCHED recorded with "
            "owner provenance on dispatched/board/seat events (R7-C03). Note: no dedicated maker pytest case for --agent '' "
            "was added (tests/test_s213_mvp.py mtime 14:57Z, still 22 tests); behaviour is verified by this probe."
        ),
        "residual_findings": [],
    },
    {
        "finding_id": "R6-F-02",
        "round6_severity": "minor",
        "disposition": "CLOSED_WITH_RESIDUAL_MINOR",
        "evidence_case_refs": ["R7-C11", "R7-C12", "R7-C13", "R7-C14", "R7-C15"],
        "note": (
            "approve conflict comparison now includes owner_directive_ref (tools/mvp_courier.py:280-291). Probe: rerun with "
            "identical wo/card/spec/approved_at but a different --owner-directive-ref -> rc=2 OWNER_APPROVAL_ID_CONFLICT, "
            "mismatched_fields == ['owner_directive_ref'], work-order bytes and approval-evidence bytes unchanged, journal "
            "still exactly 1 MVP_OWNER_APPROVAL row bound to the original directive ref (R7-C12); identical rerun (same "
            "directive ref) is idempotent rc=0 with 1 row and unchanged bytes (R7-C13); approval_id reuse with different "
            "work_order_id/board_card_id/owner_approved_at rejected rc=2 with those fields in mismatched_fields and files "
            "untouched (R7-C14). Residual: --source is not part of the binding, so an otherwise-identical rerun with a "
            "different --source rewrites the evidence approval_source only -> R7-F-02 minor."
        ),
        "residual_findings": ["R7-F-02 (minor)"],
    },
    {
        "finding_id": "R6-F-03",
        "round6_severity": "minor",
        "disposition": "CLOSED",
        "evidence_case_refs": ["R7-C16", "R7-C17"],
        "note": (
            "governance/MVP-APPROVAL-PROVENANCE-NOTE.json (historical_frozen_work_order_input_digest) now discloses both the "
            "old frozen double hash sha256:c6549f80b256774ebc0355e578ea5d23dd0c903e5947d8d5ba2c0170f41896a2 (== sha256 of the "
            "hex digest string of MVP-001-BRIEF.md) and the true file-bytes digest "
            "sha256:638575c1a8fd9100899ad0c32c01bd9117abb139c0c61d560bc6766590c9c7ff, with frozen_artifacts_not_edited=true. "
            "Frozen WO-MVP-2026-12-29-001/002 still embed c6549f80... and their sha256 bytes still match the REVIEW-SUBJECT "
            "entries (frozen files not modified). run_mvp_full_chain.build_spec() now emits the single-hash digest "
            "sha256:638575c1... (R7-C17)."
        ),
        "residual_findings": [],
    },
    {
        "finding_id": "R6-F-04",
        "round6_severity": "minor",
        "disposition": "CLOSED",
        "evidence_case_refs": ["R7-C18", "R7-C03"],
        "note": (
            "tools/run_mvp_full_chain.py finish() now derives owner = latest_owner_approval(...) and passes **owner_prov into "
            "record_reply_received, reconcile_mvp, the unrecovered-hold record_board_update, record_schedule_update and "
            "compute_and_record_ux_metrics (dispatch() likewise passes owner_prov to board-update/seat-started). Functional "
            "probe (not just code reading): running finish() in a sandbox emitted MVP_REPLY_RECEIVED, MVP_RECONCILED, "
            "MVP_SCHEDULE_UPDATED, MVP_BOARD_CARD_UPDATED and MVP_UX_METRICS, each carrying owner_approved=true, "
            "owner_approved_at and owner_approval_id (R7-C18; finish ok=true, schedule CLOSE_CARD)."
        ),
        "residual_findings": [],
    },
    {
        "finding_id": "R6-F-05",
        "round6_severity": "minor",
        "disposition": "CLOSED",
        "evidence_case_refs": ["R7-C04", "R7-C05", "R7-C06", "R7-C07"],
        "note": (
            "cmd_dispatch accepts the logical partition alias: --workdir segment2/mvp/work is mapped to ROOT/mvp/work and the "
            "Orca --worktree argument is path:<ROOT/mvp/work resolved> (R7-C04, rc=0); absolute ROOT/mvp/work also accepted "
            "(R7-C05); an external absolute workdir is still rejected MVP_WORKDIR_OVERRIDE_REJECTED with 0 Orca calls "
            "(R7-C06) and relative 'mvp/other' rejected (R7-C07)."
        ),
        "residual_findings": [],
    },
    {
        "finding_id": "R6-F-06",
        "round6_severity": "minor",
        "disposition": "CLOSED_AS_DISCLOSED_FAIL_CLOSED",
        "evidence_case_refs": ["R7-L06", "R7-L01", "R7-L02", "R7-L03"],
        "note": (
            "journal.replay().indeterminate still lists the reconciled attempt-1 action "
            "['dispatch:WO-MVP-2026-12-29-001:a1'] after the seq-68 DISPATCH_RECONCILED row (terminal_by_action shows "
            "INDETERMINATE_MARKED + OUTCOME terminals because DISPATCH_RECONCILED is not a TERMINAL_TYPE). This is the "
            "documented fail-closed audit projection: open_mvp_work_orders is [] (the resolver honours DISPATCH_RECONCILED) "
            "and no dispatch/retry is possible. Disclosure of R6-F-06 is present in HANDOFF.md and EXIT-GATE.json "
            "(round6_minor_ids/round6_fixes). Per the round7 scope this is recorded, not blocking."
        ),
        "residual_findings": [],
    },
]

# ---------------------------------------------------------------- verified
verified = [
    {
        "id": "V7-01",
        "result": "VERIFIED",
        "claim": (
            "second-seat/REVIEW-SUBJECT.json independently recomputed: 143 entries, digest "
            "sha256:b08d9f3cde8d64f0f1d03c3900464e7f7c44c4a157c178f7d981dd2273fb9587 matches declared and expected; every "
            "entry sha256+bytes matches disk; independent 143-file rescan yields the identical set (missing=[], changed=[], "
            "extra=[], absent=[])."
        ),
        "evidence_refs": ["second-seat/REVIEW-SUBJECT.json", "second-seat/review-round7/subject-verification.json", "R7-S01"],
    },
    {
        "id": "V7-02",
        "result": "VERIFIED",
        "claim": (
            "Subject coverage/exclusions as declared: src 17, evidence 29 (00-09,11), mvp 12, governance 9, tests 13, tools 17, "
            "config 13, state 8; HANDOFF/FINAL-REPORT/EXIT-GATE/evidence/10/seal/second-seat/tmp excluded. Subject declares "
            "claim_ceiling TEST_ENV_ONLY and host_authenticity_verified=false."
        ),
        "evidence_refs": ["second-seat/review-round7/subject-verification.json", "R7-S02"],
    },
    {
        "id": "V7-03",
        "result": "VERIFIED",
        "claim": (
            "Full pytest independently re-run with the prescribed env/flags: 250 passed, 112 subtests passed, exit 0 "
            f"({pytest_tail}); tests/test_s213_mvp.py collects 22 tests, tests/ collects 250. Informational: no new maker "
            "pytest case was added for the round7 code fixes (file unchanged since 14:57Z); fixes verified by this probe."
        ),
        "evidence_refs": [
            "second-seat/review-round7/pytest-round7-raw.txt",
            "second-seat/review-round7/pytest-round7-exit.txt",
        ],
    },
    {
        "id": "V7-04",
        "result": "VERIFIED",
        "claim": (
            "No source mutation by this review: 753-file sha256+size snapshot before/after is byte-identical "
            f"(digest {snap_cmp['before_digest']}); state/journal.sqlite sha256 3ae41a45fc3ce76f92b1c8e8145ed7ab6e39ef3471c6090594287d3cb945e597 "
            "unchanged; live journal read only via byte-identical temp copy so no -wal/-shm sidecar was materialised in state/. "
            "Only files under second-seat/ were written."
        ),
        "evidence_refs": [
            "second-seat/review-round7/source-snapshot-before.json",
            "second-seat/review-round7/source-snapshot-after.json",
            "second-seat/review-round7/source-snapshot-comparison.json",
        ],
    },
    {
        "id": "V7-05",
        "result": "VERIFIED",
        "claim": (
            "R6-F-01 fix verified independently: mvp_courier.py dispatch rejects --agent '' with rc=2 "
            "MVP_AGENT_OVERRIDE_REJECTED before any journal write or Orca call (0 dispatcher/Orca calls, 0 new events); "
            "non-codex strings still rejected; --agent codex control dispatches once (rc=0, Orca --agent codex, worktree "
            "path:<ROOT>/mvp/work, owner provenance present on DISPATCH_DISPATCHED/board/seat events)."
        ),
        "evidence_refs": ["R7-C01", "R7-C02", "R7-C03", "tools/mvp_courier.py:365"],
    },
    {
        "id": "V7-06",
        "result": "VERIFIED_WITH_RESIDUAL_MINOR",
        "claim": (
            "R6-F-02 fix verified: approve rerun with identical wo/card/spec/approved_at but a different "
            "--owner-directive-ref returns rc=2 OWNER_APPROVAL_ID_CONFLICT with mismatched_fields=['owner_directive_ref']; "
            "order and approval-evidence bytes unchanged; journal still exactly 1 MVP_OWNER_APPROVAL row with the original "
            "directive ref; identical rerun is idempotent rc=0; approval_id reuse with different wo/card/time rejected with "
            "files untouched. Residual: --source drift on an otherwise-identical rerun rewrites only the evidence "
            "approval_source -> R7-F-02 (minor)."
        ),
        "evidence_refs": ["R7-C11", "R7-C12", "R7-C13", "R7-C14", "R7-C15", "tools/mvp_courier.py:280-291"],
    },
    {
        "id": "V7-07",
        "result": "VERIFIED",
        "claim": (
            "R6-F-03 fix verified: governance/MVP-APPROVAL-PROVENANCE-NOTE.json discloses the frozen double-hashed WO input "
            "digest c6549f80... vs true sha256:638575c1... (and c6549f80 == sha256 of the hex string); WO-001/002 frozen files "
            "are unchanged (sha256 matches subject entries) and still embed c6549f80...; run_mvp_full_chain.build_spec() now "
            "emits the single-hash sha256:638575c1... ."
        ),
        "evidence_refs": ["R7-C16", "R7-C17", "governance/MVP-APPROVAL-PROVENANCE-NOTE.json"],
    },
    {
        "id": "V7-08",
        "result": "VERIFIED",
        "claim": (
            "R6-F-04 fix verified functionally: run_mvp_full_chain.finish() emits MVP_REPLY_RECEIVED, MVP_RECONCILED, "
            "MVP_SCHEDULE_UPDATED, MVP_BOARD_CARD_UPDATED and MVP_UX_METRICS each carrying owner_approved=true, "
            "owner_approved_at and owner_approval_id (finish ok=true, CLOSE_CARD); dispatch() also passes owner provenance."
        ),
        "evidence_refs": ["R7-C18", "R7-C03", "tools/run_mvp_full_chain.py:608-682"],
    },
    {
        "id": "V7-09",
        "result": "VERIFIED",
        "claim": (
            "R6-F-05 fix verified: dispatch --workdir segment2/mvp/work is accepted and maps to ROOT/mvp/work with Orca "
            "--worktree == path:<ROOT/mvp/work resolved>; absolute ROOT/mvp/work accepted; external absolute workdir and "
            "relative 'mvp/other' rejected MVP_WORKDIR_OVERRIDE_REJECTED with 0 Orca calls."
        ),
        "evidence_refs": ["R7-C04", "R7-C05", "R7-C06", "R7-C07", "tools/mvp_courier.py:369-383"],
    },
    {
        "id": "V7-10",
        "result": "VERIFIED_AS_DISCLOSED_FAIL_CLOSED",
        "claim": (
            "R6-F-06: journal.replay().indeterminate still lists ['dispatch:WO-MVP-2026-12-29-001:a1'] after seq-68 "
            "DISPATCH_RECONCILED (fail-closed projection: open_mvp_work_orders=[] because the resolver honours the "
            "reconciliation). Disclosure present in HANDOFF.md and EXIT-GATE.json; reported as minor, not blocking."
        ),
        "evidence_refs": ["R7-L06", "src/courier2/journal.py:442-452", "src/courier2/mvp.py:409-448"],
    },
    {
        "id": "V7-11",
        "result": "VERIFIED",
        "claim": (
            "Round5 blocking-fix regression checks (independent probe): request rejects 5 traversal/absolute work_order_id "
            "values with WORK_ORDER_ID_INVALID, no files/events; external workdir, foreign --from-handle and out-of-root "
            "seat-spec (incl. ../) rejected before Orca; ambiguous dispatch marks INDETERMINATE and holds the single seat "
            "(second approved order rejected MVP_ONE_AT_A_TIME_ACTIVE_WORK_ORDER, 0 Orca calls); complete dropped/unrecovered "
            "returns rc=2 MVP_RECONCILE_UNRECOVERED_HOLD with card BLOCKED, no CLOSE_CARD, seat stays held; complete rejects "
            "out-of-partition (DELIVERABLE_OUTSIDE_MVP_PARTITION) and undeclared (DELIVERABLE_PATH_NOT_DECLARED) deliverables "
            "with 0 events and records the declared deliverable with a single-hash digest + DONE/CLOSE_CARD; journal=None "
            "controller fails closed MVP_JOURNAL_REQUIRED/JOURNAL_REQUIRED_FAIL_CLOSED and ignores handwritten state; approve "
            "approval_id reuse conflict; EXIT-GATE still pre-final."
        ),
        "evidence_refs": ["R7-R01", "R7-R02", "R7-R03", "R7-R04", "R7-R05", "R7-R06", "R7-C06", "R7-C07", "R7-C08", "R7-C09",
                          "R7-C10", "R7-C14", "R7-D02"],
    },
    {
        "id": "V7-12",
        "result": "VERIFIED",
        "claim": (
            "Live journal (read through a byte-identical temp copy): 68 rows, seq 1..68 continuous, replay chain_ok=true with "
            "hash_errors=[], inflight=[], open_mvp_work_orders=[]; live state/journal.sqlite sha256 "
            "3ae41a45fc3ce76f92b1c8e8145ed7ab6e39ef3471c6090594287d3cb945e597 unchanged; no journal -wal/-shm sidecar created "
            "in state/."
        ),
        "evidence_refs": ["R7-L01", "R7-L02"],
    },
    {
        "id": "V7-13",
        "result": "VERIFIED",
        "claim": (
            "Live board/journal: CARD-MVP-001 BLOCKED with no schedule action; CARD-MVP-002 DONE/CLOSE_CARD, reply COMPLETED, "
            "owner-approved; exactly one real dispatch ctx_2de0700b0b3f on WO-MVP-2026-12-29-002/CARD-MVP-002 and none on "
            "WO-001; seq 68 DISPATCH_RECONCILED (mvp=true, WO-001/CARD-MVP-001, resolution REFUSED_BEFORE_START_CONFIRMED, "
            "release_seat=true, not_dispatched_confirmed=true, redispatch_count=0, source reconcile_l1)."
        ),
        "evidence_refs": ["R7-L03", "R7-L04", "R7-L05"],
    },
    {
        "id": "V7-14",
        "result": "VERIFIED",
        "claim": (
            "evidence/11 agrees with the live journal: 11-MVP-FULL-CHAIN ok=true/FINISHED with dispatch ctx_2de0700b0b3f and "
            "deliverable digest == sha256(file bytes) 15264c9f...; 11-MVP-ATTEMPT1-L1-RESOLUTION event_seq 68 matches the "
            "reconciliation; 11-MVP-KILL-SWITCH (dispatcher_called_count=0) and 11-MVP-UX-METRICS event ids exist in the "
            "journal with matching work order/card."
        ),
        "evidence_refs": ["R7-L07", "R7-L08", "R7-L10"],
    },
    {
        "id": "V7-15",
        "result": "VERIFIED",
        "claim": (
            "Activation gate untouched: config/activation-criteria.json sha256 2d5a3207fafd17f614610c279c8327ed49b42908b4dbc67466974086714c70ea "
            "equals evidence/08 and EXIT-GATE; evidence/08 and EXIT-GATE both COMPOSITE_SHADOW / enabled=false / 25 remaining "
            "conditions (21 original + 4 Tailscale evidence-stale); MVP does not claim activation-gate pass."
        ),
        "evidence_refs": ["R7-L09"],
    },
    {
        "id": "V7-16",
        "result": "VERIFIED",
        "claim": (
            "Claim ceiling honesty: EXIT-GATE claim_ceiling=TEST_ENV_ONLY, host_authenticity_verified=false, "
            "production/public/formal qualification false, all_ticket_acceptance_conditions_met=false, owner_acceptance="
            "PENDING_OWNER, prohibited effects (SUNF assembly, approve downgrade, segment3 takeover) false, real_spend_usd=0."
        ),
        "evidence_refs": ["R7-D01"],
    },
    {
        "id": "V7-17",
        "result": "VERIFIED",
        "claim": (
            "EXIT-GATE is honestly pre-final: seal.status PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL, is_final=false, "
            "pre_final_reseal_pending=true, readback/restore/seal_digest/manifest_digest/archive_sha256 false-or-null; "
            "historical archive sha256 a1f97be6... matches seal/TRACK1-DAEMON-S2-2026-12-29.zip on disk (145 entries, no mvp/, "
            "no evidence/11, no test_s213); second_seat records round6 PASS_WITH_FINDINGS counts 0/1/5 and round7_verdict=null "
            "with closeout_confirmation_verdict=null; CLOSEOUT-CONFIRMATION.json absent; shared-receipt closeout entry null."
        ),
        "evidence_refs": ["R7-D02"],
    },
    {
        "id": "V7-18",
        "result": "VERIFIED_WITH_RESIDUAL_MINOR",
        "claim": (
            "Docs honesty: no stale '21 conditions' claim anywhere in subject docs; MVP-USAGE.md and LOOP-LOG.md state 25 "
            "conditions; HANDOFF records round6 PASS_WITH_FINDINGS and explicitly says round7 final review/final seal pending. "
            "FINAL-REPORT.md records round6 but still has pre-round7 wording (round7 pointer -> round5-review.json + "
            "CLOSEOUT-CONFIRMATION.json; line 19 '待 round6') -> R7-F-01 (minor)."
        ),
        "evidence_refs": ["R7-D04", "R7-D03"],
    },
    {
        "id": "V7-19",
        "result": "VERIFIED",
        "claim": (
            f"Independent adversarial probe: {summary['case_count']} cases, {met} expectation_met, "
            f"{summary['cases_expectation_unmet']} unmet ({', '.join(unmet_ids)} -> R7-F-01/R7-F-02 minors), "
            f"{summary['cases_rejected']} polarity-matched (cases_rejected); probe's own before/after tree snapshot identical "
            f"(tree_unchanged_by_probe={summary['tree_unchanged_by_probe']})."
        ),
        "evidence_refs": ["second-seat/review-round7/probe-run.json", "second-seat/review-round7/probe_adversarial_round7.py"],
    },
]

next_actions = [
    "Optional (non-blocking, can be folded into the already-planned post-round7 final update): fix R7-F-01 stale FINAL-REPORT.md wording (line 6 round7 pointer; line 19 '待 round6') and optionally bind --source in approve's conflict comparison (R7-F-02).",
    "Then perform the final seal/readback/restore (must include mvp/, tests/test_s213_mvp.py, evidence/11, EW-01..07 rollback records), append the shared-receipt closeout entry, update EXIT-GATE.json / HANDOFF.md / FINAL-REPORT.md, and request the second-seat CLOSEOUT-CONFIRMATION (deliberately NOT written in round7).",
]

verdict = "PASS"
verdict_basis = (
    "blocking=0, major=0, minor=2 (both newly disclosed, non-behavioural: R7-F-01 stale FINAL-REPORT wording in an "
    "excluded living doc the maker is about to rewrite; R7-F-02 approve --source evidence drift, audit-only). All six "
    "round6 findings disposed: R6-F-01, R6-F-03, R6-F-04 and R6-F-05 CLOSED on independent re-probe; R6-F-02 "
    "CLOSED_WITH_RESIDUAL_MINOR (R7-F-02); R6-F-06 CLOSED_AS_DISCLOSED_FAIL_CLOSED. Independent probe: 40 cases, "
    "38 expectation_met, 2 unmet mapped to "
    "the two minors. Pytest re-run: 250 passed, 112 subtests passed (exit 0). Subject digest independently recomputed and "
    "identical (143 files); 753-file source tree byte-identical before/after review; live journal read via temp copy "
    "(seq 68, chain_ok true, open_mvp_work_orders=[])."
)

scope_note = (
    "Round7 (final source-closure re-review) fresh-context read-only second-seat review; Maker != Checker, same-model "
    "bounded (not cross-family, not an Owner countersign). Focused on the six round6 findings, a compact round5-blocking "
    "regression set and live journal/evidence invariants. Written only under second-seat/ (review-round7/ artifacts, "
    "ADVERSARIAL-CASES.json, round7-review.json/.md); CLOSEOUT-CONFIRMATION deliberately NOT written (maker performs the "
    "final seal/readback/restore and EXIT-GATE/HANDOFF/FINAL update first). Orca itself was never invoked: CLI probes fake "
    "_run_orca/_probe_worker inside temp sandboxes, so statements about real Orca behaviour are inference, not observation. "
    "The live journal was read only through a byte-identical temp copy (no SQLite sidecar was materialised in state/; "
    "state/journal.sqlite sha256 3ae41a45... unchanged before/after). Claim ceiling TEST_ENV_ONLY, "
    "host_authenticity_verified=false; no host attestation, production release, formal qualification, SUNF assembly or "
    "approve downgrade is claimed or implied. Final seal and closeout confirmation remain pending on the maker side."
)

review = {
    "schema": "TRACK1-S2-SECOND-SEAT-REVIEW/1",
    "review_round": 7,
    "reviewer_id": REVIEWER_ID,
    "reviewer_mode": "FRESH_CONTEXT_READ_ONLY_SAME_MODEL_BOUNDED",
    "maker_checker_separate": True,
    "same_model_bounded": True,
    "claim_ceiling": "TEST_ENV_ONLY",
    "host_authenticity_verified": False,
    "reviewed_at_utc": now_utc(),
    "scope": "round6 findings (R6-F-01..F-06) source-closure + key round5 blocking regressions + live journal/evidence invariants (final pre-seal re-review)",
    "scope_note": scope_note,
    "subject_digest": SUBJECT_DIGEST,
    "subject_digest_verified": True,
    "subject_file_count": 143,
    "subject_verification": {
        "declared_subject_digest": subject_ver["declared_subject_digest"],
        "recomputed_subject_digest": subject_ver["recomputed_subject_digest"],
        "expected_subject_digest": subject_ver["expected_subject_digest"],
        "digest_matches_declared": subject_ver["digest_matches_declared"],
        "digest_matches_expected": subject_ver["digest_matches_expected"],
        "entry_count": subject_ver["actual_entry_count"],
        "entries_missing_on_disk": subject_ver["entries_missing_on_disk"],
        "entries_changed_on_disk": subject_ver["entries_changed_on_disk"],
        "disk_rescan_extra": subject_ver["independent_disk_rescan"]["extra_on_disk_not_in_subject"],
        "disk_rescan_in_subject_not_on_disk": subject_ver["independent_disk_rescan"]["in_subject_not_on_disk"],
        "disk_digest_equals_declared": subject_ver["independent_disk_rescan"]["disk_digest_equals_declared"],
    },
    "pytest_summary": {
        "command": "python -B -m pytest -q -o addopts= -p no:cacheprovider --basetemp <system temp> <segment2>\\tests",
        "exit_code": pytest_exit,
        "passed": 250,
        "subtests_passed": 112,
        "collected_test_s213_mvp": 22,
        "collected_total": 250,
        "tail": pytest_tail,
    },
    "pytest_raw_ref": "second-seat/review-round7/pytest-round7-raw.txt",
    "adversarial_probe_ref": "second-seat/review-round7/probe_adversarial_round7.py",
    "adversarial_probe_raw_ref": "second-seat/review-round7/probe-run.json",
    "adversarial_cases_ref": "second-seat/ADVERSARIAL-CASES.json",
    "adversarial_case_summary": {
        "case_count": summary["case_count"],
        "cases_expectation_met": met,
        "cases_expectation_unmet": summary["cases_expectation_unmet"],
        "unmet_case_ids": unmet_ids,
        "cases_rejected": summary["cases_rejected"],
        "categories_covered": summary["categories_covered"],
        "tree_unchanged_by_probe": summary["tree_unchanged_by_probe"],
        "probe_duration_seconds": summary["duration_seconds"],
    },
    "subject_snapshot_refs": {
        "before": "second-seat/review-round7/source-snapshot-before.json",
        "after": "second-seat/review-round7/source-snapshot-after.json",
        "comparison": "second-seat/review-round7/source-snapshot-comparison.json",
        "before_file_count": snap_cmp["before_file_count"],
        "after_file_count": snap_cmp["after_file_count"],
        "before_digest": snap_cmp["before_digest"],
        "after_digest": snap_cmp["after_digest"],
        "identical": snap_cmp["identical"],
        "changed": snap_cmp["changed"],
        "added": snap_cmp["added"],
        "removed": snap_cmp["removed"],
        "subject_verification": "second-seat/review-round7/subject-verification.json",
        "wal_sidecar_note": (
            "Live journal was read via a byte-identical temp copy; no state/journal.sqlite-wal/-shm sidecar was created "
            "(state/journal.sqlite sha256 3ae41a45fc3ce76f92b1c8e8145ed7ab6e39ef3471c6090594287d3cb945e597 unchanged "
            "before and after)."
        ),
    },
    "verdict": verdict,
    "verdict_basis": verdict_basis,
    "blocking_count": 0,
    "major_count": 0,
    "minor_count": len(findings),
    "findings": findings,
    "round6_disposition": round6_disposition,
    "verified": verified,
    "next_actions_required": next_actions,
}

(SS / "round7-review.json").write_text(
    json.dumps(review, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

# ---------------------------------------------------------------- ADVERSARIAL-CASES.json
adv = {
    "schema": "TRACK1-S2-SECOND-SEAT-ADVERSARIAL-CASES/1",
    "review_round": 7,
    "reviewer_id": REVIEWER_ID,
    "reviewer_mode": "FRESH_CONTEXT_READ_ONLY_SAME_MODEL_BOUNDED",
    "maker_checker_separate": True,
    "same_model_bounded": True,
    "claim_ceiling": "TEST_ENV_ONLY",
    "host_authenticity_verified": False,
    "generated_at_utc": now_utc(),
    "subject_digest": SUBJECT_DIGEST,
    "probe_raw_ref": "second-seat/review-round7/probe-run.json",
    "probe_script_ref": "second-seat/review-round7/probe_adversarial_round7.py",
    "case_count": summary["case_count"],
    "cases_expectation_met": met,
    "cases_expectation_unmet": summary["cases_expectation_unmet"],
    "unmet_case_ids": unmet_ids,
    "cases_rejected": summary["cases_rejected"],
    "categories_covered": summary["categories_covered"],
    "cases": cases,
    "summary": {
        "case_count": summary["case_count"],
        "cases_expectation_met": met,
        "cases_expectation_unmet": summary["cases_expectation_unmet"],
        "unmet_case_ids": unmet_ids,
        "cases_rejected": summary["cases_rejected"],
        "categories_covered": summary["categories_covered"],
        "tree_unchanged_by_probe": summary["tree_unchanged_by_probe"],
        "probe_duration_seconds": summary["duration_seconds"],
    },
    "design_statement": (
        "Round7 fresh-context probe written from scratch (focused, 40 cases; no maker test or prior second-seat probe code "
        "copied). Coverage: independent REVIEW-SUBJECT digest/file verification; EXIT-GATE claim-ceiling + pre-final seal "
        "honesty; HANDOFF/FINAL round6-round7 wording + stale-21-condition scan; live journal/evidence invariants via a "
        "byte-identical temp copy (seq 68, chain_ok, open=[], board projection, unique dispatch ctx_2de0700b0b3f, seq-68 "
        "DISPATCH_RECONCILED, evidence/11 agreement, activation criteria pin, kill-switch/UX evidence links); R6-F-01 "
        "(--agent '' / non-codex / codex control), R6-F-02 (directive-ref conflict, idempotent rerun, approval-id reuse, "
        "--source drift diagnostic), R6-F-03 (governance disclosure + frozen WO digests + build_spec single hash), R6-F-04 "
        "(finish() owner provenance functional probe), R6-F-05 (logical/absolute/outside workdir), R6-F-06 (replay "
        "indeterminate + disclosure); round5 blocking regressions (request traversal, indeterminate seat hold, complete "
        "unrecovered hold, deliverable containment + single-hash digest, journal=None fail-closed). All mutation is confined "
        "to tempfile.TemporaryDirectory(); the reviewed tree is read-only and the probe records identical before/after "
        "sha256+size snapshots."
    ),
    "notes": {
        "doc_case_semantics": (
            "Doc/static and negative cases use rejected=true when the required honesty/guard check passed; positive controls "
            "use rejected=false. expectation_met is the authoritative pass/fail field."
        ),
        "unmet_mapping": {
            "R7-D03": "R7-F-01 (minor): FINAL-REPORT.md stale round7 pointer to round5-review.json + stale '待 round6' line; HANDOFF/EXIT-GATE correct",
            "R7-C15": "R7-F-02 (minor): approve idempotent rerun with different --source rewrites evidence approval_source while journal row source stays original (audit-only)",
        },
        "subject_digest": SUBJECT_DIGEST,
        "subject_digest_recomputed_in_probe": True,
        "tree_unchanged": summary["tree_unchanged_by_probe"],
        "live_journal_read_mode": "byte-identical temp copy; state/journal.sqlite never opened in place",
    },
}
(SS / "ADVERSARIAL-CASES.json").write_text(
    json.dumps(adv, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

# ---------------------------------------------------------------- round7-review.md
md = []
md.append("# 卡31（TRACK1-DAEMON-S2-2026-12-29）第二席獨立審查 — Round 7（fresh context，最終 source-closure 複核）\n")
md.append(f"- reviewer_id: `{REVIEWER_ID}`；maker_checker_separate=true；same_model_bounded=true")
md.append(f"- reviewed_at_utc: `{review['reviewed_at_utc']}`；claim_ceiling `TEST_ENV_ONLY`；host_authenticity_verified=false")
md.append(f"- **verdict: `{verdict}`** — blocking 0 / major 0 / minor {len(findings)}（皆已揭露，非行為性）")
md.append(f"- subject_digest（獨立重算）: `{SUBJECT_DIGEST}` ✓（143 files；逐檔 sha256+bytes 與磁碟一致；全樹 rescan 無缺無多）")
md.append(f"- pytest（獨立重跑）: **250 passed, 112 subtests passed**（exit {pytest_exit}；`tests/test_s213_mvp.py` 收 22 案）")
md.append(f"- 對抗 probe: {summary['case_count']} 案 / {met} expectation_met / {summary['cases_expectation_unmet']} unmet（{', '.join(unmet_ids)}）；probe 自身前後樹快照相同")
md.append(f"- source mutation: **無**（{snap_cmp['before_file_count']} 檔 sha256+size 前後完全相同；`state/journal.sqlite` sha256 `3ae41a45…` 不變；未產生 journal WAL sidecar）\n")
md.append("## 判定依據\n")
md.append(verdict_basis + "\n")
md.append("## Findings（本輪新發現，皆 minor、已揭露）\n")
md.append("| ID | 嚴重度 | 摘要 | 對應 case |")
md.append("|---|---|---|---|")
md.append("| R7-F-01 | minor | FINAL-REPORT.md 殘留 round6 前措辭：round7 指向 `round5-review.json`/`CLOSEOUT-CONFIRMATION.json`、line 19 仍寫「待 round6」；HANDOFF/EXIT-GATE 正確 | R7-D03 |")
md.append("| R7-F-02 | minor | approve 重跑同 5 綁定欄但改 `--source`：證據 `approval_source` 被改寫而 journal row `source` 不變（僅審計不一致；journal 仍權威） | R7-C15 |\n")

for f in findings:
    md.append(f"### {f['id']} ({f['severity']}) — {f['title']}\n")
    md.append("- files: " + "；".join(f"`{x}`" for x in f["files"]))
    md.append("- evidence: `" + json.dumps(f["evidence"], ensure_ascii=False, sort_keys=True) + "`")
    md.append("- impact: " + f["impact"])
    md.append("- recommendation: " + f["recommendation"] + "\n")

md.append("## Round6 findings 逐項處置\n")
md.append("| Round6 | 原嚴重度 | 處置 | 殘留 | 證據 case |")
md.append("|---|---|---|---|---|")
for d in round6_disposition:
    md.append(
        f"| {d['finding_id']} | {d['round6_severity']} | {d['disposition']} | "
        f"{', '.join(d['residual_findings']) if d['residual_findings'] else '—'} | {', '.join(d['evidence_case_refs'])} |"
    )
md.append("")
for d in round6_disposition:
    md.append(f"- **{d['finding_id']}** → `{d['disposition']}`：{d['note']}")
md.append("")
md.append("## 獨立驗證（節錄）\n")
for v in verified:
    md.append(f"- **{v['id']} [{v['result']}]**：{v['claim']}")
md.append("")
md.append("## 判準／證據摘要\n")
md.append("- 啟用閘判準 sha256 `2d5a3207…` 未改；live `evidence/08` 仍 `COMPOSITE_SHADOW` / `enabled=false` / 25 條件（21 原判準＋4 TS 證據過期）；EXIT-GATE 同步。")
md.append("- live journal（temp copy 唯讀）：seq 68、`chain_ok=true`、`open_mvp_work_orders=[]`；`CARD-MVP-001` BLOCKED（無排程）、`CARD-MVP-002` DONE/CLOSE_CARD。")
md.append("- 唯一真派工：`ctx_2de0700b0b3f` / `WO-MVP-2026-12-29-002` / `CARD-MVP-002`；attempt-1 `WO-001` 無 `DISPATCH_DISPATCHED`，seq 68 以 `DISPATCH_RECONCILED`（mvp=true、`REFUSED_BEFORE_START_CONFIRMED`、release_seat/not_dispatched_confirmed、redispatch_count=0、source reconcile_l1）收束、未重派。")
md.append("- EXIT-GATE 仍 pre-final 且誠實：`seal.status=PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL`、`is_final=false`、`pre_final_reseal_pending=true`、readback/restore/seal_digest/manifest_digest/archive_sha256 false/null；歷史 12:49 archive sha `a1f97be6…` 對磁碟一致（145 files、無 mvp/evidence11/test_s213）；`second_seat` 已記 round6 `PASS_WITH_FINDINGS` 0/1/5、`round7_verdict=null`、`closeout_confirmation_verdict=null`；`CLOSEOUT-CONFIRMATION.json` 不存在；共用收據 closeout 條目未追加。")
md.append("- 文件：MVP-USAGE/LOOP-LOG 25 條件、無 stale 21 條件；HANDOFF round6＋round7 pending 正確；FINAL 殘留措辭列 R7-F-01 minor。")
md.append("- R6-F-06：`replay().indeterminate` 仍列 `dispatch:WO-MVP-2026-12-29-001:a1`（fail-closed 投影，`open_mvp_work_orders=[]`），已於 HANDOFF/EXIT-GATE 揭露，依指示不列 blocking。\n")
md.append("## 下一步（maker）\n")
md.append("1. （可選、非 blocking，可併入最終更新）修 R7-F-01 FINAL-REPORT.md 殘留措辭（line 6 round7 指向、line 19「待 round6」）；可選修 R7-F-02（approve conflict 綁定 source）。")
md.append("2. 執行最終封存／讀回／還原（須含 mvp/、tests/test_s213_mvp.py、evidence/11、EW-01..07 回滾紀錄）、共用收據 closeout 最終 append、更新 EXIT-GATE.json / HANDOFF.md / FINAL-REPORT.md，然後請第二席寫 CLOSEOUT-CONFIRMATION（本 round7 刻意未寫）。\n")
md.append("## Scope note\n")
md.append(scope_note + "\n")
md.append("## 產出檔案（全在 second-seat/）\n")
md.append("- `second-seat/round7-review.json`、`second-seat/round7-review.md`、`second-seat/ADVERSARIAL-CASES.json`")
md.append("- `second-seat/review-round7/`：`probe_adversarial_round7.py`、`probe-run.json`、`verify_subject_r7.py`、`subject-verification.json`、`snapshot_tree_r7.py`、`source-snapshot-before.json`、`source-snapshot-after.json`、`compare_snapshots_r7.py`、`source-snapshot-comparison.json`、`pytest-round7-raw.txt`、`pytest-round7-exit.txt`、`build_round7_outputs.py`\n")

(SS / "round7-review.md").write_text("\n".join(md), encoding="utf-8")

print(json.dumps({
    "verdict": verdict, "blocking": 0, "major": 0, "minor": len(findings),
    "cases": summary["case_count"], "met": met, "unmet": unmet_ids,
    "wrote": ["second-seat/round7-review.json", "second-seat/round7-review.md",
              "second-seat/ADVERSARIAL-CASES.json"],
}, ensure_ascii=False, sort_keys=True))
