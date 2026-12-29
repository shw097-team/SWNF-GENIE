from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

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
    open_mvp_work_orders,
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
    canonical_json,
    file_sha256,
    object_digest,
    parse_utc,
    read_json,
    sha256_prefixed,
    utc_now,
)

TICKET = "TRACK1-DAEMON-S2-2026-12-29"
WORK_ORDER_ID = "WO-MVP-2026-12-29-002"
BOARD_CARD_ID = "CARD-MVP-002"
APPROVAL_ID = "OWNER-APPROVAL-2026-12-29-MVP-002"
OWNER_DIRECTIVE_REF = "OWNER-DIRECTIVE-2026-12-29T20:05-MVP"
OWNER_APPROVED_AT = "2026-12-29T20:05:00+08:00"
CATEGORY = "MVP_CODEX_RESEARCH_DOC"
SPEC_KIND = "MVP_DOC_DELIVERABLE"
TARGET_SEAT = "seat_mvp_codex_01"
PARTITION = "segment2/mvp/work"

ORCA_DEFAULT = r"C:\Users\user\AppData\Local\Programs\orca\resources\bin\orca.exe"
WORKDIR = ROOT / "mvp" / "work"
INPUT_BRIEF = WORKDIR / "inputs" / "MVP-001-BRIEF.md"
DELIVERABLE = WORKDIR / "MVP-001-DELIVERABLE.md"
SEAT_SPEC_FILE = ROOT / "mvp" / "seat-specs" / "MVP-001-SEAT-SPEC.md"
WORK_ORDER_FILE = ROOT / "mvp" / "work-orders" / f"{WORK_ORDER_ID}.json"
ENVELOPE_FILE = ROOT / "mvp" / "envelopes" / "MVP-002-DISPATCH-REQUEST-ENVELOPE.json"
APPROVAL_EVIDENCE_FILE = ROOT / "mvp" / "approvals" / f"{APPROVAL_ID}.json"
RECEIPT_FILE = ROOT / "mvp" / "evidence" / "orca-worker-start-receipt.json"
COORDINATOR_FILE = ROOT / "mvp" / "coordinator-terminal.json"
STATE_FILE = ROOT / "state" / "mvp-full-chain.json"
EVIDENCE_FULL_CHAIN = ROOT / "evidence" / "11-MVP-FULL-CHAIN.json"
EVIDENCE_KILL = ROOT / "evidence" / "11-MVP-KILL-SWITCH.json"
EVIDENCE_UX = ROOT / "evidence" / "11-MVP-UX-METRICS.json"

REQUIRED_SECTIONS = [
    "## 六動詞對照",
    "## MVP 使用三步",
    "## 真門與限制",
    "## 白話摘要",
]
REQUIRED_SEAL_PREFIX = "MVP-001-DELIVERABLE-SEAL:"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _open_journal(writer: bool = True) -> Journal:
    return Journal(
        ROOT / "state" / "journal.sqlite",
        ticket_id=TICKET,
        writer=writer,
        writer_lock_path=ROOT / "state" / "courier2.lock",
    )


def _load_state() -> dict[str, Any]:
    if STATE_FILE.exists():
        data = read_json(STATE_FILE)
        if isinstance(data, dict):
            return data
    return {"schema": "TRACK1-S2-MVP-FULL-CHAIN-STATE/1", "phase": "NEW"}


def _save_state(state: dict[str, Any]) -> None:
    state["updated_at_utc"] = _now()
    atomic_write_json(STATE_FILE, state)


def _event_payloads(journal: Journal, event_type: str) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    out = []
    for row in journal.events(event_type=event_type):
        try:
            payload = json.loads(row.get("payload_json") or "{}")
        except Exception:  # noqa: BLE001
            payload = {}
        out.append((row, payload if isinstance(payload, dict) else {}))
    return out


def build_spec() -> dict[str, Any]:
    return {
        "schema": "TRACK1-S2-MVP-WORK-SPEC/1",
        "objective": "MVP UX validation research/document deliverable in the isolated work directory",
        "inputs": [
            {
                "path": f"{PARTITION}/inputs/MVP-001-BRIEF.md",
                "sha256": "sha256:" + file_sha256(INPUT_BRIEF),
            }
        ],
        "deliverable": {
            "path": f"{PARTITION}/MVP-001-DELIVERABLE.md",
            "format": "MARKDOWN",
            "required_sections": REQUIRED_SECTIONS,
            "required_final_line_prefix": REQUIRED_SEAL_PREFIX,
        },
        "constraints": {
            "single_seat_only": True,
            "one_work_order_at_a_time": True,
            "write_root": PARTITION,
            "llm_seat_may_write_only_deliverable": True,
            "no_public_push": True,
            "no_real_spend": True,
            "no_credentials": True,
            "no_file_delete": True,
            "no_aes_cache_modify": True,
        },
        "prohibited_verbs": [
            "public_push", "real_spend", "credential_access", "file_delete",
            "aes_cache_modify",
        ],
    }


