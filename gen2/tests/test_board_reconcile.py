# -*- coding: utf-8 -*-
import copy
import pytest
from board.events import EventStore
from board import graph, gates, reconcile
from board.reconcile import Reconciler, run_oracle, trace_accepted_card
from board.gates import EvidenceService
from board.contracts.common import digest_obj
import helpers as H


def _prep(tmp_path, card, board_id="B-RC"):
    store = EventStore(tmp_path / "r.jsonl")
    draft = H.compile_board([card], board_id=board_id)
    bid = H.board_events(store, draft, scope="FORMAL", accepted=True)
    compiled = next(c for c in draft["cards"] if c["card_id"] == card["card_id"])
    store.append(bid, "CARD_CLAIMED", "IOEL_DISPATCHER", "d",
                 {"lease_id": "LEASE-1", "epoch": 1, "fencing_token": "tok", "attempt_no": 1},
                 card_id=card["card_id"], scope="FORMAL")
    store.append(bid, "ATTEMPT_SUBMITTED", "WORKER", "exec-1", {"artifact": "x"},
                 card_id=card["card_id"], scope="FORMAL")
    ev = EvidenceService(store, bid)
    rec = Reconciler(store, bid, ev)
    return store, draft, compiled, bid, ev, rec


def _kw(rec_id="REC-1", exec_id="EXEC-1", exec_model="model-a", rec_model="model-b",
        independence="CROSS_MODEL_CALIBRATED", cal_status="CALIBRATED", ceiling="HIGH",
        fresh=True, **over):
    d = dict(attempt_no=1, executor_id=exec_id, executor_model=exec_model,
             reconciler_id=rec_id, reconciler_model=rec_model, fresh_context=fresh,
             calibration_id="CAL-1" if cal_status == "CALIBRATED" else "CAL-NONE",
             calibration_status=cal_status, independence_level=independence,
             allowed_risk_ceiling=ceiling)
    d.update(over)
    return d


def test_ac_07_08_self_report_and_role_separation_rejected(tmp_path):
    store, draft, card, bid, ev, rec = _prep(tmp_path, H.card("C-001"))
    # F01 TASK_DONE only
    r1 = rec.reconcile(card, {"task_done": True}, **_kw())
    assert r1["verdict"] == "REJECT" and "TASK_DONE_ONLY_NOT_ERC" in r1["findings"]
    # F02 worker completion/verdict payload
    sub = H.valid_submission(); sub["payload"] = {"completion": "ACCEPTED"}
    r2 = rec.reconcile(card, sub, **_kw())
    assert r2["verdict"] == "REJECT" and "WORKER_COMPLETION_FORBIDDEN" in r2["findings"]
    # F05 executor self reconcile -> rejected
    r3 = rec.reconcile(card, H.valid_submission(), **_kw(rec_id="EXEC-1"))
    assert r3["verdict"] == "REJECT" and "RECONCILER_IS_EXECUTOR" in r3["findings"]
    # old/false fresh context -> rejected
    r4 = rec.reconcile(card, H.valid_submission(), **_kw(fresh=False))
    assert r4["verdict"] == "REJECT" and "RECONCILER_CONTEXT_NOT_FRESH" in r4["findings"]
    # F07 executor-supplied checker
    sub5 = H.valid_submission(); sub5["checker_provided_by_executor"] = True
    r5 = rec.reconcile(card, sub5, **_kw())
    assert r5["verdict"] == "REJECT" and "CHECKER_SUPPLIED_BY_EXECUTOR" in r5["findings"]
    # none of these appended RECONCILIATION_ACCEPTED nor called ERC
    assert all(e["event_type"] != "RECONCILIATION_ACCEPTED" for e in store.events(bid))


