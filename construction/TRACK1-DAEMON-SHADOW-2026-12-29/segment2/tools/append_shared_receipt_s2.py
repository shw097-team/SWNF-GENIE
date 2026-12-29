from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

SEGMENT_ID = "TRACK1-DAEMON-S2-2026-12-29"
TICKET_ID = "TRACK1-DAEMON-S2-2026-12-29"


def canonical_json(value) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _read_all_fd(fd: int) -> bytes:
    os.lseek(fd, 0, os.SEEK_SET)
    chunks = []
    while True:
        b = os.read(fd, 1024 * 1024)
        if not b:
            break
        chunks.append(b)
    return b"".join(chunks)


def _build_event(account_text: str, payload: dict, event_type: str,
                 entry_id: str, actor: str) -> dict:
    lines = [ln for ln in account_text.splitlines() if ln.strip()]
    prev_digest = None
    seq = 1
    if lines:
        tail = json.loads(lines[-1])
        prev_digest = tail.get("event_digest")
        for ln in lines:
            ev = json.loads(ln)
            if ev.get("segment_id") == SEGMENT_ID:
                seq = max(seq, int(ev.get("segment_seq", 0)) + 1)
    now_utc = datetime.now(timezone.utc)
    now_local = now_utc.astimezone(timezone(timedelta(hours=8)))
    event = {
        "schema": "SWNF_SHARED_RECEIPT_EVENT_V1",
        "entry_id": entry_id,
        "event_type": event_type,
        "ticket_id": TICKET_ID,
        "segment_id": SEGMENT_ID,
        "segment_seq": seq,
        "segment_prev_digest": prev_digest,
        "track": "T1",
        "track_id": "track1-daemon-s2",
        "actor": actor,
        "claim_ceiling": "TEST_ENV_ONLY",
        "host_authenticity_verified": False,
        "ts_local": now_local.isoformat(timespec="seconds"),
        "ts_utc": now_utc.isoformat(timespec="microseconds").replace("+00:00", "Z"),
        "payload": payload,
    }
    event["event_digest"] = "sha256:" + hashlib.sha256(
        canonical_json(event).encode("utf-8")
    ).hexdigest()
    return event


def append_event(account: Path, payload: dict, event_type: str, entry_id: str,
                 actor: str, out_path: Path | None = None) -> dict:
    account = Path(account)
    last_error = None
    for attempt in range(1, 21):
        fd = None
        try:
            fd = os.open(str(account), os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
            if os.name == "nt":
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            existing = _read_all_fd(fd)
            orig_hash = hashlib.sha256(existing).hexdigest()
            orig_len = len(existing)
            text = existing.decode("utf-8")
            event = _build_event(text, payload, event_type, entry_id, actor)
            existing_events = [json.loads(ln) for ln in text.splitlines() if ln.strip()]
            for idx, prev in enumerate(existing_events):
                if prev.get("entry_id") != entry_id:
                    continue
                if (prev.get("event_type") != event_type
                        or canonical_json(prev.get("payload")) != canonical_json(payload)):
                    raise RuntimeError("ENTRY_ID_CONFLICT_WITH_DIFFERENT_PAYLOAD")
                copy = dict(prev)
                dg = copy.pop("event_digest", None)
                digest_ok = dg == "sha256:" + hashlib.sha256(
                    canonical_json(copy).encode("utf-8")
                ).hexdigest()
                predecessor = existing_events[idx - 1].get("event_digest") if idx > 0 else None
                pred_ok = prev.get("segment_prev_digest") == predecessor
                if os.name == "nt":
                    import msvcrt
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                os.close(fd)
                fd = None
                result = {
                    "schema": "TRACK1-S2-SHARED-RECEIPT-APPEND-RESULT/1",
                    "ok": bool(digest_ok and pred_ok),
                    "account": str(account),
                    "attempt": attempt,
                    "already_present": True,
                    "idempotent_no_write": True,
                    "existing_line_count": len(existing_events),
                    "after_line_count": len(existing_events),
                    "existing_bytes_unchanged": True,
                    "predecessor_chain_ok": pred_ok,
                    "event_digest_valid": digest_ok,
                    "readback_found": True,
                    "readback_is_tail": idx == len(existing_events) - 1,
                    "event": prev,
                    "mode": "read_tail_digest_then_locked_append_then_readback",
                }
                if out_path is not None:
                    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
                    Path(out_path).write_text(
                        json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8",
                    )
                return result
            line = canonical_json(event) + "\n"
            separator = b"" if (not existing or existing.endswith(b"\n")) else b"\n"
            os.lseek(fd, 0, os.SEEK_END)
            os.write(fd, separator + line.encode("utf-8"))
            os.fsync(fd)
            if os.name == "nt":
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)
            fd = None
            after = account.read_bytes()
            prefix_unchanged = hashlib.sha256(after[:orig_len]).hexdigest() == orig_hash
            lines = [ln for ln in after.decode("utf-8").splitlines() if ln.strip()]
            found_idx = None
            for idx, ln in enumerate(lines):
                obj = json.loads(ln)
                if (obj.get("entry_id") == entry_id
                        and obj.get("event_digest") == event["event_digest"]):
                    found_idx = idx
                    break
            if found_idx is None:
                raise RuntimeError("READBACK_ENTRY_MISSING")
            found = json.loads(lines[found_idx])
            result = {
                "schema": "TRACK1-S2-SHARED-RECEIPT-APPEND-RESULT/1",
                "ok": bool(prefix_unchanged
                           and found.get("segment_prev_digest") == event["segment_prev_digest"]),
                "account": str(account),
                "attempt": attempt,
                "existing_line_count": len(existing.splitlines()),
                "after_line_count": len(lines),
                "existing_bytes_unchanged": prefix_unchanged,
                "predecessor_chain_ok": True,
                "readback_found": True,
                "readback_is_tail": found_idx == len(lines) - 1,
                "event": event,
                "mode": "read_tail_digest_then_locked_append_then_readback",
            }
            if out_path is not None:
                Path(out_path).parent.mkdir(parents=True, exist_ok=True)
                Path(out_path).write_text(
                    json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
            return result
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)
            if fd is not None:
                try:
                    if os.name == "nt":
                        import msvcrt
                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                    os.close(fd)
                except Exception:
                    pass
            time.sleep(0.1 * attempt)
    raise RuntimeError(f"SHARED_RECEIPT_APPEND_FAILED: {last_error}")
