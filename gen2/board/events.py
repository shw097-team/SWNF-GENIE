# -*- coding: utf-8 -*-
"""Append-only Board event store adapter (AMBP §6). SHA-256 hash-chain log per board.

Canonical events would be written to AES append-only ledger; in S0 shadow they live in
scope=SHADOW namespace. This module implements the same envelope/digest/replay semantics
locally inside gen2 (no second authoritative DB: projection is derived-only).
"""
from __future__ import annotations
import json, os, threading
from pathlib import Path
from typing import Any
from .contracts.common import (digest_obj, now_iso, sha256_text, refuse, BoardRefusal)
from .contracts.models import EVENT_TYPES, validate_board_event

GENESIS = "0" * 64


class EventStore:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else None
        self._lock = threading.RLock()
        self._events: dict[str, list[dict]] = {}
        if self.path and self.path.exists():
            self._load()

    def _load(self) -> None:
        self._events.clear()
        if not self.path:
            return
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            ev = json.loads(line)
            self._events.setdefault(ev["board_id"], []).append(ev)

    def _persist(self, ev: dict) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(ev, ensure_ascii=False, sort_keys=True) + "\n")
                f.flush()
                os.fsync(f.fileno())

    def append(self, board_id: str, event_type: str, actor_role: str, actor_ref: str,
               payload: dict | None = None, *, card_id: str | None = None,
               scope: str = "SHADOW", occurred_at: str | None = None,
               event_id: str | None = None, nonce: str | None = None) -> dict:
        if event_type not in EVENT_TYPES:
            refuse("UNKNOWN_EVENT_TYPE", "events", str(board_id), f"event_type {event_type!r} not allowed")
        with self._lock:
            evs = self._events.setdefault(board_id, [])
            if event_id:
                for e in evs:
                    if e.get("event_id") == event_id:
                        return e  # idempotent replay
            seq = (evs[-1]["seq"] + 1) if evs else 1
            prev = evs[-1]["event_digest"] if evs else GENESIS
            body = {
                "event_id": event_id or ("EV-" + sha256_text(f"{board_id}|{seq}|{event_type}|{prev}|{now_iso()}|{nonce or ''}")[:20]),
                "board_id": board_id,
                "seq": seq,
                "event_type": event_type,
                "occurred_at": occurred_at or now_iso(),
                "actor_role": actor_role,
                "actor_ref": actor_ref,
                "payload": payload or {},
                "prev_event_digest": prev,
                "scope": scope,
                "claim_ceiling": "TEST_ENV_ONLY",
            }
            if card_id is not None:
                body["card_id"] = card_id
            body["event_digest"] = digest_obj(body)
            errs = validate_board_event(body)
            if errs:
                refuse("EVENT_INVALID", "events", str(board_id), "; ".join(errs))
            evs.append(body)
            self._persist(body)
            return dict(body)

    def events(self, board_id: str | None = None, scope: str | None = None, card_id: str | None = None) -> list[dict]:
        with self._lock:
            if board_id is not None:
                evs = list(self._events.get(board_id, []))
            else:
                evs = [e for lst in self._events.values() for e in lst]
            if scope is not None:
                evs = [e for e in evs if e.get("scope") == scope]
            if card_id is not None:
                evs = [e for e in evs if e.get("card_id") == card_id]
            return sorted(evs, key=lambda e: (e["board_id"], e["seq"]))

    def boards(self) -> list[str]:
        return sorted(self._events.keys())

    def event_root_digest(self, board_id: str) -> str:
        evs = self.events(board_id)
        return digest_obj([e["event_digest"] for e in evs])

    def verify_chain(self, board_id: str | None = None) -> dict:
        boards = [board_id] if board_id else self.boards()
        errors = []
        for b in boards:
            evs = self.events(b)
            prev = GENESIS
            for i, e in enumerate(evs):
                if e.get("seq") != i + 1:
                    errors.append(f"{b}: seq gap at {i}")
                if e.get("prev_event_digest") != prev:
                    errors.append(f"{b}: prev digest mismatch at seq {e.get('seq')}")
                body = {k: v for k, v in e.items() if k != "event_digest"}
                if e.get("event_digest") != digest_obj(body):
                    errors.append(f"{b}: event digest tampered at seq {e.get('seq')}")
                prev = e.get("event_digest")
        return {"ok": not errors, "errors": errors, "boards": boards}


# Compatibility alias for tests/consumers
InMemoryEventStore = EventStore
JsonlEventStore = EventStore


def event_store_for(workdir: str | Path, name: str = "shadow-events.jsonl", shadow: bool = True) -> EventStore:
    return EventStore(Path(workdir) / name)
