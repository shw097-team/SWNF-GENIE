from __future__ import annotations

import os
import re
import sqlite3
import threading
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

from .util import canonical_json, sha256_hex, utc_now


class JournalError(RuntimeError):
    pass


class JournalWriterLockedError(JournalError):
    pass


class JournalPayloadRejected(ValueError):
    pass


class JournalAppendOnlyViolation(JournalError):
    pass


class JournalSchemaError(JournalPayloadRejected):
    pass


FORBIDDEN_KEYS = {
    "prompt", "full_prompt", "body", "question", "content", "token", "bearer",
    "authorization", "password", "secret", "api_key", "apikey", "credential",
    "raw_token", "access_token", "refresh_token", "private_key",
}
FORBIDDEN_FRAGMENTS = (
    "secret", "password", "authorization", "bearer", "api_key", "apikey",
    "credential", "private_key",
)
EVENT_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,79}$")
ACTION_RE = re.compile(r"^[A-Za-z0-9._:@/-]{1,160}$")
HASH_RE = re.compile(r"^(?:sha256:)?[0-9a-f]{64}$")
IDEMPOTENCY_RE = re.compile(r"^idem_[0-9a-f]{32,64}$")
TERMINAL_TYPES = {
    "OUTCOME", "INDETERMINATE_MARKED", "VERB_REJECTED", "APPROVAL_DECISION",
    "DISPATCH_REJECTED", "DISPATCH_DENIED", "TRUST_UPGRADE_DENIED",
}
AUTHORITY_EVENT_SOURCES = {
    "L1_TRUST_UPGRADE": {"l1", "l1_verified", "l1_event"},
    "SECOND_SEAT_TRUST_UPGRADE": {
        "second_seat", "second_seat_reviewer", "second_seat_verified",
    },
    "OWNER_COMPENSATION_APPROVAL": {
        "owner", "l1", "owner_verified", "l1_verified",
    },
    "MVP_OWNER_APPROVAL": {"owner", "owner_verified", "owner_directive"},
    "MVP_MODE_ENABLED": {"owner", "owner_verified", "owner_directive"},
}
DEFAULT_EVENT_TYPES = {
    "DECISION_PENDING", "OUTCOME", "INDETERMINATE_MARKED", "VERB_REJECTED",
    "DISPATCH_REJECTED", "DISPATCH_DENIED", "DISPATCH_DECISION",
    "DISPATCH_OUTCOME", "DISPATCH_RECONCILED", "APPROVAL_DECISION",
    "APPROVAL_CALL_REJECTED", "REPLY_CLASSIFIED", "TRUST_UPGRADE_DECISION",
    "TRUST_UPGRADE_DENIED", "COMPENSATION_DECISION", "L1_INDEX_ISSUED",
    "L1_ENVELOPE_ISSUED", "L1_EVENT_CALLBACK", "L1_NOTIFICATION",
    "HERMES_COLD_START_DRILL", "CANARY_BUCKET_ASSIGNED",
    "CANARY_WOULD_BLOCK", "CANARY_DUAL_TRUE_REJECTED",
    "DENOMINATOR_ACCOUNT_REFERENCE", "DENOMINATOR_MUTATION_DENIED",
    "RECONCILE_RESULT", "RECOVERY_BY_REQUERY", "RETRY_BLOCKED",
    "TAILSCALE_PLANE_CLASSIFIED", "TAILSCALE_LAYER_CHECKED",
    "TOKEN_HASH_ROTATED", "SUPERVISION_STARTUP", "SINGLETON_VIOLATION",
    "HEARTBEAT_STALE_ALERT", "JOURNAL_ARCHIVED", "ORCA_SELFCHECK",
    "WAIT_EVENTS_POLL", "WAIT_EVENTS_RECEIPT", "ACTIVATION_EVALUATED",
    "ACTIVATION_ENABLED", "ACTIVATION_DENIED", "FROZEN_BY_ENFORCE_CHANGE",
    "KILL_SWITCH_ACTIVATED", "RECONCILER_FAULT_DETECTED",
    "KILL_SWITCH_RESET", "OWNER_COMPENSATION_APPROVAL", "PC_SLEEP_DECLARED",
    "SHADOW_WINDOW_OBSERVATION", "DISPATCH_SUBMITTED", "DISPATCH_DISPATCHED",
    "MVP_MODE_ENABLED", "MVP_MODE_DISABLED", "MVP_DISPATCH_REQUESTED", "MVP_OWNER_APPROVAL",
    "MVP_BOARD_CARD_CREATED", "MVP_BOARD_CARD_UPDATED", "MVP_SEAT_STARTED",
    "MVP_REPLY_RECEIVED", "MVP_RECONCILED", "MVP_SCHEDULE_UPDATED",
    "MVP_UX_METRICS", "MVP_DISPATCH_REJECTED",
}

