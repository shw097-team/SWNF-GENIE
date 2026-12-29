# -*- coding: utf-8 -*-
import copy, json
from pathlib import Path
import pytest
from board.contracts import models, baseline as baseline_mod, schema_validate
from board.contracts.common import digest_obj, sha256_text
from board.contracts.adapters.aes_adapter import aes_mapping, bdu_id
import helpers as H

SCHEMA_DIR = Path(__file__).resolve().parents[1] / "board" / "schema"


def test_schema_files_exist_and_parse():
    files = sorted(SCHEMA_DIR.glob("*.schema.json"))
    assert len(files) >= 10
    for f in files:
        s = json.loads(f.read_text(encoding="utf-8"))
        assert s.get("$schema") and s.get("$id") and s.get("title")
        # Validate a minimal wrong-type input produces errors for object schemas
        errs = schema_validate.validate("not-an-object", s)
        assert errs


def test_ac_06_card_schema_required_fields_rejected():
    c = H.card("C-100")
    assert models.validate_card_contract(c, research_whitelist={"RB-001"}, board_id="B-TEST") == []
    # schema validates too
    s = json.loads((SCHEMA_DIR / "card_contract.schema.json").read_text(encoding="utf-8"))
    assert schema_validate.validate(c, s) == []
    required = ["outcome", "intent_refs", "research_refs", "depends_on", "write_scope",
                "authorization_shape", "independence_requirement", "acceptance_contract",
                "risk_tier", "budget", "rollback_plan"]
    for field in required:
        bad = copy.deepcopy(c)
        bad.pop(field)
        errs = models.validate_card_contract(bad, research_whitelist={"RB-001"})
        assert errs, f"missing {field} not rejected"
        assert schema_validate.validate(bad, s), f"schema did not reject missing {field}"


def test_card_status_field_forbidden():
    c = H.card("C-101")
    c["status"] = "ACCEPTED"
    errs = models.validate_card_contract(c, research_whitelist={"RB-001"})
    assert any("CARD_STATUS_FORBIDDEN" in e for e in errs)
    c2 = H.card("C-102"); c2["status"] = "READY"
    assert any("CARD_STATUS_FORBIDDEN" in e for e in models.validate_card_contract(c2, research_whitelist={"RB-001"}))


def test_card_intent_quote_digest_and_research_whitelist():
    c = H.card("C-103")
    c["intent_refs"][0]["quote_digest"] = "0" * 64
    assert any("quote_digest mismatch" in e for e in models.validate_card_contract(c))
    c = H.card("C-104")
    assert any("not in whitelist" in e for e in models.validate_card_contract(c, research_whitelist={"RB-999"}))
    c = H.card("C-105"); c["research_refs"] = []
    assert any("research_refs" in e for e in models.validate_card_contract(c))


def test_gate_required_requires_gate_ref_and_true_gate_write_scope_empty():
    c = H.card("C-106", auth_shape="GATE_REQUIRED")
    assert any("gate_ref" in e for e in models.validate_card_contract(c))
    g = H.card("G-1", card_type="TRUE_GATE", write_scope=["x"], depends_on=[])
    errs = models.validate_card_contract(g)
    assert any("write_scope" in e for e in errs)


def test_write_scope_disjoint_and_cycle_detection():
    c1 = H.card("C-201", write_scope=["artifacts/shared.json"])
    c2 = H.card("C-202", write_scope=["artifacts/shared.json"])
    errs = models.check_write_scope_disjoint([c1, c2])
    assert any("overlap" in e for e in errs)
    cyc = models.find_cycle(["A", "B"], {"A": ["B"], "B": ["A"]})
    assert cyc and cyc[0] == cyc[-1]
    assert models.find_cycle(["A", "B"], {"A": ["B"], "B": []}) is None


