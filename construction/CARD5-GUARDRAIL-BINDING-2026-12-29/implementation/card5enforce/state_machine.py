from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .evidence_chain import EvidenceChain
from .util import digest_obj, now_utc, read_json, write_json

STATES = ("SHADOW", "CANARY", "FULL", "ROLLED_BACK", "LAPSED", "PETITION")

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "SHADOW": {"CANARY", "PETITION", "LAPSED"},
    "CANARY": {"FULL", "SHADOW", "PETITION", "LAPSED"},
    "FULL": {"ROLLED_BACK", "LAPSED"},
    "ROLLED_BACK": {"SHADOW", "FULL", "PETITION", "LAPSED"},
    "PETITION": {"SHADOW", "CANARY", "LAPSED"},
    "LAPSED": set(),  # terminal for this authorization; only a new Owner grant may renew
}


class StateMachine:
    def __init__(
        self,
        state_path: Path | str,
        *,
        chain: EvidenceChain | None = None,
        initial_state: str = "SHADOW",
    ):
        self.state_path = Path(state_path)
        self.chain = chain
        if self.state_path.exists():
            self.state = read_json(self.state_path)
        else:
            self.state = {
                "schema": "CARD5_FULL_ENFORCE_STATE_MACHINE/1",
                "ticket_id": "CARD5-GUARDRAIL-BINDING-2026-12-29-01",
                "claim_ceiling": "TEST_ENV_ONLY",
                "mode": initial_state,
                "full_enforce_enabled": initial_state == "FULL",
                "last_reason": "INITIALIZED",
                "created_at_utc": now_utc(),
                "updated_at_utc": now_utc(),
                "transition_count": 0,
                "history": [],
                "recovery_events_24h": [],
                "oscillation_limit": 2,
            }
            write_json(self.state_path, self.state)

    def _save(self) -> None:
        self.state["updated_at_utc"] = now_utc()
        write_json(self.state_path, self.state)

    def transition(
        self,
        new_state: str,
        reason: str,
        *,
        receipt: dict[str, Any] | None = None,
        allow_same: bool = False,
    ) -> dict[str, Any]:
        if new_state not in STATES:
            return {"ok": False, "error": "UNKNOWN_STATE", "new_state": new_state}
        old_state = self.state.get("mode", "SHADOW")
        if new_state == old_state and not allow_same:
            return {"ok": True, "noop": True, "mode": old_state, "reason": "SAME_STATE"}
        if new_state != old_state and new_state not in ALLOWED_TRANSITIONS.get(old_state, set()):
            event = {
                "event_type": "INVALID_TRANSITION_REJECTED",
                "from_state": old_state,
                "to_state": new_state,
                "reason": reason,
                "timestamp_utc": now_utc(),
            }
            if self.chain is not None:
                self.chain.append("INVALID_TRANSITION_REJECTED", event)
            return {"ok": False, "error": "INVALID_TRANSITION", **event}
        rec = {
            "schema": "CARD5_STATE_TRANSITION_RECEIPT/1",
            "from_state": old_state,
            "to_state": new_state,
            "reason": reason,
            "receipt": receipt or {},
            "timestamp_utc": now_utc(),
            "claim_ceiling": "TEST_ENV_ONLY",
        }
        rec["transition_digest"] = digest_obj(rec)
        self.state["mode"] = new_state
        self.state["full_enforce_enabled"] = new_state == "FULL"
        self.state["last_reason"] = reason
        self.state["last_transition_receipt"] = rec
        self.state["transition_count"] = int(self.state.get("transition_count", 0)) + 1
        self.state.setdefault("history", []).append({
            "from": old_state,
            "to": new_state,
            "reason": reason,
            "at_utc": rec["timestamp_utc"],
            "transition_digest": rec["transition_digest"],
        })
        self._save()
        if self.chain is not None:
            self.chain.append("STATE_TRANSITION", rec)
        return {"ok": True, "transition": rec, "mode": new_state}

    def recent_recoveries_count(self, now_dt) -> int:
        from .util import parse_dt
        count = 0
        for entry in self.state.get("recovery_events_24h", []):
            ts = parse_dt(entry.get("at_utc"))
            if ts is not None and (now_dt - ts).total_seconds() <= 24 * 3600:
                count += 1
        return count

    def record_recovery(self, now_dt, detail: dict[str, Any]) -> None:
        self.state.setdefault("recovery_events_24h", []).append({
            "at_utc": now_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "detail": detail,
        })
        self._save()

    def snapshot(self) -> dict[str, Any]:
        return json.loads(json.dumps(self.state))
