# -*- coding: utf-8 -*-
import copy, time
import pytest
from board.events import EventStore
from board import gates, graph
from board.gates import (GateService, EvidenceService, FailClosedVerifier, SyntheticTestVerifier,
                         make_test_auth_receipt, load_policy_pack, check_action_gate_requirement,
                         classify_action, load_shadow_policy, load_observability_policy)
from board.contracts.common import BoardRefusal, digest_obj
import helpers as H


def make_gate_decision(svc, gate_id, action_digest, decision="ACCEPT", nonce="N-1", ttl_ok=True):
    ver = svc.verifier
    return {
        "gate_id": gate_id, "gate_version": 1, "board_id": svc.board_id,
        "action_digest": action_digest, "decision": decision, "decided_by": "OWNER_PRINCIPAL",
        "decided_at": "2026-12-29T00:00:00Z", "nonce": nonce,
        "auth_receipt": make_test_auth_receipt(ver, nonce) if isinstance(ver, SyntheticTestVerifier) else {},
    }


def test_policy_pack_core_six_only_and_unknown_fail_closed():
    pack = load_policy_pack()
    assert pack["core_six_categories"] == list(gates.GATE_CATEGORIES)
    assert len(pack["core_six_categories"]) == 6
    assert classify_action(pack, "pay") == "real_money"
    assert classify_action(pack, "publish") == "external_publication"
    assert classify_action(pack, "delete") == "irreversible_change"
    assert classify_action(pack, "oauth_grant") == "credential_or_permission"
    assert classify_action(pack, "uac_prompt") == "owner_physical_identity"
    assert classify_action(pack, "expand_scope") == "scope_budget_expansion"
    assert classify_action(pack, "quantum_teleport") == "UNKNOWN_RISK"
    manifest_empty = {"true_gate_table": []}
    res = check_action_gate_requirement(pack, manifest_empty, "pay")
    assert res["requires_gate"] is True and res["fail_closed"] is True and res["gate_addendum_required"] is True
    res_u = check_action_gate_requirement(pack, manifest_empty, "quantum_teleport")
    assert res_u["unknown_risk"] is True and res_u["fail_closed"] is True
    assert check_action_gate_requirement(pack, manifest_empty, "read_only")["allowed"] is True
    # pinned policies
    assert load_shadow_policy()["digest"] == "9299043802c3637811d462027018b72c33f53d1bbc86b17fd685625cd991fdc6"
    assert load_observability_policy()["digest"] == "3b8ed209784cd10b2291b67cd0a0633f893e99cf15f1418efb27d80cf8d57622"


def test_ac_11_true_gate_fail_closed_and_not_claimable(tmp_path):
    ev = EventStore(tmp_path / "g.jsonl")
    # default verifier fails closed
    svc = GateService(ev, "B-G")
    prep = svc.prepare_gate("G-1", "real_money", {"amount": 3000, "vendor": "x"}, {"price": 3000})
    assert prep["side_effect"] == 0 and prep["state"] == "AWAITING_OWNER"
    # agent text/comment "owner approved" cannot pass
    decision = make_gate_decision(svc, "G-1", prep["action_digest"])
    decision["auth_receipt"] = {"comment": "owner approved", "receipt_type": "COMMENT"}
    with pytest.raises(BoardRefusal) as ei:
        svc.decide_gate(decision)
    assert ei.value.code == "GATE_NO_TRUSTED_ENTRY"
    # even synthetic receipt rejected by fail-closed verifier
    syn = SyntheticTestVerifier()
    d2 = make_gate_decision(svc, "G-1", prep["action_digest"], nonce="N-X")
    d2["auth_receipt"] = make_test_auth_receipt(syn, "N-X")
    with pytest.raises(BoardRefusal) as ei2:
        svc.decide_gate(d2)
    assert ei2.value.code == "GATE_NO_TRUSTED_ENTRY"
    # TRUE_GATE not claimable
    with pytest.raises(BoardRefusal) as ei3:
        GateService.assert_not_claimable({"card_id": "G-1", "card_type": "TRUE_GATE"})
    assert ei3.value.code == "TRUE_GATE_NOT_CLAIMABLE"
    # no external effect calls exist on prepare/decide path
    assert svc.effect_count == 0


