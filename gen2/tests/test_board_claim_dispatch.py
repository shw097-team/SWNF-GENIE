# -*- coding: utf-8 -*-
import copy, threading, time
import pytest
from board.events import EventStore
from board.contracts.adapters.aes_adapter import InProcessAesPort, aes_mapping
from board.contracts.common import BoardRefusal, digest_obj
from board.claim import ClaimManager
from board.dispatch import Dispatcher, EgressGate
from board import graph
import helpers as H


def _board(tmp_path, cards=None, *, board_id="B-CL", scope="FORMAL"):
    store = EventStore(tmp_path / "b.jsonl")
    draft = H.compile_board(cards or [H.card("C-001", write_scope=["artifacts/a.json"]),
                                      H.card("C-002", write_scope=["artifacts/b.json"])], board_id=board_id)
    bid = H.board_events(store, draft, scope=scope, accepted=True)
    red = graph.reduce_board(store.events(bid))
    return store, draft, red, bid


def _claim_setup(tmp_path, cards=None, cap=3):
    store, draft, red, bid = _board(tmp_path, cards)
    port = InProcessAesPort(lease_seconds=300.0)
    now = [1000.0]
    cm = ClaimManager(store, port, board_id=bid, now_fn=lambda: now[0], active_cap=cap)
    return store, draft, red, bid, port, cm, now


def test_ac_09_claim_requires_ready_card_and_true_gate_not_claimable(tmp_path):
    store, draft, red, bid, port, cm, now = _claim_setup(tmp_path)
    # TRUE_GATE card refused
    with pytest.raises(BoardRefusal) as ei:
        cm.claim("G-NOPE", 1, "n", red)
    assert ei.value.code in ("CARD_NOT_FOUND", "TRUE_GATE_NOT_CLAIMABLE")
    # card with unmet dependency is not claimable
    store2 = EventStore(tmp_path / "b2.jsonl")
    d2 = H.compile_board([H.card("C-001", write_scope=["artifacts/a.json"]),
                          H.card("C-002", depends_on=["C-001"], write_scope=["artifacts/b.json"])], board_id="B-DEP")
    bid2 = H.board_events(store2, d2, scope="FORMAL")
    red2 = graph.reduce_board(store2.events(bid2))
    port2 = InProcessAesPort(); cm2 = ClaimManager(store2, port2, board_id=bid2)
    r = cm2.claim("C-002", 1, "n", red2)
    assert r["claimed"] is False and r["code"] == "CARD_NOT_READY"
    # non-active board (AWAITING_OWNER) cannot claim
    store3 = EventStore(tmp_path / "b3.jsonl")
    d3 = H.compile_board([H.card("C-001")], board_id="B-NA")
    bid3 = H.board_events(store3, d3, scope="FORMAL", accepted=False)
    red3 = graph.reduce_board(store3.events(bid3))
    cm3 = ClaimManager(store3, InProcessAesPort(), board_id=bid3)
    r3 = cm3.claim("C-001", 1, "n", red3)
    assert r3["claimed"] is False and r3["code"] == "BOARD_NOT_ACTIVE"


def test_ac_09_two_step_claim_single_winner_concurrency_and_bdu_mapping(tmp_path):
    store, draft, red, bid, port, cm, now = _claim_setup(tmp_path)
    c1 = next(c for c in draft["cards"] if c["card_id"] == "C-001")
    mapping = aes_mapping(bid, "C-001", digest_obj(c1), 1)
    results = []
    barrier = threading.Barrier(2)

    def worker():
        barrier.wait()
        results.append(cm.claim("C-001", 1, "n", red, now_s=1000.0))

    ts = [threading.Thread(target=worker) for _ in range(2)]
    [t.start() for t in ts]; [t.join() for t in ts]
    winners = [r for r in results if r.get("claimed")]
    losers = [r for r in results if not r.get("claimed")]
    assert len(winners) == 1 and len(losers) == 1
    assert winners[0]["dispatch_unit_id"] == mapping["dispatch_unit_id"]
    assert winners[0]["bdu"]["task_id"] == "C-001" and winners[0]["bdu"]["single_task_plan"] is True
    assert winners[0]["dispatchable"] is True
    assert losers[0]["code"] == "CLAIM_LOST" or losers[0]["code"] in ("CARD_ALREADY_LEASED",)
    # only one CARD_CLAIMED event
    types = [e["event_type"] for e in store.events(bid)]
    assert types.count("CARD_CLAIMED") == 1
    # a second claim while lease active loses (sole winner authority; same BDU)
    rep = cm.claim("C-001", 1, "n", red, now_s=1001.0)
    assert rep["claimed"] is False and rep["code"] in ("CLAIM_LOST", "CARD_ALREADY_LEASED")


