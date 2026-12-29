"""Append Track1 segment to SWNF_Workspace/SHARED-RECEIPT-ACCOUNT.jsonl (append-only)."""

from __future__ import annotations
import datetime, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import *  # noqa

LEDGER = SWNF / "SHARED-RECEIPT-ACCOUNT.jsonl"
SEG = "TRACK1-GENIE-MAKER-BUILD-2026-12-29"

def _l(rel, default=None):
    p = TICKET / rel
    return load_json(p) if p.exists() else (default if default is not None else {})

def evdigest(e: dict) -> str:
    d = {k: v for k, v in e.items() if k != "event_digest"}
    return "sha256:" + sha256_json(d)

def main():
    shadow = _l("MEASUREMENT/shadow/SHADOW-RESULT.json")
    hidden = _l("MEASUREMENT/checker-blind/REVEAL-SCORE.json")
    maker = _l("MEASUREMENT/maker-formal/FORMAL-RETURN-RATE.json")
    s3d = _l("MEASUREMENT/s3-determination/S3-DETERMINATION.json")
    gb = _l("evidence/gbrain/INHERITANCE-VERDICT.json")
    acc = _l("evidence/acceptance/SUMMARY.json")
    blind = _l("TRACK3-ACTIVATION/BLIND-ANSWER-DRILL/SCORE.json")
    cg = _l("evidence/track3/citation-gate.json")
    fn2 = _l("evidence/track3/false-negative-batch2.json")
    cf2 = _l("evidence/track3/conflict-round2.json")
    seal = _l("seal/SEAL-RECEIPT.json")
    rb = _l("seal/READBACK.json")
    rd = _l("seal/RESTORE-DRILL.json")
    def _round(r):
        a = _l(f"second-seat/round-{r}/VERDICT-A.json")
        b = _l(f"second-seat/round-{r}/VERDICT-B.json")
        if not a and not b:
            return None
        complete = bool(a and b)
        ab = (a or {}).get("blocking_count"); bb = (b or {}).get("blocking_count")
        am = (a or {}).get("major_count"); bm = (b or {}).get("major_count")
        ok = (complete and str((a or {}).get("verdict")).upper() == "PASS"
              and str((b or {}).get("verdict")).upper() == "PASS"
              and (ab or 0) == 0 and (bb or 0) == 0 and (am or 0) == 0 and (bm or 0) == 0)
        return {"round": r, "complete": complete, "aggregate_verdict": "PASS" if ok else "FAIL",
                "blocking_A": ab, "blocking_B": bb, "major_A": am, "major_B": bm,
                "blocking_count_sum": ((ab or 0) + (bb or 0)) if complete else None,
                "major_count_sum": ((am or 0) + (bm or 0)) if complete else None,
                "verdict_A": (a or {}).get("verdict"), "verdict_B": (b or {}).get("verdict")}
    rounds = {r: _round(r) for r in (1, 2, 3, 4)}
    r1 = rounds.get(1) or {}
    r2 = rounds.get(2) or {}
    r3 = rounds.get(3) or {}
    latest = next((rounds[r] for r in (4, 3, 2, 1) if rounds.get(r) and rounds[r]["complete"]), None)
    cand_act = _l("GOVERNANCE/CANDIDATE-v1.1+track1-001/ACTIVATION-RECORD.json")
    nowz = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    nowl = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec="seconds")

    raw = LEDGER.read_bytes()
    pre_size, pre_sha = len(raw), sha256_bytes(raw)
    lines = [ln for ln in raw.decode("utf-8").splitlines() if ln.strip()]
    existing = [json.loads(ln) for ln in lines]
    seg_existing = [e for e in existing if e.get("segment_id") == SEG]
    existing_ids = {e.get("entry_id") for e in seg_existing}
    prev = existing[-1].get("event_digest") if existing else None
    next_seq = len(seg_existing) + 1

    specs = [
        ("T1-SCOPE-FREEZE", "T1_SCOPE_FREEZE", {"work_items": 17, "ambp_chapters": 14, "ambp_clauses": 42,
                                                "acceptance_cases": 42, "gen1_55": {"PASS": 45, "FAIL": 0, "UNKNOWN": 10},
                                                "gen1_residuals": 30, "track3_concepts": 306, "track3_conflicts": 21,
                                                "track2_supply_items": 115, "track2_effective_n": 83}),
        ("T1-AMBP-FULL-42", "T1_AMBP_FULL_ACCEPTANCE", {"clauses": 42, "tests_passed": acc.get("tests_passed"),
                                                        "tests_total": acc.get("tests_total"), "exit_code": acc.get("exit_code"),
                                                        "subject_digest": acc.get("subject_digest"),
                                                        "raw_stdout_sha256": acc.get("raw_stdout_sha256")}),
        ("T1-AMBP-FULL-FINAL", "T1_AMBP_FULL_ACCEPTANCE_FINAL_REBIND", {"clauses": 42, "tests_passed": acc.get("tests_passed"),
                                                                        "tests_total": acc.get("tests_total"), "exit_code": acc.get("exit_code"),
                                                                        "subject_digest": acc.get("subject_digest"),
                                                                        "raw_stdout_sha256": acc.get("raw_stdout_sha256"),
                                                                        "note": "append-only rebind after final harness audit fix; supersedes prior subject digest binding"}),
        ("T1-TRACK3-ACTIVATION", "T1_TRACK3_ACTIVATION", {"blind_answer": {"passed": blind.get("passed"), "questions": blind.get("questions")},
                                                           "citation_gate": {"real_wo_allowed": cg.get("real_work_order_allowed"), "real_wo_total": cg.get("real_work_order_count"),
                                                                             "bad_caught": cg.get("real_violation_corpus", {}).get("caught_any"),
                                                                             "bad_total": cg.get("real_violation_corpus", {}).get("n"),
                                                                             "clean_fp_rate": cg.get("clean_real_corpus", {}).get("false_block_rate")},
                                                           "fn2": {"n": fn2.get("sample_total"), "overlap": fn2.get("overlap_with_first_batch"), "seed": fn2.get("seed")},
                                                           "conflict_round2": {"candidates": cf2.get("candidates_total"), "unresolved": cf2.get("unresolved_candidates")},
                                                           "drift_external_consumers": 0, "drift_external_status": "NOBODY_USING_BASELINE_YET"}),
        ("T1-SHADOW", "T1_REAL_SUPPLY_SHADOW", {"decision": shadow.get("decision"), "real_items_n": shadow.get("real_items_n"),
                                                "false_block_count": shadow.get("false_block_count"),
                                                "false_block_rate": shadow.get("false_block_rate"),
                                                "bypass_penetration": shadow.get("bypass_penetration"),
                                                "fake_completion_bypass": shadow.get("fake_completion_bypass"),
                                                "manifest_sha256": shadow.get("envelope", {}).get("manifest_sha256")}),
        ("T1-CHECKER-BLIND", "T1_CHECKER_HIDDEN_BLIND", {"verdict": hidden.get("verdict"), "n_bad": hidden.get("n_bad"),
                                                          "bad_detected": hidden.get("bad_detected"),
                                                          "n_clean": hidden.get("n_clean"),
                                                          "clean_false_positive": hidden.get("clean_false_positive"),
                                                          "answer_key_sha256": hidden.get("answer_key_sha256")}),
        ("T1-MAKER-FORMAL", "T1_MAKER_FORMAL_RETURN_RATE", {"n": maker.get("n"), "accepted": maker.get("accepted"),
                                                            "returned": maker.get("returned"), "return_rate": maker.get("return_rate"),
                                                            "status": maker.get("status"), "label": maker.get("label"),
                                                            "one_pass_wilson95": maker.get("one_pass_wilson95")}),
        ("T1-GBRAIN-CAME", "T1_GBRAIN_CAME_INHERITANCE", {"verdict": gb.get("verdict"),
                                                           "gbrain_came_inheritance_pass": gb.get("gbrain_came_inheritance_pass"),
                                                           "swndf_nine_rules": gb.get("swndf_nine_rules"),
                                                           "gen1_thin_core_is_not_full_inheritance": gb.get("gen1_thin_core_boundary", {}).get("gen1_thin_came_is_not_full_inheritance"),
                                                           "baseline_bytes_modified": False}),
        ("T1-S3-DETERMINATION", "T1_S3_DETERMINATION", {"s3_determination": s3d.get("s3_determination"),
                                                        "s3_pass": s3d.get("s3_pass"),
                                                        "track3_cell_pass_does_not_imply_s3_pass": True,
                                                        "blockers": s3d.get("s3_blockers"),
                                                        "owner_authorization_present": False}),
        ("T1-SECOND-SEAT", "T1_SECOND_SEAT_REVIEW", {"rounds": {str(k): v for k, v in rounds.items() if v},
                                                     "note": "initial event; superseded by T1-SECOND-SEAT-ROUND-N / FINAL events"}),
        ("T1-SEAL-READBACK-RESTORE", "T1_SEAL_READBACK_RESTORE", {"seal_digest": seal.get("seal_digest"),
                                                                  "archive_sha256": seal.get("archive_sha256"),
                                                                  "file_count": seal.get("file_count"),
                                                                  "readback_ok": rb.get("readback_ok"),
                                                                  "restore_ok": rd.get("restore_ok"),
                                                                  "off_disk_copy": "NOT_DONE_NO_AUTHORIZED_TARGET"}),
        ("T1-CLOSEOUT", "T1_CLOSEOUT_PENDING_OWNER", {"status": "WORK_COMPLETE_PENDING_OWNER_ACCEPTANCE",
                                                      "owner_acceptance": "PENDING_OWNER",
                                                      "acc2_enforce_enabled": False, "sunf_assembled": False,
                                                      "s3_assembly_executed": False, "public_release": False,
                                                      "real_spend_usd": 0,
                                                      "candidate_activation": cand_act.get("activated_in")}),
    ]
    for r in (1, 2, 3, 4):
        if rounds.get(r) and rounds[r]["complete"]:
            specs.append((f"T1-SECOND-SEAT-ROUND-{r}", f"T1_SECOND_SEAT_ROUND_{r}", rounds[r]))
    if latest and latest["aggregate_verdict"] == "PASS" and (latest.get("blocking_count_sum") == 0) and (latest.get("major_count_sum") == 0):
        specs.append(("T1-SECOND-SEAT-FINAL", "T1_SECOND_SEAT_FINAL_PASS", {
            "round": latest["round"], **latest,
            "model_label": "SAME_MODEL_BOUNDED_DEEPSEEK_V4_1_FLASH_FRESH_CONTEXT",
            "verdict_files_sha256": {
                f"VERDICT-{x}.json": sha256_file(TICKET / "second-seat" / f"round-{latest['round']}" / f"VERDICT-{x}.json")
                for x in ("A", "B") if (TICKET / "second-seat" / f"round-{latest['round']}" / f"VERDICT-{x}.json").exists()
            },
        }))
    if seal.get("seal_digest"):
        specs.append((f"T1-SEAL-FINAL-{seal['seal_digest'][7:19]}", "T1_SEAL_READBACK_RESTORE_FINAL_RESTATE", {
            "seal_digest": seal.get("seal_digest"), "archive_sha256": seal.get("archive_sha256"),
            "content_manifest_sha256": seal.get("content_manifest_sha256"),
            "file_count": seal.get("file_count"), "readback_ok": rb.get("readback_ok"),
            "restore_ok": rd.get("restore_ok"), "restore_dir_outside_ticket": rd.get("restore_dir_outside_ticket"),
            "off_disk_copy": "NOT_DONE_NO_AUTHORIZED_TARGET",
            "note": "final seal restate; append-only supersedes intermediate mid-run event if any",
        }))
    if cand_act:
        specs.append(("T1-CANDIDATE-ACTIVATION-RESTATED", "T1_GOVERNANCE_CANDIDATE_ACTIVATION", {
            "candidate_id": "track1-001", "activated_in": cand_act.get("activated_in"),
            "activated": bool(cand_act.get("second_seat_gate", {}).get("activated")),
            "current_baseline_modified": False, "candidate_subject_digest": cand_act.get("candidate_subject_digest"),
            "second_seat_review_digest": cand_act.get("second_seat_gate", {}).get("review_digest"),
        }))
    if latest and latest["aggregate_verdict"] == "PASS" and (latest.get("blocking_count_sum") == 0) and (latest.get("major_count_sum") == 0):
        specs.append(("T1-CLOSEOUT-FINAL", "T1_CLOSEOUT_FINAL_PENDING_OWNER", {
            "status": "WORK_COMPLETE_PENDING_OWNER_ACCEPTANCE", "owner_acceptance": "PENDING_OWNER",
            "final_review_round": latest["round"], "final_blocking": latest.get("blocking_count_sum"),
            "final_major": latest.get("major_count_sum"),
            "acc2_enforce_enabled": False, "sunf_assembled": False, "s3_assembly_executed": False,
            "public_release": False, "real_spend_usd": 0,
        }))
    events = []
    for eid, etype, payload in specs:
        if eid in existing_ids:
            continue
        e = {
            "schema": "SWNF_SHARED_RECEIPT_EVENT_V1",
            "claim_ceiling": "TEST_ENV_ONLY",
            "host_authenticity_verified": False,
            "actor": "codex-main-track1",
            "track": "T1",
            "track_id": "track1-genie-maker-build",
            "segment_id": SEG, "segment_seq": next_seq, "segment_prev_digest": prev,
            "entry_id": eid, "event_type": etype, "payload": payload,
            "ts_utc": nowz, "ts_local": nowl,
            "task_id": "TRACK1",
            "ticket_id": "TRACK1-GENIE-MAKER-BUILD-2026-12-29",
        }
        e["event_digest"] = evdigest(e)
        events.append(e)
        prev = e["event_digest"]
        next_seq += 1
    with open(LEDGER, "ab") as f:
        if not raw.endswith(b"\n"):
            f.write(b"\n")
        for e in events:
            f.write((json.dumps(e, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8"))
    raw2 = LEDGER.read_bytes()
    all_seg = seg_existing + events
    summary = {
        "schema": "TRACK1-SHARED-RECEIPT-APPEND/1",
        "generated_at_utc": nowz,
        "ledger": str(LEDGER),
        "segment_id": SEG,
        "pre_size": pre_size, "pre_sha256": pre_sha,
        "post_size": len(raw2), "append_bytes": len(raw2) - pre_size,
        "existing_bytes_unchanged": raw2[:pre_size] == raw,
        "events_appended_this_run": len(events),
        "events_total_in_segment": len(all_seg),
        "segment_anchor_digest": all_seg[-1]["event_digest"] if all_seg else prev,
        "event_entry_ids": [e["entry_id"] for e in all_seg],
        "digest_method": "sha256(canonical JSON without event_digest; utf-8; sort_keys; compact separators)",
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    write_json(TICKET / "state" / "shared-receipt-append.json", summary)
    write_json(TICKET / "seal" / "POST-SEAL-SHARED-APPEND.json", summary)
    print(json.dumps({k: summary[k] for k in ("events_appended_this_run", "events_total_in_segment", "segment_anchor_digest", "pre_size", "post_size", "existing_bytes_unchanged")}, ensure_ascii=False))
    if not summary["existing_bytes_unchanged"]:
        sys.exit(1)

if __name__ == "__main__":
    main()
