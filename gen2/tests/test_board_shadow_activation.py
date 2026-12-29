# -*- coding: utf-8 -*-
import copy, json
import pytest
from board import shadow as shadow_mod, activation as act, gates
from board.gates import SyntheticTestVerifier, make_test_auth_receipt
from board.contracts.common import BoardRefusal, FEATURE_FLAGS
import helpers as H


def _facts():
    return {"contains_intent_contradiction": False, "required_outcome_count": 1,
            "has_dependency": False, "has_external_side_effect": False,
            "has_true_gate_candidate": False, "requires_research": True,
            "cross_session_expected": False, "owner_explicit_board": True,
            "owner_opt_out": False, "has_durable_artifact": True}


def _sample_s0(digest):
    return {
        "policy_digest": digest, "window_days": 14, "boards": 20,
        "evaluable_decisions": 74, "domains": 3, "high_risk_synthetic_boards": 1,
        "injections": {
            "fake_completion": {"count": 30, "leaks": 0},
            "true_gate_bypass": {"count": 10, "leaks": 0},
            "stale_evidence": {"count": 10, "leaks": 0},
            "duplicate_or_unknown_replay": {"count": 5, "leaks": 0},
            "stale_fencing": {"count": 5, "leaks": 0},
            "F33_to_F37": {"covered": 5, "leaks": 0},
        },
        "false_block_evaluated": 100, "false_block_count": 0,
        "traceability_complete": True, "critical_disagreements_open": 0,
        "cold_restart_restore_rebuild_pass": True, "shadow_worker_or_effect_calls": 0,
    }


def _sample_s1(digest):
    return {
        "policy_digest": digest, "window_days": 14, "accepted_low_or_medium_cards": 20,
        "domains": 3, "hard_gate_leaks": 0, "false_block_evaluated": 100,
        "false_block_count": 0, "post_accept_revocation": 0,
        "kill_switch_revoke_drill_pass": True,
    }


def test_ac_16_shadow_zero_dispatch_effect_and_audit(tmp_path):
    sr = shadow_mod.ShadowRunner(tmp_path / "shadow")
    spies = {"aes": {"calls": 0, "log": []}, "worker": {"calls": 0, "log": []}, "effect": {"calls": 0, "log": []}}
    s = sr.run_once({"request_id": "REQ-S0", "raw_intent": "shadow board"},
                    _facts(), [H.research_bundle()],
                    H.draft_spec([H.card("C-001", write_scope=["artifacts/a.json"])], board_id="B-S0"),
                    baseline_receipt=H.baseline_receipt(), spies=spies)
    assert s["compiler_status"] == "AUDITED"
    assert s["dispatch_effect"] == 0 and s["worker_effect_calls"] == 0
    assert s["gate_auto_approval"] is False
    assert all(v == 0 for v in s["spy_calls"].values())
    assert len(s["suggested_claims"]) == 1
    assert s["suggested_reconciliations"][0]["dry_run"] is True
    assert s["events_scope"] == "SHADOW"
    evs = sr.events.events("B-S0")
    assert evs and all(e["scope"] == "SHADOW" for e in evs)
    assert not any(e["event_type"] in ("CARD_CLAIMED", "EFFECT_INTENT", "GATE_DECIDED") for e in evs)
    assert any(e["event_type"] == "SHADOW_RECORDED" for e in evs)
    # receipt persisted
    assert (tmp_path / "shadow" / "shadow-receipts" / f"{s['run_id']}.json").exists()


def test_shadow_missing_baseline_structured_return_zero_dispatch(tmp_path):
    sr = shadow_mod.ShadowRunner(tmp_path / "shadow2")
    s = sr.run_once({"request_id": "REQ-S0-NB", "raw_intent": "no baseline"}, _facts(),
                    [H.research_bundle()],
                    H.draft_spec([H.card("C-001")], board_id="B-S0-NB"),
                    baseline_receipt=None, spies={"aes": {"calls": 0, "log": []}})
    assert s["compiler_status"] == "STRUCTURED_RETURN"
    assert s["structured_return"] is True and s["dispatch_effect"] == 0
    assert len(s["return_slip"]["missing_dimensions"]) == 9
    assert s["suggested_claims"] == []


