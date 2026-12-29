# -*- coding: utf-8 -*-
import copy
import pytest
from board import trigger, compiler as compiler_mod
from board.contracts.common import digest_obj, BoardRefusal
from board.contracts.baseline import structured_return_slip
import helpers as H


def base_facts(**over):
    f = {
        "contains_intent_contradiction": False, "required_outcome_count": 1,
        "has_dependency": False, "has_external_side_effect": False,
        "has_true_gate_candidate": False, "requires_research": False,
        "cross_session_expected": False, "owner_explicit_board": False,
        "owner_opt_out": False, "has_durable_artifact": False,
    }
    f.update(over)
    return f


def test_ac_01_trigger_truth_table_all_rules_and_receipts():
    # Rule 1 contradiction -> BLOCKED_INTENT_CONFLICT
    r = trigger.evaluate(base_facts(contains_intent_contradiction=True), "REQ-1", ["ev:1"])
    assert r["outcome"] == "BLOCKED_INTENT_CONFLICT" and r["matched_rule"].startswith("R1")
    assert r["rule_version"] == "BT/1" and r["facts_digest"] == digest_obj(r["facts"])
    assert r["evidence_refs"] == ["ev:1"] and r["receipt_id"].startswith("BTR-")
    # Rule 2 any decision fact UNKNOWN -> OPEN_BOARD (conservative)
    for fact in trigger.DECISION_FACTS:
        f = base_facts(owner_opt_out=True)
        f.pop(fact, None)
        rr = trigger.evaluate(f, f"REQ-U-{fact}")
        assert rr["outcome"] == "OPEN_BOARD", fact
        assert rr["facts"][fact] == "UNKNOWN"
    # Rule 3 true gate candidate -> OPEN even with owner_opt_out
    r = trigger.evaluate(base_facts(has_true_gate_candidate=True, owner_opt_out=True), "REQ-3")
    assert r["outcome"] == "OPEN_BOARD" and r["matched_rule"].startswith("R3")
    # F30: true gate request can never be NO_BOARD
    assert trigger.evaluate(base_facts(has_true_gate_candidate=True), "REQ-F30")["outcome"] == "OPEN_BOARD"
    # Rule 4 owner opt out all known -> NO_BOARD
    r = trigger.evaluate(base_facts(owner_opt_out=True), "REQ-4")
    assert r["outcome"] == "NO_BOARD" and r["matched_rule"].startswith("R4")
    # Rule 5 owner explicit board
    r = trigger.evaluate(base_facts(owner_explicit_board=True), "REQ-5")
    assert r["outcome"] == "OPEN_BOARD" and r["matched_rule"].startswith("R5")
    # Rule 6 dependency + >=2 outcomes
    r = trigger.evaluate(base_facts(has_dependency=True, required_outcome_count=2), "REQ-6")
    assert r["outcome"] == "OPEN_BOARD" and r["matched_rule"].startswith("R6")
    # Rule 7 external side effect + >=1
    r = trigger.evaluate(base_facts(has_external_side_effect=True, required_outcome_count=1), "REQ-7")
    assert r["outcome"] == "OPEN_BOARD" and r["matched_rule"].startswith("R7")
    # Rule 8 research + >=2
    r = trigger.evaluate(base_facts(requires_research=True, required_outcome_count=2), "REQ-8")
    assert r["outcome"] == "OPEN_BOARD" and r["matched_rule"].startswith("R8")
    # Rule 9 cross session
    r = trigger.evaluate(base_facts(cross_session_expected=True), "REQ-9")
    assert r["outcome"] == "OPEN_BOARD" and r["matched_rule"].startswith("R9")
    # Rule 10 all known others false -> NO_BOARD (pure Q&A reversible single action)
    r = trigger.evaluate(base_facts(), "REQ-10")
    assert r["outcome"] == "NO_BOARD" and r["matched_rule"].startswith("R10")


