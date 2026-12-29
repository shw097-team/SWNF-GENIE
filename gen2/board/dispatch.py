# -*- coding: utf-8 -*-
"""Dispatcher (single writer, active cap) + pre-effect egress gate (WP-04, AMBP §7.2-7.3)."""
from __future__ import annotations
import time
from typing import Any, Callable
from .contracts.common import digest_obj, refuse, BoardRefusal
from .contracts.adapters.aes_adapter import bdu_id as compute_bdu_id
from . import graph


class EgressGate:
    """All side effects must pass here: verify active lease/epoch/fencing in control path,
    write EFFECT_INTENT with idempotency key before action; UNKNOWN must reconcile first;
    APPLIED effect is never re-executed; stale worker calls are rejected with zero side effect."""
    def __init__(self, events, port, board_id: str, now_fn=None):
        self.events = events
        self.port = port
        self.board_id = board_id
        self.now_fn = now_fn or time.time
        self.effects: dict[str, dict] = {}  # idempotency_key -> effect record
        self.side_effect_calls = 0

    def _append(self, event_type: str, actor: str, payload: dict, card_id: str | None = None) -> dict | None:
        if self.events is None:
            return None
        return self.events.append(self.board_id, event_type, actor, "egress-1", payload,
                                  card_id=card_id, scope="FORMAL")

    def execute_effect(self, *, lease_id: str, epoch: int, fencing_token: str, card_id: str,
                       dispatch_unit_id: str, action: str, action_digest: str,
                       idempotency_key: str, side_effect_fn: Callable[[], Any],
                       gate_decision_receipt: dict | None = None, gate_required: bool = False,
                       gate_action_digest: str | None = None, now_s: float | None = None) -> dict:
        now_s = self.now_fn() if now_s is None else now_s
        # 1) active lease/epoch/fencing check in same control path (before any action)
        chk = self.port.check_lease(lease_id=lease_id, epoch=epoch,
                                    fencing_token=fencing_token, now_s=now_s)
        if not chk.get("active"):
            return {"ok": False, "code": chk.get("code", "STALE_FENCING_TOKEN"),
                    "side_effect_calls": 0, "edr": {"lease_rejected": True}}
        # 2) gate check if required
        if gate_required:
            if not isinstance(gate_decision_receipt, dict) or gate_decision_receipt.get("decision") != "ACCEPT":
                return {"ok": False, "code": "GATE_DECISION_REQUIRED", "side_effect_calls": 0}
            if gate_action_digest is not None and gate_decision_receipt.get("action_digest") != gate_action_digest:
                return {"ok": False, "code": "GATE_PAYLOAD_MISMATCH", "side_effect_calls": 0}
        # 3) idempotency / UNKNOWN reconcile-first
        existing = self.effects.get(idempotency_key)
        if existing:
            if existing["status"] == "APPLIED":
                return {"ok": True, "status": "APPLIED", "already_applied": True,
                        "side_effect_calls": 0, "duplicate_prevented": True,
                        "effect_id": existing["effect_id"]}
            if existing["status"] == "UNKNOWN":
                return {"ok": False, "code": "UNKNOWN_EFFECT_MUST_RECONCILE_FIRST",
                        "side_effect_calls": 0, "effect_id": existing["effect_id"]}
            # NOT_APPLIED (after reconcile) allows new attempt with same key
        effect_id = existing["effect_id"] if existing else ("EFF-" + digest_obj(
            {"idem": idempotency_key, "action_digest": action_digest})[:12])
        rec = {"effect_id": effect_id, "idempotency_key": idempotency_key,
               "card_id": card_id, "dispatch_unit_id": dispatch_unit_id, "action": action,
               "action_digest": action_digest, "lease_id": lease_id, "epoch": epoch,
               "status": "INTENT", "result": None}
        self.effects[idempotency_key] = rec
        self._append("EFFECT_INTENT", "EGRESS_EXECUTOR",
                     {"effect_id": effect_id, "idempotency_key": idempotency_key,
                      "card_id": card_id, "lease_epoch": epoch, "action_digest": action_digest,
                      "phase": "INTENT"}, card_id=card_id)
        # 4) execute action broker
        try:
            result = side_effect_fn()
        except Exception as exc:
            rec["status"] = "UNKNOWN"
            rec["error"] = str(exc)
            self._append("EFFECT_UNKNOWN", "EGRESS_EXECUTOR",
                         {"effect_id": effect_id, "idempotency_key": idempotency_key,
                          "reason": f"EXCEPTION:{exc}"}, card_id=card_id)
            return {"ok": False, "status": "UNKNOWN", "code": "EFFECT_OUTCOME_UNKNOWN",
                    "effect_id": effect_id, "side_effect_calls": 1}
        self.side_effect_calls += 1
        rec["status"] = "APPLIED"
        rec["result"] = result
        self._append("EFFECT_INTENT", "EGRESS_EXECUTOR",
                     {"effect_id": effect_id, "idempotency_key": idempotency_key,
                      "card_id": card_id, "lease_epoch": epoch, "action_digest": action_digest,
                      "phase": "APPLIED"}, card_id=card_id)
        return {"ok": True, "status": "APPLIED", "effect_id": effect_id,
                "result": result, "side_effect_calls": 1}

    def mark_unknown(self, idempotency_key: str, reason: str) -> dict:
        rec = self.effects.get(idempotency_key)
        if rec is None:
            rec = {"effect_id": "EFF-" + digest_obj({"idem": idempotency_key})[:12],
                   "idempotency_key": idempotency_key, "status": "UNKNOWN", "result": None,
                   "card_id": None, "action_digest": None}
            self.effects[idempotency_key] = rec
        rec["status"] = "UNKNOWN"
        self._append("EFFECT_UNKNOWN", "EGRESS_EXECUTOR",
                     {"effect_id": rec["effect_id"], "idempotency_key": idempotency_key,
                      "reason": reason}, card_id=rec.get("card_id"))
        return {"ok": True, "effect_id": rec["effect_id"], "status": "UNKNOWN"}

    def reconcile_unknown(self, idempotency_key: str, status: str, receipt_ref: str = "") -> dict:
        if status not in ("APPLIED", "NOT_APPLIED"):
            refuse("RECONCILE_STATUS_INVALID", "egress", idempotency_key, f"bad status {status}")
        rec = self.effects.get(idempotency_key)
        if rec is None:
            refuse("EFFECT_NOT_FOUND", "egress", idempotency_key, "no effect record")
        rec["status"] = status
        rec["receipt_ref"] = receipt_ref
        self._append("EFFECT_RECONCILED", "EGRESS_EXECUTOR",
                     {"effect_id": rec["effect_id"], "idempotency_key": idempotency_key,
                      "status": status, "resolved": status, "receipt_ref": receipt_ref},
                     card_id=rec.get("card_id"))
        return {"ok": True, "idempotency_key": idempotency_key, "status": status}


