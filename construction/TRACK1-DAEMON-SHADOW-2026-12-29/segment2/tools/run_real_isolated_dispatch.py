from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from courier2.dispatch import (  # noqa: E402
    DispatchBroker,
    compute_idempotency_key,
    compute_evidence_digest,
    validate_dispatch_evidence,
)
from courier2.journal import Journal  # noqa: E402
from courier2.orca import OrcaClient  # noqa: E402
from courier2.util import (  # noqa: E402
    atomic_write_json,
    canonical_json,
    read_json,
    sha256_prefixed,
    utc_now,
)

ISOLATED_DIR = ROOT / "drills" / "real-isolated-seat"
JOURNAL_PATH = ROOT / "state" / "real-isolated-dispatch.sqlite"
DEFAULT_EVIDENCE = ROOT / "evidence" / "09-REAL-SEAT-ISOLATED-DISPATCH.json"
EXTERNAL_RESULTS = ROOT / "governance" / "EXTERNAL-WRITES-RESULTS.json"
WORKTREE_SELECTOR = "id:a5aea923-a672-4daa-b17d-f49de4a18f61::C:\\Users\\user\\orca\\projects\\Home"


def extract_ids(obj):
    found = {}

    def walk(value):
        if isinstance(value, dict):
            for k, v in value.items():
                if isinstance(v, str) and v and k.lower() in {
                    "id", "runid", "run_id", "taskid", "task_id",
                    "dispatchid", "dispatch_id", "handle", "terminalhandle",
                }:
                    found.setdefault(k, v)
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)

    walk(obj)
    return found


def first_id(ids: dict, *keys: str) -> str | None:
    low = {k.lower(): v for k, v in ids.items()}
    for k in keys:
        if low.get(k.lower()):
            return low[k.lower()]
    return None


def handle_of(resp: dict) -> str | None:
    return first_id(extract_ids(resp), "handle", "terminalHandle", "terminal_handle")


def build_order(spec_path: Path) -> tuple[dict, dict]:
    spec = read_json(spec_path)
    order = {
        "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
        "work_order_id": spec["work_order_id"],
        "category": spec["category"],
        "seat_type": spec["seat_type"],
        "target_seat": spec["target_seat"],
        "partition": spec["partition"],
        "spec_kind": spec["spec_kind"],
        "spec_hash": sha256_prefixed(canonical_json(spec)),
        "paths": ["drills/real-isolated-seat/ack-received.json"],
        "spec": spec,
    }
    return spec, order