def test_trigger_no_board_sampling_and_false_negative_upgrade():
    log = trigger.TriggerReceiptLog()
    receipts = [log.evaluate_and_record(base_facts(owner_opt_out=True), f"R{i}") for i in range(25)]
    assert all(r["outcome"] == "NO_BOARD" for r in receipts)
    sampled = log.sample_no_board()
    assert len(sampled) == 1  # 25 NO_BOARD receipts -> 1 sampled (every 20th)
    audit = log.audit_reclassification("OPEN_BOARD", sampled[0])
    assert audit["false_negative"] is True and audit["upgraded_outcome"] == "OPEN_BOARD"
    assert audit["rca_required"] is True and sampled[0]["outcome"] == "OPEN_BOARD"
    # <20 -> full sample
    log2 = trigger.TriggerReceiptLog()
    for i in range(5):
        log2.evaluate_and_record(base_facts(owner_opt_out=True), f"S{i}")
    assert len(log2.sample_no_board()) == 5


def test_ac_02_compiler_research_first_and_negative_control():
    res = H.compile_board([H.card("C-001")])
    assert res["status"] == "AUDITED" and res["dispatch_count"] == 0
    assert res["audit"]["blocking_count"] == 0
    # remove research_ref from a card -> compile failure
    bad_card = H.card("C-002")
    bad_card["research_refs"] = []
    res2 = H.compile_board([bad_card, H.card("C-003")], expect_status=None)
    assert res2["status"] == "AUDIT_FAILED"
    assert any("research_refs" in e for e in res2["blocking_errors"])
    # card referencing non-whitelisted research bundle -> blocked
    rb = H.research_bundle("RB-001")
    bad_card2 = H.card("C-004", research_refs=["RB-999"])
    res3 = H.compile_board([bad_card2], research_bundles=[rb], expect_status="COMPILE_BLOCKED")
    assert res3["status"] == "COMPILE_BLOCKED" and res3["code"] == "RESEARCH_REF_NOT_WHITELISTED"
    # missing counterevidence in research bundle -> blocked
    rb2 = H.research_bundle(); rb2["counterevidence"] = []
    res4 = H.compile_board([H.card("C-005")], research_bundles=[rb2], expect_status="COMPILE_BLOCKED")
    assert res4["status"] == "COMPILE_BLOCKED" and any("counterevidence" in e for e in res4["errors"])


