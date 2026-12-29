# -*- coding: utf-8 -*-
"""AES adapter boundary: single-card BDU mapping (AMBP 7.2.1), AES reconcile record format,
and an in-process AES-equivalent port used only for deterministic tests / S0 shadow dry-run.

Formal dispatch is DISABLED in this ticket (S0 only; S1/S2 flags off).
No AES workspace file is ever written by this module.
"""
from __future__ import annotations
import threading, time
from typing import Any
from ..common import BoardRefusal, digest_obj, sha256_text, refuse, FEATURE_FLAGS

AES_RECONCILE_SCHEMA = "AES-RECONCILE/1"
AES_RUNTIME_SOURCE = "AES_Workspace/AES/src/aes/orchestrator.py (read-only boundary; issue_ticket/issue_grant/lease)"


def bdu_id(board_id: str, card_id: str, contract_digest: str, attempt_no: int) -> str:
    return "BDU-" + sha256_text(f"{board_id}|{card_id}|{contract_digest}|{attempt_no}")[:24]


def plan_id(dispatch_unit_id: str) -> str:
    return "PLAN-" + sha256_text(dispatch_unit_id)[:24]


def lane_id(dispatch_unit_id: str) -> str:
    return "LANE-" + sha256_text(dispatch_unit_id)[:20]


def activation_id(dispatch_unit_id: str) -> str:
    return "ACT-" + sha256_text(dispatch_unit_id)[:24]


def aes_mapping(board_id: str, card_id: str, contract_digest: str, attempt_no: int) -> dict:
    bdu = bdu_id(board_id, card_id, contract_digest, attempt_no)
    return {
        "dispatch_unit_id": bdu,
        "mission_id": bdu,
        "plan_id": plan_id(bdu),
        "plan_revision": 1,
        "task_id": card_id,
        "lane_id": lane_id(bdu),
        "activation_id": activation_id(bdu),
        "single_task_plan": True,
    }


def formal_dispatch_enabled() -> bool:
    return bool(FEATURE_FLAGS.get("FORMAL_DISPATCH_ENABLED", False))


def aes_reconcile_record(*, scope: str, board_id: str, card_id: str, dispatch_unit_id: str,
                         lease_id: str, fencing_token: str, epoch: int, effect_id: str,
                         idempotency_key: str, action_digest: str, status: str,
                         receipt_ref: str = "") -> dict:
    if status not in ("APPLIED", "NOT_APPLIED", "UNKNOWN"):
        refuse("AES_RECORD_INVALID", "aes_adapter", effect_id, f"bad status {status}")
    return {
        "schema": AES_RECONCILE_SCHEMA,
        "scope": scope,
        "board_id": board_id, "card_id": card_id, "dispatch_unit_id": dispatch_unit_id,
        "lease_id": lease_id, "fencing_token": fencing_token, "epoch": epoch,
        "effect_id": effect_id, "idempotency_key": idempotency_key,
        "action_digest": action_digest, "status": status, "receipt_ref": receipt_ref,
        "claim_ceiling": "TEST_ENV_ONLY", "host_authenticity_verified": False,
    }


class ShadowAesPort:
    """S0 shadow port: records would-be calls, never issues real grants or effects."""
    def __init__(self):
        self.calls: list[dict] = []

    def issue_ticket(self, **kw):
        self.calls.append({"call": "issue_ticket", **kw})
        return {"dry_run": True, "shadow": True, "ticket_id": "SHADOW-TICKET", **kw}

    def issue_grant(self, **kw):
        self.calls.append({"call": "issue_grant", **kw})
        return {"dry_run": True, "shadow": True, "claimed": False, "code": "SHADOW_ONLY", **kw}

    def revoke_lease(self, **kw):
        self.calls.append({"call": "revoke_lease", **kw})
        return {"dry_run": True, "shadow": True, **kw}


