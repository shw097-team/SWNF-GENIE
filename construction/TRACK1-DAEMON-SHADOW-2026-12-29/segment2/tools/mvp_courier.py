from __future__ import annotations

import argparse
import json
import re
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
TOOLS = Path(__file__).resolve().parent
for p in (SRC, TOOLS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from courier2.dispatch import DispatchBroker, compute_idempotency_key  # noqa: E402
from courier2.journal import Journal  # noqa: E402
from courier2.l1 import build_dispatch_request  # noqa: E402
from courier2.mvp import (  # noqa: E402
    MvpModeController,
    board_projection,
    compute_and_record_ux_metrics,
    load_mvp_config,
    latest_owner_approval,
    mvp_journal_summary,
    reconcile_mvp,
    record_board_card_created,
    record_board_update,
    record_dispatch_requested,
    record_owner_approval,
    record_reply_received,
    record_schedule_update,
    record_seat_started,
)
from courier2.util import (  # noqa: E402
    atomic_write_json,
    file_sha256,
    parse_utc,
    read_json,
    sha256_prefixed,
    utc_now,
)
from run_mvp_full_chain import (  # noqa: E402
    _extract_orca_fields,
    _now,
    _oracle_contains,
    _probe_worker,
    _run_orca,
)

TICKET = "TRACK1-DAEMON-S2-2026-12-29"
COORDINATOR_FILE = ROOT / "mvp" / "coordinator-terminal.json"
SAFE_WORK_ORDER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._@-]{0,159}$")
SAFE_BOARD_CARD_RE = re.compile(r"^CARD-[A-Za-z0-9._:-]{1,80}$")
SAFE_SPEC_KIND_RE = re.compile(r"^[A-Za-z0-9._:-]{1,80}$")


def _validate_order_scope(order: dict[str, Any]) -> dict[str, Any]:
    """Return validated (cfg, category_cfg) or exit before any write."""
    cfg = load_mvp_config(ROOT)
    wo = order.get("work_order_id")
    if not isinstance(wo, str) or not SAFE_WORK_ORDER_RE.fullmatch(wo) or ".." in wo:
        raise SystemExit("WORK_ORDER_ID_INVALID")
    card = order.get("board_card_id")
    if not isinstance(card, str) or not SAFE_BOARD_CARD_RE.fullmatch(card):
        raise SystemExit("BOARD_CARD_ID_INVALID")
    category = order.get("category")
    categories = cfg.get("allowed_categories") or {}
    if not isinstance(category, str) or category not in categories:
        raise SystemExit("MVP_CATEGORY_NOT_ALLOWED")
    cat = categories[category]
    if order.get("partition") != cat.get("directory_partition"):
        raise SystemExit("MVP_PARTITION_NOT_ALLOWED")
    spec_kind = order.get("spec_kind")
    if not isinstance(spec_kind, str) or spec_kind not in (cat.get("spec_kinds") or []):
        raise SystemExit("MVP_SPEC_KIND_NOT_ALLOWED")
    target = order.get("target_seat")
    if target not in (cfg.get("allowed_target_seats") or []):
        raise SystemExit("MVP_TARGET_SEAT_NOT_ALLOWED")
    if order.get("mvp") is not True:
        raise SystemExit("MVP_FLAG_REQUIRED")
    paths = order.get("paths")
    if not isinstance(paths, list) or not paths:
        raise SystemExit("ORDER_PATHS_REQUIRED")
    part = str(order["partition"])
    for raw in paths:
        if not isinstance(raw, str) or ".." in raw.replace("\\", "/").split("/"):
            raise SystemExit("ORDER_PATH_INVALID")
        rel = raw.replace("\\", "/")
        if not (rel == part or rel.startswith(part + "/")):
            raise SystemExit("ORDER_PATH_OUTSIDE_MVP_PARTITION")
    return cfg


def _root_resolved() -> Path:
    return Path(ROOT).resolve()