def test_board_manifest_policy_pack_and_gate_table():
    pack = H.policy_pack()
    manifest = {
        "board_id": "B-1", "owner_acceptance": "PAVE-DECISION-RECORD/1",
        "domain_policy_pack": {"id": pack["policy_id"], "version": pack["version"], "digest": pack["digest"]},
        "true_gate_table": [{"gate_id": "G-1", "action_class": "real_money", "scope": "order<=3000", "owner_action": "accept_or_reject"}],
        "shadow_exit_policy": {"policy_id": "SHADOW-BOARD/1", "digest": "e" * 64},
    }
    assert models.validate_board_manifest(manifest, pack) == []
    bad = copy.deepcopy(manifest); bad["true_gate_table"][0]["action_class"] = "unknown_magic"
    assert any("core six" in e for e in models.validate_board_manifest(bad, pack))
    bad2 = copy.deepcopy(manifest); bad2["domain_policy_pack"]["digest"] = "0" * 64
    assert any("digest mismatch" in e for e in models.validate_board_manifest(bad2, pack))
    # empty table is formal declaration (valid schema)
    m3 = copy.deepcopy(manifest); m3["true_gate_table"] = []
    assert models.validate_board_manifest(m3, pack) == []


def test_research_bundle_validation_and_single_source_label():
    rb = H.research_bundle()
    assert models.validate_research_bundle(rb) == []
    bad = copy.deepcopy(rb); bad["external_refs"] = []
    assert any("external_refs" in e for e in models.validate_research_bundle(bad))
    bad2 = copy.deepcopy(rb); bad2["counterevidence"] = []
    assert any("counterevidence" in e for e in models.validate_research_bundle(bad2))


def test_evidence_binding_and_reconciliation_receipt_validation():
    b = {"binding_id": "EB-1", "card_id": "C-1", "subject_digest": "a" * 64,
         "oracle_id": "o1", "oracle_version": "1.0", "tool_versions": {"python": "3.12"},
         "source_refs": ["local:1"], "source_as_of": "2026-12-29T00:00:00Z", "ttl_seconds": 3600}
    b["binding_digest"] = digest_obj(b)
    assert models.validate_evidence_binding(b) == []
    b2 = copy.deepcopy(b); b2["binding_digest"] = "0" * 64
    assert any("binding_digest mismatch" in e for e in models.validate_evidence_binding(b2))
    r = {"receipt_id": "RR-1", "board_id": "B", "card_id": "C", "attempt_no": 1,
         "executor_id": "EX", "reconciler_id": "RC", "executor_model": "m1", "reconciler_model": "m2",
         "same_model": False, "fresh_context": True, "calibration_id": "NONE",
         "calibration_status": "UNCALIBRATED", "independence_level": "AUTO_ORACLE",
         "allowed_risk_ceiling": "HIGH", "verdict": "ACCEPT", "subject_digest": "a" * 64,
         "artifact_hashes": {}, "oracle_raw_output": {"ok": True}}
    r["receipt_digest"] = digest_obj(r)
    assert models.validate_reconciliation_receipt(r) == []
    r_self = copy.deepcopy(r); r_self["reconciler_id"] = "EX"
    assert any("RECONCILER_IS_EXECUTOR" in e for e in models.validate_reconciliation_receipt(r_self))


def test_nine_dim_baseline_contract_accepts_real_receipt_and_slips_missing():
    b = H.baseline_receipt()
    assert baseline_mod.validate_baseline(b) == []
    slip = baseline_mod.structured_return_slip(None)
    assert slip["type"] == "STRUCTURED_RETURN" and slip["dispatch_count"] == 0
    assert len(slip["missing_dimensions"]) == 9
    partial = copy.deepcopy(b); partial["dimensions"] = [d for d in partial["dimensions"] if d["dim_id"] != "R5"]
    errs = baseline_mod.validate_baseline(partial)
    assert any("R5" in e for e in errs)
    slip2 = baseline_mod.structured_return_slip(partial)
    assert slip2["missing_dimensions"] == ["R5"] and slip2["dispatch_count"] == 0


def test_aes_bdu_mapping_deterministic_single_task_plan():
    m = aes_mapping("B-1", "C-1", "a" * 64, 1)
    assert m["mission_id"] == m["dispatch_unit_id"] and m["dispatch_unit_id"].startswith("BDU-")
    assert m["plan_revision"] == 1 and m["task_id"] == "C-1" and m["single_task_plan"] is True
    assert m["lane_id"].startswith("LANE-") and m["activation_id"].startswith("ACT-")
    assert bdu_id("B-1", "C-1", "a" * 64, 1) == m["dispatch_unit_id"]
    assert bdu_id("B-1", "C-1", "a" * 64, 2) != m["dispatch_unit_id"]

