from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))
sys.path.insert(0, str(ROOT / "harness"))

from card5enforce.util import digest_obj, now_utc, parse_dt, read_json, write_json  # noqa: E402
from watcher_runner import _freshness, _watcher_cfg, run_soak  # noqa: E402


def _ps_quote(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def rearm_task(wid: str) -> dict:
    cfg = _watcher_cfg(wid)
    task = cfg.get("scheduler_task_name")
    if wid == "W-SOAK-C5-3H":
        trigger_ps = (
            "$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) "
            "-RepetitionInterval (New-TimeSpan -Hours 3) -RepetitionDuration (New-TimeSpan -Days 3650)"
        )
    elif wid == "W-DEADMAN":
        trigger_ps = (
            "$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) "
            "-RepetitionInterval (New-TimeSpan -Hours 1) -RepetitionDuration (New-TimeSpan -Days 3650)"
        )
    else:
        at = "03:05" if wid == "W-CARD18-PROPOSAL-DAILY" else "03:35"
        trigger_ps = f"$trigger = New-ScheduledTaskTrigger -Daily -At {_ps_quote(at)}"
    ps = (
        "$ErrorActionPreference='Stop'\n"
        + trigger_ps + "\n"
        f"Set-ScheduledTask -TaskName {_ps_quote(task)} -Trigger $trigger | Out-Null\n"
        f"Export-ScheduledTask -TaskName {_ps_quote(task)} | Out-File -Encoding utf8 "
        f"{_ps_quote(str(ROOT / 'monitoring' / 'scheduler-evidence' / (task + '.rearmed.xml')))} \n"
        "Get-ScheduledTaskInfo -TaskName " + _ps_quote(task) + " | "
        "Select-Object LastRunTime,LastTaskResult,NextRunTime | ConvertTo-Json -Compress\n"
    )
    tmp = ROOT / "state" / "rearm-trigger.tmp.ps1"
    tmp.write_text(ps, encoding="utf-8")
    res = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(tmp)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
    )
    return {
        "task_name": task,
        "command": "Set-ScheduledTask -TaskName <task> -Trigger <rearmed trigger>",
        "returncode": res.returncode,
        "stdout": res.stdout.strip(),
        "stderr": res.stderr.strip(),
        "ok": res.returncode == 0,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--watcher", default="W-SOAK-C5-3H")
    ap.add_argument("--rearm", action="store_true")
    args = ap.parse_args()
    wid = args.watcher
    cfg = _watcher_cfg(wid)
    task = cfg.get("scheduler_task_name")
    hb = read_json(ROOT / "monitoring" / "heartbeats" / f"{wid}.latest.json", {}) or {}
    live_ts = parse_dt(hb.get("heartbeat_at_utc"))
    live_age = (datetime.now(timezone.utc) - live_ts).total_seconds() if live_ts else None
    # Real wall-clock drill expiry: a drill heartbeat is stamped now; a short
    # drill threshold (2s + 1s grace) is actually waited out. No future as-of.
    drill_max_age = 2
    drill_grace = 1
    drill_start = datetime.now(timezone.utc)
    time.sleep(drill_max_age + drill_grace + 0.25)
    drill_now = datetime.now(timezone.utc)
    drill_age = (drill_now - drill_start).total_seconds()
    overdue_detected = bool(drill_age > drill_max_age + drill_grace)
    freshness_before = {
        "fresh": not overdue_detected,
        "age_seconds": drill_age,
        "max_age_seconds": drill_max_age,
        "grace_seconds": drill_grace,
        "heartbeat_at_utc": drill_start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "evaluated_at_utc": drill_now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "drill_threshold": True,
        "future_as_of_used": False,
    }
    rca = {
        "schema": "CARD5_WATCHER_OVERDUE_RCA/1",
        "drill": True,
        "watcher_id": wid,
        "task_name": task,
        "detected_at_utc": drill_now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "freshness_before": freshness_before,
        "live_production_heartbeat_age_seconds_at_drill": live_age,
        "production_cadence_overdue": False,
        "overdue_detected": overdue_detected,
        "root_cause": "DRILL_HEARTBEAT_AGE_EXCEEDED_DRILL_GRACE_THRESHOLD",
        "repair_mechanism": "ACTUAL_REARM_SCHEDULED_TASK_TRIGGER_THEN_REPLAY_SINGLE_MISSED_TICK",
        "timestamp_utc": now_utc(),
    }
    rca["digest"] = digest_obj(rca)
    rca_path = ROOT / "state" / "overdue-rca.jsonl"
    rca_path.parent.mkdir(parents=True, exist_ok=True)
    with rca_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rca, ensure_ascii=False, sort_keys=True) + "\n")
    rearm = rearm_task(wid) if args.rearm else {"ok": False, "returncode": None,
                                                "stderr": "REARM_NOT_REQUESTED"}
    replay_now = datetime.now(timezone.utc)
    replay = run_soak(replay_now, "scheduled_replay_after_rca", task) if wid == "W-SOAK-C5-3H" else {
        "watcher_id": wid, "status": "UNSUPPORTED_REPLAY_WATCHER"
    }
    freshness_after = _freshness(wid, datetime.now(timezone.utc))
    hb_after = read_json(ROOT / "monitoring" / "heartbeats" / f"{wid}.latest.json", {}) or {}
    replay_ok = bool(
        hb_after.get("trigger_source") == "scheduled_replay_after_rca"
        and hb_after.get("work_performed") is True
        and hb_after.get("denominator_current") == 116
        and bool(hb_after.get("subject_digest"))
        and bool(hb_after.get("criterion_digest"))
    )
    ok = bool(overdue_detected and rearm.get("ok") and replay_ok and freshness_after["fresh"])
    out = {
        "schema": "CARD5_OVERDUE_RCA_REPAIR_DRILL/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "claim_ceiling": "TEST_ENV_ONLY",
        "watcher_id": wid,
        "task_name": task,
        "overdue_detected": overdue_detected,
        "actual_wall_clock_elapsed_seconds": drill_age,
        "drill_threshold_seconds": drill_max_age + drill_grace,
        "future_as_of_used": False,
        "production_cadence_note": "drill uses short real-time threshold; live 3h/4h production cadence was not overdue",
        "live_production_heartbeat_age_seconds_at_drill": live_age,
        "fresh_before_repair": freshness_before,
        "rca_written": rca_path.exists(),
        "rca_record": rca,
        "rearm_performed": bool(rearm.get("ok")),
        "rearm_command_exit": rearm.get("returncode"),
        "rearm_receipt": rearm,
        "replay_tick_performed": replay_ok,
        "replay_heartbeat_id": hb_after.get("heartbeat_id"),
        "replay_heartbeat_digest": hb_after.get("heartbeat_digest"),
        "replay_trigger_source": hb_after.get("trigger_source"),
        "fresh_after_repair": bool(freshness_after["fresh"]),
        "freshness_after": freshness_after,
        "continued_after_repair": bool(replay_ok and freshness_after["fresh"]),
        "ok": ok,
        "generated_at_utc": now_utc(),
    }
    out["digest"] = digest_obj(out)
    write_json(ROOT / "evidence" / "watcher" / "OVERDUE-RCA-REPAIR.json", out)
    print(json.dumps({k: out[k] for k in (
        "ok", "overdue_detected", "rca_written", "rearm_performed",
        "rearm_command_exit", "replay_tick_performed", "fresh_after_repair",
        "continued_after_repair",
    )}, ensure_ascii=False))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
