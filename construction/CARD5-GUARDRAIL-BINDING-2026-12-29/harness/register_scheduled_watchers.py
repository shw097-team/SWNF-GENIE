from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))

from card5enforce.util import digest_obj, now_utc, parse_dt, read_json, read_jsonl, sha256_file, write_json, write_text  # noqa: E402

MON = ROOT / "monitoring"
WRAPPERS = MON / "scheduled-wrappers"
STATE = ROOT / "state"
SCHEDULER_EVIDENCE = MON / "scheduler-evidence"
PY = sys.executable

TASKS = [
    {
        "watcher_id": "W-SOAK-C5-3H",
        "task_name": "SWNF-CARD5-W-SOAK-C5-3H",
        "wrapper": WRAPPERS / "run-W-SOAK-C5-3H.ps1",
        "start_offset_seconds": 20,
        "proof_minutes": 6,
        "standing_kind": "repeat_hours",
        "standing_hours": 3,
    },
    {
        "watcher_id": "W-CARD18-PROPOSAL-DAILY",
        "task_name": "SWNF-CARD5-W-CARD18-PROPOSAL-DAILY",
        "wrapper": WRAPPERS / "run-W-CARD18-PROPOSAL-DAILY.ps1",
        "start_offset_seconds": 25,
        "proof_minutes": 6,
        "standing_kind": "daily",
        "standing_at": "03:05",
    },
    {
        "watcher_id": "W-EXPIRY-DAILY",
        "task_name": "SWNF-CARD5-W-EXPIRY-DAILY",
        "wrapper": WRAPPERS / "run-W-EXPIRY-DAILY.ps1",
        "start_offset_seconds": 55,
        "proof_minutes": 6,
        "standing_kind": "daily",
        "standing_at": "03:35",
    },
    {
        "watcher_id": "W-DEADMAN",
        "task_name": "SWNF-CARD5-W-DEADMAN",
        "wrapper": WRAPPERS / "run-W-DEADMAN.ps1",
        "start_offset_seconds": 75,
        "proof_minutes": 6,
        "standing_kind": "repeat_hours",
        "standing_hours": 1,
    },
]


def _ps_quote(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def _write_wrappers() -> None:
    WRAPPERS.mkdir(parents=True, exist_ok=True)
    (STATE / "scheduler-runs").mkdir(parents=True, exist_ok=True)
    for t in TASKS:
        log = STATE / "scheduler-runs" / f"{t['task_name']}.log"
        extra = ""
        if t["watcher_id"] == "W-DEADMAN":
            args = f'--watcher W-DEADMAN --trigger-source scheduled --scheduler-task {t["task_name"]}'
        else:
            args = f'--watcher {t["watcher_id"]} --trigger-source scheduled --scheduler-task {t["task_name"]}'
        content = (
            f"$env:SWNF_SCHEDULER_TASK='{t['task_name']}'\n"
            f"& '{PY}' -B '{ROOT / 'harness' / 'watcher_runner.py'}' {args} *>> '{log}'\n"
            "exit $LASTEXITCODE\n"
        )
        t["wrapper"].write_text(content, encoding="utf-8", newline="")


def _run_ps(script_text: str) -> subprocess.CompletedProcess:
    tmp = STATE / "register-scheduled-task.tmp.ps1"
    tmp.write_text(script_text, encoding="utf-8")
    env = os.environ.copy()
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(tmp)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        env=env, timeout=180,
    )