def _is_within_resolved(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except Exception:  # noqa: BLE001
        return False


def _partition_rel_to_root(order: dict[str, Any]) -> str:
    """Map logical partition 'segment2/mvp/work' to ROOT-relative 'mvp/work'."""
    partition = str(order["partition"]).replace("\\", "/").strip("/")
    if partition.startswith("segment2/"):
        return partition[len("segment2/"):]
    return partition


def _journal(writer: bool = True) -> Journal:
    return Journal(
        ROOT / "state" / "journal.sqlite", ticket_id=TICKET,
        writer=writer, writer_lock_path=ROOT / "state" / "courier2.lock",
    )


def _ctl(journal: Journal) -> MvpModeController:
    return MvpModeController(ROOT, journal=journal, config=load_mvp_config(ROOT))


def _emit(obj: Any) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True))


def cmd_status(args: argparse.Namespace) -> int:
    j = _journal(writer=False)
    try:
        ctl = _ctl(j)
        gate = ctl.dispatch_gate()
        _emit({
            "ok": True,
            "mvp_mode_state": gate.get("state"),
            "mvp_real_dispatch_enabled": bool(gate.get("allowed")),
            "gate_code": gate.get("code"),
            "activation_gate_separate": True,
            "activation_gate_not_claimed_passed": True,
            "journal_summary": mvp_journal_summary(j),
        })
        return 0
    finally:
        j.close()


def cmd_enable(args: argparse.Namespace) -> int:
    j = _journal(writer=True)
    try:
        ctl = _ctl(j)
        state = ctl.enable(owner_directive_ref=args.owner_directive_ref, source=args.source)
        _emit({"ok": True, "state": state, "gate": ctl.dispatch_gate()})
        return 0
    finally:
        j.close()


def cmd_kill(args: argparse.Namespace) -> int:
    j = _journal(writer=True)
    try:
        ctl = _ctl(j)
        t0 = time.perf_counter()
        state = ctl.kill_switch(args.reason_code)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        _emit({
            "ok": True,
            "state": state,
            "gate": ctl.dispatch_gate(),
            "kill_switch_latency_ms": elapsed_ms,
            "note": "Kill switch is latched. Only an Owner-authorized mvp_courier enable call clears it.",
        })
        return 0
    finally:
        j.close()


def cmd_request(args: argparse.Namespace) -> int:
    order = read_json(args.work_order_file)
    if not isinstance(order, dict):
        raise SystemExit("work order file must be a JSON object")
    _validate_order_scope(order)
    for key in ("spec_hash",):
        if key not in order:
            raise SystemExit(f"work order missing field: {key}")
    order.setdefault("ticket_id", TICKET)
    order.setdefault("idempotency_key", compute_idempotency_key(order))
    spec_hash = str(order["spec_hash"])
    board_card_id = str(order["board_card_id"])
    work_order_id = str(order["work_order_id"])
    if not SAFE_WORK_ORDER_RE.fullmatch(work_order_id) or ".." in work_order_id:
        raise SystemExit("WORK_ORDER_ID_INVALID")
    l1_cfg = read_json(ROOT / "config" / "l1-interface.json")
    envelope = build_dispatch_request(
        {
            "request_type": "DISPATCH_REQUEST",
            "ticket_id": TICKET,
            "work_order_id": work_order_id,
            "category": order["category"],
            "target_seat": order["target_seat"],
            "partition": order["partition"],
            "spec_hash": spec_hash,
            "idempotency_key": order["idempotency_key"],
            "structured_fields": {
                "board_card_id": board_card_id,
                "mvp": True,
                "owner_approval_required": True,
                "owner_approval_id": order.get("owner_approval_id"),
                "deliverable_path": order["paths"][0],
            },
        },
        daemon_id="courier2-s2-daemon",
        config=l1_cfg,
    )
    envelopes_dir = (Path(ROOT) / "mvp" / "envelopes").resolve()
    envelope_path = envelopes_dir / f"{work_order_id}-ENVELOPE.json"
    if envelope_path.resolve().parent != envelopes_dir:
        raise SystemExit("ENVELOPE_PATH_ESCAPE_REJECTED")
    atomic_write_json(envelope_path, envelope)
    j = _journal(writer=True)
    try:
        existing_card = [
            r for r in j.events(event_type="MVP_BOARD_CARD_CREATED")
            if json.loads(r["payload_json"]).get("board_card_id") == board_card_id
        ]
        if not existing_card:
            record_board_card_created(
                j, board_card_id=board_card_id, work_order_id=work_order_id,
                category=str(order["category"]), spec_hash=spec_hash,
                title_digest=str(order.get("title_digest") or sha256_prefixed(work_order_id)),
                requested_by=str(order.get("requested_by") or "GENERAL_MANAGER"),
            )
        existing_req = [
            r for r in j.events(event_type="MVP_DISPATCH_REQUESTED")
            if json.loads(r["payload_json"]).get("board_card_id") == board_card_id
        ]
        if not existing_req:
            record_dispatch_requested(
                j, board_card_id=board_card_id, work_order_id=work_order_id,
                category=str(order["category"]), spec_hash=spec_hash,
                envelope_digest=str(envelope["envelope_digest"]),
                requested_by="MUSE_STRUCTURED_REQUEST",
            )
        _emit({
            "ok": True,
            "work_order_id": work_order_id,
            "board_card_id": board_card_id,
            "envelope_path": str(envelope_path),
            "envelope_digest": envelope["envelope_digest"],
            "next": "Owner must run: mvp_courier.py approve --work-order-file <path> ...",
        })
        return 0
    finally:
        j.close()