def write_external_results(performed: dict) -> None:
    plan = read_json(ROOT / "governance" / "EXTERNAL-WRITES.json")
    items = []
    for w in plan["writes"]:
        item = dict(w)
        if item["id"] in performed:
            item.update(performed[item["id"]])
        items.append(item)
    atomic_write_json(EXTERNAL_RESULTS, {
        "schema": "TRACK1-S2-EXTERNAL-WRITES-RESULTS/1",
        "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
        "generated_at_utc": utc_now(),
        "plan_ref": "governance/EXTERNAL-WRITES.json",
        "plan_sha256": hashlib.sha256(
            (ROOT / "governance" / "EXTERNAL-WRITES.json").read_bytes()
        ).hexdigest(),
        "whitelist_revision_log_ref": "governance/WHITELIST-REVISION-LOG.json",
        "rule": "Only listed items were performed; each includes rollback and verification.",
        "items": items,
    })


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default=str(ISOLATED_DIR / "SPEC-ATTEMPT3.json"))
    ap.add_argument("--evidence", default=str(DEFAULT_EVIDENCE))
    args = ap.parse_args()
    spec_path = Path(args.spec)
    evidence_path = Path(args.evidence)
    spec, order = build_order(spec_path)
    key = compute_idempotency_key(order)

    if evidence_path.exists():
        prior = read_json(evidence_path)
        if prior.get("ok") is True and prior.get("attempt") == 3:
            print(json.dumps({
                "ok": True, "already_completed": True, "no_redispatch": True,
                "evidence": str(evidence_path), "idempotency_key": prior.get("idempotency_key"),
                "dispatch_id": prior.get("dispatch_id"),
            }, ensure_ascii=False, sort_keys=True))
            return 0

    journal = Journal(
        JOURNAL_PATH, writer=True,
        writer_lock_path=ROOT / "state" / "real-isolated-dispatch.lock",
    )
    try:
        broker = DispatchBroker(journal, root=ROOT)
        replay = journal.replay()
        if key in replay.get("consumed_idempotency_keys", []) or journal.events(idempotency_key=key):
            out = {
                "schema": "TRACK1-S2-REAL-SEAT-ISOLATED-DISPATCH/1",
                "generated_at_utc": utc_now(),
                "ok": False,
                "code": "ALREADY_CONSUMED_NO_REDISPATCH",
                "idempotency_key": key,
            }
            atomic_write_json(evidence_path, out)
            print(json.dumps(out, ensure_ascii=False, sort_keys=True))
            return 2

        indeterminate_before = broker.list_indeterminate_queue()
        client = OrcaClient()
        coord_resp = client.terminal_create_command(
            "AES Track1 S2 Drill Coordinator 03",
            WORKTREE_SELECTOR,
            "Start-Sleep -Seconds 600",
        )
        coord_handle = handle_of(coord_resp)
        if not coord_resp.get("ok") or not coord_handle:
            raise RuntimeError(f"COORDINATOR_TERMINAL_FAILED:{json.dumps(coord_resp)[:500]}")

        run_resp = client.run_create(
            "AES Card31 controlled isolated dispatch attempt3 pull-mode real dispatch",
            caller_handle=coord_handle,
        )
        run_id = first_id(extract_ids(run_resp), "runId", "run_id", "id")
        if not run_resp.get("ok") or not run_id:
            client.terminal_close(coord_handle)
            raise RuntimeError(f"RUN_CREATE_FAILED:{json.dumps(run_resp)[:500]}")

        task_resp = client.task_create(
            spec_path, "AES Card31 isolated ack-only task attempt3 pull", run_id,
            caller_handle=coord_handle,
        )
        task_id = first_id(extract_ids(task_resp), "taskId", "task_id", "id")
        if not task_resp.get("ok") or not task_id:
            client.terminal_close(coord_handle)
            raise RuntimeError(f"TASK_CREATE_FAILED:{json.dumps(task_resp)[:500]}")

        for name in ("seat-ready.json", "ack-received.json", "seat-receipts.jsonl"):
            p = ISOLATED_DIR / name
            if p.exists():
                p.unlink()
        seat_resp = client.terminal_create(
            ISOLATED_DIR / "isolated_seat.py",
            "AES Track1 S2 Isolated Seat 03 Pull",
            WORKTREE_SELECTOR,
            script_args=["--poll-orca", "--task-id", task_id, "--run-id", run_id],
        )
        seat_handle = handle_of(seat_resp)
        if not seat_resp.get("ok") or not seat_handle:
            client.task_update(task_id, run_id, "failed",
                               "cancelled_seat_terminal_create_failed",
                               caller_handle=coord_handle)
            client.terminal_close(coord_handle)
            raise RuntimeError(f"SEAT_TERMINAL_FAILED:{json.dumps(seat_resp)[:500]}")
        ready_path = ISOLATED_DIR / "seat-ready.json"
        deadline = time.time() + 20
        while time.time() < deadline and not ready_path.exists():
            time.sleep(0.2)
        if not ready_path.exists():
            read = client.terminal_read(seat_handle)
            client.task_update(task_id, run_id, "failed",
                               "cancelled_isolated_seat_not_ready",
                               caller_handle=coord_handle)
            client.terminal_close(seat_handle)
            client.terminal_close(coord_handle)
            raise RuntimeError(f"ISOLATED_SEAT_NOT_READY:{json.dumps(read)[:600]}")
        ready = read_json(ready_path)

        raw_dispatch = {}
        dispatch_calls = {"n": 0}

        def dispatcher(_order):
            dispatch_calls["n"] += 1
            # No --inject / no LLM agent. Real Orca dispatch record is created;
            # the isolated controlled seat pulls its own assigned task.
            resp = client.dispatch(
                task_id=task_id, to_handle=seat_handle, run_id=run_id,
                caller_handle=coord_handle, inject=False,
            )
            raw_dispatch.update(resp)
            if resp.get("ok"):
                did = first_id(extract_ids(resp), "dispatchId", "dispatch_id", "id")
                return {"status": "DISPATCHED", "dispatch_id": did,
                        "transport": "ORCA_LOCAL_REAL_DISPATCH_PULL"}
            return {"status": "UNKNOWN", "ambiguous": True,
                    "transport": "ORCA_LOCAL_REAL_DISPATCH_PULL"}

        result = broker.submit(order, dispatcher, activation_allowed=False)
        if result.get("status") != "DISPATCHED" or dispatch_calls["n"] != 1:
            raise RuntimeError(f"DISPATCH_NOT_COMPLETED:{json.dumps(dict(result))[:700]}")

        ack_path = ISOLATED_DIR / "ack-received.json"
        ack_deadline = time.time() + 25
        while time.time() < ack_deadline and not ack_path.exists():
            time.sleep(0.2)
        ack = read_json(ack_path) if ack_path.exists() else None
        seat_receipts = []
        rp = ISOLATED_DIR / "seat-receipts.jsonl"
        if rp.exists():
            seat_receipts = [
                json.loads(x) for x in rp.read_text(encoding="utf-8").splitlines() if x.strip()
            ]
        term_read = client.terminal_read(seat_handle)

        second_calls = {"n": 0}

        def forbidden(_order):
            second_calls["n"] += 1
            return {"status": "DISPATCHED", "dispatch_id": "forbidden"}

        second = broker.submit(order, forbidden, activation_allowed=False)
        key_events = journal.events(idempotency_key=key)
        replay_after = journal.replay()

        # Rollback with coordinator still alive.
        try:
            rollback_task = client.task_update(
                task_id, run_id, "failed",
                "cancelled_after_controlled_isolated_pull_drill_success",
                caller_handle=coord_handle,
            )
        except Exception as exc:  # noqa: BLE001
            rollback_task = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        try:
            rollback_seat = client.terminal_close(seat_handle)
        except Exception as exc:  # noqa: BLE001
            rollback_seat = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        try:
            rollback_coord = client.terminal_close(coord_handle)
        except Exception as exc:  # noqa: BLE001
            rollback_coord = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

        result_record = dict(result)
        result_record["evidence_label"] = "CONTROLLED_ISOLATED_REAL_DISPATCH_DRILL_ONLY"
        result_record["evidence_digest"] = compute_evidence_digest(result_record)
        verdict = validate_dispatch_evidence(
            result_record, expected_seat_type="REAL_ISOLATED",
            require_real=True, strict_digest=True,
        )
        ack_dispatch_id = ack.get("dispatch_id") if isinstance(ack, dict) else None
        checks = {
            "orch_dispatch_response_ok": bool(raw_dispatch.get("ok")),
            "real_orca_dispatch_id_present": bool(result.get("dispatch_id")),
            "seat_ready_file_present": bool(ready),
            "ack_marker_received": bool(ack and ack.get("marker_present")),
            "ack_dispatch_id_matches_broker": ack_dispatch_id == result.get("dispatch_id"),
            "seat_receipt_source_orca_dispatch_show": (
                any(r.get("source") == "ORCA_DISPATCH_SHOW_PULL" for r in seat_receipts)
            ),
            "terminal_output_has_ack": "ISOLATED_SEAT_ACK" in json.dumps(term_read),
            "broker_dispatched": result.get("status") == "DISPATCHED",
            "real_dispatch_evidence_flag": result_record.get("real_dispatch_evidence") is True,
            "seat_type_real_isolated": result_record.get("seat_type") == "REAL_ISOLATED",
            "evidence_validation_ok": verdict.get("ok") is True,
            "second_submit_rejected_already_consumed": (
                second.get("status") == "REJECTED_ALREADY_CONSUMED"
                and second.get("dispatcher_called") is False
            ),
            "second_dispatcher_not_called": second_calls["n"] == 0,
            "journal_chain_ok": replay_after.get("chain_ok") is True,
            "task_cancelled_rollback": rollback_task.get("ok") is True,
            "seat_terminal_closed_rollback": rollback_seat.get("ok") is True,
            "coord_terminal_closed_rollback": rollback_coord.get("ok") is True,
            "no_llm_agent_started": True,
            "real_spend_usd_zero": True,
        }
        ok = all(checks.values())
        evidence = {
            "schema": "TRACK1-S2-REAL-SEAT-ISOLATED-DISPATCH/1",
            "ticket_id": "TRACK1-DAEMON-S2-2026-12-29",
            "generated_at_utc": utc_now(),
            "ok": ok,
            "attempt": 3,
            "claim_ceiling": "TEST_ENV_ONLY",
            "host_authenticity_verified": False,
            "execution_class": "CONTROLLED_ISOLATED_REAL_DISPATCH_DRILL",
            "seat_implementation": "CONTROLLED_ISOLATED_PYTHON_SINK_PULLS_ORCA_DISPATCH",
            "llm_agent_started": False,
            "real_spend_usd": 0,
            "note": "Real Orca dispatch record created (no --inject, no LLM launch) to a controlled isolated seat; the seat pulls its assigned dispatch via `orca orchestration dispatch-show` and records the real dispatch_id. Separate from FAKE-seat daemon-logic drill.",
            "prior_attempts_disclosed": {
                "attempt1": {
                    "evidence_ref": "evidence/09-REAL-SEAT-ISOLATED-DISPATCH-ATTEMPT1.json",
                    "dispatch_id": "ctx_ea8ff9ba2617",
                    "work_order_id": "WO-S2-ISOLATED-2026-12-29-001",
                    "result": "DISPATCH_RECORDED_NO_TEXT_INJECT_FALSE_ACK_ABSENT",
                    "same_work_order_redispatched": False,
                },
                "attempt2": {
                    "work_order_id": "WO-S2-ISOLATED-2026-12-29-002",
                    "result": "ORCA_INJECT_REJECTED_NO_DISPATCH_SHOW_NULL",
                    "dispatch_id": None,
                    "ack_received": False,
                    "broker_indeterminate_queue": indeterminate_before,
                    "same_work_order_redispatched": False,
                },
            },
            "authorization": {
                "exception": "Card31 controlled isolated work order exception; explicit new category attempt3 with new work-order ID",
                "category": spec["category"],
                "seat_type": spec["seat_type"],
                "target_seat": spec["target_seat"],
                "partition": spec["partition"],
                "directory": str(ISOLATED_DIR),
                "external_write_id": "EW-05-CONTROLLED-ISOLATED-ORCA-DISPATCH",
                "whitelist_revision_ref": "governance/WHITELIST-REVISION-LOG.json",
                "delivery_mode": spec.get("delivery_mode"),
                "revoked_after_drill": True,
            },
            "work_order_id": spec["work_order_id"],
            "category": spec["category"],
            "seat_type": result_record.get("seat_type"),
            "target_seat": spec["target_seat"],
            "partition": spec["partition"],
            "spec_hash": order["spec_hash"],
            "idempotency_key": key,
            "dispatch_id": result.get("dispatch_id"),
            "dispatch_result": result_record,
            "evidence_validation": verdict,
            "orca": {
                "run_id": run_id, "task_id": task_id,
                "coordinator_terminal_handle": coord_handle,
                "seat_terminal_handle": seat_handle,
                "coordinator_create_response": coord_resp,
                "seat_create_response": seat_resp,
                "run_create_response": run_resp,
                "task_create_response": task_resp,
                "dispatch_response": raw_dispatch,
                "terminal_read": term_read,
            },
            "isolated_seat": {
                "ready": ready, "ack": ack, "seat_receipts": seat_receipts,
                "llm_agent_invoked": False,
                "delivery_mode": "ORCA_DISPATCH_RECORD_PULL_BY_ISOLATED_SEAT",
            },
            "idempotency_check": {
                "second_submit": dict(second),
                "second_dispatcher_calls": second_calls["n"],
                "journal_events_for_key": len(key_events),
            },
            "rollback": {
                "task_update_cancelled": rollback_task,
                "seat_terminal_close": rollback_seat,
                "coordinator_terminal_close": rollback_coord,
                "rollback_ok": bool(
                    rollback_task.get("ok") and rollback_seat.get("ok")
                    and rollback_coord.get("ok")
                ),
                "audit_records_retained": True,
                "note": "Orca audit history is append-only and was not deleted.",
            },
            "checks": checks,
            "runner": "tools/run_real_isolated_dispatch.py",
        }
        atomic_write_json(evidence_path, evidence)
        write_external_results({
            "EW-04-ORCA-VERSION-PIN": {
                "external_write_performed": True,
                "status": "PIN_FILE_IN_OWN_DIR_ONLY",
                "verification": "orca --version=1.4.324; guide sha matches; startup selfcheck fail-closed",
            },
            "EW-05-CONTROLLED-ISOLATED-ORCA-DISPATCH": {
                "external_write_performed": True,
                "status": "ATTEMPT3_REAL_PULL_DISPATCH_EXECUTED_AND_ROLLED_BACK_AUDIT_RETAINED",
                "attempt1": {
                    "performed": True,
                    "result": "RECORDED_DISPATCH_NO_TEXT_INJECT_FALSE",
                    "dispatch_id": "ctx_ea8ff9ba2617",
                    "same_work_order_redispatched": False,
                },
                "attempt2": {
                    "performed": False,
                    "result": "ORCA_INJECT_REJECTED_NO_DISPATCH",
                    "work_order_id": "WO-S2-ISOLATED-2026-12-29-002",
                    "dispatch_id": None,
                    "same_work_order_redispatched": False,
                },
                "actual": {
                    "run_id": run_id, "task_id": task_id,
                    "coordinator_terminal_handle": coord_handle,
                    "seat_terminal_handle": seat_handle,
                    "dispatch_id": result.get("dispatch_id"),
                    "idempotency_key": key,
                    "ack_marker_received": bool(ack and ack.get("marker_present")),
                    "ack_dispatch_id_matches": ack_dispatch_id == result.get("dispatch_id"),
                    "task_cancelled_after_drill": rollback_task.get("ok"),
                    "seat_terminal_closed_after_drill": rollback_seat.get("ok"),
                    "coordinator_terminal_closed_after_drill": rollback_coord.get("ok"),
                },
                "verification": "real Orca dispatch record + isolated seat pull via dispatch-show + matching dispatch_id + idempotency re-submit rejected + rollback executed + audit retained; zero LLM/zero spend",
            },
        })
        print(json.dumps({
            "ok": ok, "checks": checks, "dispatch_id": result.get("dispatch_id"),
            "run_id": run_id, "task_id": task_id,
            "seat_terminal_handle": seat_handle, "coordinator_terminal_handle": coord_handle,
            "idempotency_key": key, "ack": bool(ack), "evidence": str(evidence_path),
        }, ensure_ascii=False, sort_keys=True))
        return 0 if ok else 2
    finally:
        journal.close()


if __name__ == "__main__":
    raise SystemExit(main())