def register_proof() -> int:
    _write_wrappers()
    SCHEDULER_EVIDENCE.mkdir(parents=True, exist_ok=True)
    lines = ["$ErrorActionPreference='Stop'"]
    for t in TASKS:
        lines += [
            "$action = New-ScheduledTaskAction -Execute 'powershell.exe' "
            f"-Argument {_ps_quote('-NoProfile -ExecutionPolicy Bypass -File \"' + str(t['wrapper']) + '\"')} "
            f"-WorkingDirectory {_ps_quote(str(ROOT))}",
            "$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddSeconds(" + str(t["start_offset_seconds"]) + ") "
            f"-RepetitionInterval (New-TimeSpan -Minutes 1) -RepetitionDuration (New-TimeSpan -Minutes {t['proof_minutes']})",
            "$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable "
            "-MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 2)",
            f"Register-ScheduledTask -TaskName {_ps_quote(t['task_name'])} -Action $action -Trigger $trigger "
            f"-Settings $settings -Description {_ps_quote('Card30 Card5 watcher proof schedule ' + t['watcher_id'])} -Force | Out-Null",
            f"Export-ScheduledTask -TaskName {_ps_quote(t['task_name'])} | Out-File -Encoding utf8 "
            f"{_ps_quote(str(SCHEDULER_EVIDENCE / (t['task_name'] + '.proof.xml')))}",
        ]
    lines.append("Write-Output 'REGISTERED'")
    ps = "\n".join(lines) + "\n"
    (STATE / "register-proof.ps1").write_text(ps, encoding="utf-8")
    res = _run_ps(ps)
    ok = res.returncode == 0 and "REGISTERED" in res.stdout
    rec = {
        "schema": "CARD5_SCHEDULER_REGISTRATION_PROOF/1",
        "phase": "proof_registration",
        "timestamp_utc": now_utc(),
        "ok": ok,
        "returncode": res.returncode,
        "stdout": res.stdout,
        "stderr": res.stderr,
        "tasks": [{"task_name": t["task_name"], "watcher_id": t["watcher_id"],
                   "wrapper": str(t["wrapper"]),
                   "xml_path": str(SCHEDULER_EVIDENCE / (t["task_name"] + ".proof.xml"))} for t in TASKS],
        "scheduler": "WINDOWS_TASK_SCHEDULER",
        "trigger_source_expected": "scheduled",
        "task_names_distinct": len({t["task_name"] for t in TASKS}) == len(TASKS),
    }
    write_json(MON / "SCHEDULER-REGISTRATION-PROOF.json", rec)
    print(json.dumps({k: rec[k] for k in ("ok", "returncode", "tasks", "task_names_distinct")}, ensure_ascii=False))
    return 0 if ok else 2


def _task_info_ps(task_names: list[str]) -> tuple[str, list[dict[str, Any]]]:
    lines = ["$ErrorActionPreference='Stop'", "$out=@()"]
    for name in task_names:
        lines += [
            f"$t = Get-ScheduledTask -TaskName {_ps_quote(name)}",
            f"$i = Get-ScheduledTaskInfo -TaskName {_ps_quote(name)}",
            "$out += [pscustomobject]@{task_name=$t.TaskName; state=[string]$t.State; "
            "last_run_time=if($i.LastRunTime){$i.LastRunTime.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')}else{$null}; "
            "last_task_result=$i.LastTaskResult; next_run_time=if($i.NextRunTime){$i.NextRunTime.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')}else{$null}; "
            "number_of_missed_runs=$i.NumberOfMissedRuns}",
        ]
    lines.append("$out | ConvertTo-Json -Depth 4")
    ps = "\n".join(lines) + "\n"
    res = _run_ps(ps)
    try:
        data = json.loads(res.stdout) if res.stdout.strip() else []
        if isinstance(data, dict):
            data = [data]
    except Exception:
        data = []
    return res.stderr, data


