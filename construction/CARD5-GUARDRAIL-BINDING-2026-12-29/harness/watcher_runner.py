from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "implementation"))

from card5enforce.executor import FullEnforceExecutor, REPORT_30D_AT, LAPSE_90D_AT  # noqa: E402
from card5enforce.util import (  # noqa: E402
    append_jsonl_locked,
    digest_obj,
    now_utc,
    parse_dt,
    read_json,
    sha256_file,
    write_json,
)

MON = ROOT / "monitoring"
HEARTBEATS = MON / "heartbeats"
STATE = ROOT / "state"
WATCHER_IDS = ("W-SOAK-C5-3H", "W-CARD18-PROPOSAL-DAILY", "W-EXPIRY-DAILY")


def _registry() -> dict[str, Any]:
    return read_json(MON / "WATCHER-REGISTRY.json", {}) or {}


def _watcher_cfg(wid: str) -> dict[str, Any]:
    for w in _registry().get("watchers", []):
        if w.get("watcher_id") == wid:
            return w
    if wid == "W-DEADMAN":
        return {
            "watcher_id": "W-DEADMAN",
            "max_heartbeat_age_seconds": 3600,
            "grace_seconds": 300,
            "scheduler_task_name": "SWNF-CARD5-W-DEADMAN",
        }
    raise KeyError(f"WATCHER_NOT_REGISTERED:{wid}")


def _latest(wid: str) -> dict[str, Any] | None:
    p = HEARTBEATS / f"{wid}.latest.json"
    return read_json(p, None) if p.exists() else None


def _freshness(wid: str, as_of: datetime) -> dict[str, Any]:
    cfg = _watcher_cfg(wid)
    hb = _latest(wid)
    if not hb:
        return {"watcher_id": wid, "fresh": False, "reason": "NO_HEARTBEAT",
                "age_seconds": None, "max_age_seconds": int(cfg.get("max_heartbeat_age_seconds", 108000)),
                "grace_seconds": int(cfg.get("grace_seconds", 0))}
    ts = parse_dt(hb.get("heartbeat_at_utc"))
    max_age = int(cfg.get("max_heartbeat_age_seconds", 108000))
    grace = int(cfg.get("grace_seconds", 0))
    age = (as_of - ts).total_seconds() if ts else None
    fresh = bool(age is not None and -5 <= age <= max_age + grace)
    return {
        "watcher_id": wid,
        "fresh": fresh,
        "reason": "FRESH" if fresh else "STALE_OR_MISSING",
        "age_seconds": age,
        "max_age_seconds": max_age,
        "grace_seconds": grace,
        "last_heartbeat_utc": hb.get("heartbeat_at_utc"),
        "trigger_source": hb.get("trigger_source"),
    }


def _scheduler_verify(wid: str, trigger_source: str, scheduler_task: str | None) -> tuple[bool, str]:
    cfg = _watcher_cfg(wid)
    expected = cfg.get("scheduler_task_name")
    if trigger_source == "scheduled":
        env_task = os.environ.get("SWNF_SCHEDULER_TASK")
        if not scheduler_task or scheduler_task != expected:
            return False, "SCHEDULER_TASK_MISMATCH"
        if env_task != expected:
            return False, "SCHEDULER_ENV_TASK_MISMATCH"
        return True, "OK"
    return True, "MANUAL"