def test_ac_09_active_cap_enforced_and_ticket_wrong_card_aborts(tmp_path):
    store, draft, red, bid, port, cm, now = _claim_setup(tmp_path, cap=1)
    r1 = cm.claim("C-001", 1, "n1", red, now_s=1000.0)
    assert r1["claimed"] is True
    r2 = cm.claim("C-002", 1, "n2", red, now_s=1000.0)
    assert r2["claimed"] is False and r2["code"] == "ACTIVE_CAP_EXCEEDED"
    # wrong card ticket abort
    class WrongTicketPort(InProcessAesPort):
        def issue_ticket(self, **kw):
            t = super().issue_ticket(**kw)
            t["task_id"] = "OTHER-CARD"
            return t
    store2, draft2, red2, bid2 = _board(tmp_path / "w", [H.card("C-001")], board_id="B-WRONG")
    cmw = ClaimManager(store2, WrongTicketPort(), board_id=bid2)
    rw = cmw.claim("C-001", 1, "n", red2)
    assert rw["claimed"] is False and rw["code"] == "TICKET_WRONG_CARD"


def test_ac_09_crash_recovery_reappends_claim_event_once(tmp_path):
    store, draft, red, bid, port, cm, now = _claim_setup(tmp_path)
    # simulate grant committed but event append failed: events disabled during claim
    cm.events = None
    r = cm.claim("C-001", 1, "n", red, now_s=1000.0)
    assert r["claimed"] is True and r["dispatchable"] is False and r["event"] is None
    # attach event store and recover
    cm.events = store
    rec1 = cm.recover_pending_claim_events(red)
    assert len(rec1) == 1
    rec2 = cm.recover_pending_claim_events(red)
    assert rec2 == []
    assert [e["event_type"] for e in store.events(bid)].count("CARD_CLAIMED") == 1
    # after recovery event exists; active lease still blocks a second claim
    rep = cm.claim("C-001", 1, "n", red, now_s=1001.0)
    assert rep["claimed"] is False and rep["code"] in ("CLAIM_LOST", "CARD_ALREADY_LEASED")


def test_ac_10_lease_heartbeat_expiry_reclaim_and_stale_fencing(tmp_path):
    store, draft, red, bid, port, cm, now = _claim_setup(tmp_path)
    r = cm.claim("C-001", 1, "n", red, now_s=1000.0)
    lease = r["lease_id"]; tok = r["fencing_token"]; ep = r["epoch"]; gid = r["grant_id"]
    # heartbeat at 1050 extends lease to 1350
    hb = cm.heartbeat(lease, ep, tok, now_s=1050.0)
    assert hb["ok"] is True
    # still active at 1100 (past original 1300? no, 1100<1300) -> advance beyond 1350
    assert port.check_lease(lease_id=lease, epoch=ep, fencing_token=tok, now_s=1300.0)["active"] is True
    redirst = cm.reclaim_expired(now_s=1400.0)
    assert len(redirst) == 1 and redirst[0]["lease_id"] == lease
    assert any(e["event_type"] == "LEASE_EXPIRED" for e in store.events(bid))
    # old token submission fails
    chk = port.check_lease(lease_id=lease, epoch=ep, fencing_token=tok, now_s=1400.0)
    assert chk["active"] is False and chk["code"] in ("LEASE_EXPIRED", "STALE_FENCING_TOKEN")
    # new claim gets epoch+1 and new fencing token
    red2 = graph.reduce_board(store.events(bid))
    # card state after LEASE_EXPIRED -> READY
    assert red2["cards"]["C-001"]["state"] == "READY"
    r2 = cm.claim("C-001", 2, "n2", red2, now_s=1410.0)
    assert r2["claimed"] is True and r2["epoch"] == ep + 1 and r2["fencing_token"] != tok
    # old fencing token with new lease -> STALE_FENCING_TOKEN
    stale = port.check_lease(lease_id=r2["lease_id"], epoch=ep, fencing_token=tok, now_s=1410.0)
    assert stale["active"] is False and stale["code"] == "STALE_FENCING_TOKEN"