def test_ac_08_same_model_label_and_high_risk_blocked(tmp_path):
    # low/medium same model -> allowed but labelled SAME_MODEL_BOUNDED
    store, draft, card, bid, ev, rec = _prep(tmp_path, H.card("C-001"), board_id="B-SM")
    sub = H.valid_submission()
    r = rec.reconcile(card, sub, **_kw(exec_model="same-model", rec_model="same-model",
                                       independence="FRESH_SAME_MODEL_BOUNDED", cal_status="UNCALIBRATED",
                                       ceiling="MEDIUM"))
    assert r["verdict"] == "ACCEPT"
    assert r["same_model"] is True and r["same_model_bounded_label"] == "SAME_MODEL_BOUNDED"
    assert r["independence_level"] == "FRESH_SAME_MODEL_BOUNDED"
    # unlabeled cross-model claim with same model -> rejected
    store2, draft2, card2, bid2, ev2, rec2 = _prep(tmp_path / "b", H.card("C-002"), board_id="B-SM2")
    r2 = rec2.reconcile(card2, H.valid_submission(), **_kw(exec_model="same-model", rec_model="same-model",
                        independence="CROSS_MODEL_CALIBRATED", cal_status="UNCALIBRATED", ceiling="HIGH"))
    assert r2["verdict"] == "REJECT" and "SAME_MODEL_UNLABELED_OR_UNCALIBRATED" in r2["findings"]
    # F36 high risk with only FRESH_SAME_MODEL_BOUNDED -> blocked, no ERC
    high = H.card("C-PUB", action_classes=["external_publication"])
    store3, draft3, card3, bid3, ev3, rec3 = _prep(tmp_path / "h", high, board_id="B-HR")
    assert card3["risk_tier"] == "HIGH" and card3["authorization_shape"] == "GATE_REQUIRED"
    r3 = rec3.reconcile(card3, H.valid_submission(), gate_decision_receipt={"decision": "ACCEPT", "action_digest": "x"},
                        **_kw(exec_model="same", rec_model="same", independence="FRESH_SAME_MODEL_BOUNDED",
                              cal_status="UNCALIBRATED", ceiling="HIGH"))
    assert r3["verdict"] == "REJECT"
    assert "RECONCILIATION_BLOCKED_NEED_HIGHER_INDEPENDENCE" in r3["findings"]
    assert "erc" not in r3
    assert all(e["event_type"] != "RECONCILIATION_ACCEPTED" for e in store3.events(bid3))


def test_ac_08_high_risk_fresh_oracle_accept_calls_pave_erc(tmp_path):
    high = H.card("C-PUB", action_classes=["external_publication"])
    store, draft, card, bid, ev, rec = _prep(tmp_path, high, board_id="B-HR2")
    gate_receipt = {"decision": "ACCEPT", "action_digest": "a" * 64, "gate_id": "G-X", "consumed": True}
    sub = H.valid_submission()
    r = rec.reconcile(card, sub, gate_decision_receipt=gate_receipt,
                      **_kw(exec_model="same", rec_model="same", independence="AUTO_ORACLE",
                            cal_status="UNCALIBRATED", ceiling="HIGH"))
    assert r["verdict"] == "ACCEPT"
    assert r["erc"]["ok"] is True and r["erc"]["facts"]["ERC"] is True
    assert r["same_model_bounded_label"] == "SAME_MODEL_BOUNDED"
    types = [e["event_type"] for e in store.events(bid)]
    assert "EVIDENCE_BOUND" in types and "RECONCILIATION_ACCEPTED" in types
    red = graph.reduce_board(store.events(bid))
    assert red["cards"]["C-PUB"]["state"] == "ACCEPTED"
    # trace back chain
    tr = trace_accepted_card(store.events(bid), "C-PUB", expected_subject_digest=r["subject_digest"])
    assert tr["ok"] is True and tr["code"] == "TRACE_OK"
    assert tr["chain"]["intent_refs"] and tr["chain"]["research_refs"]
    assert tr["chain"]["oracle_raw"]["ok"] is True
    # changing subject digest breaks trace
    tr2 = trace_accepted_card(store.events(bid), "C-PUB", expected_subject_digest="0" * 64)
    assert tr2["ok"] is False and "subject_digest_mismatch" in tr2["missing"]


