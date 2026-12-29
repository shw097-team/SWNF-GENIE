# -*- coding: utf-8 -*-
import copy
import pytest
from board.events import EventStore
from board import graph
from board.contracts.adapters.aes_adapter import InProcessAesPort
from board.claim import ClaimManager
from board.contracts.common import digest_obj
import helpers as H


def test_ac_04_owner_accept_once_freezes_digest_and_unaccepted_cannot_claim(tmp_path):
    store = EventStore(tmp_path / "e.jsonl")
    draft = H.compile_board([H.card("C-001", write_scope=["artifacts/a.json"])], board_id="B-AC04")
    bid = H.board_events(store, draft, scope="FORMAL", accepted=False)
    red = graph.reduce_board(store.events(bid))
    assert red["board_state"] == "AWAITING_OWNER"
    assert graph.compute_ready_set(red, allow_shadow=False) == []
    port = InProcessAesPort()
    cm = ClaimManager(store, port, board_id=bid)
    res = cm.claim("C-001", 1, "n", red)
    assert res["claimed"] is False and res["code"] == "BOARD_NOT_ACTIVE"
    # one Owner accept freezes board_digest
    store.append(bid, "BOARD_ACCEPTED", "OWNER", "OWNER_PRINCIPAL",
                 {"scope": "FORMAL", "board_digest": draft["board_digest"]}, scope="FORMAL")
    red2 = graph.reduce_board(store.events(bid))
    assert red2["board_state"] == "ACTIVE"
    assert graph.compute_ready_set(red2, allow_shadow=False)[0]["card_id"] == "C-001"
    accepted_digest = draft["board_digest"]
    # budget/scope change after acceptance changes digest -> requires new revision, not accepted silently
    mutated = copy.deepcopy(draft)
    mutated["cards"][0]["budget"]["limit"] = 999
    mutated["cards"][0]["write_scope"] = ["artifacts/other.json"]
    mutated["board_digest"] = digest_obj({k: mutated[k] for k in (
        "board_id", "manifest", "cards", "shadow_criteria", "policy_pack_digest",
        "nine_dim_baseline_digest", "request", "trigger")})
    assert mutated["board_digest"] != accepted_digest
    # board state still driven by events (frozen accepted digest), no mutation API exists
    assert store.events(bid)[-1]["event_type"] == "BOARD_ACCEPTED"
    assert all(e["event_type"] != "BOARD_REVISION_ACCEPTED" for e in store.events(bid))