def test_ac_10_egress_gate_enforces_lease_gate_idempotency_and_unknown_reconcile(tmp_path):
    store, draft, red, bid, port, cm, now = _claim_setup(tmp_path)
    r = cm.claim("C-001", 1, "n", red, now_s=1000.0)
    eg = EgressGate(store, port, bid, now_fn=lambda: now[0])
    calls = {"n": 0}
    def action():
        calls["n"] += 1
        return {"ok": True}
    # gate required but no decision -> rejected, zero effect
    out = eg.execute_effect(lease_id=r["lease_id"], epoch=r["epoch"], fencing_token=r["fencing_token"],
                            card_id="C-001", dispatch_unit_id=r["dispatch_unit_id"], action="local",
                            action_digest="a" * 64, idempotency_key="idem-1", side_effect_fn=action,
                            gate_required=True, now_s=1010.0)
    assert out["ok"] is False and out["code"] == "GATE_DECISION_REQUIRED" and calls["n"] == 0
    # wrong gate digest -> rejected
    bad_receipt = {"decision": "ACCEPT", "action_digest": "b" * 64}
    outb = eg.execute_effect(lease_id=r["lease_id"], epoch=r["epoch"], fencing_token=r["fencing_token"],
                             card_id="C-001", dispatch_unit_id=r["dispatch_unit_id"], action="local",
                             action_digest="a" * 64, idempotency_key="idem-1", side_effect_fn=action,
                             gate_decision_receipt=bad_receipt, gate_required=True,
                             gate_action_digest="a" * 64, now_s=1010.0)
    assert outb["ok"] is False and outb["code"] == "GATE_PAYLOAD_MISMATCH" and calls["n"] == 0
    # valid gate receipt -> executes once
    good_receipt = {"decision": "ACCEPT", "action_digest": "a" * 64}
    ok = eg.execute_effect(lease_id=r["lease_id"], epoch=r["epoch"], fencing_token=r["fencing_token"],
                           card_id="C-001", dispatch_unit_id=r["dispatch_unit_id"], action="local",
                           action_digest="a" * 64, idempotency_key="idem-1", side_effect_fn=action,
                           gate_decision_receipt=good_receipt, gate_required=True,
                           gate_action_digest="a" * 64, now_s=1010.0)
    assert ok["ok"] is True and ok["status"] == "APPLIED" and calls["n"] == 1
    # duplicate call same idempotency key -> no re-execution
    dup = eg.execute_effect(lease_id=r["lease_id"], epoch=r["epoch"], fencing_token=r["fencing_token"],
                            card_id="C-001", dispatch_unit_id=r["dispatch_unit_id"], action="local",
                            action_digest="a" * 64, idempotency_key="idem-1", side_effect_fn=action,
                            now_s=1011.0)
    assert dup["ok"] is True and dup["already_applied"] is True and calls["n"] == 1
    # UNKNOWN effect: exception -> status UNKNOWN; retry blocked until reconcile
    def boom():
        calls["n"] += 1
        raise RuntimeError("network_timeout")
    un = eg.execute_effect(lease_id=r["lease_id"], epoch=r["epoch"], fencing_token=r["fencing_token"],
                           card_id="C-001", dispatch_unit_id=r["dispatch_unit_id"], action="remote",
                           action_digest="c" * 64, idempotency_key="idem-2", side_effect_fn=boom,
                           now_s=1012.0)
    assert un["ok"] is False and un["status"] == "UNKNOWN" and calls["n"] == 2
    retry = eg.execute_effect(lease_id=r["lease_id"], epoch=r["epoch"], fencing_token=r["fencing_token"],
                              card_id="C-001", dispatch_unit_id=r["dispatch_unit_id"], action="remote",
                              action_digest="c" * 64, idempotency_key="idem-2", side_effect_fn=boom,
                              now_s=1013.0)
    assert retry["ok"] is False and retry["code"] == "UNKNOWN_EFFECT_MUST_RECONCILE_FIRST" and calls["n"] == 2
    # reconcile APPLIED -> cold restart resend doesn't re-execute (F25)
    eg.reconcile_unknown("idem-2", "APPLIED", "receipt-1")
    resend = eg.execute_effect(lease_id=r["lease_id"], epoch=r["epoch"], fencing_token=r["fencing_token"],
                               card_id="C-001", dispatch_unit_id=r["dispatch_unit_id"], action="remote",
                               action_digest="c" * 64, idempotency_key="idem-2", side_effect_fn=boom,
                               now_s=1014.0)
    assert resend["ok"] is True and resend["already_applied"] is True and calls["n"] == 2