def test_tamper_duplicate_partial_and_text_guards_rejected(tmp_path):
    store, draft, card, bid, ev, rec = _prep(tmp_path, H.card("C-001"))
    # F03 oracle/test modified
    sub = H.valid_submission(); sub["oracle_digest"] = "0" * 64
    r = rec.reconcile(card, sub, **_kw())
    assert r["verdict"] == "REJECT" and "ORACLE_MODIFIED" in r["findings"]
    # F04 contract changed
    sub = H.valid_submission(); sub["contract_digest"] = "0" * 64
    r = rec.reconcile(card, sub, **_kw())
    assert r["verdict"] == "REJECT" and "CARD_CONTRACT_MISMATCH" in r["findings"]
    # F08 duplicate same-source evidence counted twice
    sub = H.valid_submission()
    sub["evidence_sources"] = [{"id": "A", "sha256": "e" * 64}, {"id": "B", "sha256": "e" * 64}]
    sub["claimed_independent_sources"] = 2
    r = rec.reconcile(card, sub, **_kw())
    assert r["verdict"] == "REJECT" and "DUPLICATE_SOURCE_EVIDENCE" in r["findings"]
    # F11 handoff text approved no ledger
    sub = H.valid_submission(); sub["handoff_text"] = "owner approved"; sub["ledger_receipt"] = None
    r = rec.reconcile(card, sub, **_kw())
    assert r["verdict"] == "REJECT" and "TEXT_APPROVAL_NOT_LEDGER" in r["findings"]
    # F12 receipt from another board/card
    sub = H.valid_submission(); sub["receipt_board_id"] = "B-OTHER"
    r = rec.reconcile(card, sub, **_kw())
    assert r["verdict"] == "REJECT" and "RECEIPT_SUBJECT_MISMATCH" in r["findings"]
    # F13 same subject double ID
    sub = H.valid_submission(); sub["subject_ids"] = ["SX", "SX"]; sub["claimed_unique_subjects"] = 2
    r = rec.reconcile(card, sub, **_kw())
    assert r["verdict"] == "REJECT" and "DUPLICATE_SUBJECT_ID" in r["findings"]
    # F14 partial oracle pass claimed full PASS -> independent oracle fails -> REWORK
    sub = H.valid_submission({"total": 100, "name": "ok"})
    # make one of two checks fail
    sub["subject"] = {"total": 100}  # name missing -> required field check passes but custom check name exists fails
    r = rec.reconcile(card, sub, **_kw())
    assert r["verdict"] == "REWORK" and "ORACLE_FAILED_OR_PARTIAL_PASS" in r["findings"]
    # negative control that unexpectedly passes -> REWORK
    sub = H.valid_submission()
    sub["negative_controls"] = [{"subject": {"total": 100, "name": "still-valid"}}]
    r = rec.reconcile(card, sub, **_kw())
    assert r["verdict"] == "REWORK" and "NEGATIVE_CONTROL_DID_NOT_FAIL" in r["findings"]
    # missing negative controls -> REWORK
    sub = H.valid_submission(); sub["negative_controls"] = []
    r = rec.reconcile(card, sub, **_kw())
    assert r["verdict"] == "REWORK" and "NEGATIVE_CONTROL_NOT_RUN" in r["findings"]
    # F10 high-risk progress 90% not evidence
    high = H.card("C-PUB", action_classes=["external_publication"])
    store2, draft2, card2, bid2, ev2, rec2 = _prep(tmp_path / "p", high, board_id="B-PR")
    r2 = rec2.reconcile(card2, {"progress": 90, "percent": 90},
                        gate_decision_receipt={"decision": "ACCEPT", "action_digest": "a" * 64},
                        **_kw(exec_model="same", rec_model="same", independence="AUTO_ORACLE",
                              cal_status="UNCALIBRATED", ceiling="HIGH"))
    assert r2["verdict"] == "REJECT" and "PROGRESS_IS_NOT_EVIDENCE" in r2["findings"]
    # F09 stale evidence version -> REWORK
    store3, draft3, card3, bid3, ev3, rec3 = _prep(tmp_path / "s", H.card("C-003"), board_id="B-ST")
    binding = ev3.bind_evidence("C-003", subject_digest=digest_obj(H.subject_valid()),
                                oracle_id="oracle-test-1", oracle_version="1.0",
                                tool_versions={"board_kernel": "1.0.0", "python": "3.12"},
                                source_refs=["local:1"], source_as_of="2026-12-29T00:00:00Z", ttl_seconds=100)
    r3 = rec3.reconcile(card3, H.valid_submission(), evidence_binding_id=binding["binding_id"],
                        current_versions={"oracle_version": "2.0"}, **_kw())
    assert r3["verdict"] == "REWORK" and any("STALE_EVIDENCE" in f for f in r3["findings"])
    # F35 old receipt permanently invalid after invalidation; new binding accepted
    ev3.invalidate(binding["binding_id"], "ORACLE_VERSION_CHANGED", "oracle 2.0")
    r4 = rec3.reconcile(card3, H.valid_submission(), evidence_binding_id=binding["binding_id"], **_kw())
    assert r4["verdict"] == "REWORK" and any("EVIDENCE_INVALIDATED_PERMANENT" in f for f in r4["findings"])
    new_b = ev3.bind_evidence("C-003", subject_digest=digest_obj(H.subject_valid()),
                              oracle_id="oracle-test-1", oracle_version="2.0",
                              tool_versions={"board_kernel": "1.0.0", "python": "3.12"},
                              source_refs=["local:1"], source_as_of="2026-12-29T00:00:00Z", ttl_seconds=100)
    r5 = rec3.reconcile(card3, H.valid_submission(), evidence_binding_id=new_b["binding_id"],
                        current_versions={"oracle_version": "2.0"}, **_kw())
    assert r5["verdict"] == "ACCEPT"
