# -*- coding: utf-8 -*-
import copy, json
import pytest
from board.events import EventStore
from board import graph, projection
from board.contracts.common import BoardRefusal, digest_obj
import helpers as H


def _setup(tmp_path, cards=None, accepted=True, scope="FORMAL"):
    store = EventStore(tmp_path / "events.jsonl")
    draft = H.compile_board(cards or [H.card("C-001")], board_id="B-GP")
    bid = H.board_events(store, draft, scope=scope, accepted=accepted)
    return store, draft, bid


def test_event_chain_append_replay_idempotent_and_tamper_detected(tmp_path):
    store, draft, bid = _setup(tmp_path)
    evs = store.events(bid)
    assert [e["seq"] for e in evs] == list(range(1, len(evs) + 1))
    assert all(e["event_digest"] for e in evs)
    assert store.verify_chain(bid)["ok"] is True
    # idempotent replay: same event_id returns same event, no duplicate seq
    n = len(store.events(bid))
    e1 = store.append(bid, "CARD_READY", "TEST", "t", {"x": 1}, card_id="C-001", scope="FORMAL", event_id="DUP-1")
    e2 = store.append(bid, "CARD_READY", "TEST", "t", {"x": 1}, card_id="C-001", scope="FORMAL", event_id="DUP-1")
    assert e1["seq"] == e2["seq"] and len(store.events(bid)) == n + 1
    # tamper digest -> verify fails
    bad = copy.deepcopy(store.events(bid))
    bad[0]["payload"] = {"tampered": True}
    from board.contracts.models import validate_board_event
    assert validate_board_event({**bad[0], "event_digest": evs[0]["event_digest"]}) != []
    assert store.event_root_digest(bid) == digest_obj([e["event_digest"] for e in store.events(bid)])


def test_reducer_state_machine_and_ready_set_only_after_accepted_deps(tmp_path):
    store, draft, bid = _setup(tmp_path, cards=[
        H.card("C-001", write_scope=["artifacts/a.json"], priority=1, deadline="2027-02-01T00:00:00Z"),
        H.card("C-002", depends_on=["C-001"], write_scope=["artifacts/b.json"], priority=5, deadline="2027-01-02T00:00:00Z"),
    ])
    red = graph.reduce_board(store.events(bid))
    assert red["board_state"] == "ACTIVE"
    ready = graph.compute_ready_set(red, allow_shadow=False)
    assert [r["card_id"] for r in ready] == ["C-001"]  # C-002 waits for C-001 ACCEPTED
    # claim/submitted never accepted
    store.append(bid, "CARD_CLAIMED", "IOEL_DISPATCHER", "d", {"lease_id": "L1", "epoch": 1, "fencing_token": "f", "attempt_no": 1}, card_id="C-001", scope="FORMAL")
    store.append(bid, "ATTEMPT_SUBMITTED", "WORKER", "w", {"note": "TASK_DONE"}, card_id="C-001", scope="FORMAL")
    red = graph.reduce_board(store.events(bid))
    assert red["cards"]["C-001"]["state"] == "VERIFYING"
    assert graph.compute_ready_set(red, allow_shadow=False) == []
    # ACCEPT without ERC must not transition to ACCEPTED
    store.append(bid, "RECONCILIATION_ACCEPTED", "LAFE_RECONCILER", "r", {"receipt": {}, "erc": {"ok": False}}, card_id="C-001", scope="FORMAL")
    red = graph.reduce_board(store.events(bid))
    assert red["cards"]["C-001"]["state"] == "VERIFYING"
    # ACCEPT with ERC -> ACCEPTED -> unlocks C-002
    store.append(bid, "RECONCILIATION_ACCEPTED", "LAFE_RECONCILER", "r", {"receipt": {"reconciler_id": "r"}, "erc": {"ok": True, "facts": {"ERC": True}}}, card_id="C-001", scope="FORMAL")
    red = graph.reduce_board(store.events(bid))
    assert red["cards"]["C-001"]["state"] == "ACCEPTED"
    ready2 = graph.compute_ready_set(red, allow_shadow=False)
    assert [r["card_id"] for r in ready2] == ["C-002"]
    # deterministic sorting: two ready cards priority desc then deadline asc then id
    store.append(bid, "BOARD_REVISION_ACCEPTED", "OWNER", "o", {}, scope="FORMAL")
    store.append(bid, "CARD_READY", "TEST", "t", {}, card_id="C-001", scope="FORMAL")
    red = graph.reduce_board(store.events(bid))
    # C-001 was accepted; add two independent ready cards via extra draft not needed; verify sort helper on synthetic dict
    synth = copy.deepcopy(red)
    synth["draft"]["cards"] = [
        {"card_id": "X", "card_type": "WORK", "depends_on": [], "priority": 0, "deadline": "2027-01-01", "authorization_shape": "READ_ONLY"},
        {"card_id": "Y", "card_type": "WORK", "depends_on": [], "priority": 2, "deadline": "2027-03-01", "authorization_shape": "READ_ONLY"},
        {"card_id": "Z", "card_type": "WORK", "depends_on": [], "priority": 2, "deadline": "2027-01-01", "authorization_shape": "READ_ONLY"},
    ]
    synth["cards"] = {k: {"state": "READY", "last_seq": 1, "lease": None, "unknown_effect": False} for k in ("X", "Y", "Z")}
    ordered = [r["card_id"] for r in graph.compute_ready_set(synth, allow_shadow=False)]
    assert ordered == ["Z", "Y", "X"]


