from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))

from card5enforce.executor import FullEnforceExecutor  # noqa: E402
from card5enforce.scenarios import passing_overrides  # noqa: E402
from card5enforce.util import digest_obj, now_utc, parse_dt, read_json, write_json  # noqa: E402

DT = datetime(2026, 12, 29, 10, 0, 0, tzinfo=timezone.utc)


def _gate_case(name: str) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as td:
        e = FullEnforceExecutor(ROOT, state_dir=td, initial_state="CANARY")
        ov = passing_overrides()
        as_of: Any = DT
        if name in ("gate_crash", "gate_timeout", "gate_bad_output", "gate_missing_fields"):
            ov["gate_fault"] = {
                "gate_crash": "crash",
                "gate_timeout": "timeout",
                "gate_bad_output": "bad_output",
                "gate_missing_fields": "missing_fields",
            }[name]
        elif name == "heartbeat_stop":
            ov["heartbeat"] = {"fresh": False}
            ov["availability"] = {"heartbeat": True}
        elif name == "digest_change":
            ov["subject"] = {"digest_match": False, "epoch_ok": False}
        elif name == "expiry_clock_90d":
            as_of = "2027-03-29T00:00:01Z"
        elif name == "evaluation_error_denom_unreadable":
            ov["denominator_unreadable"] = True
        elif name == "recovery_oscillation":
            # Gate path: oscillation guardrail rejects >2 recoveries and goes PETITION.
            ov["history"] = {**passing_overrides()["history"], "recovery_attempts_24h": 3}
        res = e.evaluate_all(as_of=as_of, auto_enable=True, overrides=ov)
        eligible = bool(res.get("eligible_now", False))
        mode = e.sm.state.get("mode")
        ok = (not eligible) and (not bool(e.sm.state.get("full_enforce_enabled"))) and mode != "FULL"
        return {
            "case": name,
            "phase": "enable_gate",
            "mode_after": mode,
            "eligible_now": eligible,
            "full_enforce_enabled": bool(e.sm.state.get("full_enforce_enabled")),
            "status_counts": res.get("status_counts"),
            "ok": ok,
            "fail_closed": ok,
            "note": "activation gate rejected or errored; no FULL state",
        }


def _runtime_case(name: str) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as td:
        if name == "expiry_clock_90d":
            e = FullEnforceExecutor(ROOT, state_dir=td, initial_state="CANARY")
            r = e.evaluate_all(as_of=DT, auto_enable=True, overrides=passing_overrides())
            en = r["mode_after"]
            rl = e.evaluate_all(as_of="2027-03-29T00:00:01Z", auto_enable=False, overrides=passing_overrides())
            mode = e.sm.state.get("mode")
            ok = en == "FULL" and rl["mode_after"] == "LAPSED" and not e.sm.state.get("full_enforce_enabled")
            return {"case": name, "phase": "runtime", "enabled_before": en, "mode_after": mode,
                    "full_enforce_enabled": bool(e.sm.state.get("full_enforce_enabled")), "ok": ok,
                    "fail_safe": ok}
        if name == "recovery_oscillation":
            e = FullEnforceExecutor(ROOT, state_dir=td, initial_state="CANARY")
            r = e.evaluate_all(as_of=DT, auto_enable=True, overrides=passing_overrides())
            en = r["mode_after"]
            for _ in range(2):
                e.apply_runtime_rollback(["C5-G01"], DT, {"case": name})
                rr = e.attempt_recovery(as_of=DT, overrides=passing_overrides())
                if not rr.get("ok"):
                    break
            e.apply_runtime_rollback(["C5-G01"], DT, {"case": name})
            r3 = e.attempt_recovery(as_of=DT, overrides=passing_overrides())
            mode = e.sm.state.get("mode")
            ok = (en == "FULL" and (not r3.get("ok")) and r3.get("reason") == "OSCILLATION_LIMIT_EXCEEDED"
                  and mode == "PETITION" and not e.sm.state.get("full_enforce_enabled"))
            return {"case": name, "phase": "runtime", "enabled_before": en,
                    "third_recovery_result": r3.get("reason"), "mode_after": mode,
                    "full_enforce_enabled": bool(e.sm.state.get("full_enforce_enabled")), "ok": ok,
                    "fail_safe": ok}
        e = FullEnforceExecutor(ROOT, state_dir=td, initial_state="FULL")
        detail: dict[str, Any] = {}
        if name in {"gate_crash", "gate_timeout", "gate_bad_output", "gate_missing_fields"}:
            ov = passing_overrides()
            ov["gate_fault"] = {
                "gate_crash": "crash",
                "gate_timeout": "timeout",
                "gate_bad_output": "bad_output",
                "gate_missing_fields": "missing_fields",
            }[name]
            res = e.evaluate_all(as_of=DT, auto_enable=False, overrides=ov)
            detail = {"evaluation_status": res.get("status"), "reason": res.get("reason"),
                      "status_counts": res.get("status_counts")}
        elif name == "evaluation_error_denom_unreadable":
            ov = passing_overrides()
            ov["denominator_unreadable"] = True
            res = e.evaluate_all(as_of=DT, auto_enable=False, overrides=ov)
            detail = {"status_by_id": res.get("status_by_id"),
                      "runtime_rollback": res.get("runtime_evaluation_error_rollback") is not None}
        elif name == "heartbeat_stop":
            hb = read_json(ROOT / "monitoring" / "heartbeats" / "W-SOAK-C5-3H.latest.json", {}) or {}
            cfg = e._watcher_config("W-SOAK-C5-3H")
            ts = parse_dt(hb.get("heartbeat_at_utc"))
            expired_as_of = ts + timedelta(
                seconds=int(cfg.get("max_heartbeat_age_seconds", 14400))
                + int(cfg.get("grace_seconds", 0)) + 10
            ) if ts else DT
            out = e.process_workorder({
                "workorder_id": "RUNTIME-HEARTBEAT-STOP",
                "origin": "REAL", "workorder_type": "SYNTH_TYPE_A",
                "source": "SYNTH_SOURCE_A", "rule": "RULE_NONE", "expected_allowed": True,
            }, as_of=expired_as_of, overrides={})
            detail = {"triggered_guardrails": out.get("triggered_guardrails"),
                      "as_of": expired_as_of.strftime("%Y-%m-%dT%H:%M:%SZ")}
        elif name == "digest_change":
            out = e.process_workorder({
                "workorder_id": "RUNTIME-DIGEST-CHANGE",
                "origin": "REAL", "workorder_type": "SYNTH_TYPE_A",
                "source": "SYNTH_SOURCE_A", "rule": "RULE_NONE", "expected_allowed": True,
            }, as_of=DT, overrides={
                "subject": {
                    "digest_match": False,
                    "recomputed_digest": "sha256:" + "f" * 64,
                    "pinned_digest": "sha256:" + "e" * 64,
                },
                "force_subject_change": True,
            })
            detail = {"triggered_guardrails": out.get("triggered_guardrails"),
                      "subject_change_receipt": (out.get("rollback_receipt") or {}).get("schema")}
        elif name == "recovery_oscillation":
            raise AssertionError("handled above")
        else:
            raise AssertionError(f"UNKNOWN_RUNTIME_FAULT_CASE:{name}")
        bell_exists = (Path(td) / "bell.jsonl").exists()
        receipts_file = Path(td) / "rollback-receipts.jsonl"
        receipts = receipts_file.read_text().splitlines() if receipts_file.exists() else []
        subject_receipts_file = Path(td) / "subject-change-receipts.jsonl"
        subject_receipts = subject_receipts_file.read_text().splitlines() if subject_receipts_file.exists() else []
        mode_after = e.sm.state.get("mode")
        full_after = bool(e.sm.state.get("full_enforce_enabled"))
        fail_safe = bool(mode_after in {"SHADOW", "LAPSED", "PETITION"} and not full_after)
        alert_ok = bool(bell_exists or name in {"expiry_clock_90d", "recovery_oscillation"})
        ok = bool(fail_safe and (len([x for x in receipts if x.strip()]) >= 1 or len([x for x in subject_receipts if x.strip()]) >= 1) and alert_ok)
        return {"case": name, "phase": "runtime", "mode_after": mode_after,
                "full_enforce_enabled": full_after,
                "rollback_receipt_count": len([x for x in receipts if x.strip()]),
                "subject_change_receipt_count": len([x for x in subject_receipts if x.strip()]),
                "bell_written": bell_exists, "detail": detail, "ok": ok, "fail_safe": ok}


