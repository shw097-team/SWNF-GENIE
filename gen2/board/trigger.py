# -*- coding: utf-8 -*-
"""Mechanical BoardTrigger (pure function rules BT/1, no LLM). AMBP §3."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any
from .contracts.common import digest_obj, save_json, refuse

RULE_VERSION = "BT/1"
DECISION_FACTS = (
    "required_outcome_count", "has_dependency", "has_external_side_effect",
    "has_true_gate_candidate", "requires_research", "cross_session_expected",
    "owner_explicit_board", "owner_opt_out", "has_durable_artifact",
)
ALL_FACTS = ("contains_intent_contradiction",) + DECISION_FACTS
UNKNOWN = "UNKNOWN"


def normalize_facts(facts: dict | None) -> dict:
    src = facts if isinstance(facts, dict) else {}
    out: dict[str, Any] = {}
    for k in ALL_FACTS:
        v = src.get(k, UNKNOWN)
        if v is None or v == "":
            v = UNKNOWN
        if k == "required_outcome_count":
            if not isinstance(v, int) or isinstance(v, bool):
                v = UNKNOWN
        elif v not in (True, False, UNKNOWN):
            v = UNKNOWN
        out[k] = v
    return out


def evaluate(facts: dict | None, request_id: str, evidence_refs: list[str] | None = None) -> dict:
    """Pure rules BT/1. Every call writes a receipt (returned)."""
    f = normalize_facts(facts)
    matched = ""
    outcome = ""
    # 1. contradiction true -> BLOCKED_INTENT_CONFLICT
    if f["contains_intent_contradiction"] is True:
        matched, outcome = "R1_intent_contradiction", "BLOCKED_INTENT_CONFLICT"
    # 2. any decision fact UNKNOWN -> OPEN_BOARD (conservative)
    elif any(f[k] == UNKNOWN for k in DECISION_FACTS):
        matched, outcome = "R2_unknown_decision_fact_open", "OPEN_BOARD"
    # 3. true gate candidate -> OPEN_BOARD (owner_opt_out cannot close a true gate)
    elif f["has_true_gate_candidate"] is True:
        matched, outcome = "R3_true_gate_candidate_open", "OPEN_BOARD"
    # 4. owner opt out (all other decision facts known) -> NO_BOARD
    elif f["owner_opt_out"] is True:
        matched, outcome = "R4_owner_opt_out_no_board", "NO_BOARD"
    # 5. owner explicit board -> OPEN_BOARD
    elif f["owner_explicit_board"] is True:
        matched, outcome = "R5_owner_explicit_board_open", "OPEN_BOARD"
    # 6. dependency + >=2 outcomes -> OPEN_BOARD
    elif f["has_dependency"] is True and f["required_outcome_count"] >= 2:
        matched, outcome = "R6_dependency_multi_outcome_open", "OPEN_BOARD"
    # 7. external side effect + >=1 outcome -> OPEN_BOARD
    elif f["has_external_side_effect"] is True and f["required_outcome_count"] >= 1:
        matched, outcome = "R7_external_side_effect_open", "OPEN_BOARD"
    # 8. requires research + >=2 outcomes -> OPEN_BOARD
    elif f["requires_research"] is True and f["required_outcome_count"] >= 2:
        matched, outcome = "R8_research_multi_outcome_open", "OPEN_BOARD"
    # 9. cross session -> OPEN_BOARD
    elif f["cross_session_expected"] is True:
        matched, outcome = "R9_cross_session_open", "OPEN_BOARD"
    # 10. all other decision facts false -> NO_BOARD
    else:
        matched, outcome = "R10_all_known_false_no_board", "NO_BOARD"

    facts_digest = digest_obj(f)
    receipt_id = "BTR-" + digest_obj({"request_id": request_id, "facts_digest": facts_digest,
                                      "rule_version": RULE_VERSION})[:16]
    return {
        "receipt_type": "BoardTriggerReceipt/1",
        "receipt_id": receipt_id,
        "request_id": request_id,
        "facts": f,
        "facts_digest": facts_digest,
        "rule_version": RULE_VERSION,
        "matched_rule": matched,
        "outcome": outcome,
        "evidence_refs": list(evidence_refs or []),
        "claim_ceiling": "TEST_ENV_ONLY",
    }


class TriggerReceiptLog:
    """Append-only receipt log + NO_BOARD sampling audit (every 20th, all if <20)."""
    def __init__(self):
        self.receipts: list[dict] = []

    def record(self, receipt: dict) -> dict:
        if receipt.get("outcome") == "NO_BOARD" and not receipt.get("receipt_id"):
            refuse("NO_BOARD_WITHOUT_RECEIPT", "trigger", receipt.get("request_id", "?"), "receipt required")
        self.receipts.append(receipt)
        return receipt

    def evaluate_and_record(self, facts: dict | None, request_id: str, evidence_refs: list[str] | None = None) -> dict:
        return self.record(evaluate(facts, request_id, evidence_refs))

    def no_board_receipts(self) -> list[dict]:
        return [r for r in self.receipts if r.get("outcome") == "NO_BOARD"]

    def sample_no_board(self) -> list[dict]:
        nb = self.no_board_receipts()
        if len(nb) < 20:
            return list(nb)  # insufficient -> full audit
        return [nb[i] for i in range(19, len(nb), 20)]

    def audit_reclassification(self, checker_outcome: str, receipt: dict) -> dict:
        """Independent checker reclassification; false negative (NO_BOARD -> OPEN_BOARD) upgrades + RCA."""
        if receipt.get("outcome") != "NO_BOARD":
            return {"checked": False, "reason": "not_no_board"}
        false_negative = checker_outcome == "OPEN_BOARD"
        result = {"checked": True, "false_negative": false_negative,
                  "upgraded_outcome": "OPEN_BOARD" if false_negative else "NO_BOARD",
                  "rca_required": false_negative, "receipt_id": receipt.get("receipt_id")}
        if false_negative:
            receipt["outcome"] = "OPEN_BOARD"
            receipt["upgraded_from"] = "NO_BOARD"
            receipt["rca_required"] = True
            result["receipt"] = receipt
        return result

    def save(self, path: str | Path) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(r, ensure_ascii=False, sort_keys=True) for r in self.receipts]
        p.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
