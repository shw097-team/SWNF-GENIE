"""Final audit: recompute key receipts and write EXIT-GATE.json."""

from __future__ import annotations
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import *  # noqa

def _l(rel, default=None):
    p = TICKET / rel
    return load_json(p) if p.exists() else default

def main():
    acc = _l("evidence/acceptance/SUMMARY.json", {})
    shadow = _l("MEASUREMENT/shadow/SHADOW-RESULT.json", {})
    hidden = _l("MEASUREMENT/checker-blind/REVEAL-SCORE.json", {})
    maker = _l("MEASUREMENT/maker-formal/FORMAL-RETURN-RATE.json", {})
    s3d = _l("MEASUREMENT/s3-determination/S3-DETERMINATION.json", {})
    gb = _l("evidence/gbrain/INHERITANCE-VERDICT.json", {})
    delta = _l("evidence/gbrain/DELTA-REVALIDATION.json", {})
    def _round_gate(r):
        a = _l(f"second-seat/round-{r}/VERDICT-A.json")
        b = _l(f"second-seat/round-{r}/VERDICT-B.json")
        if not a or not b:
            return None
        ok = (str(a.get("verdict", "")).upper() == "PASS" and str(b.get("verdict", "")).upper() == "PASS"
              and (a.get("blocking_count") or 0) == 0 and (b.get("blocking_count") or 0) == 0
              and (a.get("major_count") or 0) == 0 and (b.get("major_count") or 0) == 0)
        return {"round": r, "ok": ok, "blocking": (a.get("blocking_count") or 0) + (b.get("blocking_count") or 0),
                "major": (a.get("major_count") or 0) + (b.get("major_count") or 0)}
    round_gates = {r: _round_gate(r) for r in (1, 2, 3, 4)}
    latest_gate = next((round_gates[r] for r in (4, 3, 2, 1) if round_gates.get(r)), None)
    seal = _l("seal/SEAL-RECEIPT.json", {})
    rb = _l("seal/READBACK.json", {})
    rd = _l("seal/RESTORE-DRILL.json", {})
    shared = _l("state/shared-receipt-append.json", {})
    cand = _l("GOVERNANCE/CANDIDATE-v1.1+track1-001/ACTIVATION-RECORD.json", {})
    unk = _l("MEASUREMENT/unknown-residual/SUMMARY.json", {})
    c2 = _l("MEASUREMENT/l1l3-c2-recheck/C2-RECHECK.json", {})
    rf = _l("MEASUREMENT/l1l3-c2-recheck/RFLEET-TRIGGER-RECHECK.json", {})
    drill = _l("MEASUREMENT/acc2-readiness/DRILL-RECEIPT.json", {})
    soak = _l("MEASUREMENT/soak/FIRST-WINDOW-RECEIPT.json", {})
    cgate = _l("evidence/track3/citation-gate.json", {})
    blind = _l("TRACK3-ACTIVATION/BLIND-ANSWER-DRILL/SCORE.json", {})
    fn2 = _l("evidence/track3/false-negative-batch2.json", {})
    cf2 = _l("evidence/track3/conflict-round2.json", {})
    cell = _l("TRACK3-ACTIVATION/S3-TRACK3-CELL-RECONCILIATION.json", {})
    c_rate = cgate.get("clean_real_corpus", {}).get("false_block_rate")
    h_rate = hidden.get("clean_false_positive_rate")

    items = {
        "MP-T00_scope_freeze": bool(_l("MUST-PASS-FREEZE.json") and _l("MUST-PASS-FREEZE-ADDENDUM-01-GBRAIN.json")),
        "MP-T01_ambp_full_42": all((TICKET / "AMBP" / f).exists() for f in ("AMBP-FULL.md", "CLAUSES.tsv", "ACCEPTANCE-CASES.tsv", "TRACEABILITY-MATRIX.tsv", "ADDENDUM-01-GBRAIN-CAME.md")),
        "MP-T02_implementation": (TICKET / "IMPLEMENTATION" / "geniefull" / "gbrain.py").exists() and (TICKET / "IMPLEMENTATION" / "geniefull" / "pave.py").exists(),
        "MP-T03_acceptance_42_of_42": bool(acc.get("tests_total") == 42 and acc.get("tests_passed") == 42 and acc.get("exit_code") == 0),
        "MP-T04_consumer_support_and_blind": bool(blind.get("all_pass") is True and blind.get("passed", 0) == blind.get("questions", -1)),
        "MP-T05_citation_gate_and_drift": bool(cgate.get("real_work_order_count") == 2 and cgate.get("real_violation_corpus", {}).get("caught_any", 0) >= 80
                                              and c_rate is not None and c_rate <= 0.05),
        "MP-T06_false_negative_batch2": bool(fn2.get("sample_total", 0) >= 120 and fn2.get("disjoint") is True),
        "MP-T07_conflict_round2_cell_governance": bool(cf2.get("method_differs_from_round1") is True and cf2.get("unresolved_candidates") == 0
                                                      and cell.get("track3_cell_pass_does_not_imply_s3_pass") is True
                                                      and cell.get("track3_cell_all_pass") is True),
        "MP-T08_shadow": bool(shadow.get("decision") == "PASS" and shadow.get("real_items_n", 0) >= 40
                             and shadow.get("false_block_count", 1) / max(1, shadow.get("real_items_n", 1)) <= 0.05
                             and shadow.get("bypass_penetration") == 0 and shadow.get("fake_completion_bypass") == 0),
        "MP-T09_hidden_blind": bool(hidden.get("verdict") == "PASS" and hidden.get("bad_detected") == hidden.get("n_bad")
                                    and h_rate is not None and h_rate <= 0.05),
        "MP-T10_maker_formal": bool(maker.get("n", 0) >= 20 and maker.get("status") in ("PASS", "UNKNOWN")),
        "MP-T11_unknown_residual_c2_rfleet": bool(unk.get("unknown_count") == 10 and unk.get("residual_total") == 30
                                                  and c2.get("recheck_status") == "PASS" and rf.get("r_fleet_01_trigger_now_met") is True),
        "MP-T12_s3_determination": bool(s3d.get("s3_determination") in ("PASS", "FAIL", "HOLD") and s3d.get("s3_pass") is False),
        "MP-T13_acc2_drill_soak": bool(drill.get("all_steps_ok") is True and drill.get("real_acc2_enabled") is False and soak.get("soak_complete") is False),
        "MP-T14_second_seat_zero_blocking": bool(latest_gate and latest_gate["ok"]),
        "MP-T15_seal_readback_restore_shared": bool(seal.get("seal_digest") and rb.get("readback_ok") is True and rd.get("restore_ok") is True and shared.get("existing_bytes_unchanged") is True),
        "MP-T16_gbrain_came_inheritance": bool(gb.get("gbrain_came_inheritance_pass") is True and delta.get("delta_revalidation_result") == "PASS"
                                               and gb.get("gen1_thin_core_boundary", {}).get("gen1_thin_came_is_not_full_inheritance") is True),
    }
    all_pass = all(items.values())
    out = {
        "schema": "TRACK1-EXIT-GATE/1",
        "goal_id": "G-TRACK1-FULL-AMBP-2026-12-29",
        "ticket_id": "TRACK1-GENIE-MAKER-BUILD-2026-12-29",
        "claim_ceiling": "TEST_ENV_ONLY",
        "items": [{"id": k, "ok": bool(v)} for k, v in items.items()],
        "items_passed": sum(1 for v in items.values() if v), "items_total": len(items),
        "all_work_items_pass": all_pass,
        "owner_acceptance": "PENDING_OWNER",
        "private_deliverable_accepted": False,
        "acc2_enforce_enabled": False,
        "s3_determination": s3d.get("s3_determination"),
        "s3_pass": s3d.get("s3_pass"),
        "gbrain_came_inheritance_pass": gb.get("gbrain_came_inheritance_pass"),
        "subject_digest": acc.get("subject_digest"),
        "stop_point": "WAIT_OWNER_ACCEPTANCE_ONCE; then stop until separate authorization for ACC-2 enforce / SUNF / S3 assembly / publication / off-disk / spend",
    }
    write_json(TICKET / "EXIT-GATE.json", out)
    print(json.dumps({"all_pass": all_pass, "passed": out["items_passed"], "total": out["items_total"],
                      "failed": [k for k, v in items.items() if not v]}, ensure_ascii=False))
    if not all_pass:
        sys.exit(1)

if __name__ == "__main__":
    main()