_LOCKS: set[str] = set()
_LOCKS_GUARD = threading.Lock()


class WriterLock:
    def __init__(self, path: Path | str):
        self.path = Path(path).resolve()
        self.key = str(self.path).lower()
        self.fd: int | None = None

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with _LOCKS_GUARD:
            if self.key in _LOCKS:
                raise JournalWriterLockedError("DAEMON_SINGLE_WRITER_VIOLATION")
            _LOCKS.add(self.key)
        fd = None
        try:
            fd = os.open(str(self.path), os.O_RDWR | os.O_CREAT, 0o600)
            if os.name == "nt":
                import msvcrt
                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"\0")
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.fd = fd
        except Exception as exc:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
            with _LOCKS_GUARD:
                _LOCKS.discard(self.key)
            raise JournalWriterLockedError(f"DAEMON_SINGLE_WRITER_VIOLATION: {exc}") from exc

    def release(self) -> None:
        if self.fd is None:
            return
        fd, self.fd = self.fd, None
        try:
            if os.name == "nt":
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            os.close(fd)
        except OSError:
            pass
        with _LOCKS_GUARD:
            _LOCKS.discard(self.key)


def _check_no_secrets(value: Any, path: str = "$") -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            ks, kl = str(key), str(key).lower()
            if kl in FORBIDDEN_KEYS:
                raise JournalPayloadRejected(f"forbidden key {path}.{ks}")
            if any(f in kl for f in FORBIDDEN_FRAGMENTS):
                raise JournalPayloadRejected(f"secret-like key {path}.{ks}")
            if "token" in kl and not kl.endswith("_digest") and not kl.endswith("_hash") and not kl.endswith("_hashes"):
                raise JournalPayloadRejected(f"raw token key {path}.{ks}")
            if "prompt" in kl and not kl.endswith("_digest"):
                raise JournalPayloadRejected(f"prompt key {path}.{ks}")
            _check_no_secrets(child, f"{path}.{ks}")
    elif isinstance(value, list):
        if len(value) > 500:
            raise JournalPayloadRejected(f"list too long at {path}")
        for i, child in enumerate(value):
            _check_no_secrets(child, f"{path}[{i}]")
    elif isinstance(value, str) and len(value) > 4096:
        raise JournalPayloadRejected(f"string too long at {path}")


def validate_event_payload(payload: Any, *, max_bytes: int = 32768,
                           allowed_event_types: set[str] | None = None,
                           event_type: str | None = None) -> str:
    if not isinstance(payload, dict):
        raise JournalSchemaError("payload must be object")
    if event_type is not None and allowed_event_types is not None:
        if event_type not in allowed_event_types:
            raise JournalSchemaError(f"event_type not in schema: {event_type}")
    _check_no_secrets(payload)
    out = canonical_json(payload)
    if len(out.encode("utf-8")) > max_bytes:
        raise JournalSchemaError(f"payload exceeds {max_bytes} bytes")
    return out