def cmd_approve(args: argparse.Namespace) -> int:
    path = Path(args.work_order_file)
    order = read_json(path)
    if not isinstance(order, dict):
        raise SystemExit("work order file must be a JSON object")
    _validate_order_scope(order)
    approved_at = args.owner_approved_at or _now()
    if parse_utc(approved_at) is None:
        raise SystemExit("owner_approved_at must be an ISO-8601 timestamp")
    j = _journal(writer=True)
    try:
        effective_source = args.source
        existing = [
            r for r in j.events(event_type="MVP_OWNER_APPROVAL")
            if json.loads(r["payload_json"]).get("owner_approval_id") == args.owner_approval_id
        ]
        if existing:
            row = existing[-1]
            payload = json.loads(row.get("payload_json") or "{}")
            expected = {
                "work_order_id": str(order["work_order_id"]),
                "spec_hash": str(order["spec_hash"]),
                "board_card_id": str(order["board_card_id"]),
                "owner_approved_at": approved_at,
                "owner_directive_ref": args.owner_directive_ref,
            }
            mismatched = [
                key for key, value in expected.items()
                if payload.get(key) != value
            ]
            if mismatched:
                _emit({
                    "ok": False,
                    "code": "OWNER_APPROVAL_ID_CONFLICT",
                    "mismatched_fields": mismatched,
                    "owner_approval_id": args.owner_approval_id,
                    "journal_bound_work_order": payload.get("work_order_id"),
                    "journal_bound_board_card": payload.get("board_card_id"),
                    "note": "An approval id already bound to a different work order/spec/card/time cannot be reused.",
                })
                return 2
            effective_source = str(row.get("source") or args.source)
        else:
            row = record_owner_approval(
                j, work_order_id=str(order["work_order_id"]),
                spec_hash=str(order["spec_hash"]),
                board_card_id=str(order["board_card_id"]),
                owner_approval_id=args.owner_approval_id,
                owner_approved_at=approved_at,
                owner_directive_ref=args.owner_directive_ref,
                source=args.source,
            )
        order.update({
            "owner_approved": True,
            "owner_approved_at": approved_at,
            "owner_approval_id": args.owner_approval_id,
            "owner_directive_ref": args.owner_directive_ref,
        })
        path.write_text(json.dumps(order, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
        approval_evidence = {
            "schema": "TRACK1-S2-MVP-OWNER-APPROVAL-EVIDENCE/1",
            "ticket_id": TICKET,
            "work_order_id": order["work_order_id"],
            "board_card_id": order["board_card_id"],
            "spec_hash": order["spec_hash"],
            "owner_approval_id": args.owner_approval_id,
            "owner_approved": True,
            "owner_approved_at": approved_at,
            "owner_directive_ref": args.owner_directive_ref,
            "approval_source": effective_source,
            "approval_scope": "SINGLE_DISPATCH",
            "claim_ceiling": "TEST_ENV_ONLY",
            "host_authenticity_verified": False,
        }
        apath = ROOT / "mvp" / "approvals" / f"{args.owner_approval_id}.json"
        atomic_write_json(apath, approval_evidence)
        _emit({
            "ok": True,
            "approval_event_id": row.get("event_id"),
            "approval_evidence_path": str(apath),
            "owner_approval_id": args.owner_approval_id,
            "owner_approved_at": approved_at,
            "next": "Courier may now dispatch this work order once (mvp_courier.py dispatch ...).",
        })
        return 0
    finally:
        j.close()


def _coordinator_handle() -> str:
    if not COORDINATOR_FILE.exists():
        raise SystemExit("mvp/coordinator-terminal.json missing; create an Orca terminal for the courier first")
    data = read_json(COORDINATOR_FILE)
    handle = data.get("handle") if isinstance(data, dict) else None
    if not isinstance(handle, str) or not handle.startswith("term_"):
        raise SystemExit("invalid coordinator terminal handle")
    return handle


def cmd_dispatch(args: argparse.Namespace) -> int:
    order = read_json(args.work_order_file)
    if not isinstance(order, dict):
        raise SystemExit("work order file must be a JSON object")
    _validate_order_scope(order)
    if args.agent != "codex":
        _emit({"ok": False, "code": "MVP_AGENT_OVERRIDE_REJECTED",
               "note": "MVP single seat only allows the codex agent"})
        return 2
    expected_workdir = (Path(ROOT) / _partition_rel_to_root(order)).resolve()
    if args.workdir:
        candidate = Path(args.workdir)
        if not candidate.is_absolute():
            wd_text = str(args.workdir).replace("\\", "/").strip("/")
            logical_partition = str(order["partition"]).replace("\\", "/").strip("/")
            if wd_text == logical_partition:
                candidate = expected_workdir
            else:
                candidate = Path(ROOT) / candidate
        if candidate.resolve() != expected_workdir:
            _emit({"ok": False, "code": "MVP_WORKDIR_OVERRIDE_REJECTED",
                   "expected": str(expected_workdir), "supplied": str(candidate)})
            return 2
    workdir = expected_workdir
    if not workdir.exists():
        _emit({"ok": False, "code": "MVP_WORKDIR_MISSING", "workdir": str(workdir)})
        return 2
    seat_spec_file = Path(args.seat_spec_file)
    if not seat_spec_file.is_absolute():
        seat_spec_file = Path(ROOT) / seat_spec_file
    seat_spec_file = seat_spec_file.resolve()
    seat_specs_root = (Path(ROOT) / "mvp" / "seat-specs").resolve()
    if not _is_within_resolved(seat_spec_file, seat_specs_root):
        _emit({"ok": False, "code": "MVP_SEAT_SPEC_PATH_REJECTED",
               "allowed_root": str(seat_specs_root)})
        return 2
    coord_handle = _coordinator_handle()
    if args.from_handle and args.from_handle != coord_handle:
        _emit({"ok": False, "code": "MVP_FROM_HANDLE_OVERRIDE_REJECTED",
               "note": "only the recorded courier coordinator terminal handle may be used"})
        return 2
    handle = coord_handle
    j = _journal(writer=True)
    try:
        ctl = _ctl(j)
        gate = ctl.dispatch_gate()
        if not gate.get("allowed"):
            _emit({"ok": False, "code": gate.get("code"), "reason": gate.get("reason")})
            return 2
        broker = DispatchBroker(j, mvp_controller=ctl)
        capture: dict[str, Any] = {}

        def dispatcher(o: dict[str, Any]) -> dict[str, Any]:
            args_list = [
                "orchestration", "worker-start", "--environment", "local",
                "--spec-file", str(seat_spec_file),
                "--task-title", args.task_title or str(order["work_order_id"]),
                "--agent", args.agent,
                "--worktree", f"path:{workdir}",
                "--from", handle, "--json",
            ]
            proc = _run_orca(args_list, timeout=300)
            parsed = None
            try:
                parsed = json.loads(proc.stdout)
            except Exception:  # noqa: BLE001
                parsed = None
            fields = _extract_orca_fields(parsed or {})
            capture.update({"proc": proc, "parsed": parsed, "fields": fields})
            receipt_path = ROOT / "mvp" / "evidence" / f"orca-worker-start-{order['work_order_id']}.json"
            atomic_write_json(receipt_path, {
                "schema": "TRACK1-S2-MVP-ORCA-WORKER-START-RAW/1",
                "captured_at_utc": _now(),
                "command": args_list,
                "exit_code": proc.returncode,
                "stdout_json": parsed,
                "stderr": proc.stderr,
                "raw_stdout": proc.stdout,
            })
            if proc.returncode == 0 and isinstance(parsed, dict) and parsed.get("ok") is True:
                return {
                    "status": "DISPATCHED",
                    "dispatch_id": fields.get("dispatch_id"),
                    "orca_task_id": fields.get("task_id"),
                    "orca_run_id": fields.get("run_id"),
                }
            if isinstance(parsed, dict) and parsed.get("ok") is False:
                err = parsed.get("error")
                code = err.get("code") if isinstance(err, dict) else ""
                if code in {"no_active_sender_terminal", "repo_not_found", "invalid_argument"}:
                    return {"status": "NOT_APPLIED", "not_applied": True, "reason": str(code)}
            return {"status": "UNKNOWN", "ambiguous": True,
                    "reason": f"ORCA_WORKER_START_AMBIGUOUS_EXIT_{proc.returncode}"}

        res = broker.submit(order, dispatcher, mvp_mode_allowed=True)
        fields = capture.get("fields") or {}
        if not res.ok or res.status != "DISPATCHED":
            _emit({"ok": False, "status": str(res.status), "code": res.code,
                   "reason": res.reason, "orca_fields": fields})
            return 2
        owner = latest_owner_approval(j, str(order["work_order_id"])) or {}
        owner_prov = {
            "owner_approved": True if owner else None,
            "owner_approved_at": owner.get("owner_approved_at"),
            "owner_approval_id": owner.get("owner_approval_id"),
        }
        record_board_update(
            j, board_card_id=str(order["board_card_id"]),
            work_order_id=str(order["work_order_id"]),
            card_status="IN_PROGRESS", reason_code="DISPATCH_DISPATCHED",
            dispatch_id=str(res.dispatch_id),
            **owner_prov,
        )
        record_seat_started(
            j, board_card_id=str(order["board_card_id"]),
            work_order_id=str(order["work_order_id"]),
            dispatch_id=str(res.dispatch_id), seat_id=str(order["target_seat"]),
            orca_task_id=str(fields.get("task_id") or ""),
            orca_dispatch_id=str(fields.get("dispatch_id") or res.dispatch_id),
            seat_workdir=str(workdir),
            **owner_prov,
        )
        ops = {
            "schema": "TRACK1-S2-MVP-OPS-STATE/1",
            "work_order_id": order["work_order_id"],
            "dispatch_id": str(res.dispatch_id),
            "orca_task_id": fields.get("task_id"),
            "orca_run_id": fields.get("run_id"),
            "dispatched_at_utc": _now(),
            "seat_workdir": str(workdir),
        }
        atomic_write_json(ROOT / "state" / f"mvp-ops-{order['work_order_id']}.json", ops)
        _emit({"ok": True, "dispatch_id": str(res.dispatch_id),
               "orca_task_id": fields.get("task_id"), "orca_run_id": fields.get("run_id"),
               "seat_type": res.seat_type, "mvp": res.mvp})
        return 0
    finally:
        j.close()


def cmd_complete(args: argparse.Namespace) -> int:
    order = read_json(args.work_order_file)
    if not isinstance(order, dict):
        raise SystemExit("work order file must be a JSON object")
    _validate_order_scope(order)
    ops_path = ROOT / "state" / f"mvp-ops-{order['work_order_id']}.json"
    ops = read_json(ops_path) if ops_path.exists() else {}
    dispatch_id = args.dispatch_id or ops.get("dispatch_id")
    task_id = args.task_id or ops.get("orca_task_id")
    run_id = args.run_id or ops.get("orca_run_id")
    if not dispatch_id:
        _emit({"ok": False, "code": "MVP_DISPATCH_ID_REQUIRED",
               "note": "complete requires recorded dispatch_id (ops state or --dispatch-id)"})
        return 2
    allowed_root = (Path(ROOT) / _partition_rel_to_root(order)).resolve()
    raw_deliverable = args.deliverable if args.deliverable else str(order["paths"][0])
    raw_text = str(raw_deliverable).replace("\\", "/")
    logical_partition = str(order["partition"]).replace("\\", "/").strip("/")
    if raw_text.startswith(logical_partition + "/"):
        raw_text = raw_text[len("segment2/"):] if logical_partition.startswith("segment2/") else raw_text
    deliverable = Path(raw_text)
    if not deliverable.is_absolute():
        deliverable = Path(ROOT) / deliverable
    deliverable = deliverable.resolve()
    if not _is_within_resolved(deliverable, allowed_root):
        _emit({"ok": False, "code": "DELIVERABLE_OUTSIDE_MVP_PARTITION",
               "allowed_root": str(allowed_root)})
        return 2
    try:
        rel_inside = deliverable.relative_to(allowed_root).as_posix()
    except Exception:  # noqa: BLE001
        _emit({"ok": False, "code": "DELIVERABLE_OUTSIDE_MVP_PARTITION"})
        return 2
    rel_deliverable = f"{logical_partition}/{rel_inside}"
    declared_paths = {str(x).replace("\\", "/") for x in order.get("paths", [])}
    if rel_deliverable not in declared_paths:
        _emit({"ok": False, "code": "DELIVERABLE_PATH_NOT_DECLARED",
               "declared_paths": sorted(declared_paths), "supplied": rel_deliverable})
        return 2
    if not deliverable.exists() or not deliverable.is_file() or deliverable.stat().st_size <= 0:
        _emit({"ok": False, "code": "DELIVERABLE_MISSING", "path": rel_deliverable})
        return 2
    deadline = time.time() + args.max_wait
    last_probe: dict[str, Any] = {}
    while time.time() < deadline:
        last_probe = _probe_worker(str(dispatch_id), str(task_id) if task_id else None,
                                   str(run_id) if run_id else None)
        if deliverable.exists() and deliverable.stat().st_size > 0:
            break
        time.sleep(args.poll_interval)
    exists = deliverable.exists() and deliverable.stat().st_size > 0
    digest = "sha256:" + file_sha256(deliverable) if exists else sha256_prefixed("missing")
    j = _journal(writer=True)
    try:
        now_utc = _now()
        owner = latest_owner_approval(j, str(order["work_order_id"])) or {}
        owner_prov = {
            "owner_approved": True if owner else None,
            "owner_approved_at": owner.get("owner_approved_at"),
            "owner_approval_id": owner.get("owner_approval_id"),
        }
        seat_rows = [
            r for r in j.events(event_type="MVP_SEAT_STARTED")
            if json.loads(r["payload_json"]).get("work_order_id") == order["work_order_id"]
        ]
        seat_started = seat_rows[-1]["ts_utc"] if seat_rows else ops.get("dispatched_at_utc") or now_utc
        reply_status = "COMPLETED" if exists else "NEEDS_FIX"
        reply_id = "mvpreply_" + uuid.uuid4().hex
        reply_row = record_reply_received(
            j, board_card_id=str(order["board_card_id"]),
            work_order_id=str(order["work_order_id"]),
            dispatch_id=str(dispatch_id), reply_envelope_id=reply_id,
            reply_status=reply_status, deliverable_paths=[rel_deliverable],
            deliverable_digest=digest,
            result_code="MVP_DELIVERABLE_WRITTEN" if exists else "MVP_DELIVERABLE_MISSING",
            seat_started_at_utc=seat_started, seat_completed_at_utc=now_utc,
            **owner_prov,
        )
        task_row = ((last_probe.get("task_list") or {}).get("task"))
        task_observed = bool(task_row)
        dispatch_observed = bool(last_probe.get("dispatch_show")
                                 and _oracle_contains(last_probe.get("dispatch_show"), str(dispatch_id)))
        if task_observed and dispatch_observed:
            dropped, recovered, source = False, False, "TASK_LIST_AND_DISPATCH_SHOW"
        elif dispatch_observed and not task_observed:
            dropped, recovered, source = True, True, "DISPATCH_SHOW_RECOVERY_TASK_LIST_MISSING"
        elif task_observed:
            dropped, recovered, source = False, False, "TASK_LIST_ONLY_DISPATCH_SHOW_MISSING"
        else:
            dropped, recovered, source = True, False, "NOT_OBSERVED"
        if dropped and not recovered:
            record_board_update(
                j, board_card_id=str(order["board_card_id"]),
                work_order_id=str(order["work_order_id"]),
                card_status="BLOCKED", reason_code="MVP_RECONCILE_UNRECOVERED_HOLD",
                dispatch_id=str(dispatch_id), **owner_prov,
            )
            _emit({
                "ok": False,
                "code": "MVP_RECONCILE_UNRECOVERED_HOLD",
                "reply_status": reply_status,
                "reply_event_id": reply_row.get("event_id"),
                "deliverable": {"path": rel_deliverable, "sha256": digest},
                "reconciliation": {
                    "task_observed": task_observed, "dispatch_observed": dispatch_observed,
                    "dropped": dropped, "recovered": recovered, "source": source,
                },
                "held": True,
                "schedule_action": None,
                "note": "Card stays held (no CLOSE_CARD, seat not freed) until read-only requery recovers the item.",
            })
            return 2
        reconcile_row = reconcile_mvp(
            j, board_card_id=str(order["board_card_id"]),
            work_order_id=str(order["work_order_id"]), dispatch_id=str(dispatch_id),
            task_list_observed=task_observed, dispatch_show_observed=dispatch_observed,
            dropped=dropped, recovered=recovered, requery_source=source,
            **owner_prov,
        )
        schedule_action = "CLOSE_CARD" if reply_status == "COMPLETED" else "NEEDS_FIX"
        schedule_rows = record_schedule_update(
            j, board_card_id=str(order["board_card_id"]),
            work_order_id=str(order["work_order_id"]), schedule_action=schedule_action,
            **owner_prov,
        )
        ux = compute_and_record_ux_metrics(
            j, board_card_id=str(order["board_card_id"]),
            work_order_id=str(order["work_order_id"]),
            **owner_prov,
        )
        _emit({
            "ok": True,
            "reply_status": reply_status,
            "reply_event_id": reply_row.get("event_id"),
            "deliverable": {"path": rel_deliverable, "exists": exists, "sha256": digest},
            "reconciliation": {"task_observed": task_observed, "dispatch_observed": dispatch_observed,
                               "dropped": dropped, "recovered": recovered, "source": source},
            "schedule_action": schedule_action,
            "ux_metrics": ux["metrics"],
        })
        return 0
    finally:
        j.close()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Card31 MVP mode courier/owner CLI")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status", help="show mvp_mode state, gate and board projection")
    s.set_defaults(func=cmd_status)
    s = sub.add_parser("enable", help="Owner-authorized mvp_mode enable (journal event)")
    s.add_argument("--owner-directive-ref", required=True)
    s.add_argument("--source", default="owner_directive")
    s.set_defaults(func=cmd_enable)
    s = sub.add_parser("kill", help="Owner kill switch: latched stop of new MVP dispatch")
    s.add_argument("--reason-code", default="OWNER_KILL_SWITCH")
    s.set_defaults(func=cmd_kill)
    s = sub.add_parser("request", help="Muse/總管 writes a structured dispatch request + board card")
    s.add_argument("--work-order-file", required=True)
    s.set_defaults(func=cmd_request)
    s = sub.add_parser("approve", help="Owner approves one specific MVP work order once")
    s.add_argument("--work-order-file", required=True)
    s.add_argument("--owner-approval-id", required=True)
    s.add_argument("--owner-approved-at", default=None)
    s.add_argument("--owner-directive-ref", required=True)
    s.add_argument("--source", default="owner")
    s.set_defaults(func=cmd_approve)
    s = sub.add_parser("dispatch", help="Courier dispatches one Owner-approved MVP work order to the single Codex seat")
    s.add_argument("--work-order-file", required=True)
    s.add_argument("--seat-spec-file", required=True)
    s.add_argument("--task-title", default=None)
    s.add_argument("--agent", default="codex")
    s.add_argument("--workdir", default=None)
    s.add_argument("--from-handle", default=None)
    s.set_defaults(func=cmd_dispatch)
    s = sub.add_parser("complete", help="Poll seat, record structured reply, reconcile, update board and UX metrics")
    s.add_argument("--work-order-file", required=True)
    s.add_argument("--deliverable", default=None)
    s.add_argument("--dispatch-id", default=None)
    s.add_argument("--task-id", default=None)
    s.add_argument("--run-id", default=None)
    s.add_argument("--max-wait", type=int, default=300)
    s.add_argument("--poll-interval", type=float, default=5.0)
    s.set_defaults(func=cmd_complete)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