def test_gate_card_never_ready_and_work_waits_for_gate_acceptance(tmp_path):
    store = EventStore(tmp_path / "g.jsonl")
    draft = H.compile_board([H.card("C-PUB", action_classes=["external_publication"])], board_id="B-GATE")
    bid = H.board_events(store, draft, scope="FORMAL", accepted=True)
    gate_card = next(c for c in draft["cards"] if c["card_type"] == "TRUE_GATE")
    gid = gate_card["card_id"]
    red = graph.reduce_board(store.events(bid))
    assert all(r["card_id"] != gid for r in graph.compute_ready_set(red, allow_shadow=False))
    assert graph.compute_ready_set(red, allow_shadow=False) == []  # work depends on gate
    # prepare gate -> AWAITING_OWNER, still not ready
    store.append(bid, "GATE_PREPARED", "LAFE_PREPARE", "p", {"gate_version": 1, "action_digest": "a" * 64, "action_class": "external_publication"}, card_id=gid, scope="FORMAL")
    red = graph.reduce_board(store.events(bid))
    assert red["cards"][gid]["state"] == "AWAITING_OWNER"
    assert graph.compute_ready_set(red, allow_shadow=False) == []
    # owner accept -> work becomes ready
    store.append(bid, "GATE_DECIDED", "OWNER", "OWNER_PRINCIPAL", {"gate_version": 1, "decision": "ACCEPT", "receipt": {"receipt_digest": "b" * 64}}, card_id=gid, scope="FORMAL")
    red = graph.reduce_board(store.events(bid))
    assert red["cards"][gid]["state"] == "OWNER_ACCEPTED"
    ready = graph.compute_ready_set(red, allow_shadow=False)
    assert [r["card_id"] for r in ready] == ["C-PUB"]


def test_evidence_invalidation_and_unknown_effect_block_downstream(tmp_path):
    store, draft, bid = _setup(tmp_path, cards=[
        H.card("C-001", write_scope=["artifacts/a.json"]),
        H.card("C-002", depends_on=["C-001"], write_scope=["artifacts/b.json"]),
    ])
    store.append(bid, "RECONCILIATION_ACCEPTED", "LAFE_RECONCILER", "r",
                 {"receipt": {"reconciler_id": "r"}, "erc": {"ok": True, "facts": {"ERC": True}}},
                 card_id="C-001", scope="FORMAL")
    store.append(bid, "ATTEMPT_SUBMITTED", "WORKER", "w", {}, card_id="C-002", scope="FORMAL")
    store.append(bid, "RECONCILIATION_ACCEPTED", "LAFE_RECONCILER", "r",
                 {"receipt": {"reconciler_id": "r"}, "erc": {"ok": True, "facts": {"ERC": True}}},
                 card_id="C-002", scope="FORMAL")
    assert graph.reduce_board(store.events(bid))["cards"]["C-002"]["state"] == "ACCEPTED"
    store.append(bid, "EVIDENCE_INVALIDATED", "CAME_VERSION_WATCHER", "vw",
                 {"binding_id": "EB-1", "card_id": "C-001", "reason": "TOOL_VERSION_CHANGED", "changed_ref": "python"},
                 card_id="C-001", scope="FORMAL")
    red = graph.reduce_board(store.events(bid))
    assert red["cards"]["C-001"]["state"] == "REVERIFY_REQUIRED"
    assert red["cards"]["C-002"]["state"] == "BLOCKED_BY_INVALIDATED_DEP"
    synth = copy.deepcopy(red)
    synth["board_state"] = "ACTIVE"
    assert graph.compute_ready_set(synth, allow_shadow=False) == []
    # unknown effect blocks card
    store.append(bid, "EFFECT_UNKNOWN", "EGRESS", "e", {"reason": "timeout"}, card_id="C-002", scope="FORMAL")
    assert graph.reduce_board(store.events(bid))["cards"]["C-002"]["state"] == "BLOCKED_UNKNOWN_EFFECT"


