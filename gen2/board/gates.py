# -*- coding: utf-8 -*-
"""TRUE_GATE service, domain policy pack (core six), GateAddendum and EvidenceBinding (WP-05).

Fail-closed: GateService always requires a trusted entry verifier. Default is FailClosedVerifier
which refuses every decision. Plain text / comments / env vars can never approve.
Synthetic test principals are TEST_ONLY and only accepted by SyntheticTestVerifier in tests.
"""
from __future__ import annotations
import copy, json, secrets, time
from pathlib import Path
from typing import Any
from .contracts.common import (BoardRefusal, digest_obj, now_iso, parse_iso, refuse,
                               sha256_file, POLICY_SOURCE_DATE)
from .contracts.models import (GATE_CATEGORIES, UNKNOWN_RISK, validate_gate_decision,
                               validate_evidence_binding)
from . import graph

POLICY_DIR = Path(__file__).resolve().parent.parent / "policies"
DOMAIN_POLICY_FILE = POLICY_DIR / "domain-policy-core6-1.0.0.json"
SHADOW_POLICY_FILE = POLICY_DIR / "SHADOW-BOARD-1.json"
OBSERVABILITY_POLICY_FILE = POLICY_DIR / "OBSERVABILITY-1.json"
PINNED_SHADOW_SHA = "9299043802c3637811d462027018b72c33f53d1bbc86b17fd685625cd991fdc6"
PINNED_OBSERVABILITY_SHA = "3b8ed209784cd10b2291b67cd0a0633f893e99cf15f1418efb27d80cf8d57622"


def load_policy_pack(path: str | Path | None = None) -> dict:
    p = Path(path) if path else DOMAIN_POLICY_FILE
    if not p.exists():
        refuse("POLICY_PACK_MISSING", "gates", str(p), "domain policy pack not found")
    pack = json.loads(p.read_text(encoding="utf-8"))
    pack["digest"] = sha256_file(p)
    pack["path"] = str(p)
    if pack.get("core_six_categories") != list(GATE_CATEGORIES):
        refuse("POLICY_PACK_INVALID", "gates", str(p), "core six categories mismatch AMBP §8.2")
    return pack


def load_shadow_policy() -> dict:
    if not SHADOW_POLICY_FILE.exists():
        refuse("SHADOW_POLICY_MISSING", "gates", str(SHADOW_POLICY_FILE), "SHADOW-BOARD/1 missing")
    actual = sha256_file(SHADOW_POLICY_FILE)
    if actual != PINNED_SHADOW_SHA:
        refuse("SHADOW_POLICY_DIGEST_MISMATCH", "gates", str(SHADOW_POLICY_FILE),
               f"expected {PINNED_SHADOW_SHA}, got {actual}")
    return {"policy": json.loads(SHADOW_POLICY_FILE.read_text(encoding="utf-8")),
            "digest": actual, "path": str(SHADOW_POLICY_FILE)}


def load_observability_policy() -> dict:
    actual = sha256_file(OBSERVABILITY_POLICY_FILE)
    if actual != PINNED_OBSERVABILITY_SHA:
        refuse("OBSERVABILITY_POLICY_DIGEST_MISMATCH", "gates", str(OBSERVABILITY_POLICY_FILE),
               f"expected {PINNED_OBSERVABILITY_SHA}, got {actual}")
    return {"policy": json.loads(OBSERVABILITY_POLICY_FILE.read_text(encoding="utf-8")),
            "digest": actual, "path": str(OBSERVABILITY_POLICY_FILE)}


def classify_action(pack: dict, action: str) -> str:
    """Map raw action or action_class to known class, or UNKNOWN_RISK (fail-closed)."""
    if action in pack.get("known_action_classes", []):
        return action
    cat = (pack.get("actions") or {}).get(action)
    if cat in GATE_CATEGORIES:
        return cat
    return UNKNOWN_RISK


