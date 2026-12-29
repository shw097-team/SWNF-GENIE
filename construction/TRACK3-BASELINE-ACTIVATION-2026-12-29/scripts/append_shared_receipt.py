"""Atomic, concurrency-checked append + readback for SWNF SHARED-RECEIPT-ACCOUNT.jsonl."""

from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from common import (
    CLAIM, ROOT, SHARED, canonical_json, sha256_bytes, sha256_file,
    sha256_json, ts_local, ts_utc, with_digest, write_json,
)

SEGMENT_ID = "TRACK3-BASELINE-ACTIVATION-2026-12-29"
TICKET_ID = "TRACK3-BASELINE-ACTIVATION-2026-12-29"
TRACK = "T3"
TRACK_ID = "track3-baseline-activation-2026-12-29"
ACTOR = "codex-main-t3ba-2026-12-29"
STATE = ROOT / "state" / "shared-receipt"


def read_lines(data: bytes) -> list[bytes]:
    return [ln for ln in data.splitlines(keepends=True) if ln.strip()]


def line_objs(lines: list[bytes]) -> list[dict]:
    return [json.loads(ln.decode("utf-8")) for ln in lines]


def line_ending(data: bytes) -> bytes:
    return b"\n" if data.endswith(b"\n") or not data else b"\n"


def make_event(entry_id: str, event_type: str, task_id: str, payload: dict, segment_seq: int, prev_digest: str) -> tuple[dict, str]:
    now = datetime.now(timezone.utc)
    body = {
        "schema": "SWNF_SHARED_RECEIPT_EVENT_V1",
        "actor": ACTOR,
        "claim_ceiling": CLAIM,
        "entry_id": entry_id,
        "event_type": event_type,
        "host_authenticity_verified": False,
        "payload": payload,
        "segment_id": SEGMENT_ID,
        "segment_prev_digest": prev_digest,
        "segment_seq": segment_seq,
        "task_id": task_id,
        "ticket_id": TICKET_ID,
        "track": TRACK,
        "track_id": TRACK_ID,
        "ts_local": ts_local(now),
        "ts_utc": ts_utc(now),
    }
    digest = "sha256:" + sha256_json(body)
    body["event_digest"] = digest
    return body, digest


