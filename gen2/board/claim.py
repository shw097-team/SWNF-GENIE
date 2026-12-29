# -*- coding: utf-8 -*-
"""READY claim, two-step AES claim, lease/epoch/fencing, heartbeat, reclaim (WP-04, AMBP §7.1-7.3)."""
from __future__ import annotations
import time
from typing import Any
from .contracts.common import BoardRefusal, digest_obj, sha256_text, refuse
from .contracts.adapters.aes_adapter import aes_mapping, bdu_id as compute_bdu_id
from . import graph

DEFAULT_ACTIVE_CAP = 3
CANARY_ACTIVE_CAP = 1
LEASE_TTL_SECONDS = 300.0
HEARTBEAT_MAX_INTERVAL = 60.0
LEASE_EXPIRY_NO_HEARTBEAT = 300.0


class ClaimManager:
    """Single-writer dispatcher-facing claim manager with idempotent two-step claim.

    Step A: obtain/replay ticket (task_id must equal card_id).
    Step B: AES issue_grant active-lease conflict is the sole winner authority.
    Only after grant + CARD_CLAIMED event are both present is dispatch allowed.
    """
    def __init__(self, events, port, board_id: str, now_fn=None,
                 active_cap: int = DEFAULT_ACTIVE_CAP, lease_seconds: float = LEASE_TTL_SECONDS):
        self.events = events
        self.port = port
        self.board_id = board_id
        self.now_fn = now_fn or time.time
        self.active_cap = active_cap
        self.lease_seconds = lease_seconds
        self._granted: dict[str, dict] = {}   # grant_id -> grant + card_id
        self._claim_keys: dict[str, dict] = {}  # claim_key -> grant_id
        self._claimed_events: set[str] = set()

    # ---- helpers ----
    def _card_meta(self, reduced: dict) -> dict:
        return {c.get("card_id"): c for c in reduced.get("draft", {}).get("cards", [])}

    def active_count(self, now_s: float | None = None) -> int:
        now_s = self.now_fn() if now_s is None else now_s
        active = set()
        for g in self.port.active_grants(now_s=now_s):
            active.add(g["grant_id"])
        for gid, info in self._granted.items():
            if gid not in active:
                chk = self.port.check_lease(lease_id=info["lease_id"], epoch=info["epoch"],
                                            fencing_token=info["fencing_token"], now_s=now_s)
                if chk.get("active"):
                    active.add(gid)
        return len(active)

    def _claim_event(self, card_id: str, grant: dict) -> dict:
        """Idempotently append CARD_CLAIMED for (grant_id, lease_id)."""
        eid = f"CARD_CLAIMED-{grant['grant_id']}"
        ev = self.events.append(
            self.board_id, "CARD_CLAIMED", "IOEL_DISPATCHER", "dispatcher-1",
            {"dispatch_unit_id": grant["dispatch_unit_id"], "grant_id": grant["grant_id"],
             "lease_id": grant["lease_id"], "fencing_token": grant["fencing_token"],
             "epoch": grant["epoch"], "attempt_no": grant["attempt_no"],
             "ticket_id": grant["ticket_id"], "lease_expires_at": grant["expires_at"]},
            card_id=card_id, scope="FORMAL", event_id=eid,
        ) if self.events else None
        if ev is not None:
            self._claimed_events.add(grant["grant_id"])
        return ev

    # ---- claim ----
    def claim(self, card_id: str, attempt_no: int, nonce: str, reduced: dict,
              now_s: float | None = None) -> dict:
        now_s = self.now_fn() if now_s is None else now_s
        cards = self._card_meta(reduced)
        card = cards.get(card_id)
        if card is None:
            refuse("CARD_NOT_FOUND", "claim", card_id, "card not found in board draft")
        if card.get("card_type") == "TRUE_GATE":
            refuse("TRUE_GATE_NOT_CLAIMABLE", "claim", card_id, "TRUE_GATE cards cannot be claimed")
        if reduced.get("board_state") != "ACTIVE":
            return {"claimed": False, "code": "BOARD_NOT_ACTIVE", "board_state": reduced.get("board_state")}
        cs = reduced["cards"].get(card_id, {})
        # Ready check (state may be READY/REWORK); recheck deps/gate/lease
        ready = {r["card_id"] for r in graph.compute_ready_set(reduced, allow_shadow=False)}
        if card_id not in ready:
            return {"claimed": False, "code": "CARD_NOT_READY", "state": cs.get("state")}
        if cs.get("lease"):
            return {"claimed": False, "code": "CARD_ALREADY_LEASED"}
        if self.active_count(now_s) >= self.active_cap:
            return {"claimed": False, "code": "ACTIVE_CAP_EXCEEDED", "active_count": self.active_count(now_s),
                    "cap": self.active_cap}
        contract_digest = digest_obj(card)
        claim_key = sha256_text(f"{self.board_id}|{card_id}|{contract_digest}|{attempt_no}")
        mapping = aes_mapping(self.board_id, card_id, contract_digest, attempt_no)
        ddu = mapping["dispatch_unit_id"]
        # Phase A: ticket
        ticket = self.port.issue_ticket(dispatch_unit_id=ddu, card_id=card_id,
                                        attempt_no=attempt_no, contract_digest=contract_digest, now_s=now_s)
        if ticket.get("task_id") != card_id:
            return {"claimed": False, "code": "TICKET_WRONG_CARD", "ticket": ticket}
        # Phase B: grant (sole winner authority)
        grant = self.port.issue_grant(ticket_id=ticket["ticket_id"], dispatch_unit_id=ddu,
                                      card_id=card_id, lane=mapping["lane_id"],
                                      attempt_no=attempt_no, now_s=now_s)
        if not grant.get("claimed"):
            code = grant.get("code", "CLAIM_LOST")
            if code in ("LANE_LEASE_CONFLICT", "TICKET_EXPIRED_OR_MISSING", "TICKET_WRONG_CARD"):
                code_out = "CLAIM_LOST" if code == "LANE_LEASE_CONFLICT" else code
            else:
                code_out = code
            return {"claimed": False, "code": code_out, "raw_code": code,
                    "dispatch_unit_id": ddu, "ticket_id": ticket["ticket_id"]}
        g = {k: grant[k] for k in ("grant_id", "lease_id", "fencing_token", "epoch",
                                   "dispatch_unit_id", "ticket_id", "attempt_no",
                                   "granted_at", "expires_at", "lane")}
        g["card_id"] = card_id
        self._granted[g["grant_id"]] = g
        self._claim_keys[claim_key] = g["grant_id"]
        ev = self._claim_event(card_id, g)
        return {"claimed": True, "code": "OK", "dispatch_unit_id": ddu,
                "ticket_id": ticket["ticket_id"], "grant_id": g["grant_id"],
                "lease_id": g["lease_id"], "fencing_token": g["fencing_token"],
                "epoch": g["epoch"], "attempt_no": attempt_no, "event": ev,
                "dispatchable": ev is not None, "bdu": mapping}

    def recover_pending_claim_events(self, reduced: dict | None = None) -> list[dict]:
        """Crash recovery: if grant committed but CARD_CLAIMED event missing, append it.
        Intermediate state never starts a worker until both exist."""
        recovered = []
        for gid, g in self._granted.items():
            if gid in self._claimed_events:
                continue
            chk = self.port.check_lease(lease_id=g["lease_id"], epoch=g["epoch"],
                                        fencing_token=g["fencing_token"], now_s=self.now_fn())
            if chk.get("active"):
                ev = self._claim_event(g["card_id"], g)
                if ev is not None:
                    recovered.append({"grant_id": gid, "event_id": ev["event_id"], "seq": ev["seq"]})
        return recovered

    # ---- heartbeat / reclaim / revoke ----
    def heartbeat(self, lease_id: str, epoch: int, fencing_token: str,
                  now_s: float | None = None) -> dict:
        now_s = self.now_fn() if now_s is None else now_s
        res = self.port.heartbeat(lease_id=lease_id, epoch=epoch, fencing_token=fencing_token, now_s=now_s)
        if not res.get("ok"):
            return res
        g = self._find_by_lease(lease_id)
        if g is not None:
            self.events.append(self.board_id, "LEASE_RENEWED", "IOEL_HEARTBEAT", "worker-1",
                               {"lease_id": lease_id, "epoch": epoch, "expires_at": res.get("expires_at")},
                               card_id=g["card_id"], scope="FORMAL")
        return res

    def _find_by_lease(self, lease_id: str) -> dict | None:
        for g in self._granted.values():
            if g["lease_id"] == lease_id:
                return g
        return None

    def reclaim_expired(self, now_s: float | None = None) -> list[dict]:
        now_s = self.now_fn() if now_s is None else now_s
        out = []
        for gid, g in list(self._granted.items()):
            chk = self.port.check_lease(lease_id=g["lease_id"], epoch=g["epoch"],
                                        fencing_token=g["fencing_token"], now_s=now_s)
            if not chk.get("active"):
                ev = self.events.append(self.board_id, "LEASE_EXPIRED", "IOEL_RECLAIM", "reclaimer-1",
                                        {"lease_id": g["lease_id"], "grant_id": gid,
                                         "epoch": g["epoch"], "reason": chk.get("code", "LEASE_EXPIRED"),
                                         "attempt_no": g["attempt_no"]},
                                        card_id=g["card_id"], scope="FORMAL")
                out.append({"grant_id": gid, "lease_id": g["lease_id"], "card_id": g["card_id"],
                            "code": chk.get("code"), "event_seq": ev["seq"]})
                self._granted.pop(gid, None)
        return out

    def revoke_lease(self, lease_id: str, reason: str, now_s: float | None = None) -> dict:
        now_s = self.now_fn() if now_s is None else now_s
        res = self.port.revoke_lease(lease_id=lease_id, reason=reason, now_s=now_s)
        g = self._find_by_lease(lease_id)
        if g is not None:
            self.events.append(self.board_id, "LEASE_EXPIRED", "PAVE_REVOCATION", "revoker-1",
                               {"lease_id": lease_id, "grant_id": g["grant_id"],
                                "epoch": g["epoch"], "reason": reason, "revoked": True},
                               card_id=g["card_id"], scope="FORMAL")
            self._granted.pop(g["grant_id"], None)
        return res

    def validate_submission_token(self, lease_id: str, epoch: int, fencing_token: str,
                                  now_s: float | None = None) -> dict:
        """Old worker late submission -> STALE_FENCING_TOKEN / LEASE_EXPIRED."""
        return self.port.check_lease(lease_id=lease_id, epoch=epoch,
                                     fencing_token=fencing_token, now_s=now_s)
