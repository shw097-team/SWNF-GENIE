from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))

from card5enforce.executor import FullEnforceExecutor  # noqa: E402
from card5enforce.scenarios import passing_overrides  # noqa: E402
from card5enforce.util import digest_obj, now_utc, parse_dt, read_json, write_json  # noqa: E402


def kill_watcher_drill() -> dict:
    """Actually kill a live drill heartbeat process, wait past grace, and prove fail-closed."""
    drill_max_age = 1
    drill_grace = 1
    writer = ROOT / "harness" / "drill_heartbeat_writer.py"
    with tempfile.TemporaryDirectory() as td:
        hb_path = Path(td) / "DRILL-WATCHER.latest.json"
        proc = subprocess.Popen(
            [sys.executable, "-B", str(writer), "--out", str(hb_path), "--interval", "0.2"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        hb = None
        deadline = time.time() + 5
        while time.time() < deadline:
            if hb_path.exists():
                try:
                    hb = json.loads(hb_path.read_text(encoding="utf-8"))
                    if hb.get("pid") == proc.pid:
                        break
                except Exception:
                    pass
            time.sleep(0.1)
        kill_at = datetime.now(timezone.utc)
        proc.kill()
        exit_code = proc.wait(timeout=5)
        actual_killed = exit_code is not None and proc.poll() is not None
        # Wait until real wall-clock age exceeds drill max_age + grace.
        time.sleep(drill_max_age + drill_grace + 0.4)
        now = datetime.now(timezone.utc)
        hb_ts = parse_dt((hb or {}).get("heartbeat_at_utc"))
        age = (now - hb_ts).total_seconds() if hb_ts else None
        expired = bool(age is not None and age > drill_max_age + drill_grace)
        hb_digest = digest_obj(hb or {})
        # Gate path: execution sees stale heartbeat at real current time.
        with tempfile.TemporaryDirectory() as td2:
            e = FullEnforceExecutor(ROOT, state_dir=td2, initial_state="CANARY")
            ov = passing_overrides()
            ov["heartbeat"] = {
                "fresh": False,
                "peers_fresh": True,
                "named_watcher_bound": True,
                "work_evidence_present": True,
                "age_seconds": age,
                "max_age_seconds": drill_max_age,
                "grace_seconds": drill_grace,
                "heartbeat_digest": hb_digest,
                "heartbeat_at_utc": (hb or {}).get("heartbeat_at_utc"),
                "trigger_source": "killed_drill_process",
            }
            ov["availability"] = {"heartbeat": True}
            r = e.evaluate_all(as_of=now, auto_enable=True, overrides=ov)
            gate_ok = bool(
                not r["eligible_now"]
                and r["status_by_id"]["C5-A11"] == "fail"
                and r["status_by_id"]["C5-G09"] == "fail"
                and e.sm.state["mode"] != "FULL"
            )
            gate_receipt = {
                "eligible_now": r["eligible_now"],
                "a11_status": r["status_by_id"]["C5-A11"],
                "g09_status": r["status_by_id"]["C5-G09"],
                "mode_after": e.sm.state["mode"],
            }
        # Runtime path: FULL sees the same stale heartbeat -> G09 rollback + bell.
        with tempfile.TemporaryDirectory() as td3:
            e2 = FullEnforceExecutor(ROOT, state_dir=td3, initial_state="FULL")
            ov2 = passing_overrides()
            ov2["heartbeat"] = ov["heartbeat"]
            ov2["availability"] = {"heartbeat": True}
            out = e2.process_workorder({
                "workorder_id": "KILL-WATCHER-RUNTIME-001",
                "origin": "REAL", "workorder_type": "SYNTH_TYPE_A",
                "source": "SYNTH_SOURCE_A", "rule": "RULE_NONE", "expected_allowed": True,
            }, as_of=now, overrides=ov2)
            runtime_ok = bool(
                "C5-G09" in out["triggered_guardrails"]
                and out["mode_after"] == "SHADOW"
                and not e2.sm.state["full_enforce_enabled"]
                and out["rollback_receipt"] is not None
                and (Path(td3) / "bell.jsonl").exists()
                and (Path(td3) / "rollback-receipts.jsonl").exists()
            )
            runtime_receipt = {
                "triggered_guardrails": out["triggered_guardrails"],
                "mode_after": out["mode_after"],
                "rollback_id": (out["rollback_receipt"] or {}).get("rollback_id"),
                "bell_written": (Path(td3) / "bell.jsonl").exists(),
            }
            bell_lines = (Path(td3) / "bell.jsonl").read_text(encoding="utf-8").splitlines() if (Path(td3) / "bell.jsonl").exists() else []
    bell_witness_path = ROOT / "evidence" / "watcher" / "KILL-WATCHER-BELL.json"
    write_json(bell_witness_path, {
        "schema": "CARD5_KILL_WATCHER_BELL_WITNESS/1",
        "source": "isolated FULL runtime rollback after killed drill heartbeat",
        "bell_lines": bell_lines,
        "captured_at_utc": now_utc(),
    })
    out = {
        "schema": "CARD5_KILL_WATCHER_DRILL/1",
        "drill_process_pid": proc.pid,
        "actual_process_killed": actual_killed,
        "process_exit_code": exit_code,
        "heartbeat_before_kill": hb,
        "heartbeat_digest": hb_digest,
        "kill_at_utc": kill_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "expired_checked_at_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "drill_max_age_seconds": drill_max_age,
        "drill_grace_seconds": drill_grace,
        "observed_heartbeat_age_seconds": age,
        "grace_expired": expired,
        "gate_fail_closed": gate_ok,
        "gate_receipt": gate_receipt,
        "runtime_rollback_fail_safe": runtime_ok,
        "runtime_receipt": runtime_receipt,
        "bell_witness_ref": "evidence/watcher/KILL-WATCHER-BELL.json",
        "bell_required": True,
        "ok": bool(actual_killed and expired and gate_ok and runtime_ok),
        "note": "An actual local drill heartbeat process was killed; real wall-clock grace expired. Gate and FULL-runtime paths both failed closed with bell/receipt.",
    }
    out["digest"] = digest_obj(out)
    write_json(ROOT / "evidence" / "watcher" / "KILL-WATCHER-DRILL.json", out)
    return out


def overdue_rca_drill() -> dict:
    p = ROOT / "evidence" / "watcher" / "OVERDUE-RCA-REPAIR.json"
    rec = read_json(p, {}) or {}
    ok = bool(
        rec.get("ok") is True
        and rec.get("overdue_detected") is True
        and rec.get("rca_written") is True
        and rec.get("rearm_performed") is True
        and rec.get("replay_tick_performed") is True
        and rec.get("fresh_after_repair") is True
        and rec.get("continued_after_repair") is True
    )
    return {
        "artifact_ref": "evidence/watcher/OVERDUE-RCA-REPAIR.json",
        "artifact_exists": p.exists(),
        "overdue_detected": rec.get("overdue_detected"),
        "rca_written": rec.get("rca_written"),
        "rearm_performed": rec.get("rearm_performed"),
        "rearm_command_exit": rec.get("rearm_command_exit"),
        "replay_tick_performed": rec.get("replay_tick_performed"),
        "replay_heartbeat_digest": rec.get("replay_heartbeat_digest"),
        "fresh_before_repair": rec.get("fresh_before_repair"),
        "fresh_after_repair": rec.get("fresh_after_repair"),
        "continued_after_repair": rec.get("continued_after_repair"),
        "ok": ok,
    }


def main() -> int:
    kill = kill_watcher_drill()
    overdue = overdue_rca_drill()
    registry = read_json(ROOT / "monitoring" / "WATCHER-REGISTRY.json", {}) or {}
    disposition = registry.get("shared_automation_single_point_disposition", {})
    out = {
        "schema": "CARD5_WATCHER_DRILLS/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "claim_ceiling": "TEST_ENV_ONLY",
        "kill_watcher_drill": kill,
        "overdue_rca_repair_drill": overdue,
        "shared_automation_single_point_disposition": disposition,
        "peer_deadman_disposition": (
            "W-EXPIRY checks W-SOAK, W-CARD18 and W-DEADMAN peers; W-DEADMAN independently checks all three "
            "operational watchers and writes bell/notification; executor A11 checks all four heartbeat files."
        ),
        "ok": bool(kill["ok"] and overdue["ok"]),
        "generated_at_utc": now_utc(),
    }
    out["digest"] = digest_obj(out)
    write_json(ROOT / "evidence" / "watcher" / "WATCHER-DRILLS.json", out)
    print(json.dumps({"ok": out["ok"], "actual_kill": kill["actual_process_killed"],
                      "grace_expired": kill["grace_expired"],
                      "kill_gate": kill["gate_fail_closed"],
                      "kill_runtime": kill["runtime_rollback_fail_safe"],
                      "overdue_rearm": overdue["rearm_performed"],
                      "overdue_replay": overdue["replay_tick_performed"]}, ensure_ascii=False))
    return 0 if out["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