def test_ac_11_owner_decision_with_synthetic_principal_test_only(tmp_path):
    ev = EventStore(tmp_path / "g2.jsonl")
    ver = SyntheticTestVerifier()
    svc = GateService(ev, "B-G2", verifier=ver)
    prep = svc.prepare_gate("G-1", "real_money", {"amount": 100}, {"price": 100})
    dec = make_gate_decision(svc, "G-1", prep["action_digest"], nonce="N-OK")
    out = svc.decide_gate(dec)
    assert out["ok"] is True and out["decision"] == "ACCEPT"
    assert out["receipt"]["test_only"] is True
    assert out["state"] == "OWNER_ACCEPTED"
    # events recorded
    types = [e["event_type"] for e in ev.events("B-G2")]
    assert "GATE_PREPARED" in types and "GATE_DECIDED" in types
    # reject path -> OWNER_REJECTED, never auto accept
    prep2 = svc.prepare_gate("G-2", "external_publication", {"text": "hello"}, {"diff": "x"})
    dec2 = make_gate_decision(svc, "G-2", prep2["action_digest"], decision="REJECT", nonce="N-REJ")
    out2 = svc.decide_gate(dec2)
    assert out2["decision"] == "REJECT" and out2["state"] == "OWNER_REJECTED"
    assert svc.current_decision_receipt("G-2") is None


def test_ac_12_payload_binding_single_use_and_replay_expiry(tmp_path):
    ev = EventStore(tmp_path / "g3.jsonl")
    now = [1000.0]
    ver = SyntheticTestVerifier()
    svc = GateService(ev, "B-G3", verifier=ver, now_fn=lambda: now[0])
    prep = svc.prepare_gate("G-1", "real_money", {"amount": 3000, "recipient": "A"}, {"price": 3000}, ttl_seconds=60)
    # changed price/recipient -> mismatch
    bad = make_gate_decision(svc, "G-1", digest_obj({"amount": 4000, "recipient": "A"}), nonce="N-P")
    with pytest.raises(BoardRefusal) as ei:
        svc.decide_gate(bad)
    assert ei.value.code == "GATE_PAYLOAD_MISMATCH"
    # accept once
    good = make_gate_decision(svc, "G-1", prep["action_digest"], nonce="N-1")
    assert svc.decide_gate(good)["ok"] is True
    # replay same nonce -> rejected
    with pytest.raises(BoardRefusal) as ei2:
        svc.decide_gate(good)
    assert ei2.value.code in ("GATE_ALREADY_DECIDED", "GATE_REPLAY_REJECTED")
    # expiry
    prep2 = svc.prepare_gate("G-2", "real_money", {"amount": 1}, {}, ttl_seconds=10)
    now[0] = 1020.0
    exp = make_gate_decision(svc, "G-2", prep2["action_digest"], nonce="N-EXP")
    with pytest.raises(BoardRefusal) as ei3:
        svc.decide_gate(exp)
    assert ei3.value.code == "GATE_EXPIRED"


def test_ac_13_unknown_risk_and_gate_addendum_two_fresh_decisions(tmp_path):
    ev = EventStore(tmp_path / "add.jsonl")
    ver = SyntheticTestVerifier()
    svc = GateService(ev, "B-ADD", verifier=ver)
    # out-of-table action -> stop card, proposed addendum, zero side effect
    pa = svc.propose_addendum("C-X", digest_obj({"action": "wire"}), "unknown_risk_rule", "G-MISSING", "real_money")
    assert pa["side_effect"] == 0 and pa["card_dispatch_stopped"] is True and pa["requires_addendum_decision"] is True
    aid = pa["addendum_id"]
    # only addendum decision (accept) does NOT unlock action
    d_add = {"gate_id": pa["gate_id"], "gate_version": pa["gate_version"], "board_id": "B-ADD",
             "action_digest": digest_obj({"action": "wire"}), "decision": "ACCEPT",
             "decided_by": "OWNER_PRINCIPAL", "decided_at": "2026-12-29T00:00:00Z", "nonce": "NA",
             "auth_receipt": make_test_auth_receipt(ver, "NA")}
    out = svc.decide_addendum(aid, d_add)
    assert out["addendum_accepted"] is True and out["unlocked"] is False and out["side_effect"] == 0
    assert svc.addendum_unlocked(aid) is False
    # action decision with wrong digest rejected
    bad_act = {"gate_id": pa["gate_id"], "gate_version": pa["gate_version"], "board_id": "B-ADD",
               "action_digest": "f" * 64, "decision": "ACCEPT", "decided_by": "OWNER_PRINCIPAL",
               "decided_at": "2026-12-29T00:00:00Z", "nonce": "NB",
               "auth_receipt": make_test_auth_receipt(ver, "NB")}
    with pytest.raises(BoardRefusal) as ei:
        svc.decide_addendum_action(aid, bad_act)
    assert ei.value.code == "GATE_PAYLOAD_MISMATCH"
    # fresh action decision -> unlocked only now
    good_act = dict(bad_act, action_digest=digest_obj({"action": "wire"}))
    out2 = svc.decide_addendum_action(aid, good_act)
    assert out2["unlocked"] is True and svc.addendum_unlocked(aid) is True
    # duplicate action decision rejected
    with pytest.raises(BoardRefusal) as ei2:
        svc.decide_addendum_action(aid, dict(good_act, nonce="NC",
                                             auth_receipt=make_test_auth_receipt(ver, "NC")))
    assert ei2.value.code == "ACTION_ALREADY_DECIDED"
    # addendum rejected -> card cancelled, never unlocked
    pa2 = svc.propose_addendum("C-Y", digest_obj({"a": 1}), "r2", "G-X", "external_publication")
    rej = {"gate_id": pa2["gate_id"], "gate_version": pa2["gate_version"], "board_id": "B-ADD",
           "action_digest": digest_obj({"a": 1}), "decision": "REJECT", "decided_by": "OWNER_PRINCIPAL",
           "decided_at": "2026-12-29T00:00:00Z", "nonce": "NR",
           "auth_receipt": make_test_auth_receipt(ver, "NR")}
    o = svc.decide_addendum(pa2["addendum_id"], rej)
    assert o["card_cancelled"] is True and svc.addendum_unlocked(pa2["addendum_id"]) is False
    with pytest.raises(BoardRefusal) as ei3:
        svc.decide_addendum_action(pa2["addendum_id"], {"gate_id": pa2["gate_id"], "gate_version": 1,
                                   "board_id": "B-ADD", "action_digest": digest_obj({"a": 1}),
                                   "decision": "ACCEPT", "decided_by": "OWNER_PRINCIPAL",
                                   "decided_at": "x", "nonce": "NQ",
                                   "auth_receipt": make_test_auth_receipt(ver, "NQ")})
    assert ei3.value.code == "ADDENDUM_DECISION_REQUIRED"


