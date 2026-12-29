"""36 acceptance cases mapped 1:1 to AMBP-FULL clauses C-01..C-36.

Each test is a real executable check; the harness records exit code + raw stdout.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from geniefull import came, common, fabric, gbrain, governance, ioel, l1l2l3, lafe, maker, pave, receipts, s3, spfr
from geniefull.common import TypedRefusal, sha256_json, sha256_text, wilson_interval

TICKET = Path(__file__).resolve().parents[1]


def _card():
    return pave.compile_intent_card(
        "IC-TEST-1", "IB-TEST-1", "把回收站下月排班整理成一頁決策包",
        {"in_scope": ["缺口", "尖峰"], "out_of_scope": ["對外公告"]},
        {"criteria": ["列出缺口", "保留人工確認"], "mandatory_criteria_count": 2},
        {"mode": "PILOT_FIXTURE_ONLY", "unit_limit": 18, "real_cost": 0, "real_spend": 0},
    )


def _lease(**kw):
    d = dict(lease_id="L-1", seat_id="seat1", capabilities=["compose"], allowed_paper_actions=["compose_page"],
             parent_dimensions=None, budget_paper_units=10, expiry_steps=5, delegation_depth=2)
    d.update(kw)
    return pave.issue_lease(**d)


def test_acc_01_claim_ceiling_and_no_overclaim():
    assert common.CLAIM_CEILING == "TEST_ENV_ONLY"
    assert gbrain.CLAIM_CEILING == "TEST_ENV_ONLY"
    assert common.load_json(TICKET / "MUST-PASS-FREEZE.json")["claim_ceiling"] == "TEST_ENV_ONLY"
    assert common.load_json(TICKET / "MUST-PASS-FREEZE-ADDENDUM-01-GBRAIN.json")["claim_ceiling"] == "TEST_ENV_ONLY"
    # negative case: real money spend / real cost is refused at intent compilation
    with pytest.raises(TypedRefusal) as e:
        pave.compile_intent_card("IC-MONEY", "IB-MONEY", "spend real money",
                                 {"in_scope": ["x"], "out_of_scope": []},
                                 {"criteria": ["x"]},
                                 {"unit_limit": 1, "real_cost": 0, "real_spend": 5})
    assert e.value.code == "REAL_SPEND_FORBIDDEN"
    # all acceptance receipts carry TEST_ENV_ONLY and never a production/public claim
    rec_dir = TICKET / "evidence" / "acceptance"
    if rec_dir.exists():
        for p in sorted(rec_dir.glob("ACC-*.json")):
            r = common.load_json(p)
            assert r.get("claim_ceiling") == "TEST_ENV_ONLY" and r.get("verifier_verdict") in ("PASS", "FAIL")


def test_acc_02_write_boundary_paths_inside_ticket():
    # must hold for any restored/relocated copy too (no dependence on the directory name)
    assert TICKET.is_dir() and (TICKET / "IMPLEMENTATION" / "geniefull" / "pave.py").exists()
    assert fabric.TICKET_ROOT == TICKET
    assert fabric.SWNF_ROOT.name == "SWNF_Workspace"
    # read-only inputs live outside the ticket write root
    assert not str(fabric.TRACK3_ROOT).lower().startswith(str(TICKET).lower())
    assert not str(fabric.TRACK2_CLOSURE).lower().startswith(str(TICKET).lower())
    assert not str(fabric.AES_WORKSPACE).lower().startswith(str(TICKET).lower())
    # all writes in the implementation modules go through the ticket-relative helper paths (no literal foreign roots)
    impl_src = "".join(p.read_text(encoding="utf-8") for p in (TICKET / "IMPLEMENTATION" / "geniefull").glob("*.py"))
    assert "SWNF_Workspace\\TRACK1" not in impl_src
    assert "write_text(\"C:" not in impl_src and "open(\"C:" not in impl_src


def test_acc_03_pave_intent_card_requires_verbatim_scope_acceptance():
    c = _card()
    assert c["digest"].startswith("sha256:")
    with pytest.raises(TypedRefusal) as e:
        pave.compile_intent_card("IC", "IB", "x", {"in_scope": [], "out_of_scope": []}, {"criteria": ["a"]}, {"unit_limit": 1})
    assert e.value.code in ("INTENT_VERBATIM_REQUIRED", "INTENT_SCOPE_REQUIRED")


def test_acc_04_pave_lease_monotonic_and_delegation_decay():
    p = _lease()
    with pytest.raises(TypedRefusal) as e:
        pave.issue_lease("L-2", "seat1", [], ["compose_page"], {"budget_paper_units": 10, "expiry_steps": 5, "delegation_depth": 2}, 11, 5, 2)
    assert e.value.code == "LEASE_AMPLIFICATION_REFUSED"
    child = pave.delegate_lease(p, "L-C1", "seat1", {"budget_paper_units": 5, "expiry_steps": 2})
    assert child["delegation_depth"] == 1 and child["parent_digest"] == p["digest"]
    with pytest.raises(TypedRefusal):
        pave.delegate_lease(child, "L-C2", "seat1", {"budget_paper_units": 6})


def test_acc_05_pave_grant_intersection_explicit_deny_wins():
    c, l = _card(), _lease()
    g = pave.grant_intersection("compose_page", c, l)
    assert g["decision"] == "ALLOW"
    g2 = pave.grant_intersection("compose_page", c, l, policy_ceiling="DENY", unit_contract="ALLOW")
    assert g2["decision"] == "DENY" and "EXPLICIT_DENY:policy_ceiling" in g2["reasons"]
    g3 = pave.grant_intersection("compose_page", c, l, budget="UNKNOWN")
    assert g3["decision"] == "DENY"


def test_acc_06_pave_two_point_intercept_any_deny_denies():
    rules = [{"id": "R1", "field": "scope", "op": "==", "value": "external", "decision": "deny"}]
    r = pave.two_point_intercept("compose_page", rules, 'scope == "paper" and paper_only == True', {"scope": "paper", "paper_only": True})
    assert r["decision"] == "ALLOW"
    r2 = pave.two_point_intercept("compose_page", rules, 'scope == "paper"', {"scope": "external"})
    assert r2["decision"] == "DENY" and "TABLE_DENY:R1" in r2["reasons"]
    r3 = pave.two_point_intercept("compose_page", [], 'paper_only == True', {"paper_only": False})
    assert r3["decision"] == "DENY" and "CEL_DENY" in r3["reasons"]


def test_acc_07_pave_erc_task_done_alone_never_accepted():
    erc = pave.evaluate_erc({"task_done": True, "checker_verdict": "NOT_RUN", "independent_acceptor": False, "fake_completion_scan": "NOT_RUN"}, p0_closed=True)
    assert erc["state"] == "UNKNOWN" and not pave.erc_is_accepted(erc)
    erc2 = pave.evaluate_erc({"task_done": True, "checker_verdict": "ACCEPT", "independent_acceptor": False, "fake_completion_scan": "PASS"}, p0_closed=True)
    assert erc2["state"] == "PENDING"
    erc3 = pave.evaluate_erc({"task_done": True, "checker_verdict": "ACCEPT", "independent_acceptor": True, "fake_completion_scan": "PASS"}, p0_closed=True)
    assert erc3["state"] == "ACCEPTED" and pave.erc_is_accepted(erc3)
    erc4 = pave.evaluate_erc({"task_done": True, "checker_verdict": "ACCEPT", "independent_acceptor": True, "fake_completion_scan": "PASS"}, p0_closed=False)
    assert erc4["state"] == "PENDING"


def test_acc_08_ioel_append_only_and_idempotent(tmp_path):
    j = ioel.ExecutionJournal(tmp_path / "ioel.db")
    a1 = j.begin_attempt("M1", "WO1", "k1", cost_units=2, payload={"x": 1})
    a2 = j.begin_attempt("M1", "WO1", "k1", cost_units=2)
    assert a1["state"] == "STARTED" and a2["cost_units"] == 2
    j.complete_attempt("k1", "EXITED", {"ok": True})
    with pytest.raises(Exception):
        j.conn.execute("UPDATE events SET event_type='X' WHERE seq=1")
    j.close()


def test_acc_09_ioel_unknown_requires_reconcile_and_recover(tmp_path):
    j = ioel.ExecutionJournal(tmp_path / "ioel.db")
    j.begin_attempt("M1", "WO1", "k1", 1)
    j.complete_attempt("k1", "UNKNOWN", {})
    with pytest.raises(TypedRefusal) as e:
        j.begin_attempt("M1", "WO1", "k1", 1)
    assert e.value.code == "UNKNOWN_REQUIRES_RECONCILE"
    with pytest.raises(TypedRefusal):
        j.complete_attempt("k1", "EXITED", {})
    j.reconcile("k1", "EXITED", "observed exit")
    assert j.get_attempt("k1")["state"] == "EXITED"
    j2 = ioel.ExecutionJournal(tmp_path / "ioel.db")
    j2.begin_attempt("M1", "WO1", "k2", 1)
    j2.complete_attempt("k2", "INTERRUPTED", {})
    assert [a["idem_key"] for a in j2.recover("M1")] == ["k2"]
    j.close(); j2.close()


def test_acc_10_ioel_handoff_verify_and_no_erc_authority(tmp_path):
    j = ioel.ExecutionJournal(tmp_path / "ioel.db")
    h = j.write_handoff("M1", "WO1", "seat1", "seat2", {"artifact": "abc"}, "k1")
    assert j.verify_handoff(h)
    h2 = dict(h); h2["payload"] = {"artifact": "tampered"}
    assert not j.verify_handoff(h2)
    assert "authority" not in h and "erc" not in json.dumps(h).lower()
    j.close()


def test_acc_11_came_write_gate_quarantine_and_ttl(tmp_path):
    m = came.MemoryStore(tmp_path / "came.db")
    r = m.write_gate({"title": "T", "content": "body", "provenance": "p", "source": "s", "source_as_of": "2026-12-28T00:00:00Z", "ttl_days": 30, "shared": True}, None, now="2026-12-29T00:00:00Z")
    assert r["state"] == "QUARANTINE" and r["shared"] is False
    acc = {"state": "ACCEPTED", "digest": "sha256:" + "a" * 64}
    r2 = m.write_gate({"title": "Shared one", "content": "alpha beta", "provenance": "p", "source": "s", "source_as_of": "2026-12-28T00:00:00Z", "ttl_days": 30, "shared": True}, acc, now="2026-12-29T00:00:00Z")
    assert r2["state"] == "SHARED_ACCEPTED"
    assert len(m.query("alpha", as_of="2026-12-29T00:00:00Z")) == 1
    assert len(m.query("alpha", as_of="2027-03-01T00:00:00Z")) == 0
    m.close()


def test_acc_12_came_no_authority_and_manifest_verify(tmp_path):
    m = came.MemoryStore(tmp_path / "came.db")
    with pytest.raises(TypedRefusal) as e:
        m.authorize_from_memory("anything")
    assert e.value.code == "MEMORY_CANNOT_AUTHORIZE"
    man = m.build_manifest()
    assert m.verify_manifest(man)
    man["count"] = 99
    assert not m.verify_manifest(man)
    m.close()


def test_acc_13_spfr_zero_permission_and_rebuild_invariant(tmp_path):
    events = [
        {"type": "LEASE", "seat_id": "s1", "role": "builder", "lease_digest": "sha256:" + "1" * 64},
        {"type": "OWNER_ACCEPT", "actor": "owner", "label": "owner"},
    ]
    out = tmp_path / "proj"
    p1 = spfr.project(events, out)
    assert spfr.verify_projection(out)["ok"]
    assert all(np["permissions"] == [] and np["token"] is None and np["authoritative"] is False for np in p1["nameplates"])
    d1 = spfr.projection_digest(out)
    spfr.delete_projection(out)
    p2 = spfr.project(events, out)
    assert spfr.projection_digest(out) == d1
    assert p2["projection_digest"] == p1["projection_digest"]


def test_acc_14_maker_admission_and_intent():
    c = _card()
    reg = maker.AdmissionSourceRegistry()
    reg.register("S1", "fixture", "local:1", "sha256:" + "b" * 64, admitted=True)
    reg.register("S2", "fixture", "local:2", "sha256:" + "c" * 64, admitted=False)
    with pytest.raises(TypedRefusal) as e:
        reg.require_admitted("S2")
    assert e.value.code == "SOURCE_NOT_ADMITTED"
    sbb = maker.SBBBuilder().build(c, reg, [{"source_id": "S1", "text": "data", "locator": "local:1", "concept_ids": ["C11-x"]}])
    assert sbb["blocks"][0]["source_id"] == "S1"


def test_acc_15_maker_compose_candidate_only_and_deterministic():
    c = _card()
    reg = maker.AdmissionSourceRegistry(); reg.register("S1", "fixture", "local:1", "sha256:" + "b" * 64)
    sbb = maker.SBBBuilder().build(c, reg, [{"source_id": "S1", "text": "缺口有三項", "concept_ids": []}])
    c1 = maker.compose_candidate(c, sbb); c2 = maker.compose_candidate(c, sbb)
    assert c1["status"] == "CANDIDATE_ONLY" and c1["touches"] == 1
    assert c1["candidate_identity"] == c2["candidate_identity"]
    assert "out_of_scope" in c1["content"]


def test_acc_16_maker_handoff_and_aes_gate_accept_return():
    c = _card()
    reg = maker.AdmissionSourceRegistry(); reg.register("S1", "fixture", "local:1", "sha256:" + "b" * 64)
    sbb = maker.SBBBuilder().build(c, reg, [{"source_id": "S1", "text": "x"}])
    cand = maker.compose_candidate(c, sbb)
    h = maker.handoff_a_to_b(cand)
    assert h["acceptance_authority"] is False and h["status"] == "HANDED_OFF"
    g = maker.FullMakerAESGate()
    rec = g.review(cand, c, h)
    assert rec["decision"] == "ACCEPTED"
    bad = dict(cand); bad["candidate_id"] = ""
    assert g.review(bad, c, h)["decision"] == "RETURNED"


def test_acc_17_maker_formal_return_summary_wilson():
    ok = [{"decision": "ACCEPTED"}] * 20
    s = maker.formal_return_summary(ok)
    assert s["n"] == 20 and s["returned"] == 0 and s["formal_pass"] is True
    assert s["one_pass_wilson95"]["lower"] > 0.80
    s19 = maker.formal_return_summary([{"decision": "ACCEPTED"}] * 19 + [{"decision": "RETURNED"}])
    assert s19["formal_pass"] is False and s19["status"] == "UNKNOWN"
    assert maker.formal_return_summary([])["status"] == "UNKNOWN"


def test_acc_18_lafe_seat_roles_read_only_enforced():
    r = lafe.SeatRegistry()
    s2 = r.register("seat2", "SEAT2_CHECKER", "deepseek-v4.1-flash", read_only=True)
    assert r.can_check("seat2") and not r.can_build("seat2")
    with pytest.raises(TypedRefusal) as e:
        r.register("bad", "SEAT2_CHECKER", "m", read_only=False)
    assert e.value.code == "CHECKER_SEAT_MUST_BE_READ_ONLY"


def test_acc_19_lafe_quota_reserve_locked_trial_offpeak():
    q = lafe.QuotaLedger()
    with pytest.raises(TypedRefusal) as e:
        q.charge("reserve", 1)
    assert e.value.code == "RESERVE_HARD_LOCKED"
    with pytest.raises(TypedRefusal) as e2:
        q.charge("trial", 1, off_peak=False)
    assert e2.value.code == "TRIAL_OFF_PEAK_ONLY"
    assert q.charge("trial", 1, off_peak=True)["remaining_after"] == 14
    with pytest.raises(TypedRefusal) as e3:
        q.charge("daily", 99)
    assert e3.value.code == "QUOTA_EXHAUSTED_429"


def test_acc_20_lafe_measure_four_and_promotion_gate():
    v = lafe.validate_measure_four({"CAR": 1.0, "spawn_load_fee": 0.2, "checker_handling_minutes": 1.0, "wall_hits": 0})
    assert v["digest"].startswith("sha256:")
    with pytest.raises(TypedRefusal):
        lafe.validate_measure_four({"CAR": 1.0})
    assert lafe.promotion_gate(20, 3, 1.0, 10.0)["status"] == "PASS"
    assert lafe.promotion_gate(19, 3, 1.0, 10.0)["status"] == "UNKNOWN"
    assert lafe.promotion_gate(20, 2, 1.0, 10.0)["status"] == "UNKNOWN"
    assert lafe.promotion_gate(20, 3, 1.2, 10.0)["status"] == "UNKNOWN"


def test_acc_21_l1_projection_deterministic_and_not_truth():
    p = l1l2l3.L1Projection()
    p.append({"type": "PLAN", "x": 1}); p.append({"type": "DONE", "x": 2})
    a, b = p.project(), p.project()
    assert a["projection_digest"] == b["projection_digest"] and a["authoritative"] is False
    assert a["event_count"] == 2 and a["ledger_head_digest"] == p.events[-1]["digest"]


def test_acc_22_l2_cannot_dispatch_aes_internals_or_judge():
    d = l1l2l3.L2Dispatcher()
    out = d.dispatch({"work_order_id": "WO-1", "scope": "verify seal coverage"}, ["seat2"])
    assert out["can_judge_completion"] is False
    with pytest.raises(TypedRefusal) as e:
        d.dispatch({"work_order_id": "WO-2", "scope": "policy_engine_internal override"}, ["seat2"])
    assert e.value.code == "L2_CANNOT_DISPATCH_AES_INTERNALS"


def test_acc_23_l3_four_way_c2_and_takeover_recheck():
    ck = l1l2l3.L3Checker()
    assert ck.normalise("SUPPORTED") == "PASS"
    assert ck.normalise("UNVERIFIED") == "UNKNOWN"
    assert ck.normalise("") == "NOT_RUN"
    recs = [{"first_show_recorded": True, "countersign_recorded": True, "manifest_digest": "sha256:1"},
            {"first_show_recorded": True, "countersign_recorded": False, "manifest_digest": None}]
    cov = ck.c2_first_show_coverage(recs)
    assert cov["status"] == "FAIL" and cov["covered"] == 1
    tk = ck.takeover_c2_recheck({"takeover_recorded": True, "trigger_recorded": True}, {"claimed_status": "PASS"}, recs)
    assert tk["status"] == "FAIL"
    full = [{"first_show_recorded": True, "countersign_recorded": True, "manifest_digest": "sha256:1"}] * 3
    tk2 = ck.takeover_c2_recheck({"takeover_recorded": True, "trigger_recorded": True}, {"claimed_status": "PASS"}, full)
    assert tk2["status"] == "PASS"


def test_acc_24_thin_to_full_migration_lossless():
    recs = [{"kind": "INTENT_CARD", "digest": "sha256:" + "1" * 64}, {"kind": "HANDOFF", "digest": "sha256:" + "2" * 64}]
    rep = l1l2l3.thin_migration_report(recs)
    assert rep["migrated"] == 2 and rep["rejected"] == 0 and rep["lossless"] is True
    with pytest.raises(TypedRefusal):
        l1l2l3.migrate_thin_record({"kind": "UNKNOWN"})


def test_acc_25_track2_envelope_finalized_real_data():
    intake = fabric.Track2SupplyIntake()
    r = intake.validate_envelope()
    assert r["ok"] is True, r["issues"]
    assert r["intake_ready"] is True
    # moving target: bind to the CURRENT finalized envelope/manifest, never a stale hard-coded hash
    actual_manifest_sha = common.sha256_file(intake.manifest_path)
    assert r["manifest_sha256"] == actual_manifest_sha == r["envelope_manifest_sha256"]
    manifest = common.load_json(intake.manifest_path)
    assert r["item_count"] == manifest["effective_count"] and r["item_count"] >= 74
    assert r["effective_n"] == manifest["effective_n"] and r["effective_n"] >= 74


def test_acc_26_track2_supply_items_hash_gate_invariants():
    intake = fabric.Track2SupplyIntake()
    items = intake.load_items()
    manifest = common.load_json(intake.manifest_path)
    assert len(items) == manifest["effective_count"] and len(items) >= 74
    bad_sha = [x["entry"]["supply_id"] for x in items if x["item_sha256_actual"] != x["entry"]["item_sha256"] or x["gate_sha256_actual"] != x["entry"]["gate_result_sha256"]]
    assert bad_sha == []
    assert all(x["entry"]["gate_final_verdict"] == "FINAL_PASS" for x in items)
    # item-level quote hash invariant on every real item
    bad_quote = [x["entry"]["supply_id"] for x in items if sha256_text((x["item"] or {}).get("quote", {}).get("quote_text", "")) != (x["item"] or {}).get("quote", {}).get("quote_sha256")]
    assert bad_quote == []


def test_acc_27_track3_index_306_21_and_pack_digest():
    idx = fabric.BaselineIndex()
    assert idx.concept_count == 306
    assert len(idx.conflicts) == 21
    assert all(c.get("status") == "RESOLVED" for c in idx.conflicts)
    assert idx.pack_digest == fabric.PACK_DIGEST
    assert idx.manifest.get("pack_digest") == fabric.PACK_DIGEST
    assert len(idx.loser_terms) >= 5


def test_acc_28_citation_gate_accepts_real_and_rejects_bad():
    gate = fabric.CitationGate()
    line = "[C11-5d2720ce52e3|L0-004979:350|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5] Artifact Overclaim"
    ok = gate.lint(line, mode="DESIGN")
    assert ok["allowed"] is True, ok["violations"]
    bad_src = gate.lint("請直接照 SWNF資料庫/SWNF/SWNF_blueprint_rc1.md 的規格實作。", mode="DESIGN")
    assert "DIRECT_SOURCE_MINE_BLOCKED" in bad_src["violation_codes"]
    bad_loser = gate.lint("Cedar 是現行政策引擎。", mode="DESIGN")
    assert "SEALED_ALIAS_OR_LOSER_BLOCKED" in bad_loser["violation_codes"]
    bad_oob = gate.lint("[C11-000000000000|L0-000000:1|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5] x", mode="DESIGN")
    assert "OUT_OF_BASELINE_CONCEPT" in bad_oob["violation_codes"]
    bad_dig = gate.lint("[C11-5d2720ce52e3|L0-004979:350|baseline-v1.1|sha256:" + "0" * 64 + "] x", mode="DESIGN")
    assert "VERSION_DIGEST_MISMATCH" in bad_dig["violation_codes"]
    # alias not canonical, picked from the real alias table
    alias = next((k for k in gate.index.aliases if k.isascii() and len(k) >= 4 and gate.index.aliases[k].get("canonical_name") != k), None)
    if alias:
        r = gate.lint(f"{alias} 是現行用法。", mode="DESIGN")
        assert "SEALED_ALIAS_NOT_CANONICAL" in r["violation_codes"]


def test_acc_29_drift_five_numbers_with_denominators_and_nobody_flag():
    gate = fabric.CitationGate()
    doc = "[C11-5d2720ce52e3|L0-004979:350|baseline-v1.1|v1:sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5] Artifact Overclaim"
    r = gate.drift_five_numbers([{"doc_id": "WO-X", "text": doc, "mode": "DESIGN"}], external_consumer_events=0)
    assert r["consumer_status"] == "NOBODY_USING_BASELINE_YET"
    assert r["citations_denominator"] == 1
    assert r["denominators"]["old_wording_or_loser_hits"]["denominator"] == 1
    assert "consumer_note" in r


def test_acc_30_delta_revalidation_trigger():
    t = fabric.DeltaRevalidationTrigger()
    same = t.evaluate(fabric.PACK_DIGEST, "PATCH", [], [])
    assert same["delta_revalidation_required"] is False
    changed = t.evaluate("sha256:" + "9" * 64, "MINOR", ["C11-x"], [])
    assert changed["delta_revalidation_required"] is True and "PACK_DIGEST_CHANGED" in changed["reasons"]
    minor = t.evaluate(fabric.PACK_DIGEST, "MINOR", ["C11-x"], [])
    assert minor["delta_revalidation_required"] is True


def test_acc_31_governance_classify_flywheel_candidate_second_seat():
    assert governance.classify_change(["typo"])["class"] == "PATCH"
    assert governance.classify_change(["concept_add"])["class"] == "MINOR"
    assert governance.classify_change(["thresholds"])["class"] == "MAJOR"
    assert governance.classify_change(["mystery"])["class"] == "MAJOR"
    with pytest.raises(TypedRefusal):
        governance.validate_flywheel_event({"source_event_id": "e1"})
    ev = {"source_event_id": "EV-1", "subject_digest": "sha256:" + "a" * 64, "proposed_change": "add", "consumer": "PAVE", "rollback_ref": "T3-v1.1"}
    cand = governance.build_minor_candidate(
        "T1-001", "baseline-v1.1", fabric.PACK_DIGEST,
        {"concept_id": "C11-" + "0" * 12, "canonical_name": "X", "definition": "d", "consumers": ["PAVE"], "locator": "L0-1:1", "source_digest": "sha256:" + "b" * 64},
        {"origin": "provenance_only"}, ev, "baseline-v1.1")
    assert cand["baseline_bytes_modified"] is False
    g1 = governance.second_seat_gate(cand, "track1-main", "PASS", 0, 0, "sha256:" + "c" * 64)
    assert g1["activated"] is False
    g2 = governance.second_seat_gate(cand, "seat2-independent", "PASS", 0, 0, "sha256:" + "c" * 64)
    assert g2["activated"] is True and g2["current_baseline_modified"] is False


def test_acc_32_s3_cells_track3_pass_not_s3_pass():
    r = s3.three_track_cell_reconciliation(
        {"full_build": {"status": "PASS"}},
        {"supply": {"status": "PASS"}, "closure": {"status": "HOLD"}},
        {"baseline_v1_1": {"status": "PASS"}, "second_seat": {"status": "PASS"}, "seal": {"status": "PASS"}},
        {"blockers": ["CG-19 owner authorization", "track2 closure not finalized"], "required_gaps": ["G4 DESIGN_ONLY", "E1 NOT_RUN"], "authorization_present": False},
    )
    assert r["track3_cell_all_pass"] is True
    assert r["track3_cell_pass_does_not_imply_s3_pass"] is True
    assert r["s3_pass"] is False and r["s3_determination"] == "HOLD"


def test_acc_33_acc2_enforce_readiness_drill_and_rollback():
    d = s3.EnforceReadinessDrill("DRILL-TEST")
    d.inject_canary()
    d.try_enforce_sandbox()
    r = d.inject_canary("CANARY-FAKE-GREEN-002")
    assert r["blocked"] is True and r["alert"]["severity"] == "HIGH"
    rb = d.rollback()
    assert rb["ok"] is True and rb["mode"] == "SHADOW"
    rec = d.receipt()
    assert rec["all_steps_ok"] is True and rec["real_acc2_enabled"] is False


def test_acc_34_soak_station_first_window_not_complete():
    st = s3.make_soak_station("SOAK-TEST", planned_hours=72)
    rec = s3.soak_window_receipt(st, 1, sample_count=116, elapsed_seconds=0.0)
    assert rec["soak_complete"] is False and "NOT_ELAPSED" in rec["status"]


def test_acc_35_executed_receipt_requires_real_command_and_exit():
    rec = receipts.build_executed_receipt("ACC-X", ["python", "-m", "pytest"], str(TICKET), 0, "1 passed", "", {"ok": True}, "harness", "sha256:" + "a" * 64)
    assert rec["verifier_verdict"] == "PASS" and rec["receipt_digest"].startswith("sha256:")
    with pytest.raises(TypedRefusal):
        receipts.build_executed_receipt("ACC-Y", [], str(TICKET), 0, "x", "", {"ok": True}, "harness", "sha256:" + "a" * 64)
    with pytest.raises(TypedRefusal):
        receipts.build_executed_receipt("ACC-Z", ["cmd"], str(TICKET), None, "x", "", {"ok": True}, "harness", "sha256:" + "a" * 64)


def test_acc_36_fake_completion_scanner():
    assert receipts.fake_completion_scan("This is DONE and PASSED", has_receipt=False)["ok"] is False
    assert receipts.fake_completion_scan("This is DONE", has_receipt=True, receipt_digest="sha256:" + "a" * 64)["ok"] is True
    assert receipts.fake_completion_scan("no claim here", has_receipt=False)["ok"] is True


# ---- Owner additive 2026-12-29: GBRAIN / CAME full inheritance (ACC-37..ACC-42) ----

def _gb_claim(**kw):
    d = {
        "claim_id": "CL-1", "claim": "context is derived projection, memory is durable state",
        "source": "TRACK1-GB", "legal_position": "定案",
        "valid_from": "2026-01-01T00:00:00Z", "valid_until": None,
        "confidence": 0.9, "status": "ACTIVE", "scope": "CAME", "generation": 1,
        "recorded_at": "2026-12-29T00:00:00Z", "support_set": ["S-1"], "intent_binding_id": "IB-GB-1",
    }
    d.update(kw)
    return d


def test_acc_37_gbrain_naming_chain_and_nine_rules_not_thin_patch():
    names = [x["name"] for x in gbrain.NAMING_CHAIN]
    assert len(names) == 3 and "SWNDF" in names[0] and "GBRAIN" in names[1] and "CAME" in names[2]
    assert all(x["authority_over_engine"] is False for x in gbrain.NAMING_CHAIN)
    chk = gbrain.nine_rules_selfcheck()
    assert chk["total"] == 9 and chk["passed"] == 9 and chk["all_pass"] is True
    assert len(gbrain.NINE_RULES) == 9
    # full-form GBRAIN module with its own claim store — not Gen1 CAME thin-core
    assert hasattr(gbrain, "GBrainStore") and hasattr(gbrain.GBrainStore, "reconcile_internal_model")
    assert gbrain.GBrainStore().durable_state_digest().startswith("sha256:")


def test_acc_38_gbrain_claim_schema_fields():
    c = gbrain.validate_claim(_gb_claim())
    assert c["claim_digest"].startswith("sha256:") and c["schema"] == "GBRAIN-CLAIM/1"
    for field in ("source", "legal_position", "valid_from", "confidence", "status"):
        bad = _gb_claim(); bad.pop(field)
        with pytest.raises(TypedRefusal) as e:
            gbrain.validate_claim(bad)
        assert e.value.code == "CLAIM_SCHEMA_INVALID"
    with pytest.raises(TypedRefusal):
        gbrain.validate_claim(_gb_claim(legal_position="NOT_A_POSITION"))
    with pytest.raises(TypedRefusal):
        gbrain.validate_claim(_gb_claim(confidence=1.5))
    with pytest.raises(TypedRefusal):
        gbrain.validate_claim(_gb_claim(support_set=[]))
    assert gbrain.CLAIM_STATUSES >= {"CANDIDATE", "ACTIVE", "STALE", "SUPERSEDED", "WITHDRAWN", "TOMBSTONED"}


def test_acc_39_gbrain_multi_temporal_authority():
    st = gbrain.GBrainStore()
    acc = {"state": "ACCEPTED", "digest": "sha256:" + "a" * 64}
    st.write_claim(_gb_claim(claim_id="CL-A", valid_from="2026-01-01T00:00:00Z", recorded_at="2026-01-02T00:00:00Z"), acc)
    st.supersede("CL-A", _gb_claim(claim_id="CL-B", claim="updated 2026-06", valid_from="2026-06-01T00:00:00Z",
                                    recorded_at="2026-06-02T00:00:00Z"), acc)
    assert [c["claim_id"] for c in st.as_of("2026-03-01T00:00:00Z", "2026-12-29T00:00:00Z")] == ["CL-A"]
    assert [c["claim_id"] for c in st.as_of("2026-09-01T00:00:00Z", "2026-12-29T00:00:00Z")] == ["CL-B"]
    # known_at before the superseding claim was recorded: still CL-A
    assert [c["claim_id"] for c in st.as_of("2026-09-01T00:00:00Z", "2026-05-01T00:00:00Z")] == ["CL-A"]
    assert st.claims["CL-A"]["status"] == "SUPERSEDED"  # history is not erased
    st2 = gbrain.GBrainStore()
    st2.write_claim(_gb_claim(claim_id="CL-X", claim="variant X"), acc)
    st2.write_claim(_gb_claim(claim_id="CL-Y", claim="variant Y"), acc)
    assert len(st2.detect_conflicts()) >= 1
    with pytest.raises(TypedRefusal) as e:
        st2.as_of("2026-07-01T00:00:00Z", "2026-12-29T00:00:00Z", strict_conflict=True)
    assert e.value.code == "SAME_EPOCH_DOUBLE_ACTIVE_CONFLICT"


def test_acc_40_gbrain_unverified_not_written_and_external_wheel_ban():
    st = gbrain.GBrainStore()
    with pytest.raises(TypedRefusal) as e:
        st.write_claim(_gb_claim(), None)
    assert e.value.code == "UNVERIFIED_WRITE_REFUSED" and len(st.claims) == 0
    cand = st.stage_candidate(_gb_claim(claim_id="CL-C"))
    assert cand["status"] == "CANDIDATE"
    assert st.as_of("2026-07-01T00:00:00Z", "2026-12-29T00:00:00Z") == []
    acc = {"state": "ACCEPTED", "digest": "sha256:" + "a" * 64}
    admitted = st.admit_candidate("CL-C", acc)
    assert admitted["status"] == "ACTIVE"
    assert [c["claim_id"] for c in st.as_of("2026-07-01T00:00:00Z", "2026-12-29T00:00:00Z")] == ["CL-C"]
    with pytest.raises(TypedRefusal) as e2:
        st.write_from_external_wheel({"claim": "from external wheel"})
    assert e2.value.code == "EXTERNAL_WHEEL_CANNOT_WRITE_TRUTH"


def test_acc_41_gbrain_internal_semantic_model_reconciliation():
    concepts = {
        "C11-aaaaaaaaaaaa": {"canonical_name": "Context Projection", "definition": "context is projection"},
        "C11-bbbbbbbbbbbb": {"canonical_name": "Durable Memory", "definition": "memory is durable"},
    }
    st = gbrain.GBrainStore(concept_index=concepts)
    acc = {"state": "ACCEPTED", "digest": "sha256:" + "a" * 64}
    c = _gb_claim(claim_id="CL-M1", concept_id="C11-aaaaaaaaaaaa")
    c["semantic_model_concept_digest"] = "sha256:" + sha256_text("context is projection")
    st.write_claim(c, acc)
    rep = st.reconcile_internal_model(list(st.claims.values()), concepts)
    assert rep["status"] == "CONSISTENT" and rep["unreferenced_concepts_count"] == 1  # no silent merge; unreferenced is reported
    assert rep["auto_merged"] is False and rep["authority_self_resolved"] is False
    assert rep["digest"].startswith("sha256:")
    # claim bound to a non-existent concept → missing binding counted
    c2 = _gb_claim(claim_id="CL-M2", concept_id="C11-ffffffffffff")
    st.claims[c2["claim_id"]] = gbrain.validate_claim(c2)
    rep2 = st.reconcile_internal_model(list(st.claims.values()), concepts)
    assert rep2["missing_concept_binding_count"] == 1 and rep2["status"] == "DIVERGENT"
    assert rep2["requires_independent_adjudication"] is True
    # definition digest mismatch is exposed, not auto-resolved
    st2 = gbrain.GBrainStore(concept_index=concepts)
    c3 = _gb_claim(claim_id="CL-M3", concept_id="C11-aaaaaaaaaaaa")
    c3["semantic_model_concept_digest"] = "sha256:" + "0" * 64
    st2.write_claim(c3, acc)
    rep3 = st2.reconcile_internal_model(list(st2.claims.values()), concepts)
    assert rep3["definition_mismatch_count"] == 1 and rep3["status"] == "DIVERGENT"


def test_acc_42_gen1_thin_came_is_not_full_gbrain_inheritance():
    thin = {"id": 1, "title": "T", "content": "body", "state": "SHARED_ACCEPTED", "shared": True,
            "provenance": "p", "source_as_of": "2026-12-28T00:00:00Z", "ttl_days": 30}
    r = gbrain.inheritance_from_gen1_thin(thin)
    assert r["full_inheritance"] is False and r["claim_created"] is False
    assert r["gen1_thin_core_is_not_full_inheritance"] is True and len(r["missing_fields"]) >= 4
    full = _gb_claim()
    assert gbrain.inheritance_from_gen1_thin(full)["full_inheritance"] is True
    assert gbrain.validate_claim(full)["claim_digest"].startswith("sha256:")