def test_projection_delete_rebuild_same_digest_and_manual_tamper_rejected(tmp_path):
    store, draft, bid = _setup(tmp_path, cards=[
        H.card("C-001", write_scope=["artifacts/a.json"]),
        H.card("C-002", depends_on=["C-001"], write_scope=["artifacts/b.json"]),
    ])
    evs = store.events(bid)
    proj = projection.build_projection(evs)
    assert proj["derived"] is True and proj["authoritative"] is False
    assert proj["last_seq"] == len(evs)
    assert proj["event_root_digest"] == store.event_root_digest(bid)
    assert set(proj["group_counts"]).issubset(set(projection.GROUP_LABELS))
    assert not any(k in json.dumps(proj).lower() for k in ("percent", "eta", "manual_done"))
    d0 = proj["projection_digest"]
    pfile = tmp_path / "projection.json"
    projection.save_projection(proj, pfile)
    assert projection.verify_projection(evs, pfile)["ok"] is True
    # delete and rebuild -> same digest, truth untouched
    assert projection.delete_projection(pfile) is True
    assert not pfile.exists()
    proj2 = projection.rebuild_projection(store.events(bid))
    assert proj2["projection_digest"] == d0
    projection.save_projection(proj2, pfile)
    # manual DB edit: directly set card state ACCEPTED in projection file
    tampered = projection.load_projection(pfile)
    tampered["cards"]["C-001"]["state"] = "ACCEPTED"
    tampered["cards"]["C-001"]["group"] = "ACCEPTED"
    projection.save_projection(tampered, pfile)
    ver = projection.verify_projection(store.events(bid), pfile)
    assert ver["ok"] is False and ver["stale_or_tampered"] is True
    # rebuild restores truth (ACCEPTED disappears)
    restored = projection.rebuild_projection(store.events(bid))
    assert restored["cards"]["C-001"]["state"] != "ACCEPTED"
    assert restored["projection_digest"] == d0


def test_add_dependency_running_and_cycle_rejected(tmp_path):
    store, draft, bid = _setup(tmp_path, cards=[
        H.card("C-001", depends_on=["C-002"], write_scope=["artifacts/a.json"]),
        H.card("C-002", write_scope=["artifacts/b.json"]),
        H.card("C-003", write_scope=["artifacts/c.json"]),
    ])
    evs = store.events(bid)
    ok = graph.validate_add_dependency(evs, "C-003", "C-002")
    assert ok["ok"] is True
    with pytest.raises(BoardRefusal) as ei:
        graph.validate_add_dependency(evs, "C-002", "C-001")  # C-001 already depends on C-002 -> cycle
    assert ei.value.code == "DEPENDENCY_CYCLE"
    store.append(bid, "CARD_CLAIMED", "IOEL", "d", {"lease_id": "L", "epoch": 1, "fencing_token": "f", "attempt_no": 1}, card_id="C-002", scope="FORMAL")
    with pytest.raises(BoardRefusal) as ei2:
        graph.validate_add_dependency(store.events(bid), "C-002", "C-003")
    assert ei2.value.code == "CARD_RUNNING_CANNOT_ADD_DEPENDENCY"
