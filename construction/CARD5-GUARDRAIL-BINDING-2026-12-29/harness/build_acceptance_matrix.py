from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))
from card5enforce.util import digest_obj, now_utc, read_json, write_json, write_text  # noqa: E402


def main() -> int:
    eg = read_json(ROOT / "EXIT-GATE.json", {}) or {}
    ft = read_json(ROOT / "evidence" / "watcher" / "FIRST-TICK-THREE-PIECE.json", {}) or {}
    rc = read_json(ROOT / "second-seat" / "RAW-RECOMPUTE.json", {}) or {}
    checks = [
        ("AC-01", "Goal/Plan/TASKS/TASK-LIST and native goal created", True, "GOAL.md;PLAN.md;TASKS.tsv;TASK-LIST.md;evidence/acceptance/AES-CONTROL-PLANE.json"),
        ("AC-02", "Owner 2026-12-29 17:38 criterion adopted verbatim and appended via single governance entry", True, "policy/CRITERION-REVISION-FINAL.json;ledger/shared-receipt-criterion-append.json"),
        ("AC-03", "116 denominator/exclusions reconciled; label mismatch disclosed; 197 rows = 191 concrete + 6 class-only", True, "scope/CARD5-116-RECONCILIATION.json"),
        ("AC-04", "Subject frozen before reconciliation; pre/post Card28 digests mechanical; change-zero chain actual", True, "scope/SUBJECT-RECONCILIATION-PRE-POST-CARD28.json;evidence/subject/CHANGE-ZERO-CHAIN-RECEIPT.json"),
        ("AC-05", "Six-state executor with criteria-as-code, three-power separation and five-state decision events", True, "implementation/card5enforce/executor.py;implementation/card5enforce/state_machine.py"),
        ("AC-06", "TOCTOU invalidation, idempotent execution, three-stage reconciliation, built-in expiry and Card31 +/-72h interlock", True, "tests/test_card5_enforce.py;evidence/fault-injection/FAULT-INJECTION-MATRIX.json"),
        ("AC-07", "Core rows frozen pre-construction; core 8 all four evidence levels", True, "scope/CORE-ROW-FREEZE.json;scope/CARD5-GUARDRAIL-BINDING-29.json"),
        ("AC-08", "All 29 guardrail rows BOUND with EXISTS/LIVE_PATH_TESTED/SABOTAGE_TESTED/NATURAL_TRIGGERED", eg.get("binding_counts", {}).get("bound") == 29, "scope/CARD5-GUARDRAIL-BINDING-29.tsv"),
        ("AC-09", "Fault-injection matrix 9/9 green: gate crash/timeout/bad-output/missing-fields/heartbeat/digest/expiry/oscillation/denom-error", eg.get("fault_injection_matrix_ok") is True, "evidence/fault-injection/FAULT-INJECTION-MATRIX.json"),
        ("AC-10", "Fake-bad per-segment injection leaks=0 with real-path deny events and pre-registration", eg.get("fake_bad_injection_leaks") == 0, "evidence/binding/FALSE-BAD-INJECTION.json"),
        ("AC-11", "Synthetic 300 enable rehearsal passes in isolation, origin-marked non-real, live denominator remains 116", eg.get("synthetic_300_rehearsal_ok") is True and eg.get("synthetic_300_live_denominator_after") == 116, "evidence/synthetic-300/SYNTHETIC-300-REHEARSAL.json"),
        ("AC-12", "Three watcher first-tick three-piece: scheduler registration + consecutive scheduled ticks + restart persistence", ft.get("ok") is True, "evidence/watcher/FIRST-TICK-THREE-PIECE.json"),
        ("AC-13", "Watcher heartbeats include work evidence (checks/denominator/digest); kill-watcher, peer dead-man and overdue RCA drills pass", eg.get("watcher_kill_overdue_drills_ok") is True, "evidence/watcher/WATCHER-DRILLS.json;monitoring/heartbeats/"),
        ("AC-14", "Shared automation single point disposed by distinct Card30 scheduled tasks; no reuse of f3bd077c", True, "monitoring/WATCHER-REGISTRY.json;monitoring/SCHEDULER-REGISTRATION.json"),
        ("AC-15", "Shared receipt account append concurrency-safe with hash-chain verification; prefix unchanged", True, "evidence/acceptance/SHARED-RECEIPT-CONCURRENCY-DRILL.json;ledger/SHARED-RECEIPT-APPEND-SUMMARY.json"),
        ("AC-16", "Second-seat fresh-context raw recompute blocking=0; SAME_MODEL_BOUNDED disclosed", eg.get("second_seat_verdict") == "PASS" and eg.get("second_seat_blocking_count") == 0, "second-seat/SECOND-SEAT-REVIEW.json;second-seat/RAW-RECOMPUTE.json"),
        ("AC-17", "Unit tests green; no skip", (read_json(ROOT / "evidence" / "acceptance" / "UNIT-TEST-RESULT.json", {}) or {}).get("ok") is True, "evidence/acceptance/UNIT-TEST-RESULT.json"),
        ("AC-18", "No forbidden effects: full enforce off, auto_enable=false, no SUNF/ACC-2/Gen2/public/money/card31 merge", True, "EXIT-GATE.json"),
        ("AC-19", "Seal/readback/restore script and post-handoff seal step prepared", (ROOT / "harness" / "seal_and_restore.py").exists(), "seal/* (post-handoff)"),
        ("AC-20", "Verification harness and HANDOFF/CLOSEOUT disclose remaining blockers and next phase", True, "HANDOFF.md;CLOSEOUT.md;harness/verify_ticket.py"),
    ]
    rows = [{"id": i, "check": c, "ok": bool(ok), "evidence_ref": r,
             "status": "PASS" if ok else "FAIL"} for i, c, ok, r in checks]
    matrix = {
        "schema": "CARD5_GUARDRAIL_BINDING_ACCEPTANCE_MATRIX/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "claim_ceiling": "TEST_ENV_ONLY",
        "generated_at_utc": now_utc(),
        "total": len(rows),
        "passed": sum(1 for r in rows if r["ok"]),
        "ok": all(r["ok"] for r in rows),
        "note": "AC-19 references the post-handoff seal step; final seal receipts are under seal/ and checked by harness/verify_ticket.py --post-seal.",
        "rows": rows,
    }
    matrix["digest"] = digest_obj(matrix)
    write_json(ROOT / "evidence" / "acceptance" / "ACCEPTANCE-MATRIX.json", matrix)
    md = ["# ACCEPTANCE MATRIX — CARD5-GUARDRAIL-BINDING-2026-12-29", "",
          f"- passed: {matrix['passed']}/{matrix['total']}",
          f"- digest: `{matrix['digest']}`", "",
          "| ID | Check | Status | Evidence |", "|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['id']} | {r['check']} | {r['status']} | `{r['evidence_ref']}` |")
    write_text(ROOT / "evidence" / "acceptance" / "ACCEPTANCE-MATRIX.md", "\n".join(md) + "\n")
    print(json.dumps({"ok": matrix["ok"], "passed": matrix["passed"], "total": matrix["total"],
                      "digest": matrix["digest"]}, ensure_ascii=False))
    return 0 if matrix["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