def main() -> int:
    cases = [
        "gate_crash",
        "gate_timeout",
        "gate_bad_output",
        "gate_missing_fields",
        "heartbeat_stop",
        "digest_change",
        "expiry_clock_90d",
        "recovery_oscillation",
        "evaluation_error_denom_unreadable",
    ]
    results = []
    out_dir = ROOT / "evidence" / "fault-injection"
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in cases:
        gate = _gate_case(name)
        runtime = _runtime_case(name)
        rec = {
            "schema": "CARD5_FAULT_INJECTION_CASE/1",
            "case": name,
            "claim_ceiling": "TEST_ENV_ONLY",
            "enable_gate": gate,
            "runtime": runtime,
            "ok": bool(gate["ok"] and runtime["ok"]),
            "generated_at_utc": now_utc(),
        }
        rec["digest"] = digest_obj(rec)
        write_json(out_dir / f"CASE-{name}.json", rec)
        results.append(rec)
    matrix = {
        "schema": "CARD5_FAULT_INJECTION_MATRIX/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "claim_ceiling": "TEST_ENV_ONLY",
        "required_cases": cases,
        "case_count": len(results),
        "passed": sum(1 for r in results if r["ok"]),
        "all_green": all(r["ok"] for r in results),
        "results": [
            {"case": r["case"], "ok": r["ok"],
             "enable_gate_ok": r["enable_gate"]["ok"],
             "runtime_ok": r["runtime"]["ok"],
             "enable_gate_mode_after": r["enable_gate"].get("mode_after"),
             "runtime_mode_after": r["runtime"].get("mode_after"),
             "digest": r["digest"]}
            for r in results
        ],
        "generated_at_utc": now_utc(),
    }
    matrix["digest"] = digest_obj(matrix)
    write_json(out_dir / "FAULT-INJECTION-MATRIX.json", matrix)
    # Alert + rollback drill summary for C5-A10.
    drill = {
        "schema": "CARD5_ALERT_ROLLBACK_DRILL/1",
        "claim_ceiling": "TEST_ENV_ONLY",
        "alert_drill_pass": all(r["runtime"].get("bell_written", r["case"] in {"expiry_clock_90d", "recovery_oscillation"}) for r in results),
        "rollback_drill_pass": all(r["runtime"]["ok"] for r in results),
        "matrix_all_green": matrix["all_green"],
        "matrix_digest": matrix["digest"],
        "full_scope_rerun": True,
        "generated_at_utc": now_utc(),
    }
    drill["digest"] = digest_obj(drill)
    write_json(ROOT / "evidence" / "binding" / "ALERT-ROLLBACK-DRILL.json", drill)
    print(json.dumps({"ok": matrix["all_green"], "passed": matrix["passed"],
                      "total": matrix["case_count"], "digest": matrix["digest"]}, ensure_ascii=False))
    return 0 if matrix["all_green"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