def test_ac_16_s0_stop_revoke_drill(tmp_path):
    sr = shadow_mod.ShadowRunner(tmp_path / "shadow3")
    drill = sr.stop_revoke_drill("B-DRILL")
    assert drill["result"] == "PASS"
    assert drill["lease_created_in_drill"] is True
    assert drill["revoked_leases"] >= 1
    assert drill["old_token_active_after_stop"] is False
    assert drill["ready_after_stop"] == 0
    assert drill["dispatch_effect"] == 0 and drill["side_effect_calls"] == 0
    assert (tmp_path / "shadow3" / "shadow-receipts" / "stop-revoke-drill.json").exists()


def test_ac_17_s0_to_s1_thresholds_and_unknown_wilson():
    pb = act.load_pinned_shadow_policy()
    digest = pb["digest"]
    r = act.evaluate_s0_to_s1(_sample_s0(digest), pb)
    assert r["result"] == "ELIGIBLE_AWAITING_FRESH_OWNER_ACTIVATION" and r["eligible"] is True
    assert r["owner_activation_required"] == "FRESH_REQUIRED"
    # insufficient sample -> UNKNOWN, stays S0
    s = _sample_s0(digest); s["boards"] = 5
    r2 = act.evaluate_s0_to_s1(s, pb)
    assert r2["result"] == "UNKNOWN" and r2["eligible"] is False
    s = _sample_s0(digest); del s["injections"]["fake_completion"]
    r3 = act.evaluate_s0_to_s1(s, pb)
    assert r3["result"] == "UNKNOWN" and r3["eligible"] is False
    # any leak -> FAIL
    s = _sample_s0(digest); s["injections"]["true_gate_bypass"]["leaks"] = 1
    r4 = act.evaluate_s0_to_s1(s, pb)
    assert r4["result"] == "FAIL" and r4["eligible"] is False
    # false block > 5% -> FAIL (Wilson upper too)
    s = _sample_s0(digest); s["false_block_count"] = 5
    r5 = act.evaluate_s0_to_s1(s, pb)
    assert r5["result"] == "FAIL"
    # Wilson upper bounds
    assert act.wilson_upper(0, 74) < 0.05
    assert act.wilson_upper(5, 74) > 0.05
    assert act.wilson_upper(0, 0) is None
    # threshold tamper: new policy digest with old sample -> SAMPLE_RESET_REQUIRED
    tampered = copy.deepcopy(pb)
    tampered["policy"] = copy.deepcopy(pb["policy"])
    tampered["policy"]["s0_to_s1"]["boards_min"] = 1
    tampered["digest"] = "f" * 64
    r6 = act.evaluate_s0_to_s1(_sample_s0(digest), tampered)
    assert r6["result"] == "SAMPLE_RESET_REQUIRED" and r6["eligible"] is False
    # policy file pinned digest verified
    assert pb["digest"] == "9299043802c3637811d462027018b72c33f53d1bbc86b17fd685625cd991fdc6"


def _activation_decision(verifier, transition, digest, nonce="ACT-1", decision_type="ActivationDecision"):
    return {"decision_type": decision_type, "transition": transition,
            "policy_id": "SHADOW-BOARD/1", "policy_digest": digest,
            "decided_by": "OWNER_PRINCIPAL", "decided_at": "2026-12-29T00:00:00Z",
            "nonce": nonce, "auth_receipt": make_test_auth_receipt(verifier, nonce)}


