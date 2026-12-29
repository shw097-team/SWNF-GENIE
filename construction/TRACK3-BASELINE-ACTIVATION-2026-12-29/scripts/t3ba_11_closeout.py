"""T3BA-11: after second-seat PASS, run main seal, closing shared append, finalize docs, addendum seal."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from common import (
    CLAIM, ROOT, read_json, sha256_file, ts_utc, with_digest, write_json,
)

SEAL = ROOT / "seal"
STATE = ROOT / "state" / "shared-receipt"


def run_script(name: str, *args: str) -> str:
    cmd = [sys.executable, "-B", str(ROOT / "scripts" / name), *args]
    p = subprocess.run(cmd, cwd=str(ROOT), text=True, capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(f"{name} failed rc={p.returncode}\nSTDOUT:\n{p.stdout}\nSTDERR:\n{p.stderr}")
    return p.stdout


def main() -> int:
    rounds = sorted((ROOT / "second-seat").glob("round-*/VERDICT.json"))
    if not rounds:
        raise SystemExit("no second-seat verdict found")
    latest = rounds[-1]
    verdict = read_json(latest)
    blocking = verdict.get("blocking_count", verdict.get("blocking_findings_count", 1))
    if verdict.get("verdict") != "PASS" or blocking != 0:
        print(json.dumps({"error": "second seat not PASS", "verdict_file": str(latest), "verdict": verdict.get("verdict"), "blocking_count": blocking}, ensure_ascii=False, indent=2))
        return 2
    final_path = ROOT / "second-seat" / "FINAL-VERDICT.json"
    final_pointer = with_digest({
        "schema": "T3BA-SECOND-SEAT-FINAL-POINTER/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "source_round_file": str(latest),
        "source_round_sha256": sha256_file(latest),
        "verdict": verdict.get("verdict"),
        "blocking_count": blocking,
        "major_count": verdict.get("major_count"),
        "minor_count": verdict.get("minor_count"),
        "reviewed_subject_digest": verdict.get("reviewed_subject_digest"),
        "same_model_bounded": True,
        "note": "Pointer only; independent reviewer's round verdict bytes preserved unchanged.",
    })
    write_json(final_path, final_pointer)

    print("== boundary check pre-seal ==")
    print(run_script("t3ba_12_boundary_check.py", "pre"))

    # Main evidence subject seal, readback, restore.
    print("== main seal ==")
    print(run_script("t3ba_10_seal_restore.py", "main"))
    main_seal = read_json(SEAL / "SEAL-RECEIPT.json")
    main_rb = read_json(SEAL / "READBACK.json")
    main_restore = read_json(SEAL / "RESTORE-DRILL.json")
    if not (main_rb.get("ok") and main_restore.get("ok")):
        raise SystemExit("main seal readback/restore failed")

    truth = read_json(ROOT / "evidence" / "truth-layer-audit" / "306-source-anchor-audit.json")
    act = read_json(ROOT / "evidence" / "activation-reconcile" / "activation-item-verdicts.json")
    blind = read_json(ROOT / "evidence" / "blind-consumer" / "score-summary-v2.json")
    prov = read_json(ROOT / "evidence" / "governance" / "provenance-upgrade" / "CHANNEL.json")
    drills = read_json(ROOT / "evidence" / "governance" / "drills" / "isolated-channel-drills.json")
    s3 = read_json(ROOT / "evidence" / "s3" / "S3-TRACK3-CELL-REFRESH.json")
    c18 = read_json(ROOT / "evidence" / "s3" / "CARD18-NINE-GATE-WRITEBACK.json")
    ledger = read_json(ROOT / "evidence" / "residuals" / "residual-ledger.json")
    reg = read_json(ROOT / "evidence" / "acceptance" / "ACCEPTANCE-STATUS-REGISTER.json")
    cost = read_json(ROOT / "COST-LEDGER.json")
    import csv
    with open(ROOT / "evidence" / "workorders" / "REPAIR-QUEUE.tsv", encoding="utf-8", newline="") as f:
        rq_count = len(list(csv.DictReader(f, delimiter="\t")))

    closing_payload = {
        "goal_id": "G-T3-BASELINE-ACTIVATION-2026-12-29",
        "plan_id": "P-T3-BASELINE-ACTIVATION-R1",
        "status": "TICKET_COMPLETE_STOP_FOR_OWNER_ACCEPTANCE",
        "claim_ceiling": CLAIM,
        "owner_acceptance": "PENDING_OWNER",
        "second_seat": {
            "verdict": "PASS",
            "blocking_count": 0,
            "same_model_bounded": True,
            "final_verdict_ref": str(final_path),
            "source_round": str(latest),
            "source_round_sha256": sha256_file(latest),
        },
        "main_seal": {
            "seal_digest": main_seal.get("seal_digest"),
            "content_digest": main_seal.get("content_digest"),
            "archive_sha256": main_seal.get("archive_sha256"),
            "readback_ok": main_rb.get("ok"),
            "restore_ok": main_restore.get("ok"),
            "receipt_sha256": sha256_file(SEAL / "SEAL-RECEIPT.json"),
        },
        "truth_audit": {
            "declared_anchors_sample": f"{truth.get('sample_verified')}/{truth.get('sample_n')}",
            "source_mine_backed": f"{truth.get('full_census_source_mine_backed_verified')}/{truth.get('full_census_source_mine_backed_n')}",
            "non_source_layers": f"{truth.get('full_census_non_source_backed_n')}/{truth.get('full_census_n')}",
            "strict_conflicts": f"{truth.get('conflicts_verified')}/{truth.get('conflicts_total')}",
            "conflict_failed_ids": truth.get("conflict_failed_ids"),
            "stored_snippet_truncated": truth.get("snippet_verification", {}).get("stored_snippet_truncated_n"),
            "card54_live_drift_detected": truth.get("card54_snapshot_live_drift", {}).get("drift_detected"),
        },
        "activation_verdicts": act.get("verdicts"),
        "blind_consumer": {
            "respondent_runs": blind.get("respondent_runs"),
            "answers_total": blind.get("answers_total"),
            "correct": blind.get("correct_total"),
            "misanswers": blind.get("misanswers_total"),
            "retrieval_failures": blind.get("retrieval_failures_total"),
            "sealed_answer_key_sha256": blind.get("sealed_answer_key_sha256"),
        },
        "governance": {
            "provenance_first_batch_n": prov.get("first_batch_n"),
            "provenance_verdicts": prov.get("first_batch_verdicts"),
            "isolated_drills": f"{drills.get('passed')}/{drills.get('n')}",
            "no_normative_activation": True,
            "external_feedback_events": 0,
        },
        "s3_card18": {
            "s3_global_pass": s3.get("s3_global_pass"),
            "s3_status": s3.get("s3_status"),
            "card18_met_count": c18.get("met_count"),
            "card18_blocker_count": c18.get("blocker_count"),
        },
        "repair_queue_rows": rq_count,
        "residual_total": ledger.get("total"),
        "residual_due_three": ledger.get("due_three_carried"),
        "acceptance_status_register_digest": reg.get("digest"),
        "cost": {
            "wall_clock_seconds": cost.get("wall_clock_seconds"),
            "native_goal_aggregate_tokens_used": cost.get("native_goal_telemetry", {}).get("tokens_used"),
            "per_module_token_cost": "UNKNOWN",
            "real_spend_usd": 0,
        },
        "forbidden_actions_not_done": {
            "s3_global_pass": False, "gen2": False, "enforce": False, "sunf_assembly": False,
            "public_release": False, "offdisk_write": False, "baseline_bytes_modified": False,
        },
        "stop_point": "STOP_FOR_OWNER_ONE_ACCEPT_OR_REJECT",
    }
    write_json(STATE / "closing-payload.json", closing_payload)
    print("== closing shared receipt append ==")
    print(run_script("append_shared_receipt.py", "closing"))
    closing_append = read_json(STATE / "closing-append.json")
    if not closing_append.get("readback_ok"):
        raise SystemExit("closing shared receipt readback failed")

    print("== boundary check post-closing-append ==")
    print(run_script("t3ba_12_boundary_check.py", "final"))

    print("== finalize docs ==")
    print(run_script("t3ba_09_finalize_docs.py"))

    print("== final addendum seal ==")
    print(run_script("t3ba_10_seal_restore.py", "addendum"))
    add_receipt = read_json(SEAL / "ADDENDUM-RECEIPT.json")
    print(json.dumps({
        "ticket": "TRACK3-BASELINE-ACTIVATION-2026-12-29",
        "second_seat": "PASS",
        "main_seal_digest": main_seal.get("seal_digest"),
        "closing_append": closing_append.get("event_digest"),
        "addendum_seal_digest": add_receipt.get("seal_digest"),
        "stop": "STOP_FOR_OWNER_ONE_ACCEPT_OR_REJECT",
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