def capture_proof() -> int:
    task_names = [t["task_name"] for t in TASKS]
    err, infos = _task_info_ps(task_names)
    info_by_name = {x.get("task_name"): x for x in infos}
    per = {}
    all_ok = True
    boot_time = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for t in TASKS:
        wid = t["watcher_id"]
        hbs = read_jsonl(MON / "heartbeats" / f"{wid}.jsonl") if wid != "W-DEADMAN" else read_jsonl(MON / "heartbeats" / "W-DEADMAN.jsonl")
        sched = [h for h in hbs if h.get("trigger_source") == "scheduled" and h.get("scheduler_task") == t["task_name"]]
        sched_sorted = sorted(sched, key=lambda x: x.get("heartbeat_at_utc") or "")
        pids = {h.get("pid") for h in sched_sorted if h.get("pid") is not None}
        stamps = [h.get("heartbeat_at_utc") for h in sched_sorted]
        consecutive = len(sched_sorted) >= 2 and len(pids) >= 2 and len(set(stamps)) >= 2
        xml_path = SCHEDULER_EVIDENCE / (t["task_name"] + ".proof.xml")
        task_info = info_by_name.get(t["task_name"], {})
        persisted = bool(
            task_info.get("state") in {"Ready", "Running"}
            and task_info.get("next_run_time") is not None
            and xml_path.exists()
        )
        # Each tick runs in a separate new process; watcher-process restart is
        # demonstrated by distinct PIDs, and scheduler registration remains
        # present/ready with a next run time.
        restart_ok = bool(consecutive and persisted and len(pids) >= 2)
        item_ok = bool(consecutive and persisted and restart_ok)
        all_ok = all_ok and item_ok
        per[wid] = {
            "task_name": t["task_name"],
            "scheduler_registration_evidence": {
                "task_info": task_info,
                "task_xml_path": str(xml_path),
                "task_xml_exists": xml_path.exists(),
                "task_xml_sha256": sha256_file(xml_path) if xml_path.exists() else None,
                "scheduler": "WINDOWS_TASK_SCHEDULER",
            },
            "consecutive_scheduled_ticks": [
                {
                    "heartbeat_id": h.get("heartbeat_id"),
                    "heartbeat_at_utc": h.get("heartbeat_at_utc"),
                    "pid": h.get("pid"),
                    "trigger_source": h.get("trigger_source"),
                    "scheduler_task": h.get("scheduler_task"),
                    "status": h.get("status"),
                    "heartbeat_digest": h.get("heartbeat_digest"),
                    "denominator_current": h.get("denominator_current"),
                    "subject_digest": h.get("subject_digest"),
                    "criterion_digest": h.get("criterion_digest"),
                    "work_performed": h.get("work_performed"),
                } for h in sched_sorted
            ],
            "scheduled_tick_count": len(sched_sorted),
            "distinct_scheduled_pids": sorted(str(x) for x in pids if x is not None),
            "consecutive_scheduled_ticks_ok": consecutive,
            "restart_persistence": {
                "ok": restart_ok,
                "separate_process_pid_per_scheduled_tick": len(pids) >= 2,
                "scheduler_registration_persisted_after_ticks": persisted,
                "scope": "WATCHER_PROCESS_RESTART_PER_SCHEDULED_TICK + SCHEDULER_REGISTRATION_READBACK; OS_REBOOT_NOT_PERFORMED",
            },
            "ok": item_ok,
        }
    # Cross-watcher health: W-EXPIRY peer checks and deadman should be OK.
    peer_ok = True
    for wid in ("W-SOAK-C5-3H", "W-CARD18-PROPOSAL-DAILY", "W-EXPIRY-DAILY"):
        hb = read_json(MON / "heartbeats" / f"{wid}.latest.json", {}) or {}
        if hb.get("status") != "OK":
            peer_ok = False
    dead = read_json(MON / "heartbeats" / "W-DEADMAN.latest.json", {}) or {}
    deadman_ok = dead.get("status") == "OK" and dead.get("trigger_source") == "scheduled"
    ok = bool(all_ok and peer_ok and deadman_ok)
    out = {
        "schema": "CARD5_WATCHER_FIRST_TICK_THREE_PIECE/1",
        "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
        "claim_ceiling": "TEST_ENV_ONLY",
        "captured_at_utc": boot_time,
        "scheduler": "WINDOWS_TASK_SCHEDULER",
        "global_scheduler_stdout_stderr": err,
        "three_piece_definition": [
            "scheduler_registration_evidence",
            "consecutive trigger_source=scheduled ticks",
            "restart persistence",
        ],
        "watchers": per,
        "deadman_heartbeat": dead,
        "deadman_ok": deadman_ok,
        "peer_health_ok": peer_ok,
        "task_names_distinct": len({t['task_name'] for t in TASKS}) == len(TASKS),
        "shared_automation_single_point_disposition": (
            "Three watcher tasks + W-DEADMAN are distinct scheduled jobs; Card30 does not use BOARD shared f3bd077c."
        ),
        "os_reboot_not_performed_honest_limit": True,
        "ok": ok,
    }
    out["digest"] = digest_obj(out)
    write_json(ROOT / "evidence" / "watcher" / "FIRST-TICK-THREE-PIECE.json", out)
    # Update watcher registry bindings from real scheduler evidence.
    reg = read_json(MON / "WATCHER-REGISTRY.json", {}) or {}
    for w in reg.get("watchers", []):
        wid = w.get("watcher_id")
        if wid in per:
            p = per[wid]
            w["scheduler_binding"] = {
                "status": "BOUND_WINDOWS_SCHEDULED_TASK",
                "scheduler": "WINDOWS_TASK_SCHEDULER",
                "task_name": p["task_name"],
                "task_xml_sha256": p["scheduler_registration_evidence"]["task_xml_sha256"],
                "first_scheduled_heartbeat_observed": p["scheduled_tick_count"] >= 1,
                "consecutive_scheduled_tick_count": p["scheduled_tick_count"],
                "last_run_time": p["scheduler_registration_evidence"]["task_info"].get("last_run_time"),
                "last_task_result": p["scheduler_registration_evidence"]["task_info"].get("last_task_result"),
                "restart_persistence_ok": p["restart_persistence"]["ok"],
                "restart_scope": p["restart_persistence"]["scope"],
            }
    reg["updated_at_utc"] = now_utc()
    reg["digest"] = digest_obj({k: v for k, v in reg.items() if k != "digest"})
    write_json(MON / "WATCHER-REGISTRY.json", reg)
    write_json(MON / "SCHEDULER-REGISTRATION.json", {
        "schema": "CARD5_SCHEDULER_REGISTRATION/1",
        "scheduler": "WINDOWS_TASK_SCHEDULER",
        "captured_at_utc": boot_time,
        "tasks": infos,
        "task_names_distinct": len({t['task_name'] for t in TASKS}) == len(TASKS),
        "ok": ok,
    })
    print(json.dumps({"ok": ok, "scheduled_counts": {w: p["scheduled_tick_count"] for w, p in per.items()},
                      "deadman_ok": deadman_ok, "peer_health_ok": peer_ok}, ensure_ascii=False))
    return 0 if ok else 2