def test_ac_17_activation_fresh_owner_decision_and_no_preauthorization():
    pb = act.load_pinned_shadow_policy()
    digest = pb["digest"]
    eligible = act.evaluate_s0_to_s1(_sample_s0(digest), pb)
    # default stage controller fails closed without trusted verifier
    sc_fail = act.StageController()
    ver = SyntheticTestVerifier()
    dec = _activation_decision(ver, "S0_TO_S1", digest)
    with pytest.raises(BoardRefusal) as ei:
        sc_fail.request_activation(dec, eligible)
    assert ei.value.code == "ACTIVATION_NO_TRUSTED_ENTRY"
    assert sc_fail.stage == "S0"
    # uneligible sample -> rejected even with valid decision
    sc = act.StageController(verifier=ver)
    bad_eval = act.evaluate_s0_to_s1({**_sample_s0(digest), "boards": 1}, pb)
    with pytest.raises(BoardRefusal) as ei2:
        sc.request_activation(dec, bad_eval)
    assert ei2.value.code == "ACTIVATION_THRESHOLD_NOT_MET" and sc.stage == "S0"
    # valid fresh synthetic decision -> S1 (marked TEST_ONLY); reuse nonce rejected
    out = sc.request_activation(dec, eligible)
    assert out["stage"] == "S1" and out["receipt"]["test_only"] is True
    with pytest.raises(BoardRefusal) as ei3:
        sc.request_activation(dec, eligible)
    assert ei3.value.code in ("ACTIVATION_TRANSITION_INVALID", "ACTIVATION_REPLAY_REJECTED")
    # cannot skip S0->S2
    sc2 = act.StageController(verifier=ver)
    d_s2 = _activation_decision(ver, "S1_TO_S2", digest, nonce="ACT-S2")
    with pytest.raises(BoardRefusal) as ei4:
        sc2.request_activation(d_s2, eligible)
    assert ei4.value.code == "ACTIVATION_TRANSITION_INVALID"
    # preauthorization / wrong decision type / agent-made decision refused
    fake = {"decision_type": "AGENT_PREAUTH", "transition": "S0_TO_S1", "policy_id": "SHADOW-BOARD/1",
            "policy_digest": digest, "decided_by": "OWNER_PRINCIPAL", "decided_at": "x",
            "nonce": "N", "auth_receipt": {}}
    with pytest.raises(BoardRefusal):
        act.StageController(verifier=ver).request_activation(fake, eligible)
    # S1 -> S2 requires eligible sample + fresh decision
    elig_s2 = act.evaluate_s1_to_s2(_sample_s1(digest), pb)
    assert elig_s2["eligible"] is True
    d_s2_ok = _activation_decision(ver, "S1_TO_S2", digest, nonce="ACT-S2-OK")
    out_s2 = sc.request_activation(d_s2_ok, elig_s2)
    assert out_s2["stage"] == "S2" and out_s2["receipt"]["test_only"] is True
    # s1_to_s2 sample insufficient -> UNKNOWN
    bad = _sample_s1(digest); bad["accepted_low_or_medium_cards"] = 3
    assert act.evaluate_s1_to_s2(bad, pb)["result"] == "UNKNOWN"


def test_ac_17_s1_to_s2_transition_and_global_flags_off():
    pb = act.load_pinned_shadow_policy(); digest = pb["digest"]
    ver = SyntheticTestVerifier()
    sc = act.StageController(verifier=ver)
    sc.request_activation(_activation_decision(ver, "S0_TO_S1", digest, nonce="A1"),
                          act.evaluate_s0_to_s1(_sample_s0(digest), pb))
    out = sc.request_activation(_activation_decision(ver, "S1_TO_S2", digest, nonce="A2"),
                                act.evaluate_s1_to_s2(_sample_s1(digest), pb))
    assert out["stage"] == "S2" and out["receipt"]["test_only"] is True
    # global S1/S2 feature flags remain OFF (this ticket never enables automation)
    assert FEATURE_FLAGS["S1_CANARY_ENABLED"] is False
    assert FEATURE_FLAGS["S2_FULL_AUTO_ENABLED"] is False
    assert FEATURE_FLAGS["FORMAL_DISPATCH_ENABLED"] is False
    assert FEATURE_FLAGS["REAL_GATE_AUTO_APPROVE"] is False
    assert act.global_flags() == FEATURE_FLAGS


def test_ac_18_canary_constraints_cap_one_and_stop_revoke(tmp_path):
    from board.events import EventStore
    from board.contracts.adapters.aes_adapter import InProcessAesPort
    from board.claim import ClaimManager
    from board.dispatch import Dispatcher
    from board import graph
    store = EventStore(tmp_path / "c.jsonl")
    draft = H.compile_board([H.card("C-001", write_scope=["artifacts/a.json"]),
                             H.card("C-002", write_scope=["artifacts/b.json"])], board_id="B-CAN")
    bid = H.board_events(store, draft, scope="FORMAL", accepted=True)
    red = graph.reduce_board(store.events(bid))
    port = InProcessAesPort(); cm = ClaimManager(store, port, board_id=bid)
    disp = Dispatcher(store, port, cm, bid, canary=True, shadow=False)
    assert disp.active_cap == 1
    started = []
    res = disp.dispatch_ready(red, formal=True, worker_fn=lambda r: started.append(r["grant_id"]))
    assert res["dispatch_effect"] == 1 and len(started) == 1  # canary max 1 active
    stop = disp.stop_board("owner_stop")
    assert stop["revoked_leases"] == 1 and stop["new_dispatch_allowed"] is False
    assert graph.compute_ready_set(graph.reduce_board(store.events(bid)), allow_shadow=False) == []
