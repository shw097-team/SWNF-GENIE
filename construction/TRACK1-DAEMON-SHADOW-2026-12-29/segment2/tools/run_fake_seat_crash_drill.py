from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from courier2.dispatch import (  # noqa: E402
    DispatchBroker,
    DispatchWhitelist,
    compute_idempotency_key,
)
from courier2.journal import Journal  # noqa: E402
from courier2.util import atomic_write_json, canonical_json, read_json, sha256_prefixed  # noqa: E402


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def build_order() -> dict:
    spec = read_json(ROOT / "drills" / "fake-seat" / "SPEC.json")
    return {
        "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
        "work_order_id": spec["work_order_id"],
        "category": spec["category"],
        "seat_type": spec["seat_type"],
        "target_seat": spec["target_seat"],
        "partition": spec["partition"],
        "spec_kind": spec["spec_kind"],
        "spec_hash": sha256_prefixed(canonical_json(spec)),
        "spec": spec,
        "paths": ["drills/fake-seat/ack.json"],
    }


def child_work(db_path: Path, marker_path: Path) -> int:
    journal = Journal(db_path, writer=True, writer_lock_path=db_path.with_suffix(".lock"))
    broker = DispatchBroker(journal, root=ROOT)
    order = build_order()
    marker_written = {"done": False}

    def dispatcher(_order):
        marker_path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(marker_path, {
            "entered_dispatcher_at_utc": utc_now(),
            "pid": os.getpid(),
            "work_order_id": _order["work_order_id"],
        })
        marker_written["done"] = True
        time.sleep(120)
        return {"status": "DISPATCHED", "dispatch_id": "should_never_return"}

    broker.submit(order, dispatcher, activation_allowed=False)
    return 0


def parent_drill() -> int:
    tmp = ROOT / "tmp" / "fake-seat-crash"
    tmp.mkdir(parents=True, exist_ok=True)
    db_path = tmp / "fake-seat-crash.sqlite"
    if db_path.exists():
        db_path.unlink()
    marker = tmp / "dispatcher-entered.json"
    if marker.exists():
        marker.unlink()
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    proc = subprocess.Popen(
        [sys.executable, "-B", str(Path(__file__).resolve()), "--child-work",
         str(db_path), str(marker)],
        cwd=str(ROOT), env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + 20
    while time.time() < deadline and not marker.exists():
        time.sleep(0.1)
    entered = marker.exists()
    killed_at = None
    if entered and proc.poll() is None:
        proc.kill()
        proc.wait(timeout=10)
        killed_at = utc_now()
    order = build_order()
    key = compute_idempotency_key(order)

    journal = Journal(db_path, writer=True, writer_lock_path=db_path.with_suffix(".lock"))
    try:
        pre_mark_replay = journal.replay()
        marked = journal.mark_interrupted_indeterminate(
            reason="CONTROLLED_FAKE_SEAT_DISPATCH_MID_KILL"
        )
        broker = DispatchBroker(journal, root=ROOT)
        queue = broker.list_indeterminate_queue()
        called = {"count": 0}

        def forbidden_redispatch(_order):
            called["count"] += 1
            return {"status": "DISPATCHED", "dispatch_id": "forbidden"}

        after_restart = broker.submit(order, forbidden_redispatch, activation_allowed=False)
        post_replay = journal.replay()
        key_events = journal.events(idempotency_key=key)
    finally:
        journal.close()

    checks = {
        "dispatcher_entered_before_kill": entered,
        "child_killed_mid_dispatch": bool(killed_at and proc.returncode not in (0, None)),
        "pre_restart_pending_inflight": bool(pre_mark_replay.get("inflight")),
    }
    checks["marked_indeterminate_once"] = len(marked) == 1
    checks["indeterminate_queue_nonempty"] = len(queue) >= 1
    checks["queue_auto_reexecuted_false"] = all(
        q.get("auto_reexecuted") is False for q in queue
    )
    checks["queue_requires_l1_review"] = all(
        q.get("requires_l1_review") is True for q in queue
    )
    checks["resubmit_rejected_already_consumed"] = (
        after_restart.get("status") == "REJECTED_ALREADY_CONSUMED"
        and after_restart.get("dispatcher_called") is False
    )
    checks["dispatcher_not_called_on_restart"] = called["count"] == 0
    checks["journal_chain_ok"] = post_replay.get("chain_ok") is True
    wl = DispatchWhitelist.load(ROOT)
    validated = wl.validate_order(order, activation_allowed=False)
    checks["seat_type_fake"] = validated.seat_type == "FAKE"
    checks["evidence_label_is_logic_only"] = (
        validated.evidence_label
        == "DAEMON_LOGIC_VALIDATION_ONLY_NOT_REAL_DISPATCH_EVIDENCE"
    )
    checks["no_auto_reexecution_events"] = all(
        (ev.get("payload_json") or "").find('"auto_reexecuted":true') < 0
        for ev in key_events
    )
    ok = all(checks.values())
    result = {
        "schema": "TRACK1-S2-FAKE-SEAT-CRASH-DRILL/1",
        "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
        "generated_at_utc": utc_now(),
        "ok": ok,
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "evidence_kind": "DAEMON_LOGIC_VALIDATION_ONLY_NOT_REAL_DISPATCH_EVIDENCE",
        "seat_type": "FAKE",
        "real_dispatch_evidence": False,
        "note": "This is a fake-seat daemon logic crash drill. It is NOT real-seat dispatch evidence.",
        "idempotency_key": key,
        "dispatcher_entered_before_kill": entered,
        "killed_at_utc": killed_at,
        "child_exit_code": proc.returncode,
        "pre_restart_replay": {
            "inflight": pre_mark_replay.get("inflight"),
            "chain_ok": pre_mark_replay.get("chain_ok"),
            "seq_count": pre_mark_replay.get("seq_count"),
        },
        "marked_indeterminate_count": len(marked),
        "l1_indeterminate_queue": queue,
        "resubmit_result": dict(after_restart),
        "restart_dispatcher_call_count": called["count"],
        "post_restart_replay": {
            "chain_ok": post_replay.get("chain_ok"),
            "inflight": post_replay.get("inflight"),
            "indeterminate": post_replay.get("indeterminate"),
            "seq_count": post_replay.get("seq_count"),
        },
        "checks": checks,
    }
    out = ROOT / "evidence" / "09-FAKE-SEAT-CRASH-ZERO-REDISPATCH.json"
    atomic_write_json(out, result)
    print(json.dumps({"ok": ok, "checks": checks, "path": str(out)}, ensure_ascii=False, sort_keys=True))
    return 0 if ok else 2


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--child-work", nargs=2, metavar=("DB", "MARKER"))
    args = ap.parse_args()
    if args.child_work:
        return child_work(Path(args.child_work[0]), Path(args.child_work[1]))
    return parent_drill()


if __name__ == "__main__":
    raise SystemExit(main())