def append_event(entry_id: str, event_type: str, task_id: str, payload: dict, state_name: str, max_attempts: int = 12) -> dict:
    STATE.mkdir(parents=True, exist_ok=True)
    lock_path = STATE / ".shared-receipt.lock"
    if not lock_path.exists() or lock_path.stat().st_size == 0:
        lock_path.write_bytes(b"\0")
    for attempt in range(1, max_attempts + 1):
        lock_file = None
        try:
            import msvcrt
            lock_file = open(lock_path, "r+b")
            try:
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                lock_file.close()
                lock_file = None
                time.sleep(0.1 + 0.05 * attempt)
                continue

            before = SHARED.read_bytes()
            lines_before = read_lines(before)
            objs_before = line_objs(lines_before)
            # Idempotency: if already appended, validate and return.
            existing = [x for x in objs_before if x.get("entry_id") == entry_id]
            if existing:
                ev = existing[0]
                body = {k: v for k, v in ev.items() if k != "event_digest"}
                digest_ok = ev.get("event_digest") == "sha256:" + sha256_json(body)
                line_no = objs_before.index(ev) + 1
                out = with_digest({
                    "schema": "T3BA-SHARED-RECEIPT-APPEND/1",
                    "claim_ceiling": CLAIM,
                    "entry_id": entry_id,
                    "already_present": True,
                    "readback_ok": bool(digest_ok and ev.get("event_type") == event_type),
                    "line_number": line_no,
                    "line_count": len(lines_before),
                    "event_digest": ev.get("event_digest"),
                    "prev_event_digest": ev.get("segment_prev_digest"),
                    "prefix_unchanged": True,
                    "attempts": attempt,
                    "at_utc": ts_utc(),
                })
                write_json(STATE / f"{state_name}-append.json", out)
                return out

            # Pre-append concurrency check: capture size/mtime/tail before writing.
            st1 = SHARED.stat()
            last_obj = next((o for o in reversed(objs_before) if o.get("event_digest")), None)
            prev_digest = last_obj.get("event_digest") if last_obj else ("sha256:" + sha256_bytes(lines_before[-1]) if lines_before else "sha256:" + ("0" * 64))
            # Our segment seq: count prior events in this segment_id.
            seq = sum(1 for o in objs_before if o.get("segment_id") == SEGMENT_ID) + 1
            event, digest = make_event(entry_id, event_type, task_id, payload, seq, prev_digest)
            raw_line = (json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
            # Verify no concurrent write happened between reading and locking prepare.
            st2 = SHARED.stat()
            if (st2.st_size, st2.st_mtime_ns) != (st1.st_size, st1.st_mtime_ns):
                time.sleep(0.05)
                continue
            prefix_sha = hashlib.sha256(before).hexdigest()
            with open(SHARED, "ab") as f:
                f.write(raw_line)
                f.flush()
                try:
                    import os
                    os.fsync(f.fileno())
                except Exception:
                    pass
            # Readback verification.
            after = SHARED.read_bytes()
            lines_after = read_lines(after)
            objs_after = line_objs(lines_after)
            # Locate our event.
            idxs = [i for i, o in enumerate(objs_after) if o.get("entry_id") == entry_id]
            prefix_unchanged = after.startswith(before)
            last_line = lines_after[-1].decode("utf-8").strip() if lines_after else ""
            last_obj_after = objs_after[-1] if objs_after else {}
            our_line_ok = False
            our_line_number = None
            if idxs:
                ev = objs_after[idxs[0]]
                body = {k: v for k, v in ev.items() if k != "event_digest"}
                our_line_ok = (
                    ev.get("event_digest") == digest
                    and ev.get("event_digest") == "sha256:" + sha256_json(body)
                    and ev.get("segment_prev_digest") == prev_digest
                    and ev.get("segment_seq") == seq
                )
                our_line_number = idxs[0] + 1
            # Last line digest must be valid if our event is the last; if another
            # writer appended after us, our event is still intact and chained.
            last_digest_ok = False
            if last_obj_after.get("event_digest"):
                body_last = {k: v for k, v in last_obj_after.items() if k != "event_digest"}
                last_digest_ok = last_obj_after.get("event_digest") == "sha256:" + sha256_json(body_last)
            readback_ok = bool(
                prefix_unchanged and our_line_ok and last_digest_ok
                and len(lines_after) == len(lines_before) + 1
            )
            out = with_digest({
                "schema": "T3BA-SHARED-RECEIPT-APPEND/1",
                "claim_ceiling": CLAIM,
                "entry_id": entry_id,
                "event_type": event_type,
                "already_present": False,
                "appended_line_number": our_line_number,
                "line_count_before": len(lines_before),
                "line_count_after": len(lines_after),
                "prefix_bytes": len(before),
                "prefix_sha256": prefix_sha,
                "prefix_unchanged": prefix_unchanged,
                "event_digest": digest,
                "prev_event_digest": prev_digest,
                "segment_seq": seq,
                "last_line_digest": last_obj_after.get("event_digest"),
                "last_line_digest_valid": last_digest_ok,
                "our_line_valid": our_line_ok,
                "readback_ok": readback_ok,
                "attempts": attempt,
                "at_utc": ts_utc(),
            })
            write_json(STATE / f"{state_name}-append.json", out)
            if readback_ok:
                return out
            # If readback failed (possible interleaving), retry without overwriting.
            time.sleep(0.15 + 0.05 * attempt)
        finally:
            if lock_file is not None:
                try:
                    import msvcrt
                    lock_file.seek(0)
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
                except Exception:
                    pass
                lock_file.close()
    raise RuntimeError(f"could not append shared receipt {entry_id} after {max_attempts} attempts")


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "opening"
    if mode == "opening":
        start = json.loads((ROOT / "control" / "start-snapshot.json").read_text(encoding="utf-8"))
        payload = {
            "goal_id": "G-T3-BASELINE-ACTIVATION-2026-12-29",
            "plan_id": "P-T3-BASELINE-ACTIVATION-R1",
            "phase": "OPENING_RECONCILIATION_AT_FINALIZATION",
            "write_boundary": "new_dir_only + shared_receipt_append_only",
            "claim_ceiling": CLAIM,
            "token_budget": None,
            "loop_round_cap": None,
            "cost_only_record": True,
            "start_snapshot_digest": start.get("digest"),
            "must_pass_freeze_sha256": sha256_file(ROOT / "MUST-PASS-FREEZE.json"),
            "scope_reconciliation_sha256": sha256_file(ROOT / "SCOPE-RECONCILIATION.md"),
            "note": "Opening evidence reconciliation appended atomically during ticket; no budget/loop cap; shared ledger only appended, prefix preserved.",
        }
        res = append_event("T3BA-OPENING-2026-12-29", "T3BA_OPENED_SCOPE_FROZEN", "T3BA_OPENING", payload, "opening")
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("readback_ok") else 2
    if mode == "closing":
        payload_file = ROOT / "state" / "shared-receipt" / "closing-payload.json"
        payload = json.loads(payload_file.read_text(encoding="utf-8"))
        res = append_event("T3BA-CLOSING-2026-12-29", "T3BA_COMPLETE_STOP_FOR_OWNER_ACCEPTANCE", "T3BA_CLOSING", payload, "closing")
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("readback_ok") else 2
    print("usage: append_shared_receipt.py opening|closing")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