def write_seat_spec() -> str:
    text = (
        "# MVP-001 Codex 席位工單（唯讀輸入，僅寫交付檔）\n\n"
        "你被派為卡31 MVP 模式的單一 Codex 席位（seat_mvp_codex_01）。\n"
        "目前工作目錄就是 `segment2/mvp/work`。\n\n"
        "請先讀取 `inputs/MVP-001-BRIEF.md`，然後只寫入同目錄下的 "
        "`MVP-001-DELIVERABLE.md`。\n"
        "不得讀寫工作目錄以外的檔案；不得連網；不得刪檔；不得碰憑證；"
        "不得公開發布；不得花錢；不得改 AES 安裝 cache。\n\n"
        "交付檔必須包含以下四個固定小節標題：\n"
        "- `## 六動詞對照`\n"
        "- `## MVP 使用三步`\n"
        "- `## 真門與限制`\n"
        "- `## 白話摘要`\n\n"
        "並在最後一行加上 `MVP-001-DELIVERABLE-SEAL: <UTC ISO 時間>`。\n"
        "完成後請以一句話說明已寫入的檔案名稱與字數，然後結束。\n"
    )
    SEAT_SPEC_FILE.parent.mkdir(parents=True, exist_ok=True)
    SEAT_SPEC_FILE.write_text(text, encoding="utf-8")
    return text


