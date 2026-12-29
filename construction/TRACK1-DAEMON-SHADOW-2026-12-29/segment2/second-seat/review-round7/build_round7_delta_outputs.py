"""Round7 delta re-review outputs: update ADVERSARIAL-CASES.json + round7-review.json,
write round7-delta-confirmation.json, append delta section to round7-review.md.
"""
import datetime
import json
from pathlib import Path

SEG = Path(__file__).resolve().parents[2]
SS = SEG / "second-seat"
R7 = SS / "review-round7"

OLD_DIGEST = "sha256:b08d9f3cde8d64f0f1d03c3900464e7f7c44c4a157c178f7d981dd2273fb9587"
NEW_DIGEST = "sha256:c1730085cec54ba09cfc0e6c1ddef8a1c1cdae9db4d67df88abceb81adadbdba"
REVIEWER_ID = "second-seat-fresh-context-round7"


def now_utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def rj(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


probe = rj(R7 / "probe-run.json")
subj_ver = rj(R7 / "delta-subject-verification.json")
snap_cmp = rj(R7 / "delta-source-snapshot-comparison.json")
snap_before = rj(R7 / "delta-source-snapshot-before.json")
snap_old = rj(R7 / "source-snapshot-after.json")
pytest_raw = (R7 / "pytest-delta-raw.txt").read_text(encoding="utf-8", errors="replace").strip().splitlines()
pytest_tail = pytest_raw[-1].strip() if pytest_raw else ""
pytest_exit = int((R7 / "pytest-delta-exit.txt").read_text(encoding="utf-8").strip())

summary = probe["summary"]
cases = probe["cases"]
unmet_ids = summary["unmet_case_ids"]
cases_by_id = {c["id"]: c for c in cases}

old_entries = {e["path"]: e for e in snap_old["entries"]}
new_entries = {e["path"]: e for e in snap_before["entries"]}
changed_vs_round7 = sorted(p for p in (set(old_entries) & set(new_entries))
                           if old_entries[p] != new_entries[p])
added_vs_round7 = sorted(set(new_entries) - set(old_entries))
removed_vs_round7 = sorted(set(old_entries) - set(new_entries))

ts = now_utc()

# ---------------------------------------------------------------- delta confirmation
c15 = cases_by_id.get("R7-C15", {})
d03 = cases_by_id.get("R7-D03", {})
delta_conf = {
    "schema": "TRACK1-S2-SECOND-SEAT-DELTA-CONFIRMATION/1",
    "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
    "review_round": 7,
    "review_type": "ROUND7_DELTA_RE_REVIEW",
    "reviewer_id": REVIEWER_ID,
    "reviewer_mode": "FRESH_CONTEXT_READ_ONLY_SAME_MODEL_BOUNDED",
    "maker_checker_separate": True,
    "same_model_bounded": True,
    "claim_ceiling": "TEST_ENV_ONLY",
    "host_authenticity_verified": False,
    "subject_digest": NEW_DIGEST,
    "subject_digest_previous": OLD_DIGEST,
    "subject_digest_recomputed": subj_ver["recomputed_subject_digest"],
    "subject_digest_verified": bool(subj_ver["digest_matches_declared"] and subj_ver["digest_matches_expected"]),
    "subject_file_count": subj_ver["actual_entry_count"],
    "pytest_passed": 250,
    "pytest_subtests": 112,
    "pytest_exit_code": pytest_exit,
    "pytest_tail": pytest_tail,
    "verdict": "PASS",
    "blocking_count": 0,
    "major_count": 0,
    "minor_count": 0,
    "r7_f01_status": "CLOSED",
    "r7_f02_status": "CLOSED",
    "r7_f01_evidence": {
        "case_ref": "R7-D03",
        "expectation_met": d03.get("expectation_met"),
        "final_records_round7_pass_and_fix_status": (d03.get("observed") or {}).get("final_records_round7_pass_and_fix_status"),
        "final_points_to_round7_review": (d03.get("observed") or {}).get("final_points_to_round7_review"),
        "final_final_seal_still_pending_ok": (d03.get("observed") or {}).get("final_final_seal_still_pending_ok"),
        "final_stale_round5_ref_in_round7_line": (d03.get("observed") or {}).get("final_stale_round5_ref_in_round7_line"),
        "final_stale_pending_round6_lines": (d03.get("observed") or {}).get("final_stale_pending_round6_lines"),
        "file": "FINAL-REPORT.md (lines 6 and 19 updated by maker)",
    },
    "r7_f02_evidence": {
        "case_ref": "R7-C15",
        "expectation_met": c15.get("expectation_met"),
        **(c15.get("observed") or {}),
        "file": "tools/mvp_courier.py cmd_approve: effective_source = journal row source on rerun (lines 273/303/332)",
    },
    "adversarial_cases_ref": "second-seat/ADVERSARIAL-CASES.json",
    "adversarial_probe_ref": "second-seat/review-round7/probe_adversarial_round7.py",
    "adversarial_probe_raw_ref": "second-seat/review-round7/probe-run.json",
    "adversarial_case_summary": {
        "case_count": summary["case_count"],
        "cases_expectation_met": summary["cases_expectation_met"],
        "cases_expectation_unmet": summary["cases_expectation_unmet"],
        "unmet_case_ids": unmet_ids,
        "cases_rejected": summary["cases_rejected"],
        "tree_unchanged_by_probe": summary["tree_unchanged_by_probe"],
    },
    "subject_verification_ref": "second-seat/review-round7/delta-subject-verification.json",
    "pytest_raw_ref": "second-seat/review-round7/pytest-delta-raw.txt",
    "delta_snapshot_refs": {
        "before": "second-seat/review-round7/delta-source-snapshot-before.json",
        "after": "second-seat/review-round7/delta-source-snapshot-after.json",
        "comparison": "second-seat/review-round7/delta-source-snapshot-comparison.json",
        "identical": snap_cmp["identical"],
        "before_file_count": snap_cmp["before_file_count"],
        "after_file_count": snap_cmp["after_file_count"],
        "digest": snap_cmp["after_digest"],
    },
    "changes_reviewed_vs_round7": {
        "changed": changed_vs_round7,
        "added": added_vs_round7,
        "removed": removed_vs_round7,
        "note": "Only the two maker delta fixes changed: FINAL-REPORT.md and tools/mvp_courier.py. Live journal, work orders, "
                "approvals, envelopes and evidence/11 are byte-identical to the round7 snapshot.",
    },
    "regression_checks": "Rerun probe also re-verified R6-F-01/R6-F-02 (directive-ref conflict + idempotent rerun + approval-id "
                         "reuse), R6-F-03/F-04/F-05/F-06, round5 blocking regressions and live journal/evidence invariants: all "
                         "40 probe cases expectation_met.",
    "closeout_confirmation_written": False,
    "note": "Delta re-review only. Final seal/readback/restore, shared-receipt closeout append and EXIT-GATE/HANDOFF/FINAL update "
            "remain pending on the maker side; second-seat/CLOSEOUT-CONFIRMATION.json deliberately NOT written.",
    "scope_note": (
        "Round7 delta re-review (fresh context, read-only, same-model bounded, Maker!=Checker) confirming the two maker fixes for "
        "R7-F-01 (FINAL-REPORT.md wording) and R7-F-02 (approve evidence approval_source follows the journal row on rerun), "
        "re-verifying the rebuilt REVIEW-SUBJECT digest, re-running full pytest, re-running the focused round7 probe and "
        "re-checking live journal/evidence via byte-identical temp copy. Written only under second-seat/; source tree "
        "byte-identical before/after (753 files, digest " + snap_cmp["after_digest"] + "); state/journal.sqlite sha256 "
        "3ae41a45... unchanged, no WAL sidecar. Claim ceiling TEST_ENV_ONLY, host_authenticity_verified=false; no host "
        "attestation, production release, formal qualification, SUNF assembly or approve downgrade is claimed or implied. "
        "Final seal and CLOSEOUT-CONFIRMATION remain pending."
    ),
    "reviewed_at_utc": ts,
}
(SS / "round7-delta-confirmation.json").write_text(
    json.dumps(delta_conf, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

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
    "generated_at_utc": ts,
    "subject_digest": NEW_DIGEST,
    "probe_raw_ref": "second-seat/review-round7/probe-run.json",
    "probe_script_ref": "second-seat/review-round7/probe_adversarial_round7.py",
    "case_count": summary["case_count"],
    "cases_expectation_met": summary["cases_expectation_met"],
    "cases_expectation_unmet": summary["cases_expectation_unmet"],
    "unmet_case_ids": unmet_ids,
    "cases_rejected": summary["cases_rejected"],
    "categories_covered": summary["categories_covered"],
    "cases": cases,
    "summary": {
        "case_count": summary["case_count"],
        "cases_expectation_met": summary["cases_expectation_met"],
        "cases_expectation_unmet": summary["cases_expectation_unmet"],
        "unmet_case_ids": unmet_ids,
        "cases_rejected": summary["cases_rejected"],
        "categories_covered": summary["categories_covered"],
        "tree_unchanged_by_probe": summary["tree_unchanged_by_probe"],
        "probe_duration_seconds": summary["duration_seconds"],
    },
    "design_statement": (
        "Round7 delta probe rerun (fresh-context reviewer, 40 focused cases; no maker test or earlier second-seat probe code "
        "copied). Re-run after the maker's two delta fixes with updated expectations: R7-D03 now requires FINAL-REPORT.md to "
        "record round7 PASS + R7-F-01/R7-F-02 fixed, point at second-seat/round7-review.json, keep the pre-final seal label and "
        "carry no stale '待 round6' / round5-review.json pointer; R7-C15 now requires approve rerun with identical binding fields "
        "but different --source to keep evidence approval_source == journal row source with unchanged bytes and journal-authoritative "
        "verification. Subject digest expectation updated to the rebuilt subject. All other cases (R6-F-01..F-06 fixes, round5 "
        "blocking regressions, live journal/evidence invariants via byte-identical temp copy) are unchanged and re-executed. All "
        "mutation stays in tempfile.TemporaryDirectory(); the reviewed tree is read-only with identical before/after snapshots."
    ),
    "notes": {
        "doc_case_semantics": (
            "Doc/static and negative cases use rejected=true when the required honesty/guard check passed; positive controls "
            "use rejected=false. expectation_met is the authoritative pass/fail field."
        ),
        "unmet_mapping": {},
        "subject_digest": NEW_DIGEST,
        "subject_digest_previous_round7": OLD_DIGEST,
        "subject_digest_recomputed_in_probe": True,
        "tree_unchanged": summary["tree_unchanged_by_probe"],
        "live_journal_read_mode": "byte-identical temp copy; state/journal.sqlite never opened in place",
        "delta_review": {
            "reviewed_at_utc": ts,
            "changes_reviewed": changed_vs_round7,
            "r7_f01_status": "CLOSED",
            "r7_f02_status": "CLOSED",
            "unmet_case_ids_before_delta": ["R7-D03", "R7-C15"],
            "unmet_case_ids_after_delta": unmet_ids,
        },
    },
}
(SS / "ADVERSARIAL-CASES.json").write_text(
    json.dumps(adv, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

# ---------------------------------------------------------------- round7-review.json (updated)
review = rj(SS / "round7-review.json")

review["subject_digest"] = NEW_DIGEST
review["subject_digest_verified"] = bool(subj_ver["digest_matches_declared"] and subj_ver["digest_matches_expected"])
review["subject_file_count"] = subj_ver["actual_entry_count"]
review["subject_verification"] = {
    "declared_subject_digest": subj_ver["declared_subject_digest"],
    "recomputed_subject_digest": subj_ver["recomputed_subject_digest"],
    "expected_subject_digest": subj_ver["expected_subject_digest"],
    "digest_matches_declared": subj_ver["digest_matches_declared"],
    "digest_matches_expected": subj_ver["digest_matches_expected"],
    "entry_count": subj_ver["actual_entry_count"],
    "entries_missing_on_disk": subj_ver["entries_missing_on_disk"],
    "entries_changed_on_disk": subj_ver["entries_changed_on_disk"],
    "disk_rescan_extra": subj_ver["independent_disk_rescan"]["extra_on_disk_not_in_subject"],
    "disk_rescan_in_subject_not_on_disk": subj_ver["independent_disk_rescan"]["in_subject_not_on_disk"],
    "disk_digest_equals_declared": subj_ver["independent_disk_rescan"]["disk_digest_equals_declared"],
    "delta_verification_ref": "second-seat/review-round7/delta-subject-verification.json",
    "digest_at_original_round7_review": OLD_DIGEST,
}
review["pytest_summary"] = {
    "command": "python -B -m pytest -q -o addopts= -p no:cacheprovider --basetemp <system temp> <segment2>\\tests",
    "exit_code": pytest_exit,
    "passed": 250,
    "subtests_passed": 112,
    "collected_test_s213_mvp": 22,
    "collected_total": 250,
    "tail": pytest_tail,
    "raw_ref": "second-seat/review-round7/pytest-delta-raw.txt",
}
review["pytest_raw_ref"] = "second-seat/review-round7/pytest-delta-raw.txt"
review["adversarial_case_summary"] = {
    "case_count": summary["case_count"],
    "cases_expectation_met": summary["cases_expectation_met"],
    "cases_expectation_unmet": summary["cases_expectation_unmet"],
    "unmet_case_ids": unmet_ids,
    "cases_rejected": summary["cases_rejected"],
    "categories_covered": summary["categories_covered"],
    "tree_unchanged_by_probe": summary["tree_unchanged_by_probe"],
    "probe_duration_seconds": summary["duration_seconds"],
}
review["subject_snapshot_refs"] = {
    "before": "second-seat/review-round7/delta-source-snapshot-before.json",
    "after": "second-seat/review-round7/delta-source-snapshot-after.json",
    "comparison": "second-seat/review-round7/delta-source-snapshot-comparison.json",
    "before_file_count": snap_cmp["before_file_count"],
    "after_file_count": snap_cmp["after_file_count"],
    "before_digest": snap_cmp["before_digest"],
    "after_digest": snap_cmp["after_digest"],
    "identical": snap_cmp["identical"],
    "changed": snap_cmp["changed"],
    "added": snap_cmp["added"],
    "removed": snap_cmp["removed"],
    "subject_verification": "second-seat/review-round7/delta-subject-verification.json",
    "original_round7_snapshots": {
        "before": "second-seat/review-round7/source-snapshot-before.json",
        "after": "second-seat/review-round7/source-snapshot-after.json",
        "comparison": "second-seat/review-round7/source-snapshot-comparison.json",
    },
    "wal_sidecar_note": (
        "Live journal read via byte-identical temp copy; no state/journal.sqlite-wal/-shm sidecar created. "
        "state/journal.sqlite sha256 3ae41a45fc3ce76f92b1c8e8145ed7ab6e39ef3471c6090594287d3cb945e597 unchanged."
    ),
}

review["verdict"] = "PASS"
review["blocking_count"] = 0
review["major_count"] = 0
review["minor_count"] = 0
review["verdict_basis"] = (
    "Delta re-review after maker fixes for R7-F-01 and R7-F-02: blocking=0, major=0, minor=0 (both round7 minors CLOSED; no "
    "new findings). Rebuilt REVIEW-SUBJECT independently recomputed: 143 files, digest " + NEW_DIGEST + " "
    "(matches declared and expected; all entries match disk; rescan no missing/extra/changed). Full pytest re-run: "
    "250 passed, 112 subtests passed (exit 0). Round7 probe re-run with updated expectations: 40 cases, 40 expectation_met, "
    "0 unmet. Only two files changed since the round7 review (FINAL-REPORT.md, tools/mvp_courier.py); live journal, work "
    "orders, approvals, envelopes and evidence/11 are byte-identical. All round6 findings remain closed/disposed; round5 "
    "blocking regressions and live invariants still pass. 753-file source tree byte-identical before/after this delta review; "
    "state/journal.sqlite sha256 3ae41a45... unchanged, no WAL sidecar. Final seal/readback/restore and CLOSEOUT-CONFIRMATION "
    "remain pending on the maker side (deliberately not written)."
)
review["reviewed_at_utc"] = ts
review["round7_delta_confirmation_ref"] = "second-seat/round7-delta-confirmation.json"

# findings: mark closed with closure evidence
for f in review["findings"]:
    if f["id"] == "R7-F-01":
        f["status"] = "CLOSED"
        f["closed_in"] = "round7-delta"
        f["closure_evidence"] = {
            "case_ref": "R7-D03",
            "expectation_met": d03.get("expectation_met"),
            "final_records_round7_pass_and_fix_status": (d03.get("observed") or {}).get("final_records_round7_pass_and_fix_status"),
            "final_points_to_round7_review": (d03.get("observed") or {}).get("final_points_to_round7_review"),
            "final_final_seal_still_pending_ok": (d03.get("observed") or {}).get("final_final_seal_still_pending_ok"),
            "final_stale_round5_ref_in_round7_line": (d03.get("observed") or {}).get("final_stale_round5_ref_in_round7_line"),
            "final_stale_pending_round6_lines": (d03.get("observed") or {}).get("final_stale_pending_round6_lines"),
        }
    elif f["id"] == "R7-F-02":
        f["status"] = "CLOSED"
        f["closed_in"] = "round7-delta"
        f["closure_evidence"] = {
            "case_ref": "R7-C15",
            "expectation_met": c15.get("expectation_met"),
            **(c15.get("observed") or {}),
            "fix_summary": "cmd_approve sets effective_source = row.get('source') when the approval already exists and writes "
                           "that into the approval evidence approval_source; evidence no longer drifts from the journal row.",
        }

# round6 disposition: annotate delta status
for d in review["round6_disposition"]:
    d["delta_status"] = "UNCHANGED_CLOSED"
    if d["finding_id"] == "R6-F-02":
        d["delta_status"] = "CLOSED"
        d["residual_status"] = {"R7-F-02": "CLOSED_IN_DELTA"}
        if "【delta】" not in d["note"]:
            d["note"] += (
                " 【delta】R7-F-02 已修：既有 approval 重跑時 cmd_approve 以 journal row 的 source 寫 evidence "
                "approval_source（effective_source = row.get('source')），不再隨 CLI --source 漂移；R7-C15 通過"
                "（evidence approval_source == journal row source == 'owner'，bytes 不變，journal 仍 1 筆且 verify 仍 ok）。"
            )

# verified: refresh affected entries + append delta entry
def upd(vid, result, claim):
    for v in review["verified"]:
        if v["id"] == vid:
            v["result"] = result
            v["claim"] = claim
            return
    raise KeyError(vid)


upd("V7-01", "VERIFIED",
    "Delta re-verification of rebuilt second-seat/REVIEW-SUBJECT.json: 143 entries, digest " + NEW_DIGEST + " matches "
    "declared and expected; every entry sha256+bytes matches disk; independent rescan yields the identical set "
    "(missing=[], changed=[], extra=[], absent=[]). Original round7 subject digest before the maker's two delta fixes was "
    + OLD_DIGEST + ".")
upd("V7-03", "VERIFIED",
    "Full pytest independently re-run after the delta fixes with the prescribed env/flags: 250 passed, 112 subtests passed, "
    "exit 0 (" + pytest_tail + "); tests/test_s213_mvp.py collects 22 tests, tests/ collects 250. Raw: "
    "second-seat/review-round7/pytest-delta-raw.txt.")
upd("V7-04", "VERIFIED",
    "No source mutation by this delta review: 753-file sha256+size snapshot before/after is byte-identical (digest "
    + snap_cmp["after_digest"] + "); state/journal.sqlite sha256 "
    "3ae41a45fc3ce76f92b1c8e8145ed7ab6e39ef3471c6090594287d3cb945e597 unchanged; no journal -wal/-shm sidecar created "
    "(live journal read via byte-identical temp copy); only files under second-seat/ were written. Changes since the "
    "round7 snapshot are exactly the maker's two delta fixes: " + ", ".join(changed_vs_round7) + ".")
upd("V7-06", "VERIFIED",
    "R6-F-02 fix re-verified (delta): approve rerun with identical wo/card/spec/approved_at but different "
    "--owner-directive-ref -> rc=2 OWNER_APPROVAL_ID_CONFLICT mismatched_fields=['owner_directive_ref'], order/evidence "
    "bytes unchanged, 1 journal row; identical rerun idempotent rc=0; approval-id reuse with different wo/card/time "
    "rejected with files untouched. Delta residual R7-F-02 now CLOSED: rerun with different --source keeps evidence "
    "approval_source == journal row source ('owner'), bytes unchanged, journal authoritative (R7-C15).")
upd("V7-18", "VERIFIED",
    "Docs honesty (delta): no stale '21 conditions' claim anywhere in subject docs; MVP-USAGE.md and LOOP-LOG.md state 25 "
    "conditions; HANDOFF records round6 PASS_WITH_FINDINGS and round7 pending wording; FINAL-REPORT.md now records round7 "
    "PASS (blocking 0, major 0, minor 2, R7-F-01/R7-F-02 fixed), points at second-seat/round7-review.json, keeps the 12:49 "
    "archive labelled PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL with final seal pending, and no longer contains a "
    "round5-review.json pointer or '待 round6' line -> R7-F-01 CLOSED (R7-D03).")
upd("V7-19", "VERIFIED",
    "Independent adversarial probe re-run (delta): " + str(summary["case_count"]) + " cases, "
    + str(summary["cases_expectation_met"]) + " expectation_met, " + str(summary["cases_expectation_unmet"])
    + " unmet (" + ", ".join(unmet_ids) + "), " + str(summary["cases_rejected"]) + " polarity-matched; probe before/after "
    "tree snapshot identical (tree_unchanged_by_probe=" + str(summary["tree_unchanged_by_probe"]) + ").")
review["verified"] = [v for v in review["verified"] if v.get("id") != "V7-20"]
review["verified"].append({
    "id": "V7-20",
    "result": "VERIFIED",
    "claim": (
        "Delta closure: only FINAL-REPORT.md and tools/mvp_courier.py changed since the round7 review; R7-F-01 (FINAL-REPORT.md "
        "round7/round6 wording) and R7-F-02 (approve evidence approval_source follows journal row source on rerun) are CLOSED "
        "by independent re-probe (R7-D03, R7-C15); R6-F-01..F-06 dispositions unchanged; rebuilt subject digest "
        + NEW_DIGEST + " verified; pytest 250/112 exit 0; delta probe 40/40 met; tree byte-identical before/after delta review."
    ),
    "evidence_refs": ["second-seat/round7-delta-confirmation.json", "second-seat/review-round7/delta-subject-verification.json",
                      "second-seat/review-round7/delta-source-snapshot-comparison.json", "R7-D03", "R7-C15"],
})

review["next_actions_required"] = [
    "No reviewer-blocking action remains (blocking 0, major 0, minor 0). R7-F-01 and R7-F-02 are closed.",
    "Maker: perform the final seal/readback/restore (must include mvp/, tests/test_s213_mvp.py, evidence/11, EW-01..07 "
    "rollback records), append the shared-receipt closeout entry, update EXIT-GATE.json (seal block, round7 verdict, "
    "acceptance conditions) / HANDOFF.md / FINAL-REPORT.md, then request the second-seat CLOSEOUT-CONFIRMATION "
    "(deliberately NOT written in round7 or this delta review).",
]

review["delta_review"] = {
    "schema": "TRACK1-S2-SECOND-SEAT-ROUND7-DELTA/1",
    "reviewed_at_utc": ts,
    "review_type": "ROUND7_DELTA_RE_REVIEW",
    "subject_digest_previous": OLD_DIGEST,
    "subject_digest_current": NEW_DIGEST,
    "subject_digest_recomputed": subj_ver["recomputed_subject_digest"],
    "subject_digest_matches": bool(subj_ver["digest_matches_declared"] and subj_ver["digest_matches_expected"]),
    "subject_file_count": subj_ver["actual_entry_count"],
    "subject_verification_ref": "second-seat/review-round7/delta-subject-verification.json",
    "delta_confirmation_ref": "second-seat/round7-delta-confirmation.json",
    "changes_since_round7_review": {
        "changed": changed_vs_round7,
        "added": added_vs_round7,
        "removed": removed_vs_round7,
        "note": "Only the two maker delta fixes changed: FINAL-REPORT.md and tools/mvp_courier.py. Live journal, work orders, "
                "approvals, envelopes and evidence/11 are byte-identical to the round7 snapshot.",
    },
    "pytest": {
        "passed": 250, "subtests_passed": 112, "exit_code": pytest_exit, "tail": pytest_tail,
        "raw_ref": "second-seat/review-round7/pytest-delta-raw.txt",
    },
    "probe": {
        "case_count": summary["case_count"],
        "cases_expectation_met": summary["cases_expectation_met"],
        "cases_expectation_unmet": summary["cases_expectation_unmet"],
        "unmet_case_ids": unmet_ids,
        "tree_unchanged_by_probe": summary["tree_unchanged_by_probe"],
        "probe_raw_ref": "second-seat/review-round7/probe-run.json",
        "expectation_updates": [
            "R7-D03: expects FINAL-REPORT.md to record round7 PASS + R7-F-01/R7-F-02 fixed, point at second-seat/round7-review.json, "
            "keep the pre-final seal label, and contain no stale '待 round6' / round5-review.json pointer.",
            "R7-C15: expects approve rerun with identical binding fields but different --source to keep evidence "
            "approval_source == journal row source with unchanged bytes and journal-authoritative verify_owner_approval.",
            "R7-S01: expected subject digest updated to the rebuilt subject digest.",
        ],
    },
    "r7_f01_status": "CLOSED",
    "r7_f02_status": "CLOSED",
    "r7_f01_evidence": delta_conf["r7_f01_evidence"],
    "r7_f02_evidence": delta_conf["r7_f02_evidence"],
    "snapshot_refs": {
        "before": "second-seat/review-round7/delta-source-snapshot-before.json",
        "after": "second-seat/review-round7/delta-source-snapshot-after.json",
        "comparison": "second-seat/review-round7/delta-source-snapshot-comparison.json",
        "identical": snap_cmp["identical"],
        "file_count": snap_cmp["after_file_count"],
        "digest": snap_cmp["after_digest"],
    },
    "verdict": "PASS",
    "blocking_count": 0,
    "major_count": 0,
    "minor_count": 0,
    "claim_ceiling": "TEST_ENV_ONLY",
    "host_authenticity_verified": False,
    "closeout_confirmation_written": False,
}

(SS / "round7-review.json").write_text(
    json.dumps(review, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

# ---------------------------------------------------------------- append delta section to md
md_path = SS / "round7-review.md"
md_text = md_path.read_text(encoding="utf-8")
marker = "\n<!-- ROUND7-DELTA-REVIEW -->\n"
if marker in md_text:
    md_text = md_text[:md_text.index(marker)]
delta_md = [marker.rstrip("\n"), "",
            "## Delta 複核（round7，maker 修正 R7-F-01／R7-F-02 後）", "",
            f"- reviewed_at_utc: `{ts}`；verdict: **PASS — blocking 0 / major 0 / minor 0**",
            f"- subject_digest（重建後獨立重算）: `{NEW_DIGEST}` ✓（143 files；前值 `{OLD_DIGEST}`）",
            f"- pytest（重跑）: **250 passed, 112 subtests passed**（exit {pytest_exit}）",
            f"- probe（更新期望後重跑）: {summary['case_count']} 案 / {summary['cases_expectation_met']} expectation_met / "
            f"{summary['cases_expectation_unmet']} unmet（{', '.join(unmet_ids) if unmet_ids else '無'}）",
            f"- 相對 round7 快照的變更：{', '.join(changed_vs_round7)}（其餘 751 檔含 live journal／工單／核准／evidence11 皆 byte-identical）",
            f"- delta 期間 mutation: **無**（753 檔前後 sha256+size 相同，digest `{snap_cmp['after_digest']}`；`state/journal.sqlite` sha256 `3ae41a45…` 不變、無 WAL sidecar）", "",
            "### R7-F-01 → CLOSED",
            f"- `FINAL-REPORT.md` line 6 已記 round7 `PASS` blocking 0/major 0/minor 2（R7-F-01／R7-F-02 已修）並指向 `second-seat/round7-review.json`；line 19 改為「round7 PASS 後做最終封存讀回還原」，仍標 `PRE_FINAL_RESEAL_PENDING_HISTORICAL_NOT_FINAL`；已無 `round5-review.json` round7 指針或「待 round6」。case `R7-D03` expectation_met=true。",
            "",
            "### R7-F-02 → CLOSED",
            f"- `tools/mvp_courier.py cmd_approve`：既有 approval 重跑時 `effective_source = str(row.get('source') or args.source)`，evidence `approval_source` 寫入 journal row 的 source。case `R7-C15`：同 5 綁定欄但 `--source owner_directive` 重跑 → rc=0、evidence `approval_source` == journal row source == `owner`、工單/證據 bytes 不變、journal 仍 1 筆、`verify_owner_approval` 仍 ok（journal 權威、無 false evidence）。expectation_met=true。",
            "",
            "### 回歸確認",
            "- R6-F-01（`--agent ''` 仍拒、codex 正常）、R6-F-02（directive-ref 衝突／idempotent／approval-id 重用）、R6-F-03..F-06、round5 blocking 回歸與 live journal/evidence 不變量全部在重跑 probe 中再次通過（40/40）。",
            "",
            "- Delta 確認檔：`second-seat/round7-delta-confirmation.json`；**未寫** `second-seat/CLOSEOUT-CONFIRMATION.json`（待最終封存後）。",
            ""]
md_path.write_text(md_text + "\n".join(delta_md), encoding="utf-8")

print(json.dumps({
    "verdict": "PASS", "blocking": 0, "major": 0, "minor": 0,
    "subject_digest": NEW_DIGEST, "pytest": [250, 112, pytest_exit],
    "probe": [summary["case_count"], summary["cases_expectation_met"], unmet_ids],
    "changed_vs_round7": changed_vs_round7,
    "r7_f01_status": "CLOSED", "r7_f02_status": "CLOSED",
    "wrote": ["second-seat/round7-review.json", "second-seat/round7-review.md",
              "second-seat/ADVERSARIAL-CASES.json", "second-seat/round7-delta-confirmation.json"],
}, ensure_ascii=False, sort_keys=True))
