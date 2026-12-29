# -*- coding: utf-8 -*-
"""Shared test fixtures/helpers for gen2 board tests (TEST_ENV_ONLY)."""
from __future__ import annotations
import copy, json
from pathlib import Path
from board.contracts.common import digest_obj, sha256_text
from board import compiler as compiler_mod, gates

GEN2_ROOT = Path(__file__).resolve().parents[1]
BASELINE_PATH = GEN2_ROOT / "evidence" / "board" / "baseline" / "NINE-DIM-BASELINE-CHECK.json"


def baseline_receipt() -> dict:
    return json.loads(BASELINE_PATH.read_text(encoding="utf-8"))


def policy_pack() -> dict:
    return gates.load_policy_pack()


def shadow_policy_digest() -> str:
    return gates.load_shadow_policy()["digest"]


def intent_ref(atom="A-01", quote="Owner wants no fake completion"):
    return {"atom_id": atom, "quote": quote, "quote_digest": sha256_text(quote),
            "source_locator": "SWNF GENIE intent master A-01"}


def research_bundle(bundle_id="RB-001"):
    return {
        "bundle_id": bundle_id,
        "question": "Is a durable board kernel needed?",
        "scope": "gen2 board slice",
        "as_of": "2026-12-29",
        "local_refs": ["gen1/src/swngenie/pave.py", "research/2026-12-29_總管看板能力/02_總管看板能力_AMBP_v1.0.md"],
        "external_refs": [
            {"url": "https://example.org/paper", "retrieved_at": "2026-12-29T00:00:00Z",
             "sha256": "a" * 64, "source_class": "INDEPENDENT_RESEARCH"},
            {"url": "https://example.org/vendor", "retrieved_at": "2026-12-29T00:00:00Z",
             "sha256": "b" * 64, "source_class": "VENDOR_DOC"},
        ],
        "findings": [{"id": "F1", "text": "local durable ledger needed", "evidence": ["local_refs[0]"]}],
        "counterevidence": [{"id": "C1", "text": "no single external tool fits privacy/true-gate constraints"}],
        "unknowns": ["ui usability"],
        "sbb_decisions": [{"decision": "BUILD", "component": "board kernel contracts", "reason": "no external control plane"}],
        "ckrs_run_ref": "ckrs-run/brief.json",
    }


def acceptance_contract(kind="custom_json", command=None, expected=None, outputs=None, evidence_required=True):
    if kind == "custom_json":
        command = command or {"checks": [
            {"field": "total", "op": "gte", "value": 1},
            {"field": "name", "op": "exists"},
        ]}
        expected = expected if expected is not None else {"pass": True}
    else:
        command = command or {}
        expected = expected if expected is not None else {"pass": True}
    return {
        "outputs": outputs or ["artifact.json"],
        "oracle": {"kind": kind, "command": command, "expected": expected, "oracle_id": "oracle-test-1"},
        "negative_controls": ["invalid_subject_must_fail"],
        "sample": 1,
        "freshness": "ttl-bound",
        "evidence_required": evidence_required,
    }


def card(card_id="C-001", *, depends_on=None, write_scope=None, action_classes=None,
         auth_shape="AUTO_WITHIN_POLICY", gate_ref=None, risk_tier="LOW",
         independence="AUTO_ORACLE", acceptance=None, card_type="WORK",
         priority=0, deadline="2027-01-15T00:00:00Z", research_refs=None,
         rollback_plan="delete generated draft only"):
    c = {
        "card_id": card_id, "board_id": "B-TEST", "contract_version": "v1",
        "card_type": card_type, "title": f"Card {card_id}",
        "outcome": f"Produce verifiable outcome for {card_id}",
        "intent_refs": [intent_ref()],
        "research_refs": research_refs or ["RB-001"],
        "depends_on": list(depends_on or []),
        "write_scope": list(write_scope if write_scope is not None else [f"artifacts/{card_id}.json"]),
        "forbidden_scope": ["AES_Workspace", "gen1", "research"],
        "authorization_shape": auth_shape,
        "budget": {"unit": "work-unit", "limit": 10, "reserve": 0},
        "acceptance_contract": acceptance or acceptance_contract(),
        "risk_tier": risk_tier,
        "independence_requirement": independence,
        "stop_conditions": ["budget_exceeded", "gate_rejected", "owner_stop"],
        "max_attempts": 3,
        "deadline": deadline,
        "rollback_plan": rollback_plan,
        "priority": priority,
    }
    if gate_ref:
        c["gate_ref"] = gate_ref
    if action_classes is not None:
        c["action_classes"] = list(action_classes)
    return c


def draft_spec(cards=None, board_id="B-TEST", include_manifest_table=None):
    cards = cards or [card("C-001")]
    spec = {"board_id": board_id, "cards": cards,
            "manifest": {"board_id": board_id, "true_gate_table": list(include_manifest_table or [])},
            "shadow_criteria": {"stage": "S0", "dispatch_effect": 0}}
    return spec


def compile_board(cards=None, *, board_id="B-TEST", request_id="REQ-1",
                  facts=None, baseline=None, research_bundles=None,
                  draft_spec_override=None, expect_status="AUDITED"):
    facts = facts or {
        "contains_intent_contradiction": False, "required_outcome_count": 1,
        "has_dependency": False, "has_external_side_effect": False,
        "has_true_gate_candidate": False, "requires_research": True,
        "cross_session_expected": False, "owner_explicit_board": True,
        "owner_opt_out": False, "has_durable_artifact": True,
    }
    research_bundles = research_bundles if research_bundles is not None else [research_bundle()]
    spec = draft_spec_override or draft_spec(cards=cards or [card("C-001")], board_id=board_id)
    spec["board_id"] = board_id
    spec["baseline_receipt"] = baseline if baseline is not None else baseline_receipt()
    comp = compiler_mod.BoardCompiler(policy_pack(), shadow_policy_digest())
    res = comp.compile({"request_id": request_id, "raw_intent": "test intent", "non_goals": ["no automation"]},
                       facts, research_bundles, spec)
    if expect_status is not None and res.get("status") != expect_status:
        raise AssertionError(f"compile expected {expect_status}, got {res.get('status')}: {res.get('blocking_errors') or res}")
    return res


def subject_valid():
    return {"total": 100, "name": "offer-1"}


def valid_submission(subject=None):
    return {"subject": subject if subject is not None else subject_valid(),
            "artifact_hashes": {"artifact.json": "c" * 64},
            "evidence_sources": [{"id": "S1", "sha256": "d" * 64}],
            "source_refs": ["local:test"],
            "negative_controls": [{"subject": {"total": 0, "name": "bad"}}]}


def board_events(store, draft, *, scope="SHADOW", accepted=True):
    """Write BOARD_DRAFTED/AUDITED/ACCEPTED events; returns board_id."""
    bid = draft["board_id"]
    store.append(bid, "BOARD_DRAFTED", "BOARD_COMPILER", "compiler-1", {"draft": draft}, scope=scope)
    store.append(bid, "BOARD_AUDITED", "BOARD_AUDITOR", "auditor-1",
                 {"audit": draft.get("audit"), "board_digest": draft["board_digest"]}, scope=scope)
    if accepted:
        store.append(bid, "BOARD_ACCEPTED", "OWNER", "OWNER_PRINCIPAL",
                     {"scope": scope, "board_digest": draft["board_digest"]}, scope=scope)
    return bid