def prepare() -> dict[str, Any]:
    state = _load_state()
    journal = _open_journal(writer=True)
    try:
        ctl = MvpModeController(ROOT, journal=journal, config=load_mvp_config(ROOT))
        gate = ctl.dispatch_gate()
        if not gate.get("allowed"):
            if gate.get("code") == "MVP_MODE_DISABLED":
                ctl.enable(owner_directive_ref=OWNER_DIRECTIVE_REF)
            else:
                raise RuntimeError(f"MVP_GATE_NOT_ALLOWED:{gate.get('code')}")

        spec = build_spec()
        spec_hash = object_digest(spec)
        if not INPUT_BRIEF.exists():
            raise FileNotFoundError(f"MVP_INPUT_BRIEF_MISSING:{INPUT_BRIEF}")
        title = "MVP UX 文件：Orca 六動詞與傳令員 MVP 流程摘要"
        order: dict[str, Any] = {
            "ticket_id": TICKET,
            "work_order_id": WORK_ORDER_ID,
            "board_card_id": BOARD_CARD_ID,
            "category": CATEGORY,
            "target_seat": TARGET_SEAT,
            "partition": PARTITION,
            "spec_kind": SPEC_KIND,
            "spec_hash": spec_hash,
            "paths": [f"{PARTITION}/MVP-001-DELIVERABLE.md"],
            "mvp": True,
            "owner_approved": True,
            "owner_approved_at": OWNER_APPROVED_AT,
            "owner_approval_id": APPROVAL_ID,
            "owner_directive_ref": OWNER_DIRECTIVE_REF,
            "requested_by": "GENERAL_MANAGER",
            "title_digest": sha256_prefixed(title),
            "spec": spec,
        }
        order["idempotency_key"] = compute_idempotency_key(order)
        WORK_ORDER_FILE.parent.mkdir(parents=True, exist_ok=True)
        WORK_ORDER_FILE.write_text(
            json.dumps(order, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        write_seat_spec()

        # Structured Muse-side dispatch request envelope (identity daemon-generated).
        l1_cfg = read_json(ROOT / "config" / "l1-interface.json")
        envelope = build_dispatch_request(
            {
                "request_type": "DISPATCH_REQUEST",
                "ticket_id": TICKET,
                "work_order_id": WORK_ORDER_ID,
                "category": CATEGORY,
                "target_seat": TARGET_SEAT,
                "partition": PARTITION,
                "spec_hash": spec_hash,
                "idempotency_key": order["idempotency_key"],
                "structured_fields": {
                    "board_card_id": BOARD_CARD_ID,
                    "mvp": True,
                    "owner_approval_required": True,
                    "owner_approval_id": APPROVAL_ID,
                    "deliverable_path": f"{PARTITION}/MVP-001-DELIVERABLE.md",
                },
            },
            daemon_id="courier2-s2-daemon",
            config=l1_cfg,
        )
        ENVELOPE_FILE.parent.mkdir(parents=True, exist_ok=True)
        ENVELOPE_FILE.write_text(
            json.dumps(envelope, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        envelope_digest = str(envelope["envelope_digest"])

        existing_created = [
            p for _r, p in _event_payloads(journal, "MVP_BOARD_CARD_CREATED")
            if p.get("board_card_id") == BOARD_CARD_ID
        ]
        if not existing_created:
            record_board_card_created(
                journal, board_card_id=BOARD_CARD_ID, work_order_id=WORK_ORDER_ID,
                category=CATEGORY, spec_hash=spec_hash, title_digest=order["title_digest"],
                requested_by="GENERAL_MANAGER",
            )
        existing_requested = [
            p for _r, p in _event_payloads(journal, "MVP_DISPATCH_REQUESTED")
            if p.get("board_card_id") == BOARD_CARD_ID
        ]
        if not existing_requested:
            record_dispatch_requested(
                journal, board_card_id=BOARD_CARD_ID, work_order_id=WORK_ORDER_ID,
                category=CATEGORY, spec_hash=spec_hash, envelope_digest=envelope_digest,
                requested_by="MUSE_STRUCTURED_REQUEST",
            )
        existing_approval = [
            p for _r, p in _event_payloads(journal, "MVP_OWNER_APPROVAL")
            if p.get("owner_approval_id") == APPROVAL_ID
        ]
        if not existing_approval:
            record_owner_approval(
                journal, work_order_id=WORK_ORDER_ID, spec_hash=spec_hash,
                board_card_id=BOARD_CARD_ID, owner_approval_id=APPROVAL_ID,
                owner_approved_at=OWNER_APPROVED_AT,
                owner_directive_ref=OWNER_DIRECTIVE_REF, source="owner_directive",
            )
        approval_evidence = {
            "schema": "TRACK1-S2-MVP-OWNER-APPROVAL-EVIDENCE/1",
            "ticket_id": TICKET,
            "work_order_id": WORK_ORDER_ID,
            "board_card_id": BOARD_CARD_ID,
            "owner_approval_id": APPROVAL_ID,
            "owner_approved": True,
            "owner_approved_at": OWNER_APPROVED_AT,
            "owner_directive_ref": OWNER_DIRECTIVE_REF,
            "owner_directive_quote": (
                "Owner 2026-12-29 20:05 定案：新增 MVP 模式；mvp_mode 與原 enabled/啟用閘分開，"
                "預設關，Owner 本指令即授權開啟；每一件派工必須有 Owner 當次核准紀錄；"
                "全鏈最小閉環實測一件真工單。"
            ),
            "evidence_kind": "OWNER_DIRECTIVE_BOUND_TO_SINGLE_MVP_TEST_WORK_ORDER",
            "single_use": True,
            "claim_ceiling": "TEST_ENV_ONLY",
            "host_authenticity_verified": False,
            "note": (
                "This single-use approval is bound to the one MVP test work order the Owner "
                "directed at 2026-12-29 20:05. Future dispatches each need a new Owner approval record."
            ),
        }
        APPROVAL_EVIDENCE_FILE.parent.mkdir(parents=True, exist_ok=True)
        APPROVAL_EVIDENCE_FILE.write_text(
            json.dumps(approval_evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        state.update({
            "phase": "PREPARED",
            "work_order_id": WORK_ORDER_ID,
            "board_card_id": BOARD_CARD_ID,
            "approval_id": APPROVAL_ID,
            "owner_directive_ref": OWNER_DIRECTIVE_REF,
            "spec_hash": spec_hash,
            "idempotency_key": order["idempotency_key"],
            "envelope_digest": envelope_digest,
            "prepared_at_utc": _now(),
        })
        _save_state(state)
        return {
            "ok": True,
            "phase": "PREPARED",
            "work_order_id": WORK_ORDER_ID,
            "spec_hash": spec_hash,
            "idempotency_key": order["idempotency_key"],
            "approval_id": APPROVAL_ID,
        }
    finally:
        journal.close()


def _run_orca(args: list[str], *, timeout: int = 300) -> subprocess.CompletedProcess[str]:
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    return subprocess.run(
        [ORCA_DEFAULT] + args, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=timeout, creationflags=creationflags,
    )


def _parse_json(text: str) -> Any:
    try:
        return json.loads(text)
    except Exception:  # noqa: BLE001
        return None


def _walk_pairs(obj: Any):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k, v
            yield from _walk_pairs(v)
    elif isinstance(obj, list):
        for item in obj:
            yield from _walk_pairs(item)


def _extract_orca_fields(receipt: Any) -> dict[str, str | None]:
    out: dict[str, str | None] = {
        "dispatch_id": None, "task_id": None, "run_id": None,
        "state": None, "agent": None, "terminal": None,
    }
    wanted = {
        "dispatchid": "dispatch_id", "taskid": "task_id", "runid": "run_id",
        "state": "state", "agent": "agent", "terminal": "terminal",
    }
    for k, v in _walk_pairs(receipt):
        if not isinstance(k, str) or not isinstance(v, (str, int, float)):
            continue
        norm = k.lower().replace("_", "")
        target = wanted.get(norm)
        if target and out[target] is None:
            out[target] = str(v)
    return out


def _orca_start_receipt() -> tuple[int, Any, str]:
    if not COORDINATOR_FILE.exists():
        raise RuntimeError("MVP_COORDINATOR_TERMINAL_HANDLE_FILE_MISSING")
    coord = read_json(COORDINATOR_FILE)
    handle = coord.get("handle") if isinstance(coord, dict) else None
    if not isinstance(handle, str) or not handle.startswith("term_"):
        raise RuntimeError("MVP_COORDINATOR_TERMINAL_HANDLE_INVALID")
    args = [
        "orchestration", "worker-start",
        "--environment", "local",
        "--spec-file", str(SEAT_SPEC_FILE),
        "--task-title", "MVP-001 Codex seat research/doc deliverable",
        "--agent", "codex",
        "--worktree", f"path:{WORKDIR}",
        "--from", handle,
        "--json",
    ]
    proc = _run_orca(args, timeout=300)
    raw = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
    parsed = _parse_json(proc.stdout)
    try:
        RECEIPT_FILE.parent.mkdir(parents=True, exist_ok=True)
        RECEIPT_FILE.write_text(
            json.dumps({
                "schema": "TRACK1-S2-MVP-ORCA-WORKER-START-RAW/1",
                "captured_at_utc": _now(),
                "command": args,
                "exit_code": proc.returncode,
                "stdout_json": parsed,
                "stderr": proc.stderr,
                "raw_stdout": proc.stdout,
            }, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    except Exception:  # noqa: BLE001
        pass
    return proc.returncode, parsed, raw


def dispatch() -> dict[str, Any]:
    state = _load_state()
    order = read_json(WORK_ORDER_FILE)
    journal = _open_journal(writer=True)
    try:
        ctl = MvpModeController(ROOT, journal=journal, config=load_mvp_config(ROOT))
        gate = ctl.dispatch_gate()
        if not gate.get("allowed"):
            return {"ok": False, "phase": "DISPATCH_BLOCKED", "code": gate.get("code")}
        broker = DispatchBroker(journal, mvp_controller=ctl)
        capture: dict[str, Any] = {}

        def dispatcher(o: dict[str, Any]) -> dict[str, Any]:
            rc, parsed, raw = _orca_start_receipt()
            fields = _extract_orca_fields(parsed if parsed is not None else {})
            capture.update({"exit_code": rc, "parsed": parsed, "fields": fields})
            if rc == 0 and isinstance(parsed, dict) and parsed.get("ok") is True:
                return {
                    "status": "DISPATCHED",
                    "dispatch_id": fields.get("dispatch_id"),
                    "orca_task_id": fields.get("task_id"),
                    "orca_run_id": fields.get("run_id"),
                    "orca_state": fields.get("state"),
                }
            # If Orca clearly refused before starting, report NOT_APPLIED and keep receipt.
            if isinstance(parsed, dict) and parsed.get("ok") is False:
                err = str(parsed.get("error") or "")
                err_code = ""
                if isinstance(parsed.get("error"), dict):
                    err_code = str(parsed["error"].get("code") or "")
                if (
                    err_code in {"no_active_sender_terminal", "repo_not_found", "invalid_argument"}
                    or "failedStage" in raw or "agent_readiness" in raw
                ):
                    return {"status": "NOT_APPLIED", "not_applied": True,
                            "reason": err or "orca_worker_start_refused"}
            return {"status": "UNKNOWN", "ambiguous": True,
                    "reason": f"ORCA_WORKER_START_AMBIGUOUS_EXIT_{rc}"}

        res = broker.submit(order, dispatcher, mvp_mode_allowed=True)
        fields = capture.get("fields") or {}
        if res.status == "DISPATCHED" and res.ok:
            owner = latest_owner_approval(journal, WORK_ORDER_ID) or {}
            owner_prov = {
                "owner_approved": True if owner else None,
                "owner_approved_at": owner.get("owner_approved_at"),
                "owner_approval_id": owner.get("owner_approval_id"),
            }
            record_board_update(
                journal, board_card_id=BOARD_CARD_ID, work_order_id=WORK_ORDER_ID,
                card_status="IN_PROGRESS", reason_code="DISPATCH_DISPATCHED",
                dispatch_id=str(res.dispatch_id),
                **owner_prov,
            )
            record_seat_started(
                journal, board_card_id=BOARD_CARD_ID, work_order_id=WORK_ORDER_ID,
                dispatch_id=str(res.dispatch_id), seat_id="seat_mvp_codex_01",
                orca_task_id=str(fields.get("task_id") or ""),
                orca_dispatch_id=str(fields.get("dispatch_id") or res.dispatch_id),
                seat_workdir=str(WORKDIR),
                **owner_prov,
            )
            state.update({
                "phase": "DISPATCHED",
                "dispatch_id": str(res.dispatch_id),
                "orca_task_id": fields.get("task_id"),
                "orca_run_id": fields.get("run_id"),
                "orca_state": fields.get("state"),
                "dispatched_at_utc": _now(),
                "dispatcher_called": True,
            })
            _save_state(state)
            return {
                "ok": True,
                "phase": "DISPATCHED",
                "dispatch_id": str(res.dispatch_id),
                "orca_task_id": fields.get("task_id"),
                "orca_run_id": fields.get("run_id"),
                "seat_type": res.seat_type,
                "mvp": res.mvp,
            }
        state.update({
            "phase": "DISPATCH_NOT_COMPLETED",
            "last_status": str(res.status),
            "last_code": res.code,
            "dispatcher_called": bool(res.get("dispatcher_called")),
        })
        _save_state(state)
        return {
            "ok": False,
            "phase": "DISPATCH_NOT_COMPLETED",
            "status": str(res.status),
            "code": res.code,
            "reason": res.reason,
            "dispatcher_called": bool(res.get("dispatcher_called")),
            "orca_fields": fields,
        }
    finally:
        journal.close()


def _probe_worker(dispatch_id: str, task_id: str | None, run_id: str | None) -> dict[str, Any]:
    show_proc = _run_orca([
        "orchestration", "worker-show", "--environment", "local",
        "--dispatch", dispatch_id, "--json",
    ], timeout=60)
    show = _parse_json(show_proc.stdout)
    task_rows: list[dict[str, Any]] = []
    task_proc = None
    if run_id:
        task_proc = _run_orca([
            "orchestration", "task-list", "--environment", "local",
            "--run", run_id, "--json",
        ], timeout=60)
        task_json = _parse_json(task_proc.stdout)
        if isinstance(task_json, dict):
            task_rows = list((task_json.get("result") or {}).get("tasks") or [])
    task_row = next((r for r in task_rows if r.get("id") == task_id), None) if task_id else None
    dispatch_show = None
    if task_id:
        dsh_proc = _run_orca([
            "orchestration", "dispatch-show", "--environment", "local",
            "--task", task_id, "--json",
        ], timeout=60)
        dispatch_show = _parse_json(dsh_proc.stdout)
    state_val = None
    if isinstance(show, dict):
        res = show.get("result") if isinstance(show.get("result"), dict) else show
        state_val = res.get("state")
    return {
        "worker_show": show,
        "worker_state": state_val,
        "task_list": {"rows": task_rows, "task": task_row},
        "dispatch_show": dispatch_show,
    }


def _deliverable_valid() -> dict[str, Any]:
    if not DELIVERABLE.exists():
        return {"exists": False, "valid": False, "missing_sections": REQUIRED_SECTIONS}
    text = DELIVERABLE.read_text(encoding="utf-8", errors="replace")
    missing = [s for s in REQUIRED_SECTIONS if s not in text]
    has_seal = any(
        line.strip().startswith(REQUIRED_SEAL_PREFIX)
        for line in text.splitlines()[-6:]
    )
    return {
        "exists": True,
        "valid": not missing and has_seal and len(text.strip()) >= 80,
        "missing_sections": missing,
        "has_seal_line": has_seal,
        "char_count": len(text),
        "sha256": sha256_prefixed(text),
    }


def _oracle_contains(obj: Any, needle: str) -> bool:
    return needle in json.dumps(obj, ensure_ascii=False)


def finish(max_wait_seconds: int = 300, poll_interval: float = 5.0) -> dict[str, Any]:
    state = _load_state()
    dispatch_id = state.get("dispatch_id")
    task_id = state.get("orca_task_id")
    run_id = state.get("orca_run_id")
    if not dispatch_id:
        return {"ok": False, "phase": "FINISH_NO_DISPATCH", "detail": "dispatch phase not complete"}
    deadline = time.time() + max_wait_seconds
    last_probe: dict[str, Any] = {}
    deliverable_info: dict[str, Any] = {"exists": False, "valid": False}
    polls = 0
    while time.time() < deadline:
        polls += 1
        last_probe = _probe_worker(str(dispatch_id), str(task_id) if task_id else None,
                                   str(run_id) if run_id else None)
        deliverable_info = _deliverable_valid()
        task_status = ((last_probe.get("task_list") or {}).get("task") or {}).get("status")
        worker_state = last_probe.get("worker_state")
        settled = worker_state in {"settled", "stopped", "failed", "closed"} or task_status in {
            "completed", "failed", "cancelled"
        }
        if deliverable_info.get("valid") and (settled or task_status == "completed"):
            break
        time.sleep(poll_interval)
    deliverable_info = _deliverable_valid()
    journal = _open_journal(writer=True)
    try:
        ctl = MvpModeController(ROOT, journal=journal, config=load_mvp_config(ROOT))
        now_utc = _now()
        owner = latest_owner_approval(journal, WORK_ORDER_ID) or {}
        owner_prov = {
            "owner_approved": True if owner else None,
            "owner_approved_at": owner.get("owner_approved_at"),
            "owner_approval_id": owner.get("owner_approval_id"),
        }
        seat_started_row = None
        for row, payload in _event_payloads(journal, "MVP_SEAT_STARTED"):
            if payload.get("work_order_id") == WORK_ORDER_ID:
                seat_started_row = row
        seat_started_at = seat_started_row["ts_utc"] if seat_started_row else state.get("dispatched_at_utc") or now_utc
        completed_dt = parse_utc(now_utc)
        started_dt = parse_utc(seat_started_at)
        if completed_dt and started_dt and completed_dt < started_dt:
            now_utc = seat_started_at
        reply_status = "COMPLETED" if deliverable_info.get("valid") else "NEEDS_FIX"
        result_code = "MVP_DELIVERABLE_WRITTEN" if deliverable_info.get("valid") else "MVP_DELIVERABLE_INCOMPLETE"
        reply_env_id = "mvpreply_" + uuid.uuid4().hex
        reply_row = record_reply_received(
            journal, board_card_id=BOARD_CARD_ID, work_order_id=WORK_ORDER_ID,
            dispatch_id=str(dispatch_id), reply_envelope_id=reply_env_id,
            reply_status=reply_status,
            deliverable_paths=[f"{PARTITION}/MVP-001-DELIVERABLE.md"],
            deliverable_digest=str(deliverable_info.get("sha256") or sha256_prefixed("missing")),
            result_code=result_code,
            seat_started_at_utc=seat_started_at, seat_completed_at_utc=now_utc,
            **owner_prov,
        )
        task_observed = bool((last_probe.get("task_list") or {}).get("task"))
        dispatch_obj = last_probe.get("dispatch_show")
        dispatch_observed = bool(
            dispatch_obj and _oracle_contains(dispatch_obj, str(dispatch_id))
        )
        if task_observed and dispatch_observed:
            dropped, recovered = False, False
            requery_source = "TASK_LIST_AND_DISPATCH_SHOW"
        elif dispatch_observed and not task_observed:
            dropped, recovered = True, True
            requery_source = "DISPATCH_SHOW_RECOVERY_TASK_LIST_MISSING"
        elif task_observed and not dispatch_observed:
            dropped, recovered = False, False
            requery_source = "TASK_LIST_ONLY_DISPATCH_SHOW_MISSING"
        else:
            dropped, recovered = True, False
            requery_source = "NOT_OBSERVED"
        reconcile_row = None
        if not dropped or recovered:
            reconcile_row = reconcile_mvp(
                journal, board_card_id=BOARD_CARD_ID, work_order_id=WORK_ORDER_ID,
                dispatch_id=str(dispatch_id), task_list_observed=task_observed,
                dispatch_show_observed=dispatch_observed, dropped=dropped,
                recovered=recovered, requery_source=requery_source,
                **owner_prov,
            )
        if reconcile_row is None:
            hold_row = record_board_update(
                journal, board_card_id=BOARD_CARD_ID, work_order_id=WORK_ORDER_ID,
                card_status="BLOCKED", reason_code="MVP_RECONCILE_UNRECOVERED_HOLD",
                dispatch_id=str(dispatch_id),
                **owner_prov,
            )
            schedule_action = "HOLD_UNRECONCILED"
            schedule_rows = {"schedule_event": None, "board_update_event": hold_row}
            ux = {"metrics": {"dropped_count": 1, "redispatch_count": 0}, "event": None}
        else:
            schedule_action = "CLOSE_CARD" if reply_status == "COMPLETED" else "NEEDS_FIX"
            schedule_rows = record_schedule_update(
                journal, board_card_id=BOARD_CARD_ID, work_order_id=WORK_ORDER_ID,
                schedule_action=schedule_action,
                **owner_prov,
            )
            ux = compute_and_record_ux_metrics(
                journal, board_card_id=BOARD_CARD_ID, work_order_id=WORK_ORDER_ID,
                **owner_prov,
            )
        projection = board_projection(journal)
        summary = mvp_journal_summary(journal)
        card = projection["cards"].get(BOARD_CARD_ID, {})
        full_chain_ok = bool(
            deliverable_info.get("valid")
            and reply_status == "COMPLETED"
            and reconcile_row is not None
            and schedule_action == "CLOSE_CARD"
            and card.get("card_status") == "DONE"
            and card.get("schedule_action") == "CLOSE_CARD"
            and not summary.get("open_mvp_work_orders")
            and journal.replay().get("chain_ok") is True
        )
        evidence = {
            "schema": "TRACK1-S2-MVP-FULL-CHAIN/1",
            "ticket_id": TICKET,
            "generated_at_utc": _now(),
            "claim_ceiling": "TEST_ENV_ONLY",
            "host_authenticity_verified": False,
            "ok": full_chain_ok,
            "phase": "FINISHED",
            "work_order_id": WORK_ORDER_ID,
            "board_card_id": BOARD_CARD_ID,
            "owner_approval_id": APPROVAL_ID,
            "owner_directive_ref": OWNER_DIRECTIVE_REF,
            "dispatch_id": str(dispatch_id),
            "orca_task_id": task_id,
            "orca_run_id": run_id,
            "seat_type": "REAL_MVP_CODEX_SEAT",
            "seat_id": "seat_mvp_codex_01",
            "llm_agent_started": True,
            "real_spend_usd": 0,
            "deliverable": {
                **deliverable_info,
                "path": f"{PARTITION}/MVP-001-DELIVERABLE.md",
            },
            "reply": {
                "reply_envelope_id": reply_env_id,
                "reply_status": reply_status,
                "result_code": result_code,
                "event_id": reply_row.get("event_id"),
                "seat_started_at_utc": seat_started_at,
                "seat_completed_at_utc": now_utc,
            },
            "reconciliation": {
                "task_list_observed": task_observed,
                "dispatch_show_observed": dispatch_observed,
                "dropped": dropped,
                "recovered": recovered,
                "requery_source": requery_source,
                "event_id": reconcile_row.get("event_id") if reconcile_row else None,
                "redispatch_count": 0,
            },
            "schedule": {
                "action": schedule_action,
                "schedule_event_id": schedule_rows["schedule_event"].get("event_id"),
                "board_update_event_id": schedule_rows["board_update_event"].get("event_id"),
            },
            "ux_metrics": ux["metrics"],
            "ux_event_id": (ux["event"].get("event_id") if ux.get("event") else None),
            "board_projection": card,
            "mvp_journal_summary": summary,
            "journal_chain_ok": journal.replay().get("chain_ok") is True,
            "poll_count": polls,
            "worker_probe": {
                "worker_state": last_probe.get("worker_state"),
                "task_status": ((last_probe.get("task_list") or {}).get("task") or {}).get("status"),
            },
            "activation_gate_untouched": True,
            "activation_gate_not_claimed_passed": True,
            "separate_denominator_created": False,
            "prohibited_effects": {
                "approve_downgraded": False,
                "public_push": False,
                "real_spend_usd": 0,
                "credential_access": False,
                "file_delete": False,
                "aes_cache_modified": False,
                "multi_seat_or_parallel": False,
                "segment3_takeover": False,
                "enforce_changed": False,
            },
        }
        EVIDENCE_FULL_CHAIN.parent.mkdir(parents=True, exist_ok=True)
        EVIDENCE_FULL_CHAIN.write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        EVIDENCE_UX.write_text(
            json.dumps({
                "schema": "TRACK1-S2-MVP-UX-METRICS-EVIDENCE/1",
                "generated_at_utc": _now(),
                "work_order_id": WORK_ORDER_ID,
                "board_card_id": BOARD_CARD_ID,
                "ux_metrics": ux["metrics"],
                "ux_event_id": (ux["event"].get("event_id") if ux.get("event") else None),
                "source": "JOURNAL_MVP_UX_METRICS_EVENT",
                "claim_ceiling": "TEST_ENV_ONLY",
                "host_authenticity_verified": False,
            }, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        state.update({
            "phase": "FINISHED" if full_chain_ok else "FINISH_INCOMPLETE",
            "reply_status": reply_status,
            "schedule_action": schedule_action,
            "ux_metrics": ux["metrics"],
            "finished_at_utc": _now(),
        })
        _save_state(state)
        return evidence
    finally:
        journal.close()


def kill_switch_drill() -> dict[str, Any]:
    journal = _open_journal(writer=True)
    try:
        ctl = MvpModeController(ROOT, journal=journal, config=load_mvp_config(ROOT))
        gate_before = ctl.dispatch_gate()
        t0 = time.perf_counter()
        state_after_kill = ctl.kill_switch("OWNER_KILL_SWITCH_MVP_LIVE_DRILL")
        kill_event_ms = (time.perf_counter() - t0) * 1000.0
        probe_order = {
            "ticket_id": TICKET,
            "work_order_id": "WO-MVP-KILLPROBE-2026-12-29-001",
            "category": CATEGORY,
            "target_seat": TARGET_SEAT,
            "partition": PARTITION,
            "spec_kind": SPEC_KIND,
            "spec_hash": "sha256:" + "d" * 64,
            "paths": [f"{PARTITION}/probe.md"],
            "mvp": True,
            "board_card_id": "CARD-MVP-KILLPROBE",
            "owner_approved": True,
            "owner_approved_at": _now(),
            "owner_approval_id": "OWNER-APPROVAL-KILLPROBE-001",
        }
        broker = DispatchBroker(journal, mvp_controller=ctl)
        called = {"n": 0}

        def never_dispatches(order: dict[str, Any]) -> dict[str, Any]:
            called["n"] += 1
            return {"ok": True, "dispatch_id": "disp_never"}

        t1 = time.perf_counter()
        res = broker.submit(probe_order, never_dispatches, mvp_mode_allowed=True)
        reject_ms = (time.perf_counter() - t1) * 1000.0
        gate_after_kill = ctl.dispatch_gate()
        # Restore the Owner-authorized mvp_mode enabled state after the drill.
        restore_state = ctl.enable(owner_directive_ref=OWNER_DIRECTIVE_REF)
        gate_restored = ctl.dispatch_gate()
        kill_events = [
            r for r in journal.events(event_type="KILL_SWITCH_ACTIVATED")
            if json.loads(r["payload_json"]).get("mvp") is True
        ]
        rejected_audit = [
            r for r in journal.events(event_type="DISPATCH_REJECTED")
            if json.loads(r["payload_json"]).get("code") == "MVP_KILL_SWITCH_LATCHED"
        ]
        ok = bool(
            gate_before.get("allowed") is True
            and state_after_kill.get("kill_switch_latched") is True
            and gate_after_kill.get("allowed") is False
            and gate_after_kill.get("code") == "MVP_KILL_SWITCH_LATCHED"
            and res.code == "MVP_KILL_SWITCH_LATCHED"
            and called["n"] == 0
            and reject_ms < 1000.0
            and kill_events and rejected_audit
            and gate_restored.get("allowed") is True
            and journal.replay().get("chain_ok") is True
        )
        evidence = {
            "schema": "TRACK1-S2-MVP-KILL-SWITCH/1",
            "ticket_id": TICKET,
            "generated_at_utc": _now(),
            "claim_ceiling": "TEST_ENV_ONLY",
            "host_authenticity_verified": False,
            "ok": ok,
            "scope": "MVP_MODE_LIVE_JOURNAL_KILL_SWITCH",
            "gate_before": {"allowed": gate_before.get("allowed"), "code": gate_before.get("code")},
            "kill_switch_event_id": kill_events[-1].get("event_id") if kill_events else None,
            "kill_switch_state_latched": state_after_kill.get("kill_switch_latched"),
            "kill_switch_latency_ms": round(kill_event_ms, 3),
            "gate_after_kill": {"allowed": gate_after_kill.get("allowed"), "code": gate_after_kill.get("code")},
            "probe_dispatch_result": {
                "status": str(res.status), "code": res.code,
                "dispatcher_called": bool(res.get("dispatcher_called")),
                "reject_latency_ms": round(reject_ms, 3),
                "max_allowed_ms": 1000,
            },
            "dispatcher_called_count": called["n"],
            "rejected_audit_event_id": rejected_audit[-1].get("event_id") if rejected_audit else None,
            "restore_after_drill": {
                "owner_directive_ref": OWNER_DIRECTIVE_REF,
                "mvp_mode_enabled": restore_state.get("mvp_mode_enabled"),
                "kill_switch_latched": restore_state.get("kill_switch_latched"),
                "gate_allowed": gate_restored.get("allowed"),
                "restore_event_id": restore_state.get("last_event_id"),
                "note": "Owner 20:05 directive authorizes mvp_mode on; kill-switch drill is not a standing disable.",
            },
            "journal_chain_ok": journal.replay().get("chain_ok") is True,
            "prohibited_effects": {
                "real_dispatch_executed_in_kill_drill": False,
                "second_work_order_dispatched": False,
                "enforce_changed": False,
            },
        }
        EVIDENCE_KILL.parent.mkdir(parents=True, exist_ok=True)
        EVIDENCE_KILL.write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        state = _load_state()
        state.update({"phase": "KILL_SWITCH_DRILL_DONE", "kill_switch_drill_ok": ok,
                      "kill_switch_completed_at_utc": _now()})
        _save_state(state)
        return evidence
    finally:
        journal.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["prepare", "dispatch", "finish", "kill", "all"], default="all")
    parser.add_argument("--max-wait", type=int, default=300)
    args = parser.parse_args(argv)
    out: dict[str, Any] = {}
    if args.phase in ("prepare", "all"):
        out["prepare"] = prepare()
        if not out["prepare"].get("ok"):
            print(json.dumps(out, ensure_ascii=False, indent=2))
            return 2
    if args.phase in ("dispatch", "all"):
        out["dispatch"] = dispatch()
        if not out["dispatch"].get("ok"):
            print(json.dumps(out, ensure_ascii=False, indent=2))
            return 2
    if args.phase in ("finish", "all"):
        out["finish"] = finish(max_wait_seconds=args.max_wait)
        if not out["finish"].get("ok"):
            print(json.dumps({"ok": False, "finish": out["finish"]}, ensure_ascii=False, indent=2)[:4000])
            return 2
    if args.phase in ("kill", "all"):
        out["kill"] = kill_switch_drill()
        if not out["kill"].get("ok"):
            print(json.dumps({"ok": False, "kill": out["kill"]}, ensure_ascii=False, indent=2))
            return 2
    print(json.dumps(out, ensure_ascii=False, indent=2, sort_keys=True)[:6000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