def check_action_gate_requirement(pack: dict, manifest: dict, action: str) -> dict:
    """Evaluate whether an action needs a true gate and whether the board table lists it."""
    cat = classify_action(pack, action)
    if cat in ("read_only", "local_reversible_write"):
        return {"action": action, "category": cat, "requires_gate": False, "allowed": True}
    if cat == UNKNOWN_RISK:
        return {"action": action, "category": UNKNOWN_RISK, "requires_gate": True,
                "allowed": False, "unknown_risk": True, "fail_closed": True,
                "gate_addendum_required": True}
    table = (manifest or {}).get("true_gate_table", [])
    matches = [g for g in table if isinstance(g, dict) and g.get("action_class") == cat]
    if not matches:
        return {"action": action, "category": cat, "requires_gate": True, "allowed": False,
                "gate_missing_in_table": True, "fail_closed": True,
                "gate_addendum_required": True}
    return {"action": action, "category": cat, "requires_gate": True, "allowed": False,
            "gate_id": matches[0].get("gate_id"), "table_match": True,
            "requires_fresh_owner_decision": True}


# ---------------- Trusted entry verification (fail-closed) ----------------
class TrustedEntryVerifier:
    """Base verifier. Real deployment must supply a trusted OS/host-backed implementation."""
    trusted = False
    def verify_gate_decision(self, decision: dict) -> bool:
        return False
    def verify_activation(self, decision: dict) -> bool:
        return False


class FailClosedVerifier(TrustedEntryVerifier):
    trusted = False


class SyntheticTestVerifier(TrustedEntryVerifier):
    """TEST_ONLY synthetic principal for unit tests. Receipts MUST carry test_only=True;
    not a real credential and never a valid production trusted entry."""
    trusted = True
    def __init__(self, principal: str = "OWNER_PRINCIPAL_TEST_ONLY"):
        self.principal = principal
        self.test_only = True
    def _ok_receipt(self, ar: Any) -> bool:
        return (isinstance(ar, dict) and ar.get("test_only") is True
                and ar.get("trusted_entry") == "SYNTHETIC_TEST_ENTRY"
                and ar.get("receipt_type") == "TEST_AUTH_RECEIPT"
                and ar.get("principal") == self.principal
                and ar.get("registered") is True)
    def verify_gate_decision(self, decision: dict) -> bool:
        return self._ok_receipt(decision.get("auth_receipt"))
    def verify_activation(self, decision: dict) -> bool:
        return self._ok_receipt(decision.get("auth_receipt"))


def make_test_auth_receipt(verifier: SyntheticTestVerifier, nonce: str) -> dict:
    """Only for tests; includes TEST_ONLY marker and nonce binding."""
    if not isinstance(verifier, SyntheticTestVerifier):
        refuse("TEST_RECEIPT_REQUIRES_SYNTHETIC_VERIFIER", "gates", "auth", "only synthetic test verifier")
    return {"receipt_type": "TEST_AUTH_RECEIPT", "trusted_entry": "SYNTHETIC_TEST_ENTRY",
            "principal": verifier.principal, "registered": True, "test_only": True, "nonce": nonce,
            "claim_ceiling": "TEST_ENV_ONLY"}