def _notify(kind: str, detail: dict[str, Any], *, bell: bool = False) -> None:
    rec = {
        "schema": "CARD5_WATCHER_NOTIFICATION/1",
        "kind": kind,
        "report_only": True,
        "detail": detail,
        "timestamp_utc": now_utc(),
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    rec["notification_digest"] = digest_obj(rec)
    append_jsonl_locked(STATE / "notifications.jsonl", rec, lock_path=STATE / "notifications.jsonl.lock")
    if bell:
        append_jsonl_locked(STATE / "bell.jsonl", {
            "bell": "WATCHER_LAPSE_OR_DEADMAN_BELL",
            "kind": kind,
            "timestamp_utc": now_utc(),
            "detail": detail,
        }, lock_path=STATE / "bell.jsonl.lock")


def _work_context(as_of: datetime) -> dict[str, Any]:
    ex = FullEnforceExecutor(ROOT, state_dir=ROOT / "state", initial_state="CANARY")
    snap = ex.build_snapshot(as_of)
    return {
        "denominator_current": snap["denominator"].get("current_real_count"),
        "denominator_target": snap["denominator"].get("target"),
        "denominator_false_blocks": snap["denominator"].get("confirmed_false_blocks"),
        "subject_digest": snap["subject"].get("recomputed_digest"),
        "criterion_revision": snap["criterion_revision"],
        "criterion_digest": snap["criterion_digest"],
        "input_snapshot_hash": snap["input_snapshot_hash"],
        "soak_complete": snap["soak"].get("complete"),
        "soak_elapsed_hours": snap["soak"].get("elapsed_hours"),
        "card31_ok": snap["card31"].get("ok"),
        "card31_reason": snap["card31"].get("reason"),
        "segments": snap["segments"],
        "expiry": snap["expiry"],
        "mode": ex.sm.state.get("mode"),
        "full_enforce_enabled": bool(ex.sm.state.get("full_enforce_enabled")),
        "binding_counts": snap["binding"].get("counts"),
        "snapshot": snap,
    }


def _record_heartbeat(
    wid: str,
    status: str,
    checks: dict[str, Any],
    ctx: dict[str, Any],
    *,
    heartbeat_at: datetime,
    trigger_source: str,
    scheduler_task: str | None,
    started: float,
) -> dict[str, Any]:
    HEARTBEATS.mkdir(parents=True, exist_ok=True)
    ts = heartbeat_at.strftime("%Y-%m-%dT%H:%M:%SZ")
    hb = {
        "schema": "CARD5_WATCHER_HEARTBEAT/1",
        "kind": "CARD5_WATCHER_HEARTBEAT",
        "watcher_id": wid,
        "claim_ceiling": "TEST_ENV_ONLY",
        "heartbeat_at_utc": ts,
        "as_of_utc": ts,
        "pid": os.getpid(),
        "trigger_source": trigger_source,
        "scheduler_task": scheduler_task,
        "scheduler_kind": "WINDOWS_TASK_SCHEDULER",
        "work_performed": True,
        "status": status,
        "denominator_current": ctx["denominator_current"],
        "denominator_target": ctx["denominator_target"],
        "subject_digest": ctx["subject_digest"],
        "criterion_revision": ctx["criterion_revision"],
        "criterion_digest": ctx["criterion_digest"],
        "input_snapshot_hash": ctx["input_snapshot_hash"],
        "checks": checks,
        "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 2),
    }
    hb["heartbeat_id"] = "HB-" + digest_obj({
        "watcher": wid, "at": ts, "pid": hb["pid"], "trigger": trigger_source,
    })[7:23].upper()
    hb["heartbeat_digest"] = digest_obj(hb)
    append_jsonl_locked(
        HEARTBEATS / f"{wid}.jsonl", hb,
        lock_path=HEARTBEATS / f"{wid}.jsonl.lock",
    )
    write_json(HEARTBEATS / f"{wid}.latest.json", hb)
    return hb


def run_soak(as_of: datetime, trigger_source: str, scheduler_task: str | None) -> dict[str, Any]:
    started = time.perf_counter()
    ctx = _work_context(as_of)
    prior = _latest("W-SOAK-C5-3H")
    prior_age = None
    if prior:
        ts = parse_dt(prior.get("heartbeat_at_utc"))
        prior_age = (as_of - ts).total_seconds() if ts else None
    checks = {
        "this_run_checks": [
            "live_denominator_read",
            "subject_digest_compare",
            "criterion_digest_compare",
            "soak_elapsed_recompute",
            "card31_interlock_recompute",
            "segment_threshold_status",
        ],
        "denominator": f"{ctx['denominator_current']}/{ctx['denominator_target']}",
        "denominator_false_blocks": ctx["denominator_false_blocks"],
        "soak_complete": ctx["soak_complete"],
        "soak_elapsed_hours": ctx["soak_elapsed_hours"],
        "segment_status": [
            {"segment_key": s.get("segment_key"), "n": s.get("n"), "false_blocks": s.get("false_blocks"),
             "status": s.get("status")}
            for s in ctx["segments"]
        ],
        "card31_interlock_ok": ctx["card31_ok"],
        "card31_reason": ctx["card31_reason"],
        "prior_heartbeat_age_seconds": prior_age,
        "full_enforce_enabled": ctx["full_enforce_enabled"],
    }
    status = "OK" if ctx["card31_ok"] else "FAIL_CLOSED_CARD31_INTERLOCK"
    hb = _record_heartbeat("W-SOAK-C5-3H", status, checks, ctx,
                           heartbeat_at=as_of, trigger_source=trigger_source,
                           scheduler_task=scheduler_task, started=started)
    return {"watcher_id": "W-SOAK-C5-3H", "status": status,
            "heartbeat_id": hb["heartbeat_id"], "heartbeat_digest": hb["heartbeat_digest"]}


def run_card18(as_of: datetime, trigger_source: str, scheduler_task: str | None) -> dict[str, Any]:
    started = time.perf_counter()
    ctx = _work_context(as_of)
    card18_pack = ROOT.parent / "BOARD-STANDING-AUTH-2026-12-29" / "gates" / "CARD18-PROPOSAL-PACK-CURRENT.json"
    pack_sha = sha256_file(card18_pack) if card18_pack.exists() else None
    checks = {
        "this_run_checks": [
            "live_denominator_read",
            "subject_digest_compare",
            "criterion_digest_compare",
            "card31_interlock_recompute",
            "expiry_due_flags_recompute",
            "card18_pack_digest_readonly",
        ],
        "denominator": f"{ctx['denominator_current']}/{ctx['denominator_target']}",
        "card18_pack_exists": card18_pack.exists(),
        "card18_pack_sha256": pack_sha,
        "card31_interlock_ok": ctx["card31_ok"],
        "expiry": {
            "report_30d_due": ctx["expiry"].get("report_30d_due"),
            "lapsed": ctx["expiry"].get("lapsed"),
            "as_of_utc": ctx["expiry"].get("as_of_utc"),
        },
        "full_enforce_enabled": ctx["full_enforce_enabled"],
    }
    status = "OK" if ctx["card31_ok"] and not ctx["expiry"].get("lapsed") else "FAIL_CLOSED"
    hb = _record_heartbeat("W-CARD18-PROPOSAL-DAILY", status, checks, ctx,
                           heartbeat_at=as_of, trigger_source=trigger_source,
                           scheduler_task=scheduler_task, started=started)
    return {"watcher_id": "W-CARD18-PROPOSAL-DAILY", "status": status,
            "heartbeat_id": hb["heartbeat_id"], "heartbeat_digest": hb["heartbeat_digest"]}


def run_expiry(as_of: datetime, trigger_source: str, scheduler_task: str | None) -> dict[str, Any]:
    started = time.perf_counter()
    ctx = _work_context(as_of)
    peers = {wid: _freshness(wid, as_of) for wid in ("W-SOAK-C5-3H", "W-CARD18-PROPOSAL-DAILY", "W-DEADMAN")}
    peer_fail = [w for w, f in peers.items() if not f["fresh"]]
    due_flags = {
        "report_30d_at_utc": REPORT_30D_AT.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "lapse_90d_at_utc": LAPSE_90D_AT.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "report_30d_due": bool(as_of >= REPORT_30D_AT),
        "lapse_90d_due": bool(as_of >= LAPSE_90D_AT),
    }
    checks = {
        "this_run_checks": [
            "live_denominator_read",
            "subject_digest_compare",
            "criterion_digest_compare",
            "expiry_30d_90d_recompute",
            "peer_deadman_w_soak_and_w_card18",
        ],
        "denominator": f"{ctx['denominator_current']}/{ctx['denominator_target']}",
        "expiry_due_flags": due_flags,
        "peer_heartbeat_checks": peers,
        "peer_heartbeat_failures": peer_fail,
        "card31_interlock_ok": ctx["card31_ok"],
    }
    status = "OK" if not peer_fail else "FAIL_CLOSED_HEARTBEAT_GAP"
    if peer_fail:
        _notify("WATCHER_PEER_HEARTBEAT_GAP", {"peer_failures": peer_fail, "checks": peers}, bell=True)
        write_json(STATE / "deadman-peer-fail-closed.json", {
            "timestamp_utc": as_of.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "peer_failures": peer_fail,
            "peers": peers,
            "action": "ACTIVATION_BLOCKED_BELL_WRITTEN",
        })
    hb = _record_heartbeat("W-EXPIRY-DAILY", status, checks, ctx,
                           heartbeat_at=as_of, trigger_source=trigger_source,
                           scheduler_task=scheduler_task, started=started)
    return {"watcher_id": "W-EXPIRY-DAILY", "status": status,
            "heartbeat_id": hb["heartbeat_id"], "heartbeat_digest": hb["heartbeat_digest"],
            "peer_failures": peer_fail}


def run_deadman(as_of: datetime, trigger_source: str = "manual", scheduler_task: str | None = None) -> dict[str, Any]:
    checks = {wid: _freshness(wid, as_of) for wid in WATCHER_IDS}
    failures = [wid for wid, c in checks.items() if not c["fresh"]]
    ok = len(failures) == 0
    ctx = _work_context(as_of)
    if not ok:
        _notify("DEADMAN_WATCHER_HEARTBEAT_FAILURE", {"failures": failures, "checks": checks}, bell=True)
        write_json(STATE / "deadman-alert.json", {
            "schema": "CARD5_DEADMAN_ALERT/1",
            "timestamp_utc": as_of.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "failures": failures,
            "checks": checks,
            "fail_closed": True,
            "bell": True,
        })
        # If an isolated/runtime executor is FULL, force rollback to SHADOW.
        ex = FullEnforceExecutor(ROOT, state_dir=ROOT / "state", initial_state="CANARY")
        if ex.sm.state.get("mode") == "FULL":
            ex.apply_runtime_rollback(["C5-G09", "C5-G12", "W-DEADMAN"], as_of, {
                "deadman_failures": failures, "checks": checks,
            })
    rec = {
        "schema": "CARD5_DEADMAN_HEARTBEAT/1",
        "kind": "CARD5_WATCHER_HEARTBEAT",
        "watcher_id": "W-DEADMAN",
        "heartbeat_at_utc": as_of.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "as_of_utc": as_of.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "pid": os.getpid(),
        "trigger_source": trigger_source,
        "scheduler_task": scheduler_task,
        "scheduler_kind": "WINDOWS_TASK_SCHEDULER",
        "status": "OK" if ok else "FAIL_CLOSED_WATCHER_LAPSE",
        "work_performed": True,
        "denominator_current": ctx["denominator_current"],
        "denominator_target": ctx["denominator_target"],
        "subject_digest": ctx["subject_digest"],
        "criterion_revision": ctx["criterion_revision"],
        "criterion_digest": ctx["criterion_digest"],
        "input_snapshot_hash": ctx["input_snapshot_hash"],
        "checks": checks,
        "failures": failures,
        "bell": not ok,
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    rec["heartbeat_id"] = "HB-" + digest_obj({
        "watcher": "W-DEADMAN", "at": rec["heartbeat_at_utc"], "pid": rec["pid"],
    })[7:23].upper()
    rec["heartbeat_digest"] = digest_obj(rec)
    append_jsonl_locked(HEARTBEATS / "W-DEADMAN.jsonl", rec, lock_path=HEARTBEATS / "W-DEADMAN.jsonl.lock")
    write_json(HEARTBEATS / "W-DEADMAN.latest.json", rec)
    return {"watcher_id": "W-DEADMAN", "status": rec["status"], "failures": failures,
            "heartbeat_id": rec["heartbeat_id"], "heartbeat_digest": rec["heartbeat_digest"]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--watcher", choices=list(WATCHER_IDS) + ["W-DEADMAN", "ALL"], required=True)
    ap.add_argument("--trigger-source", choices=["manual", "scheduled"], default="manual")
    ap.add_argument("--scheduler-task", default=None)
    ap.add_argument("--as-of", default=None)
    args = ap.parse_args()
    as_of = parse_dt(args.as_of) if args.as_of else datetime.now(timezone.utc)
    if as_of is None:
        print(json.dumps({"ok": False, "error": "BAD_AS_OF"}))
        return 2
    # Operational scheduled watchers do not accept future clock injection.
    if args.trigger_source == "scheduled" and as_of > datetime.now(timezone.utc) + timedelta(seconds=2):
        print(json.dumps({"ok": False, "error": "SCHEDULED_FUTURE_AS_OF_REJECTED_NO_WRITE"}))
        return 2
    results = []
    targets = (list(WATCHER_IDS) if args.watcher == "ALL" else [args.watcher])
    for wid in targets:
        if wid == "W-DEADMAN":
            if args.trigger_source == "scheduled":
                expected_task = "SWNF-CARD5-W-DEADMAN"
                if args.scheduler_task != expected_task or os.environ.get("SWNF_SCHEDULER_TASK") != expected_task:
                    print(json.dumps({"ok": False, "error": "DEADMAN_SCHEDULER_TASK_MISMATCH", "watcher_id": wid}))
                    return 2
            results.append(run_deadman(as_of, args.trigger_source, args.scheduler_task))
            continue
        ok, why = _scheduler_verify(wid, args.trigger_source, args.scheduler_task)
        if not ok:
            print(json.dumps({"ok": False, "error": why, "watcher_id": wid}))
            return 2
        if wid == "W-SOAK-C5-3H":
            results.append(run_soak(as_of, args.trigger_source, args.scheduler_task))
        elif wid == "W-CARD18-PROPOSAL-DAILY":
            results.append(run_card18(as_of, args.trigger_source, args.scheduler_task))
        elif wid == "W-EXPIRY-DAILY":
            results.append(run_expiry(as_of, args.trigger_source, args.scheduler_task))
    print(json.dumps({"ok": True, "trigger_source": args.trigger_source,
                      "results": results}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