def test_ac_03_compiler_dag_oracle_gate_and_negative_controls():
    # valid board with two cards + dependency
    c1 = H.card("C-001", write_scope=["artifacts/a.json"])
    c2 = H.card("C-002", depends_on=["C-001"], write_scope=["artifacts/b.json"])
    res = H.compile_board([c1, c2], board_id="B-OK")
    assert res["status"] == "AUDITED"
    assert res["manifest"]["owner_acceptance"] == "PAVE-DECISION-RECORD/1"
    assert res["manifest"]["domain_policy_pack"]["digest"] == H.policy_pack()["digest"]
    assert res["shadow_criteria"]
    # terminal card lacking oracle -> audit failure
    bad = H.card("C-010")
    bad["acceptance_contract"]["oracle"] = {}
    res2 = H.compile_board([bad], board_id="B-BAD1", expect_status=None)
    assert res2["status"] == "AUDIT_FAILED"
    assert any("oracle" in e for e in res2["blocking_errors"])
    # cycle -> audit failure
    a = H.card("C-A", depends_on=["C-B"], write_scope=["artifacts/a.json"])
    b = H.card("C-B", depends_on=["C-A"], write_scope=["artifacts/b.json"])
    res3 = H.compile_board([a, b], board_id="B-BAD2", expect_status=None)
    assert res3["status"] == "AUDIT_FAILED"
    assert any("cycle" in e.lower() for e in res3["blocking_errors"])
    # write scope overlap -> audit failure
    o1 = H.card("C-O1", write_scope=["artifacts/same.json"])
    o2 = H.card("C-O2", write_scope=["artifacts/same.json"])
    res4 = H.compile_board([o1, o2], board_id="B-BAD3", expect_status=None)
    assert res4["status"] == "AUDIT_FAILED"
    assert any("overlap" in e for e in res4["blocking_errors"])
    # true gate extraction: action class publishes -> auto TRUE_GATE card + hard dep + table entry
    pub = H.card("C-PUB", action_classes=["external_publication"])
    res5 = H.compile_board([pub], board_id="B-GATE", expect_status="AUDITED")
    assert res5["status"] == "AUDITED"
    gates_cards = [c for c in res5["cards"] if c["card_type"] == "TRUE_GATE"]
    assert len(gates_cards) == 1
    work = next(c for c in res5["cards"] if c["card_id"] == "C-PUB")
    assert work["authorization_shape"] == "GATE_REQUIRED"
    assert work["gate_ref"] == gates_cards[0]["card_id"]
    assert gates_cards[0]["card_id"] in work["depends_on"]
    assert any(g["gate_id"] == gates_cards[0]["card_id"] and g["action_class"] == "external_publication"
               for g in res5["manifest"]["true_gate_table"])
    assert work["risk_tier"] == "HIGH"
    # negative control: empty gate table but action hits policy must not pass silently
    empty_table_spec = H.draft_spec([H.card("C-PAY", action_classes=["real_money"])], board_id="B-EMPTY")
    res6 = H.compile_board(draft_spec_override=empty_table_spec, board_id="B-EMPTY")
    # compiler extracts the gate and fills the table (never executes without gate)
    assert res6["status"] == "AUDITED"
    assert res6["manifest"]["true_gate_table"]
    assert any(c["action_class"] == "real_money" for c in res6["manifest"]["true_gate_table"])
    # unknown risk action -> fail-closed
    unk = H.card("C-UNK", action_classes=["drone_strike"])
    res7 = H.compile_board([unk], board_id="B-UNK", expect_status=None)
    assert res7["status"] == "UNKNOWN_RISK_BLOCKED" and res7["code"] == "UNKNOWN_RISK"
    assert res7["fail_closed"] is True and res7["dispatch_count"] == 0


def test_nine_dim_baseline_missing_returns_structured_slip_zero_dispatch():
    spec = H.draft_spec([H.card("C-001")], board_id="B-NOBASE")
    spec.pop("baseline_receipt", None)
    comp = compiler_mod.BoardCompiler(H.policy_pack(), H.shadow_policy_digest())
    facts = base_facts(owner_explicit_board=True)
    res = comp.compile({"request_id": "REQ-NB"}, facts, [H.research_bundle()], spec)
    assert res["status"] == "STRUCTURED_RETURN"
    assert res["code"] == "BASELINE_INCOMPLETE"
    assert res["policy_source"] == "2026-12-29"
    assert res["dispatch_count"] == 0 and res["code_written"] == 0
    slip = res["return_slip"]
    assert slip["type"] == "STRUCTURED_RETURN" and len(slip["missing_dimensions"]) == 9
    # partial baseline: only missing dim reported
    partial = copy.deepcopy(H.baseline_receipt())
    partial["dimensions"] = [d for d in partial["dimensions"] if d["dim_id"] != "R7"]
    res2 = comp.compile({"request_id": "REQ-NB2"}, facts, [H.research_bundle()],
                        {**spec, "baseline_receipt": partial})
    assert res2["status"] == "STRUCTURED_RETURN"
    assert res2["return_slip"]["missing_dimensions"] == ["R7"]


def test_trigger_no_board_and_conflict_paths_skip_compile():
    comp = compiler_mod.BoardCompiler(H.policy_pack(), H.shadow_policy_digest())
    rb = [H.research_bundle()]
    res = comp.compile({"request_id": "REQ-NO"}, base_facts(owner_opt_out=True), rb,
                       {**H.draft_spec(), "baseline_receipt": H.baseline_receipt()})
    assert res["status"] == "NO_BOARD" and res["dispatch_count"] == 0
    res2 = comp.compile({"request_id": "REQ-CON"}, base_facts(contains_intent_contradiction=True), rb,
                        {**H.draft_spec(), "baseline_receipt": H.baseline_receipt()})
    assert res2["status"] == "BLOCKED_INTENT_CONFLICT" and res2["dispatch_count"] == 0