class GateService:
    def __init__(self, events, board_id: str, verifier: TrustedEntryVerifier | None = None,
                 now_fn=None, default_ttl_seconds: int = 3600):
        self.events = events
        self.board_id = board_id
        # Real gate cannot be disabled; default verifier refuses everything.
        self.verifier: TrustedEntryVerifier = verifier if verifier is not None else FailClosedVerifier()
        self.now_fn = now_fn or time.time
        self.default_ttl_seconds = default_ttl_seconds
        self.gates: dict[str, dict] = {}
        self.addenda: dict[str, dict] = {}
        self.used_nonces: set[str] = set()
        self.effect_count = 0  # prepare/decision never have external side effects

    # -------- TRUE_GATE card cannot be claimed --------
    @staticmethod
    def assert_not_claimable(card: dict) -> None:
        if card.get("card_type") == "TRUE_GATE":
            refuse("TRUE_GATE_NOT_CLAIMABLE", "gates", str(card.get("card_id")), "TRUE_GATE cards cannot be claimed")

    # -------- Prepare (evidence only, zero external side effect) --------
    def prepare_gate(self, gate_id: str, action_class: str, payload: dict, evidence: dict,
                     gate_version: int = 1, ttl_seconds: int | None = None) -> dict:
        if action_class not in GATE_CATEGORIES:
            refuse("UNKNOWN_RISK_FAIL_CLOSED", "gates", str(gate_id),
                   f"action_class {action_class!r} not in core six; open GateAddendum")
        now = self.now_fn()
        expires_at = now + (ttl_seconds if ttl_seconds is not None else self.default_ttl_seconds)
        action_digest = digest_obj(payload)
        nonce = secrets.token_hex(16)
        ev = self.events.append(self.board_id, "GATE_PREPARED", "LAFE_PREPARE", "gate-prepare-1",
                                {"gate_id": gate_id, "gate_version": gate_version, "action_class": action_class,
                                 "action_digest": action_digest, "payload": copy.deepcopy(payload),
                                 "evidence": copy.deepcopy(evidence), "expires_at": expires_at,
                                 "nonce": nonce, "side_effect": 0}, card_id=gate_id, scope="SHADOW")
        rec = {
            "gate_id": gate_id, "gate_version": gate_version, "board_id": self.board_id,
            "action_class": action_class, "payload": copy.deepcopy(payload),
            "action_digest": action_digest, "evidence": copy.deepcopy(evidence),
            "prepared_at": now, "expires_at": expires_at, "nonce": nonce,
            "state": "AWAITING_OWNER", "consumed": False, "decision": None,
            "prepared_event_seq": ev["seq"], "side_effect": 0,
        }
        self.gates[gate_id] = rec
        return {"gate_id": gate_id, "gate_version": gate_version, "action_digest": action_digest,
                "expires_at": expires_at, "state": "AWAITING_OWNER", "side_effect": 0,
                "preferred_payload": copy.deepcopy(payload)}

    # -------- Fresh payload-bound single-use owner decision --------
    def decide_gate(self, decision: dict, now: float | None = None) -> dict:
        errs = validate_gate_decision(decision)
        if errs:
            refuse("GATE_DECISION_SCHEMA_INVALID", "gates", str(decision.get("gate_id")),
                   "; ".join(errs))
        now = self.now_fn() if now is None else now
        gate_id = decision["gate_id"]
        rec = self.gates.get(gate_id)
        if rec is None:
            refuse("GATE_NOT_PREPARED", "gates", gate_id, "no prepared gate with this id")
        # trusted entry verification (fail-closed); text/comment cannot satisfy
        if not self.verifier.verify_gate_decision(decision):
            refuse("GATE_NO_TRUSTED_ENTRY", "gates", gate_id,
                   "decision lacks a verified trusted-entry auth receipt (fail-closed)")
        if decision.get("board_id") != self.board_id or rec["board_id"] != self.board_id:
            refuse("GATE_BOARD_MISMATCH", "gates", gate_id, "decision board mismatch")
        if decision.get("gate_version") != rec["gate_version"]:
            refuse("GATE_VERSION_MISMATCH", "gates", gate_id, "gate_version mismatch")
        if rec["state"] != "AWAITING_OWNER" or rec["consumed"]:
            refuse("GATE_ALREADY_DECIDED", "gates", gate_id, "gate already decided/consumed")
        if now > rec["expires_at"]:
            rec["state"] = "EXPIRED"
            self.events.append(self.board_id, "GATE_DECIDED", "SYSTEM", "gate-expiry",
                               {"gate_id": gate_id, "gate_version": rec["gate_version"],
                                "decision": "EXPIRED", "side_effect": 0}, card_id=gate_id, scope="SHADOW")
            refuse("GATE_EXPIRED", "gates", gate_id, "gate expired; create new gate version")
        if decision["action_digest"] != rec["action_digest"]:
            refuse("GATE_PAYLOAD_MISMATCH", "gates", gate_id,
                   "decision action_digest does not match prepared payload (price/recipient/scope changed)")
        nonce = decision.get("nonce")
        if not nonce or nonce in self.used_nonces:
            refuse("GATE_REPLAY_REJECTED", "gates", gate_id, "replayed or missing nonce")
        # Single-use consumption
        self.used_nonces.add(nonce)
        rec["consumed"] = True
        rec["state"] = "OWNER_ACCEPTED" if decision["decision"] == "ACCEPT" else "OWNER_REJECTED"
        rec["decision"] = copy.deepcopy(decision)
        receipt = {
            "receipt_type": "GateDecisionReceipt/1",
            "gate_id": gate_id, "gate_version": rec["gate_version"], "board_id": self.board_id,
            "action_digest": rec["action_digest"], "decision": decision["decision"],
            "decided_by": decision["decided_by"], "decided_at": decision["decided_at"],
            "nonce": nonce, "auth_receipt": copy.deepcopy(decision["auth_receipt"]),
            "test_only": bool((decision.get("auth_receipt") or {}).get("test_only") is True),
            "consumed": True,
        }
        receipt["receipt_digest"] = digest_obj(receipt)
        self.events.append(self.board_id, "GATE_DECIDED", "OWNER", decision["decided_by"],
                           {"gate_id": gate_id, "gate_version": rec["gate_version"],
                            "decision": decision["decision"], "action_digest": rec["action_digest"],
                            "receipt": receipt, "side_effect": 0}, card_id=gate_id, scope="SHADOW")
        return {"ok": True, "gate_id": gate_id, "decision": decision["decision"],
                "receipt": receipt, "state": rec["state"], "side_effect": 0}

    def current_decision_receipt(self, gate_id: str) -> dict | None:
        rec = self.gates.get(gate_id)
        if not rec or rec["state"] != "OWNER_ACCEPTED" or not rec.get("decision"):
            return None
        return {"gate_id": gate_id, "gate_version": rec["gate_version"],
                "action_digest": rec["action_digest"], "decision": "ACCEPT",
                "nonce": rec["decision"]["nonce"], "receipt_digest": None}

    # -------- GateAddendum (out-of-table / unknown risk action) --------
    def propose_addendum(self, card_id: str, action_digest: str, rule_ref: str,
                         missing_gate: str, requested_action_class: str | None = None) -> dict:
        if requested_action_class not in GATE_CATEGORIES:
            action_class = "scope_budget_expansion"
        else:
            action_class = requested_action_class
        addendum_id = "GA-" + digest_obj({"board": self.board_id, "card": card_id,
                                          "action_digest": action_digest, "rule_ref": rule_ref})[:12]
        gate_id = "G-ADD-" + addendum_id[3:]
        prev_version = max([r.get("gate_version", 0) for r in self.gates.values()
                            if r.get("gate_id") == gate_id] or [0])
        self.events.append(self.board_id, "GATE_ADDENDUM_PROPOSED", "IOEL_DISPATCHER", "dispatcher-1",
                           {"addendum_id": addendum_id, "card_id": card_id,
                            "action_digest": action_digest, "rule_ref": rule_ref,
                            "missing_gate": missing_gate, "action_class": action_class,
                            "gate_id": gate_id, "gate_version": prev_version + 1,
                            "side_effect": 0, "card_dispatch_stopped": True},
                           card_id=card_id, scope="SHADOW")
        rec = {
            "addendum_id": addendum_id, "board_id": self.board_id, "card_id": card_id,
            "action_digest": action_digest, "rule_ref": rule_ref, "missing_gate": missing_gate,
            "action_class": action_class, "gate_id": gate_id,
            "gate_version": prev_version + 1, "state": "AWAITING_OWNER",
            "addendum_decision": None, "action_decision": None, "action_decision_receipt": None,
            "side_effect": 0, "used_nonces": set(),
        }
        self.addenda[addendum_id] = rec
        return {"addendum_id": addendum_id, "gate_id": gate_id, "gate_version": rec["gate_version"],
                "state": "AWAITING_OWNER", "side_effect": 0, "card_dispatch_stopped": True,
                "requires_addendum_decision": True, "requires_fresh_action_decision": True}

    def _verify_addendum_decision(self, rec: dict, decision: dict, expected_action_digest: str | None = None) -> None:
        errs = validate_gate_decision(decision)
        if errs:
            refuse("GATE_DECISION_SCHEMA_INVALID", "gates", rec["addendum_id"], "; ".join(errs))
        if not self.verifier.verify_gate_decision(decision):
            refuse("GATE_NO_TRUSTED_ENTRY", "gates", rec["gate_id"], "addendum decision lacks trusted entry")
        if decision.get("board_id") != self.board_id:
            refuse("GATE_BOARD_MISMATCH", "gates", rec["gate_id"], "board mismatch")
        if decision.get("action_digest") != (expected_action_digest or rec["action_digest"]):
            refuse("GATE_PAYLOAD_MISMATCH", "gates", rec["gate_id"], "action_digest mismatch")
        nonce = decision.get("nonce")
        if not nonce or nonce in self.used_nonces or nonce in rec["used_nonces"]:
            refuse("GATE_REPLAY_REJECTED", "gates", rec["gate_id"], "replayed/missing nonce")
        rec["used_nonces"].add(nonce)
        self.used_nonces.add(nonce)

    def decide_addendum(self, addendum_id: str, decision: dict, now: float | None = None) -> dict:
        rec = self.addenda.get(addendum_id)
        if rec is None:
            refuse("ADDENDUM_NOT_FOUND", "gates", addendum_id, "addendum not found")
        if rec["addendum_decision"] is not None:
            refuse("ADDENDUM_ALREADY_DECIDED", "gates", addendum_id, "addendum already decided")
        if rec["state"] != "AWAITING_OWNER":
            refuse("ADDENDUM_NOT_AWAITING", "gates", addendum_id, f"state={rec['state']}")
        self._verify_addendum_decision(rec, decision, rec["action_digest"])
        rec["addendum_decision"] = copy.deepcopy(decision)
        if decision["decision"] == "REJECT":
            rec["state"] = "REJECTED"
            self.events.append(self.board_id, "GATE_ADDENDUM_DECIDED", "OWNER", decision["decided_by"],
                               {"addendum_id": addendum_id, "gate_id": rec["gate_id"],
                                "decision": "REJECT", "card_id": rec["card_id"], "side_effect": 0},
                               card_id=rec["card_id"], scope="SHADOW")
            return {"ok": True, "addendum_accepted": False, "card_cancelled": True,
                    "unlocked": False, "side_effect": 0}
        # ACCEPT addendum -> BoardRevision + GATE_ADDED; gate still AWAITING_OWNER for fresh action decision
        rec["state"] = "ACCEPTED_AWAITING_ACTION_DECISION"
        self.events.append(self.board_id, "GATE_ADDENDUM_DECIDED", "OWNER", decision["decided_by"],
                           {"addendum_id": addendum_id, "gate_id": rec["gate_id"],
                            "decision": "ACCEPT", "receipt": {"action_digest": rec["action_digest"]},
                            "side_effect": 0}, card_id=rec["card_id"], scope="SHADOW")
        self.events.append(self.board_id, "BOARD_REVISION_ACCEPTED", "OWNER", decision["decided_by"],
                           {"revision": f"addendum:{addendum_id}", "adds_gate": rec["gate_id"],
                            "scope_only_add_gate": True}, scope="SHADOW")
        self.events.append(self.board_id, "GATE_ADDED", "PAVE", "gate-addendum",
                           {"gate_id": rec["gate_id"], "gate_version": rec["gate_version"],
                            "action_class": rec["action_class"], "state": "AWAITING_OWNER",
                            "addendum_id": addendum_id}, card_id=rec["gate_id"], scope="SHADOW")
        gate_rec = {
            "gate_id": rec["gate_id"], "gate_version": rec["gate_version"], "board_id": self.board_id,
            "action_class": rec["action_class"], "payload": {"action_digest": rec["action_digest"]},
            "action_digest": rec["action_digest"], "evidence": {"addendum_id": addendum_id},
            "prepared_at": self.now_fn(), "expires_at": self.now_fn() + self.default_ttl_seconds,
            "nonce": secrets.token_hex(16), "state": "AWAITING_OWNER", "consumed": False,
            "decision": None, "from_addendum": addendum_id, "side_effect": 0,
        }
        self.gates[rec["gate_id"]] = gate_rec
        return {"ok": True, "addendum_accepted": True, "action_decision_required": True,
                "gate_id": rec["gate_id"], "gate_version": rec["gate_version"],
                "unlocked": False, "side_effect": 0}

    def decide_addendum_action(self, addendum_id: str, decision: dict) -> dict:
        rec = self.addenda.get(addendum_id)
        if rec is None:
            refuse("ADDENDUM_NOT_FOUND", "gates", addendum_id, "addendum not found")
        if rec["action_decision"] is not None:
            refuse("ACTION_ALREADY_DECIDED", "gates", addendum_id, "action decision already recorded")
        if rec["addendum_decision"] is None or rec["state"] not in ("ACCEPTED_AWAITING_ACTION_DECISION",):
            refuse("ADDENDUM_DECISION_REQUIRED", "gates", addendum_id,
                   "addendum must be accepted before action decision can unlock")
        if rec["addendum_decision"]["decision"] != "ACCEPT":
            refuse("ADDENDUM_REJECTED", "gates", addendum_id, "addendum rejected")
        errs = validate_gate_decision(decision)
        if errs:
            refuse("GATE_DECISION_SCHEMA_INVALID", "gates", addendum_id, "; ".join(errs))
        if not self.verifier.verify_gate_decision(decision):
            refuse("GATE_NO_TRUSTED_ENTRY", "gates", addendum_id, "action decision lacks trusted entry")
        if decision.get("gate_id") != rec["gate_id"]:
            refuse("GATE_ID_MISMATCH", "gates", addendum_id, "action decision gate_id mismatch")
        if decision.get("board_id") != self.board_id:
            refuse("GATE_BOARD_MISMATCH", "gates", addendum_id, "board mismatch")
        if decision.get("action_digest") != rec["action_digest"]:
            refuse("GATE_PAYLOAD_MISMATCH", "gates", addendum_id, "action digest mismatch")
        nonce = decision.get("nonce")
        if not nonce or nonce in self.used_nonces:
            refuse("GATE_REPLAY_REJECTED", "gates", addendum_id, "replayed/missing nonce")
        self.used_nonces.add(nonce)
        rec["action_decision"] = copy.deepcopy(decision)
        rec["used_nonces"].add(nonce)
        if decision["decision"] != "ACCEPT":
            rec["state"] = "ACTION_REJECTED"
            return {"ok": True, "unlocked": False, "side_effect": 0, "action_rejected": True}
        rec["state"] = "UNLOCKED"
        receipt = {"receipt_type": "GateDecisionReceipt/1", "gate_id": rec["gate_id"],
                   "gate_version": rec["gate_version"], "action_digest": rec["action_digest"],
                   "decision": "ACCEPT", "decided_by": decision["decided_by"],
                   "decided_at": decision["decided_at"], "nonce": nonce,
                   "auth_receipt": copy.deepcopy(decision["auth_receipt"]),
                   "addendum_id": addendum_id, "test_only": bool((decision.get("auth_receipt") or {}).get("test_only") is True)}
        receipt["receipt_digest"] = digest_obj(receipt)
        rec["action_decision_receipt"] = receipt
        self.events.append(self.board_id, "GATE_DECIDED", "OWNER", decision["decided_by"],
                           {"gate_id": rec["gate_id"], "gate_version": rec["gate_version"],
                            "decision": "ACCEPT", "action_digest": rec["action_digest"],
                            "receipt": receipt, "addendum_id": addendum_id, "side_effect": 0},
                           card_id=rec["gate_id"], scope="SHADOW")
        return {"ok": True, "unlocked": True, "receipt": receipt, "side_effect": 0}

    def addendum_unlocked(self, addendum_id: str) -> bool:
        rec = self.addenda.get(addendum_id)
        return bool(rec and rec["state"] == "UNLOCKED"
                    and rec.get("addendum_decision", {}).get("decision") == "ACCEPT"
                    and rec.get("action_decision", {}).get("decision") == "ACCEPT")


