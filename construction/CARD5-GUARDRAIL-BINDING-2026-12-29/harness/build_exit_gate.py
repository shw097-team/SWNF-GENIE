from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))
from card5enforce.util import digest_obj, now_utc, read_json, write_json  # noqa: E402


def main() -> int:
    bm = read_json(ROOT / "scope" / "CARD5-GUARDRAIL-BINDING-29.json", {}) or {}
    counts = Counter(r.get("status") for r in bm.get("rows") or [])
    core = [r for r in bm.get("rows") or [] if r.get("core")]
    core_four = all(
        r.get("EXISTS") and r.get("LIVE_PATH_TESTED") and r.get("SABOTAGE_TESTED") and r.get("NATURAL_TRIGGERED")
        for r in core
    ) if core else False
    crit = read_json(ROOT / "policy" / "CRITERION-REVISION-FINAL.json", {}) or {}
    rec = read_json(ROOT / "scope" / "CARD5-116-RECONCILIATION.json", {}) or {}
    subj = read_json(ROOT / "scope" / "SUBJECT-RECONCILIATION-PRE-POST-CARD28.json", {}) or {}
    fm = read_json(ROOT / "evidence" / "fault-injection" / "FAULT-INJECTION-MATRIX.json", {}) or {}
    ft = read_json(ROOT / "evidence" / "watcher" / "FIRST-TICK-THREE-PIECE.json", {}) or {}
    wd = read_json(ROOT / "evidence" / "watcher" / "WATCHER-DRILLS.json", {}) or {}
    inj = read_json(ROOT / "evidence" / "binding" / "FALSE-BAD-INJECTION.json", {}) or {}
    syn = read_json(ROOT / "evidence" / "synthetic-300" / "SYNTHETIC-300-REHEARSAL.json", {}) or {}
    ss = read_json(ROOT / "second-seat" / "SECOND-SEAT-REVIEW.json", {}) or {}
    rc = read_json(ROOT / "second-seat" / "RAW-RECOMPUTE.json", {}) or {}
    unit = read_json(ROOT / "evidence" / "acceptance" / "UNIT-TEST-RESULT.json", {}) or {}
    live = read_json(ROOT / "evidence" / "binding" / "LIVE-EVALUATION.json", {}) or {}
    seal_receipt = read_json(ROOT / "seal" / "SEAL-RECEIPT.json", None)
    close_card = (live.get("snapshot_summary") or {}).get("card31_ok")
    exit_gate = {
        "schema": "CARD5_GUARDRAIL_BINDING_EXIT_GATE/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "goal_id": "G-CARD5-GUARDRAIL-BINDING-2026-12-29",
        "plan_id": "P-CARD5-GUARDRAIL-BINDING-R1",
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "formal_qualification": False,
        "production_release": False,
        "public_release": False,
        "full_enforce_enabled": False,
        "auto_enable": False,
        "card5_current_state": "CANARY_DOWNGRADED_WAITING_REAL_MILESTONE_EVIDENCE",
        "criterion_revision": crit.get("criterion_revision"),
        "criterion_digest": crit.get("criterion_digest"),
        "criterion_owner_adopted_at_utc": crit.get("owner_adoption", {}).get("adopted_at_utc"),
        "denominator_current_real": rec.get("frozen_denominator", {}).get("current_count"),
        "denominator_target": rec.get("frozen_denominator", {}).get("target"),
        "exclusions_rows": rec.get("exclusions", {}).get("row_count"),
        "exclusions_concrete_itemized": rec.get("exclusions", {}).get("concrete_rows"),
        "exclusions_class_only": rec.get("exclusions", {}).get("class_only_rows"),
        "subject_previous_digest": subj.get("previous_subject_digest"),
        "subject_after_digest": subj.get("subject_digest_after"),
        "subject_evidence_zeroed_for_final_criterion_epoch": True,
        "binding_counts": {
            "total": len(bm.get("rows") or []),
            "bound": counts.get("BOUND", 0),
            "partial": counts.get("PARTIAL", 0),
            "unbound": counts.get("UNBOUND", 0),
            "pending_second_seat": counts.get("PENDING_SECOND_SEAT", 0),
        },
        "binding_matrix_digest": bm.get("digest"),
        "core_ids": bm.get("core_ids"),
        "core_all_four_levels_passed": core_four,
        "fault_injection_matrix_ok": bool(fm.get("all_green")),
        "fault_injection_matrix_digest": fm.get("digest"),
        "fault_injection_cases": f"{fm.get('passed')}/{fm.get('case_count')}",
        "fake_bad_injection_leaks": inj.get("leaks"),
        "fake_bad_injection_segments": len(inj.get("segments_covered") or []),
        "fake_bad_injection_digest": inj.get("digest"),
        "synthetic_300_rehearsal_ok": bool(syn.get("ok")),
        "synthetic_300_rehearsal_digest": syn.get("digest"),
        "synthetic_300_live_denominator_before": syn.get("live_clean_real_denominator_before"),
        "synthetic_300_live_denominator_after": syn.get("live_clean_real_denominator_after"),
        "synthetic_300_counted_in_clean_denominator": syn.get("synthetic_counted_in_clean_denominator"),
        "watcher_first_tick_ok": bool(ft.get("ok")),
        "watcher_first_tick_digest": ft.get("digest"),
        "watcher_scheduled_ticks": {
            w: p.get("scheduled_tick_count") for w, p in (ft.get("watchers") or {}).items()
        },
        "watcher_deadman_ok": bool(ft.get("deadman_ok")),
        "watcher_kill_overdue_drills_ok": bool(wd.get("ok")),
        "shared_automation_single_point_disposition": ft.get("shared_automation_single_point_disposition"),
        "card31_interlock_live_ok": close_card,
        "second_seat_verdict": ss.get("verdict"),
        "second_seat_blocking_count": ss.get("blocking_count"),
        "second_seat_provenance": ss.get("provenance"),
        "second_seat_review_digest": ss.get("review_digest"),
        "raw_recompute_ok": rc.get("ok"),
        "raw_recompute_stage": rc.get("stage"),
        "raw_recompute_digest": rc.get("digest"),
        "unit_tests_ok": unit.get("ok"),
        "unit_tests_run": unit.get("tests_run"),
        "seal_receipt_ref": "seal/SEAL-RECEIPT.json",
        "seal_step": "POST_HANDOFF_FINAL_STEP",
        "seal_present_at_exit_gate_write": seal_receipt is not None,
        "seal_digest_if_present": (seal_receipt or {}).get("seal_digest") if seal_receipt else None,
        "remaining_blockers_to_auto_enable": [
            "clean real evidence 116/300 (need 184 more real clean items; synthetic/drill/fake-bad excluded)",
            "soak 72h not complete/expired re-evaluation not yet passed (planned 2027-01-01T02:28:16Z)",
            "final criterion evidence epoch reset to 0 due criterion version adoption; real shadow rerun under final criterion still required",
            "3 of 4 live scope categories are below per-segment n>=73 (AES_READ_ONLY_CHECK n=1, GEN1_TRUTH_EVENTS_READ_ONLY n=0, READ_ONLY_CITATION_CHECK n=0)",
            "pre-enable second-seat raw recompute must be rerun on the real 300-item raw receipt set when it exists; current second-seat review is SAME_MODEL_BOUNDED local TEST_ENV_ONLY",
        ],
        "out_of_scope_effects": {
            "full_enforce_enabled": False,
            "sunf_assembled_or_claimed": False,
            "acc2_or_gen2_opened": False,
            "external_publication": False,
            "owner_signature_forged": False,
            "real_money_spent": False,
            "card31_merged": False,
        },
        "generated_at_utc": now_utc(),
    }
    exit_gate["digest"] = digest_obj(exit_gate)
    write_json(ROOT / "EXIT-GATE.json", exit_gate)
    print(json.dumps({"ok": True, "binding": exit_gate["binding_counts"],
                      "second_seat": exit_gate["second_seat_verdict"],
                      "auto_enable": False, "digest": exit_gate["digest"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