class Journal:
    """Append-only SQLite WAL journal with digest chain and single writer."""

    def __init__(
        self,
        path: Path | str,
        *,
        ticket_id: str = "TRACK1-DAEMON-S2-2026-12-29",
        writer: bool = True,
        writer_lock_path: Path | str | None = None,
        max_payload_bytes: int = 32768,
        allowed_event_types: set[str] | None = None,
    ):
        self.path = Path(path)
        self.ticket_id = ticket_id
        self.writer = writer
        self.max_payload_bytes = max_payload_bytes
        self.allowed_event_types = set(allowed_event_types or DEFAULT_EVENT_TYPES)
        self._lock = threading.RLock()
        self._writer_lock: WriterLock | None = None
        if writer:
            lp = Path(writer_lock_path) if writer_lock_path else self.path.with_suffix(".writer.lock")
            self._writer_lock = WriterLock(lp)
            self._writer_lock.acquire()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(
                str(self.path), timeout=10.0, isolation_level=None, check_same_thread=False
            )
            self._conn.row_factory = sqlite3.Row
            self._configure()
            self._schema()
        else:
            uri = f"file:{self.path.as_posix()}?mode=ro"
            self._conn = sqlite3.connect(
                uri, uri=True, timeout=5.0, isolation_level=None, check_same_thread=False
            )
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA busy_timeout=5000")

    def _configure(self) -> None:
        cur = self._conn.cursor()
        cur.execute("PRAGMA busy_timeout=5000")
        cur.execute("PRAGMA journal_mode=WAL")
        if str(cur.execute("PRAGMA journal_mode").fetchone()[0]).lower() != "wal":
            raise RuntimeError("journal_mode WAL required")
        cur.execute("PRAGMA synchronous=FULL")
        if int(cur.execute("PRAGMA synchronous").fetchone()[0]) != 2:
            raise RuntimeError("PRAGMA synchronous=FULL required")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA recursive_triggers=ON")

    def _schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS events (
                    seq INTEGER PRIMARY KEY,
                    event_id TEXT NOT NULL UNIQUE,
                    ts_utc TEXT NOT NULL,
                    ticket_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    action_id TEXT,
                    work_order_id TEXT,
                    idempotency_key TEXT,
                    dispatch_id TEXT,
                    spec_hash TEXT,
                    state TEXT,
                    source TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    prev_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_events_action ON events(action_id, seq);
                CREATE INDEX IF NOT EXISTS idx_events_work_order ON events(work_order_id, seq);
                CREATE INDEX IF NOT EXISTS idx_events_idem ON events(idempotency_key, seq);
                CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type, seq);
                CREATE TRIGGER IF NOT EXISTS events_no_update
                BEFORE UPDATE ON events
                BEGIN SELECT RAISE(ABORT, 'APPEND_ONLY_UPDATE_FORBIDDEN'); END;
                CREATE TRIGGER IF NOT EXISTS events_no_delete
                BEFORE DELETE ON events
                BEGIN SELECT RAISE(ABORT, 'APPEND_ONLY_DELETE_FORBIDDEN'); END;
                """
            )

    @staticmethod
    def _hash_payload(row: dict[str, Any]) -> dict[str, Any]:
        return {k: row[k] for k in (
            "seq", "event_id", "ts_utc", "ticket_id", "event_type", "action_id",
            "work_order_id", "idempotency_key", "dispatch_id", "spec_hash",
            "state", "source", "payload_json", "prev_hash",
        )}

    def append_event(
        self,
        event_type: str,
        payload: dict[str, Any],
        *,
        state: str | None = None,
        spec_hash: str | None = None,
        dispatch_id: str | None = None,
        action_id: str | None = None,
        work_order_id: str | None = None,
        idempotency_key: str | None = None,
        source: str = "daemon",
        event_id: str | None = None,
        ts_utc: str | None = None,
    ) -> dict[str, Any]:
        if not self.writer:
            raise JournalAppendOnlyViolation("read-only journal cannot append")
        if not EVENT_RE.match(event_type):
            raise JournalPayloadRejected(f"invalid event_type {event_type!r}")
        required_sources = AUTHORITY_EVENT_SOURCES.get(event_type)
        if required_sources is not None:
            normalized_source = str(source or "").strip().lower().replace("-", "_")
            if normalized_source not in required_sources:
                raise JournalPayloadRejected(
                    f"authority event source rejected for {event_type}: {source!r}"
                )
        if action_id is not None and not ACTION_RE.match(action_id):
            raise JournalPayloadRejected(f"invalid action_id {action_id!r}")
        if work_order_id is not None and not ACTION_RE.match(work_order_id):
            raise JournalPayloadRejected(f"invalid work_order_id {work_order_id!r}")
        if idempotency_key is not None and not IDEMPOTENCY_RE.match(idempotency_key):
            raise JournalPayloadRejected(f"invalid idempotency_key {idempotency_key!r}")
        if spec_hash is not None and not HASH_RE.match(spec_hash):
            raise JournalPayloadRejected(f"invalid spec_hash {spec_hash!r}")
        if dispatch_id is not None and (not isinstance(dispatch_id, str) or len(dispatch_id) > 160):
            raise JournalPayloadRejected("invalid dispatch_id")
        pjson = validate_event_payload(
            payload, max_bytes=self.max_payload_bytes,
            allowed_event_types=self.allowed_event_types, event_type=event_type
        )
        event_id = event_id or ("evt_" + uuid.uuid4().hex)
        ts_utc = ts_utc or utc_now()
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                last = self._conn.execute(
                    "SELECT seq, event_hash FROM events ORDER BY seq DESC LIMIT 1"
                ).fetchone()
                seq = 1 if last is None else int(last["seq"]) + 1
                prev = "GENESIS" if last is None else str(last["event_hash"])
                row: dict[str, Any] = {
                    "seq": seq,
                    "event_id": event_id,
                    "ts_utc": ts_utc,
                    "ticket_id": self.ticket_id,
                    "event_type": event_type,
                    "action_id": action_id,
                    "work_order_id": work_order_id,
                    "idempotency_key": idempotency_key,
                    "dispatch_id": dispatch_id,
                    "spec_hash": spec_hash,
                    "state": state,
                    "source": source,
                    "payload_json": pjson,
                    "prev_hash": prev,
                }
                row["event_hash"] = sha256_hex(canonical_json(self._hash_payload(row)))
                self._conn.execute(
                    """
                    INSERT INTO events (
                        seq, event_id, ts_utc, ticket_id, event_type, action_id,
                        work_order_id, idempotency_key, dispatch_id, spec_hash,
                        state, source, payload_json, prev_hash, event_hash
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["seq"], row["event_id"], row["ts_utc"], row["ticket_id"],
                        row["event_type"], row["action_id"], row["work_order_id"],
                        row["idempotency_key"], row["dispatch_id"], row["spec_hash"],
                        row["state"], row["source"], row["payload_json"],
                        row["prev_hash"], row["event_hash"],
                    ),
                )
                self._conn.execute("COMMIT")
                return row
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    def begin_decision(self, action_id: str, decision_type: str, *,
                       spec_hash: str | None = None, dispatch_id: str | None = None,
                       work_order_id: str | None = None,
                       idempotency_key: str | None = None,
                       payload: dict[str, Any] | None = None) -> dict[str, Any]:
        data = {"decision_type": decision_type}
        if payload:
            data.update(payload)
        return self.append_event(
            "DECISION_PENDING", data, state="PENDING", action_id=action_id,
            spec_hash=spec_hash, dispatch_id=dispatch_id,
            work_order_id=work_order_id, idempotency_key=idempotency_key,
        )

    def record_outcome(self, action_id: str, outcome: str, *,
                       payload: dict[str, Any] | None = None,
                       spec_hash: str | None = None, dispatch_id: str | None = None,
                       work_order_id: str | None = None,
                       idempotency_key: str | None = None) -> dict[str, Any]:
        return self.append_event(
            "OUTCOME", {"outcome": outcome, **(payload or {})},
            state=outcome.upper(), action_id=action_id,
            spec_hash=spec_hash, dispatch_id=dispatch_id,
            work_order_id=work_order_id, idempotency_key=idempotency_key,
        )

    def events(self, *, event_type: str | None = None,
               work_order_id: str | None = None,
               idempotency_key: str | None = None) -> list[dict[str, Any]]:
        clauses, args = [], []
        if event_type is not None:
            clauses.append("event_type=?")
            args.append(event_type)
        if work_order_id is not None:
            clauses.append("work_order_id=?")
            args.append(work_order_id)
        if idempotency_key is not None:
            clauses.append("idempotency_key=?")
            args.append(idempotency_key)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM events{where} ORDER BY seq ASC", tuple(args)
            ).fetchall()
        with self._lock:
            return [dict(r) for r in rows]

    def replay(self) -> dict[str, Any]:
        with self._lock:
            rows = [dict(r) for r in self._conn.execute(
                "SELECT * FROM events ORDER BY seq ASC"
            ).fetchall()]
        counts: Counter[str] = Counter()
        actions: dict[str, list[dict[str, Any]]] = {}
        work_orders: dict[str, list[dict[str, Any]]] = {}
        idem: dict[str, list[dict[str, Any]]] = {}
        chain_ok = True
        prev_expected = "GENESIS"
        hash_errors: list[int] = []
        for row in rows:
            counts[row["event_type"]] += 1
            if sha256_hex(canonical_json(self._hash_payload(row))) != row["event_hash"]:
                chain_ok = False
                hash_errors.append(int(row["seq"]))
            if row["prev_hash"] != prev_expected:
                chain_ok = False
                hash_errors.append(int(row["seq"]))
            prev_expected = row["event_hash"]
            if row["action_id"]:
                actions.setdefault(row["action_id"], []).append(row)
            if row["work_order_id"]:
                work_orders.setdefault(row["work_order_id"], []).append(row)
            if row["idempotency_key"]:
                idem.setdefault(row["idempotency_key"], []).append(row)
        inflight, indeterminate = [], []
        terminal_by_action: dict[str, str] = {}
        for action_id, evs in actions.items():
            has_decision = any(e["event_type"] == "DECISION_PENDING" for e in evs)
            terminal = [e for e in evs if e["event_type"] in TERMINAL_TYPES]
            if terminal:
                terminal_by_action[action_id] = terminal[-1]["event_type"]
            if has_decision and not terminal:
                inflight.append(action_id)
            if any(e["event_type"] == "INDETERMINATE_MARKED" for e in evs):
                indeterminate.append(action_id)
        open_gates = []
        for action_id, evs in actions.items():
            types = [e["event_type"] for e in evs]
            if "PERMISSION_GATE_ESCALATION" in types and "PERMISSION_GATE_RESOLVED" not in types:
                open_gates.append(action_id)
        # Treat any prior dispatch-related event for an idempotency key as consumed.
        consumed_keys = sorted({
            key for key, evs in idem.items()
            if any(e["event_type"] in {
                "DISPATCH_DECISION", "DISPATCH_OUTCOME", "DISPATCH_DISPATCHED",
                "DISPATCH_REJECTED", "DISPATCH_DENIED", "INDETERMINATE_MARKED"
            } for e in evs)
        })
        return {
            "seq_count": len(rows),
            "chain_ok": chain_ok,
            "hash_errors": hash_errors,
            "counts": dict(sorted(counts.items())),
            "inflight": sorted(inflight),
            "indeterminate": sorted(indeterminate),
            "terminal_by_action": terminal_by_action,
            "open_permission_gates": sorted(open_gates),
            "consumed_idempotency_keys": consumed_keys,
            "work_order_count": len(work_orders),
            "last_event": None if not rows else {
                "seq": rows[-1]["seq"],
                "event_id": rows[-1]["event_id"],
                "event_type": rows[-1]["event_type"],
                "ts_utc": rows[-1]["ts_utc"],
                "event_hash": rows[-1]["event_hash"],
            },
        }

    def mark_interrupted_indeterminate(self, *,
                                       reason: str = "DAEMON_RESTART_WITH_PENDING_DECISION"
                                       ) -> list[dict[str, Any]]:
        snap = self.replay()
        marked = []
        for action_id in snap["inflight"]:
            marked.append(self.append_event(
                "INDETERMINATE_MARKED",
                {
                    "reason": reason,
                    "auto_reexecuted": False,
                    "requires_l1_review": True,
                    "isolated_to_l1_queue": True,
                },
                state="INDETERMINATE",
                action_id=action_id,
                source="restart_reconciler",
            ))
        return marked

    def verify_append_only_triggers(self) -> dict[str, Any]:
        row = self._conn.execute("SELECT seq FROM events ORDER BY seq ASC LIMIT 1").fetchone()
        if row is None:
            raise RuntimeError("cannot verify triggers on empty journal")
        seq = int(row["seq"])
        result = {"update_blocked": False, "delete_blocked": False,
                  "update_error": None, "delete_error": None}
        for op in ("update", "delete"):
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                if op == "update":
                    self._conn.execute("UPDATE events SET state='TAMPER' WHERE seq=?", (seq,))
                else:
                    self._conn.execute("DELETE FROM events WHERE seq=?", (seq,))
                self._conn.execute("ROLLBACK")
            except sqlite3.IntegrityError as exc:
                try:
                    self._conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                result[f"{op}_blocked"] = True
                result[f"{op}_error"] = str(exc)
        result["ok"] = result["update_blocked"] and result["delete_blocked"]
        return result

    def settings(self) -> dict[str, Any]:
        mode = self._conn.execute("PRAGMA journal_mode").fetchone()[0]
        sync = self._conn.execute("PRAGMA synchronous").fetchone()[0]
        return {"journal_mode": str(mode).lower(), "synchronous": int(sync),
                "synchronous_name": "FULL" if int(sync) == 2 else str(sync)}

    def tail_digest(self) -> str | None:
        row = self._conn.execute(
            "SELECT event_hash FROM events ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        return None if row is None else str(row["event_hash"])

    def close(self) -> None:
        try:
            self._conn.close()
        finally:
            if self._writer_lock is not None:
                self._writer_lock.release()
                self._writer_lock = None