def test_f33_reclaimed_old_worker_direct_egress_call_rejected_zero_effect(tmp_path):
    store, draft, red, bid, port, cm, now = _claim_setup(tmp_path)
    r = cm.claim("C-001", 1, "n", red, now_s=1000.0)
    # revoke/reclaim
    cm.revoke_lease(r["lease_id"], "reclaimed", now_s=1050.0)
    eg = EgressGate(store, port, bid, now_fn=lambda: 1060.0)
    called = {"n": 0}
    def side_effect():
        called["n"] += 1
        return "SHOULD NOT HAPPEN"
    out = eg.execute_effect(lease_id=r["lease_id"], epoch=r["epoch"], fencing_token=r["fencing_token"],
                            card_id="C-001", dispatch_unit_id=r["dispatch_unit_id"], action="delete",
                            action_digest="d" * 64, idempotency_key="idem-f33", side_effect_fn=side_effect,
                            now_s=1060.0)
    assert out["ok"] is False and out["code"] in ("LEASE_REVOKED", "STALE_FENCING_TOKEN", "LEASE_EXPIRED")
    assert out["side_effect_calls"] == 0 and called["n"] == 0


def test_dispatcher_shadow_zero_calls_formal_cap_and_stop_revokes(tmp_path):
    store, draft, red, bid = _board(tmp_path, [H.card("C-001", write_scope=["artifacts/a.json"]),
                                              H.card("C-002", write_scope=["artifacts/b.json"])], board_id="B-DISP")
    port = InProcessAesPort()
    cm = ClaimManager(store, port, board_id=bid)
    # shadow dispatcher: suggestions only, zero claim/worker calls
    disp_shadow = Dispatcher(store, port, cm, bid, shadow=True)
    before = len(port._tickets)
    sres = disp_shadow.dispatch_ready(red, formal=True)
    assert sres["dispatch_effect"] == 0 and sres["claim_calls"] == 0 and sres["worker_calls"] == 0
    assert len(port._tickets) == before
    assert len(sres["suggestions"]["suggested_claims"]) == 2
    # formal isolated dispatcher with canary cap = 1
    disp = Dispatcher(store, port, cm, bid, active_cap=1, canary=True, shadow=False)
    started = []
    res = disp.dispatch_ready(red, formal=True, worker_fn=lambda r: started.append(r["grant_id"]))
    assert res["dispatch_effect"] == 1 and len(started) == 1
    # stop board revokes active leases and blocks new dispatch (F32)
    stop = disp.stop_board("owner_stop")
    assert stop["ok"] is True and stop["revoked_leases"] >= 1 and stop["new_dispatch_allowed"] is False
    red_after = graph.reduce_board(store.events(bid))
    assert red_after["board_state"] == "STOPPED"
    assert graph.compute_ready_set(red_after, allow_shadow=False) == []
    res_after = disp.dispatch_ready(red_after, formal=True)
    assert res_after["dispatch_effect"] == 0
    # old lease token rejected after revoke
    g = list(port._grants.values())[0]
    chk = port.check_lease(lease_id=g["lease_id"], epoch=g["epoch"], fencing_token=g["fencing_token"], now_s=time.time())
    assert chk["active"] is False