def switch_standing() -> int:
    lines = ["$ErrorActionPreference='Stop'"]
    for t in TASKS:
        if t["standing_kind"] == "repeat_hours":
            # Repetition duration capped to 3650 days; effectively standing.
            lines += [
                "$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) "
                f"-RepetitionInterval (New-TimeSpan -Hours {t['standing_hours']}) "
                "-RepetitionDuration (New-TimeSpan -Days 3650)"
            ]
        else:
            lines += [
                f"$trigger = New-ScheduledTaskTrigger -Daily -At {_ps_quote(t['standing_at'])}"
            ]
        lines += [
            f"Set-ScheduledTask -TaskName {_ps_quote(t['task_name'])} -Trigger $trigger | Out-Null",
            f"Export-ScheduledTask -TaskName {_ps_quote(t['task_name'])} | Out-File -Encoding utf8 "
            f"{_ps_quote(str(SCHEDULER_EVIDENCE / (t['task_name'] + '.standing.xml')))}",
        ]
    lines.append("Write-Output 'STANDING_SET'")
    ps = "\n".join(lines) + "\n"
    (STATE / "switch-standing.ps1").write_text(ps, encoding="utf-8")
    res = _run_ps(ps)
    ok = res.returncode == 0 and "STANDING_SET" in res.stdout
    rec = {
        "schema": "CARD5_SCHEDULER_STANDING_BINDING/1",
        "timestamp_utc": now_utc(),
        "ok": ok,
        "returncode": res.returncode,
        "stdout": res.stdout,
        "stderr": res.stderr,
        "task_triggers": [
            {k: t[k] for k in ("task_name", "watcher_id", "standing_kind") if k in t}
            | {"cadence": (f"every {t['standing_hours']} hours" if t["standing_kind"] == "repeat_hours" else f"daily at {t['standing_at']}")}
            for t in TASKS
        ],
        "standing_xml_dir": str(SCHEDULER_EVIDENCE),
    }
    write_json(MON / "SCHEDULER-STANDING-BINDING.json", rec)
    print(json.dumps({"ok": ok, "returncode": res.returncode, "task_triggers": rec["task_triggers"]}, ensure_ascii=False))
    return 0 if ok else 2


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["register-proof", "capture-proof", "switch-standing"], required=True)
    args = ap.parse_args()
    if args.phase == "register-proof":
        return register_proof()
    if args.phase == "capture-proof":
        return capture_proof()
    return switch_standing()


if __name__ == "__main__":
    raise SystemExit(main())
