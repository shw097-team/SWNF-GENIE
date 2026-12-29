"""IOEL full form — append-only execution journal, attempts, retry/resume, handoff."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .common import TypedRefusal, now_utc, sha256_json

VALID_STATES = ("STARTED", "EXITED", "INTERRUPTED", "NOT_APPLIED", "UNKNOWN")


class ExecutionJournal:
    """SQLite-backed execution journal. Holds no ERC/completion authority."""

    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._init()

    def _init(self) -> None:
        c = self.conn
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS attempts (
                idem_key TEXT PRIMARY KEY,
                mission_id TEXT NOT NULL,
                work_order_id TEXT NOT NULL,
                state TEXT NOT NULL,
                cost_units INTEGER NOT NULL DEFAULT 0,
                payload_json TEXT,
                result_json TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS events (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                idem_key TEXT,
                mission_id TEXT,
                work_order_id TEXT,
                event_type TEXT NOT NULL,
                detail_json TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TRIGGER IF NOT EXISTS events_no_update
            BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT, 'append_only'); END;
            CREATE TRIGGER IF NOT EXISTS events_no_delete
            BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT, 'append_only'); END;
            CREATE TABLE IF NOT EXISTS handoffs (
                handoff_id TEXT PRIMARY KEY,
                mission_id TEXT,
                work_order_id TEXT,
                from_seat TEXT,
                to_seat TEXT,
                payload_json TEXT,
                digest TEXT,
                created_at TEXT NOT NULL
            );
            """
        )
        c.commit()

    def _event(self, idem_key, mission_id, work_order_id, event_type, detail) -> None:
        self.conn.execute(
            "INSERT INTO events(idem_key,mission_id,work_order_id,event_type,detail_json,created_at) VALUES(?,?,?,?,?,?)",
            (idem_key, mission_id, work_order_id, event_type, json.dumps(detail, ensure_ascii=False, sort_keys=True), now_utc()),
        )

    def begin_attempt(self, mission_id: str, work_order_id: str, idem_key: str, cost_units: int = 1, payload: dict | None = None) -> dict:
        row = self.conn.execute("SELECT * FROM attempts WHERE idem_key=?", (idem_key,)).fetchone()
        if row is not None:
            if row["state"] == "UNKNOWN":
                raise TypedRefusal("UNKNOWN_REQUIRES_RECONCILE", idem_key)
            self._event(idem_key, mission_id, work_order_id, "ATTEMPT_REPLAY_NO_RECHARGE", {"state": row["state"]})
            self.conn.commit()
            return self._row_to_dict(row)
        now = now_utc()
        self.conn.execute(
            "INSERT INTO attempts(idem_key,mission_id,work_order_id,state,cost_units,payload_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
            (idem_key, mission_id, work_order_id, "STARTED", int(cost_units), json.dumps(payload or {}, ensure_ascii=False, sort_keys=True), now, now),
        )
        self._event(idem_key, mission_id, work_order_id, "ATTEMPT_STARTED", {"cost_units": cost_units, "payload": payload or {}})
        self.conn.commit()
        return self.get_attempt(idem_key)

    def get_attempt(self, idem_key: str) -> dict:
        row = self.conn.execute("SELECT * FROM attempts WHERE idem_key=?", (idem_key,)).fetchone()
        if row is None:
            raise TypedRefusal("ATTEMPT_NOT_FOUND", idem_key)
        return self._row_to_dict(row)

    def _row_to_dict(self, row: sqlite3.Row) -> dict:
        d = dict(row)
        d["payload"] = json.loads(d.pop("payload_json") or "{}")
        d["result"] = json.loads(d.pop("result_json") or "{}")
        return d

    def complete_attempt(self, idem_key: str, state: str, result: dict | None = None) -> dict:
        if state not in ("EXITED", "INTERRUPTED", "NOT_APPLIED", "UNKNOWN"):
            raise TypedRefusal("INVALID_ATTEMPT_STATE", state)
        row = self.conn.execute("SELECT * FROM attempts WHERE idem_key=?", (idem_key,)).fetchone()
        if row is None:
            raise TypedRefusal("ATTEMPT_NOT_FOUND", idem_key)
        if row["state"] == "UNKNOWN" and state != "UNKNOWN":
            raise TypedRefusal("UNKNOWN_REQUIRES_RECONCILE", idem_key)
        self.conn.execute(
            "UPDATE attempts SET state=?, result_json=?, updated_at=? WHERE idem_key=?",
            (state, json.dumps(result or {}, ensure_ascii=False, sort_keys=True), now_utc(), idem_key),
        )
        self._event(idem_key, row["mission_id"], row["work_order_id"], f"ATTEMPT_{state}", {"result": result or {}})
        self.conn.commit()
        return self.get_attempt(idem_key)

    def reconcile(self, idem_key: str, resolved_state: str, note: str = "") -> dict:
        if resolved_state not in ("EXITED", "INTERRUPTED", "NOT_APPLIED"):
            raise TypedRefusal("INVALID_RECONCILE_STATE", resolved_state)
        row = self.conn.execute("SELECT * FROM attempts WHERE idem_key=?", (idem_key,)).fetchone()
        if row is None:
            raise TypedRefusal("ATTEMPT_NOT_FOUND", idem_key)
        if row["state"] != "UNKNOWN":
            raise TypedRefusal("RECONCILE_ONLY_FOR_UNKNOWN", row["state"])
        self.conn.execute(
            "UPDATE attempts SET state=?, result_json=?, updated_at=? WHERE idem_key=?",
            (resolved_state, json.dumps({"reconciled": True, "note": note}, ensure_ascii=False, sort_keys=True), now_utc(), idem_key),
        )
        self._event(idem_key, row["mission_id"], row["work_order_id"], "ATTEMPT_RECONCILED", {"resolved_state": resolved_state, "note": note})
        self.conn.commit()
        return self.get_attempt(idem_key)

    def recover(self, mission_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM attempts WHERE mission_id=? AND state IN ('STARTED','INTERRUPTED','UNKNOWN') ORDER BY created_at",
            (mission_id,),
        ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def write_handoff(self, mission_id: str, work_order_id: str, from_seat: str, to_seat: str, payload: dict, idempotency_key: str) -> dict:
        hid = "HANDOFF-" + str(idempotency_key)
        row = self.conn.execute("SELECT * FROM handoffs WHERE handoff_id=?", (hid,)).fetchone()
        if row is not None:
            return self._handoff_dict(row)
        body = {
            "handoff_id": hid, "mission_id": mission_id, "work_order_id": work_order_id,
            "from_seat": from_seat, "to_seat": to_seat, "payload": payload,
            "idempotency_key": idempotency_key, "created_at_utc": now_utc(),
        }
        digest = "sha256:" + sha256_json(body)
        self.conn.execute(
            "INSERT INTO handoffs(handoff_id,mission_id,work_order_id,from_seat,to_seat,payload_json,digest,created_at) VALUES(?,?,?,?,?,?,?,?)",
            (hid, mission_id, work_order_id, from_seat, to_seat, json.dumps(payload, ensure_ascii=False, sort_keys=True), digest, body["created_at_utc"]),
        )
        self._event(idempotency_key, mission_id, work_order_id, "HANDOFF_WRITTEN", {"to": to_seat, "digest": digest})
        self.conn.commit()
        return self._handoff_dict(self.conn.execute("SELECT * FROM handoffs WHERE handoff_id=?", (hid,)).fetchone())

    def _handoff_dict(self, row: sqlite3.Row) -> dict:
        d = dict(row)
        d["payload"] = json.loads(d.pop("payload_json") or "{}")
        if "created_at" in d:
            d["created_at_utc"] = d.pop("created_at")
        if not d.get("idempotency_key"):
            d["idempotency_key"] = str(d["handoff_id"]).removeprefix("HANDOFF-")
        return d

    def verify_handoff(self, handoff: dict) -> bool:
        hid = handoff["handoff_id"]
        idem = handoff.get("idempotency_key") or hid.removeprefix("HANDOFF-")
        body = {
            "handoff_id": hid, "mission_id": handoff["mission_id"], "work_order_id": handoff["work_order_id"],
            "from_seat": handoff["from_seat"], "to_seat": handoff["to_seat"], "payload": handoff["payload"],
            "idempotency_key": idem, "created_at_utc": handoff["created_at_utc"],
        }
        return handoff.get("digest") == "sha256:" + sha256_json(body)

    def events_for(self, work_order_id: str) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM events WHERE work_order_id=? ORDER BY seq", (work_order_id,)).fetchall()
        return [dict(r) for r in rows]

    def close(self) -> None:
        self.conn.close()