# ---------------- EvidenceBinding & invalidation ----------------
class EvidenceService:
    def __init__(self, events, board_id: str, now_fn=None):
        self.events = events
        self.board_id = board_id
        self.now_fn = now_fn or time.time
        self.bindings: dict[str, dict] = {}
        self.card_current: dict[str, str] = {}
        self.invalidated_bindings: set[str] = set()
        self.invalidated_receipts: set[str] = set()
        self._seq = 0

    def bind_evidence(self, card_id: str, *, subject_digest: str, oracle_id: str,
                      oracle_version: str, tool_versions: dict, source_refs: list[str],
                      source_as_of: str, ttl_seconds: int = 86400) -> dict:
        self._seq += 1
        binding_id = f"EB-{self._seq:04d}-" + digest_obj({"card": card_id, "subject": subject_digest,
                                                          "oracle": oracle_id, "v": oracle_version})[:8]
        now = self.now_fn()
        binding = {
            "binding_id": binding_id, "card_id": card_id, "subject_digest": subject_digest,
            "oracle_id": oracle_id, "oracle_version": oracle_version,
            "tool_versions": copy.deepcopy(tool_versions), "source_refs": list(source_refs),
            "source_as_of": source_as_of, "ttl_seconds": int(ttl_seconds),
            "bound_at": now, "expires_at": now + int(ttl_seconds),
        }
        binding["binding_digest"] = digest_obj(binding)
        errs = validate_evidence_binding(binding)
        if errs:
            refuse("EVIDENCE_BINDING_INVALID", "gates", card_id, "; ".join(errs))
        self.bindings[binding_id] = binding
        self.card_current[card_id] = binding_id
        self.events.append(self.board_id, "EVIDENCE_BOUND", "PAVE", "evidence-service",
                           {"binding_id": binding_id, "binding_digest": binding["binding_digest"],
                            "card_id": card_id, "subject_digest": subject_digest,
                            "oracle_id": oracle_id, "oracle_version": oracle_version,
                            "tool_versions": copy.deepcopy(tool_versions)},
                           card_id=card_id, scope="SHADOW")
        return copy.deepcopy(binding)

    def check_freshness(self, binding_id: str, *, now: float | None = None,
                        current_versions: dict | None = None) -> dict:
        if binding_id in self.invalidated_bindings:
            return {"valid": False, "code": "EVIDENCE_INVALIDATED_PERMANENT"}
        b = self.bindings.get(binding_id)
        if b is None:
            return {"valid": False, "code": "EVIDENCE_BINDING_UNKNOWN"}
        now = self.now_fn() if now is None else now
        if now > b["expires_at"]:
            return {"valid": False, "code": "EVIDENCE_TTL_EXPIRED"}
        cv = current_versions or {}
        if "subject_digest" in cv and cv["subject_digest"] != b["subject_digest"]:
            return {"valid": False, "code": "EVIDENCE_SUBJECT_CHANGED"}
        if "oracle_version" in cv and cv["oracle_version"] != b["oracle_version"]:
            return {"valid": False, "code": "EVIDENCE_ORACLE_VERSION_CHANGED"}
        if "tool_versions" in cv and cv["tool_versions"] != b["tool_versions"]:
            return {"valid": False, "code": "EVIDENCE_TOOL_VERSION_CHANGED"}
        return {"valid": True, "code": "OK", "binding": copy.deepcopy(b)}

    def invalidate(self, binding_id: str, reason: str, changed_ref: str) -> dict:
        b = self.bindings.get(binding_id)
        if b is None:
            refuse("EVIDENCE_BINDING_UNKNOWN", "gates", binding_id, "unknown binding")
        if binding_id in self.invalidated_bindings:
            return {"ok": True, "already_invalidated": True, "binding_id": binding_id}
        self.invalidated_bindings.add(binding_id)
        self.invalidated_receipts.add(binding_id)
        ev = self.events.append(self.board_id, "EVIDENCE_INVALIDATED", "CAME_VERSION_WATCHER", "version-watcher",
                                {"binding_id": binding_id, "card_id": b["card_id"],
                                 "reason": reason, "changed_ref": changed_ref,
                                 "old_receipt_permanently_invalid": True},
                                card_id=b["card_id"], scope="SHADOW")
        self.events.append(self.board_id, "REVERIFICATION_REQUIRED", "PAVE", "evidence-service",
                           {"binding_id": binding_id, "card_id": b["card_id"],
                            "reason": reason}, card_id=b["card_id"], scope="SHADOW")
        return {"ok": True, "binding_id": binding_id, "event_seq": ev["seq"],
                "old_receipt_permanently_invalid": True}

    def watch_versions(self, card_id: str, current_versions: dict) -> dict:
        bid = self.card_current.get(card_id)
        if not bid:
            return {"valid": False, "code": "NO_BINDING"}
        res = self.check_freshness(bid, current_versions=current_versions)
        if not res["valid"]:
            self.invalidate(bid, res["code"], str(current_versions))
        return res

    def accept_receipt_binding(self, card_id: str, binding_id: str, *, now: float | None = None,
                               current_versions: dict | None = None) -> dict:
        """For reverify flow: old invalidated receipt forever invalid; requires new valid binding."""
        if binding_id in self.invalidated_receipts:
            refuse("OLD_RECEIPT_PERMANENTLY_INVALID", "gates", card_id,
                   f"binding {binding_id} was invalidated; reverify with a new binding")
        b = self.bindings.get(binding_id)
        if b is None or b["card_id"] != card_id:
            refuse("EVIDENCE_BINDING_MISMATCH", "gates", card_id, "binding does not belong to card")
        res = self.check_freshness(binding_id, now=now, current_versions=current_versions)
        if not res["valid"]:
            refuse("EVIDENCE_NOT_FRESH", "gates", card_id, res["code"])
        return {"ok": True, "binding_id": binding_id}