class InProcessAesPort:
    """Deterministic AES-equivalent port for tests.

    - ticket carries task_id == card_id (single-card mission); adapter verifies.
    - issue_grant performs active-lease uniqueness per lane under a lock:
      exactly one concurrent caller for the same lane commits; others get CLAIM_LOST.
    - lease has epoch + fencing_token; heartbeat extends expiry; expiry/revocation
      invalidates tokens (STALE_FENCING_TOKEN / LEASE_EXPIRED).
    """
    def __init__(self, lease_seconds: float = 300.0, heartbeat_seconds: float = 60.0):
        self._lock = threading.RLock()
        self._tickets: dict[str, dict] = {}
        self._grants: dict[str, dict] = {}
        self._lane_active: dict[str, str] = {}  # lane_id -> grant_id
        self._lease_seq = 0
        self._grant_seq = 0
        self.lease_seconds = lease_seconds
        self.heartbeat_seconds = heartbeat_seconds

    def issue_ticket(self, *, dispatch_unit_id: str, card_id: str, attempt_no: int,
                     contract_digest: str, now_s: float | None = None) -> dict:
        now_s = time.time() if now_s is None else now_s
        with self._lock:
            for t in self._tickets.values():
                if (t["dispatch_unit_id"] == dispatch_unit_id and t["task_id"] == card_id
                        and t["attempt_no"] == attempt_no and t["expires_at"] > now_s and not t.get("consumed")):
                    return dict(t)
            self._lease_seq += 1
            tid = f"TICKET-{self._lease_seq:06d}-{sha256_text(dispatch_unit_id)[:8]}"
            t = {
                "ticket_id": tid, "task_id": card_id, "dispatch_unit_id": dispatch_unit_id,
                "attempt_no": attempt_no, "contract_digest": contract_digest,
                "issued_at": now_s, "expires_at": now_s + self.lease_seconds,
                "consumed": False,
            }
            self._tickets[tid] = t
            return dict(t)

    def issue_grant(self, *, ticket_id: str, dispatch_unit_id: str, card_id: str, lane: str,
                    attempt_no: int, now_s: float | None = None) -> dict:
        now_s = time.time() if now_s is None else now_s
        with self._lock:
            t = self._tickets.get(ticket_id)
            if t is None or t.get("consumed") or t["expires_at"] <= now_s:
                return {"claimed": False, "code": "TICKET_EXPIRED_OR_MISSING"}
            if t["task_id"] != card_id:
                return {"claimed": False, "code": "TICKET_WRONG_CARD"}
            if lane in self._lane_active:
                g = self._grants[self._lane_active[lane]]
                if g["expires_at"] > now_s and not g.get("revoked"):
                    return {"claimed": False, "code": "LANE_LEASE_CONFLICT"}
                # expired/revoked lane lease can be replaced; epoch increments
            self._grant_seq += 1
            gid = f"GRANT-{self._grant_seq:06d}-{sha256_text(dispatch_unit_id)[:8]}"
            prev_epoch = 0
            for old in self._grants.values():
                if old["card_id"] == card_id:
                    prev_epoch = max(prev_epoch, old["epoch"])
            lease = {
                "grant_id": gid, "lease_id": f"LEASE-{self._grant_seq:06d}",
                "dispatch_unit_id": dispatch_unit_id, "card_id": card_id, "lane": lane,
                "attempt_no": attempt_no, "epoch": prev_epoch + 1,
                "fencing_token": sha256_text(f"{gid}|{prev_epoch + 1}|{now_s}")[:32],
                "granted_at": now_s, "expires_at": now_s + self.lease_seconds,
                "heartbeat_at": now_s, "revoked": False, "ticket_id": ticket_id,
            }
            self._grants[gid] = lease
            self._lane_active[lane] = gid
            t["consumed"] = True
            return {"claimed": True, "code": "OK", **lease}

    def heartbeat(self, *, lease_id: str, epoch: int, fencing_token: str,
                  now_s: float | None = None) -> dict:
        now_s = time.time() if now_s is None else now_s
        with self._lock:
            g = self._find_grant(lease_id)
            if g is None:
                return {"ok": False, "code": "LEASE_NOT_FOUND"}
            if g["revoked"]:
                return {"ok": False, "code": "LEASE_REVOKED"}
            if g["expires_at"] <= now_s:
                return {"ok": False, "code": "LEASE_EXPIRED"}
            if g["epoch"] != epoch or g["fencing_token"] != fencing_token:
                return {"ok": False, "code": "STALE_FENCING_TOKEN"}
            g["heartbeat_at"] = now_s
            g["expires_at"] = now_s + self.lease_seconds
            return {"ok": True, "code": "OK", "expires_at": g["expires_at"]}

    def revoke_lease(self, *, lease_id: str, reason: str, now_s: float | None = None) -> dict:
        now_s = time.time() if now_s is None else now_s
        with self._lock:
            g = self._find_grant(lease_id)
            if g is None:
                return {"ok": False, "code": "LEASE_NOT_FOUND"}
            g["revoked"] = True
            g["revoked_at"] = now_s
            g["revoked_reason"] = reason
            return {"ok": True, "code": "OK", "lease_id": lease_id, "epoch": g["epoch"]}

    def check_lease(self, *, lease_id: str, epoch: int, fencing_token: str,
                    now_s: float | None = None) -> dict:
        now_s = time.time() if now_s is None else now_s
        with self._lock:
            g = self._find_grant(lease_id)
            if g is None:
                return {"active": False, "code": "LEASE_NOT_FOUND"}
            if g["revoked"]:
                return {"active": False, "code": "LEASE_REVOKED"}
            if g["expires_at"] <= now_s:
                return {"active": False, "code": "LEASE_EXPIRED"}
            if g["epoch"] != epoch:
                return {"active": False, "code": "STALE_FENCING_TOKEN"}
            if g["fencing_token"] != fencing_token:
                return {"active": False, "code": "STALE_FENCING_TOKEN"}
            return {"active": True, "code": "OK", "grant": dict(g)}

    def expire_lease(self, lease_id: str, now_s: float | None = None) -> dict:
        now_s = time.time() if now_s is None else now_s
        with self._lock:
            g = self._find_grant(lease_id)
            if g is None:
                return {"ok": False, "code": "LEASE_NOT_FOUND"}
            g["expires_at"] = min(g["expires_at"], now_s)
            return {"ok": True, "code": "OK", "lease_id": lease_id}

    def active_grants(self, board_id: str | None = None, now_s: float | None = None) -> list[dict]:
        now_s = time.time() if now_s is None else now_s
        with self._lock:
            out = []
            for g in self._grants.values():
                if g["revoked"] or g["expires_at"] <= now_s:
                    continue
                if board_id is not None and not g["dispatch_unit_id"].startswith("BDU-"):
                    continue
                out.append(dict(g))
            return out

    def get_grant(self, lease_id: str) -> dict | None:
        g = self._find_grant(lease_id)
        return dict(g) if g else None

    def _find_grant(self, lease_id: str) -> dict | None:
        for g in self._grants.values():
            if g["lease_id"] == lease_id:
                return g
        return None
