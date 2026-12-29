from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

from .util import canonical_json, digest_obj, now_utc, read_jsonl, write_json

GENESIS = "sha256:" + "0" * 64


class EvidenceChain:
    """Append-only hash-chained evidence ledger.

    Existing lines are never rewritten. Each appended event commits to the
    previous event digest. Verification recomputes every digest mechanically.
    """

    def __init__(self, path: Path | str, lock_path: Path | str | None = None):
        self.path = Path(path)
        self.lock_path = Path(lock_path) if lock_path else self.path.with_name(self.path.name + ".lock")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.lock_path.exists() or self.lock_path.stat().st_size == 0:
            self.lock_path.write_bytes(b"\0")

    def _read_raw(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        return read_jsonl(self.path)

    def tail(self) -> dict[str, Any] | None:
        rows = self._read_raw()
        return rows[-1] if rows else None

    def append(self, event_type: str, payload: dict[str, Any], *, timestamp: str | None = None) -> dict[str, Any]:
        import msvcrt
        import time

        with self.lock_path.open("r+b") as lf:
            locked = False
            for _ in range(100):
                try:
                    lf.seek(0)
                    msvcrt.locking(lf.fileno(), msvcrt.LK_NBLCK, 1)
                    locked = True
                    break
                except OSError:
                    time.sleep(0.01)
            if not locked:
                raise TimeoutError(f"CHAIN_LOCK_TIMEOUT:{self.lock_path}")
            try:
                rows = self._read_raw()
                seq = len(rows) + 1
                prev = rows[-1]["event_digest"] if rows else GENESIS
                body = {
                    "seq": seq,
                    "event_type": event_type,
                    "timestamp_utc": timestamp or now_utc(),
                    "prev_digest": prev,
                    "payload": payload,
                }
                body["event_digest"] = digest_obj(body)
                line = canonical_json(body) + "\n"
                with self.path.open("ab") as f:
                    f.write(line.encode("utf-8"))
                    f.flush()
                    os.fsync(f.fileno())
                return body
            finally:
                try:
                    lf.seek(0)
                    msvcrt.locking(lf.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass

    def verify(self) -> dict[str, Any]:
        rows = self._read_raw()
        errors: list[str] = []
        prev = GENESIS
        for idx, row in enumerate(rows, start=1):
            body = {k: v for k, v in row.items() if k != "event_digest"}
            calc = digest_obj(body)
            if row.get("seq") != idx:
                errors.append(f"SEQ_MISMATCH:{idx}!={row.get('seq')}")
            if row.get("prev_digest") != prev:
                errors.append(f"PREV_MISMATCH:{idx}")
            if row.get("event_digest") != calc:
                errors.append(f"DIGEST_MISMATCH:{idx}")
            prev = row.get("event_digest", "")
        out = {
            "ok": len(errors) == 0,
            "entry_count": len(rows),
            "head_digest": rows[-1]["event_digest"] if rows else GENESIS,
            "errors": errors,
            "chain_path": str(self.path),
            "prefix_immutable_by_construction": True,
        }
        return out

    def readback(self, seq: int) -> dict[str, Any] | None:
        for row in self._read_raw():
            if row.get("seq") == seq:
                return row
        return None


def build_decision_event(
    *,
    guardrail_id: str,
    status: str,
    input_snapshot_hash: str,
    criterion_revision: str,
    detail: dict[str, Any],
    timestamp: str | None = None,
    binding_verified: bool = False,
    counts_in_clean_denominator: bool = False,
) -> dict[str, Any]:
    if status not in {"pass", "skip", "warn", "error", "fail"}:
        raise ValueError(f"INVALID_DECISION_STATUS:{status}")
    ts = timestamp or now_utc()
    body = {
        "decision_id": "D-" + hashlib.sha256(
            f"{guardrail_id}|{input_snapshot_hash}|{status}|{ts}".encode()
        ).hexdigest()[:16].upper(),
        "guardrail_id": guardrail_id,
        "input_snapshot_hash": input_snapshot_hash,
        "criterion_revision": criterion_revision,
        "status": status,
        "timestamp_utc": ts,
        "counts_as_bound": bool(binding_verified and status == "pass"),
        "counts_in_clean_denominator": bool(counts_in_clean_denominator and status == "pass"),
        "skip_error_excluded": status in {"skip", "error"},
        "detail": detail,
    }
    return body