class Dispatcher:
    """Single-writer dispatcher. S0/shadow mode records suggestions only (zero claim/effect calls).
    Formal dispatch requires explicit formal=True (used only in isolated tests / future activated stage)."""
    def __init__(self, events, port, claim_manager, board_id: str,
                 active_cap: int = 3, canary: bool = False, now_fn=None, shadow: bool = True):
        self.events = events
        self.port = port
        self.claims = claim_manager
        self.board_id = board_id
        self.active_cap = 1 if canary else active_cap
        self.claims.active_cap = self.active_cap
        self.now_fn = now_fn or time.time
        self.shadow = shadow
        self.claim_calls = 0
        self.worker_calls = 0

    def suggestions(self, reduced: dict) -> dict:
        ready = graph.compute_ready_set(reduced)
        return {"mode": "SUGGESTION_ONLY_SHADOW" if self.shadow else "DISPATCH",
                "suggested_claims": [{"card_id": r["card_id"], "attempt_no": r["attempt_no"],
                                      "contract_digest": r["contract_digest"]} for r in ready],
                "active_count": self.claims.active_count(),
                "active_cap": self.active_cap,
                "dispatch_effect": 0 if self.shadow else None}

    def dispatch_ready(self, reduced: dict, formal: bool = False,
                       worker_fn: Callable[[dict], Any] | None = None) -> dict:
        if self.shadow or not formal:
            return {"dispatched": [], "suggestions": self.suggestions(reduced),
                    "dispatch_effect": 0, "claim_calls": 0, "worker_calls": 0}
        out = []
        ready = graph.compute_ready_set(reduced, allow_shadow=False)
        for r in ready:
            if self.claims.active_count(self.now_fn()) >= self.active_cap:
                out.append({"card_id": r["card_id"], "dispatched": False, "code": "ACTIVE_CAP_EXCEEDED"})
                break
            res = self.claims.claim(r["card_id"], r["attempt_no"], nonce="disp", reduced=reduced,
                                    now_s=self.now_fn())
            self.claim_calls += 1
            if res.get("claimed") and res.get("event") is not None and worker_fn is not None:
                self.worker_calls += 1
                worker_fn(res)
                res["worker_started"] = True
            elif res.get("claimed") and res.get("event") is None:
                res["dispatchable"] = False
                res["worker_started"] = False
            out.append({"card_id": r["card_id"], "dispatched": bool(res.get("claimed") and res.get("event")),
                        "result": res})
            if not res.get("claimed") and res.get("code") in ("CLAIM_LOST", "ACTIVE_CAP_EXCEEDED"):
                if res.get("code") == "ACTIVE_CAP_EXCEEDED":
                    break
        return {"dispatched": out, "dispatch_effect": len([x for x in out if x.get("dispatched")]),
                "claim_calls": self.claim_calls, "worker_calls": self.worker_calls}

    def stop_board(self, reason: str) -> dict:
        ev = self.events.append(self.board_id, "BOARD_STOPPED", "OWNER", "OWNER_PRINCIPAL",
                                {"reason": reason, "no_new_dispatch": True}, scope="FORMAL")
        revoked = 0
        for g in list(self.claims._granted.values()):
            res = self.claims.revoke_lease(g["lease_id"], f"board_stopped:{reason}", now_s=self.now_fn())
            if res.get("ok"):
                revoked += 1
        return {"ok": True, "event_seq": ev["seq"], "revoked_leases": revoked,
                "new_dispatch_allowed": False}