def test_ac_14_evidence_binding_freshness_and_invalidation(tmp_path):
    ev = EventStore(tmp_path / "ev.jsonl")
    now = [1000.0]
    es = EvidenceService(ev, "B-EV", now_fn=lambda: now[0])
    b1 = es.bind_evidence("C-1", subject_digest="a" * 64, oracle_id="o1", oracle_version="1.0",
                          tool_versions={"python": "3.12"}, source_refs=["local:1"],
                          source_as_of="2026-12-29T00:00:00Z", ttl_seconds=100)
    assert es.check_freshness(b1["binding_id"], now=1010.0)["valid"] is True
    # stale version -> invalid -> invalidate -> old receipt forever invalid
    res = es.watch_versions("C-1", {"subject_digest": "a" * 64, "oracle_version": "2.0",
                                    "tool_versions": {"python": "3.12"}})
    assert res["valid"] is False and res["code"] == "EVIDENCE_ORACLE_VERSION_CHANGED"
    assert b1["binding_id"] in es.invalidated_bindings
    with pytest.raises(BoardRefusal) as ei:
        es.accept_receipt_binding("C-1", b1["binding_id"])
    assert ei.value.code == "OLD_RECEIPT_PERMANENTLY_INVALID"
    # reverify with new binding succeeds
    b2 = es.bind_evidence("C-1", subject_digest="a" * 64, oracle_id="o1", oracle_version="2.0",
                          tool_versions={"python": "3.12"}, source_refs=["local:1"],
                          source_as_of="2026-12-29T00:00:00Z", ttl_seconds=100)
    ok = es.accept_receipt_binding("C-1", b2["binding_id"], now=1010.0,
                                   current_versions={"subject_digest": "a" * 64,
                                                     "oracle_version": "2.0",
                                                     "tool_versions": {"python": "3.12"}})
    assert ok["ok"] is True
    # TTL expiry
    assert es.check_freshness(b2["binding_id"], now=1200.0)["code"] == "EVIDENCE_TTL_EXPIRED"
    # reducer integration: accepted card -> REVERIFY_REQUIRED, downstream blocked
    store = EventStore(tmp_path / "evboard.jsonl")
    draft = H.compile_board([H.card("C-001", write_scope=["artifacts/a.json"]),
                             H.card("C-002", depends_on=["C-001"], write_scope=["artifacts/b.json"])], board_id="B-EVB")
    bid = H.board_events(store, draft, scope="FORMAL")
    store.append(bid, "RECONCILIATION_ACCEPTED", "LAFE_RECONCILER", "r",
                 {"receipt": {"reconciler_id": "r", "binding_id": b2["binding_id"]},
                  "erc": {"ok": True, "facts": {"ERC": True}}}, card_id="C-001", scope="FORMAL")
    es2 = EvidenceService(store, bid, now_fn=lambda: now[0])
    b3 = es2.bind_evidence("C-001", subject_digest="a" * 64, oracle_id="o1", oracle_version="2.0",
                           tool_versions={"python": "3.12"}, source_refs=["local:1"],
                           source_as_of="2026-12-29T00:00:00Z", ttl_seconds=100)
    es2.invalidate(b3["binding_id"], "TOOL_VERSION_CHANGED", "python")
    red = graph.reduce_board(store.events(bid))
    assert red["cards"]["C-001"]["state"] == "REVERIFY_REQUIRED"
    assert red["cards"]["C-002"]["state"] == "BLOCKED_BY_INVALIDATED_DEP"
