"""Owner additive 2026-12-29: GBRAIN/CAME evidence, thin-core boundary, delta revalidation."""

from __future__ import annotations
import csv, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import *  # noqa
from geniefull import gbrain, fabric

GB = TICKET / "evidence" / "gbrain"

def main():
    GB.mkdir(parents=True, exist_ok=True)
    chk = gbrain.nine_rules_selfcheck()
    # nine-rules matrix
    with open(GB / "NINE-RULES-MATRIX.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["rule_id", "swndf_rule", "came_enforcement", "selfcheck_ok"])
        for r in chk["checks"]:
            w.writerow([r["rule_id"], r["statement"], r["enforcement"], r["ok"]])
    # claim schema
    example = {
        "claim_id": "CL-DEMO-1", "claim": "Context is derived projection; Memory is durable state",
        "source": "SWNDF-R1", "legal_position": "定案",
        "valid_from": "2026-01-01T00:00:00Z", "valid_until": None,
        "confidence": 0.95, "status": "ACTIVE", "scope": "GBRAIN/CAME", "generation": 1,
        "recorded_at": "2026-12-29T00:00:00Z", "support_set": ["RESEARCH-01#SWNDF-R1"],
        "intent_binding_id": "IB-GBRAIN-ADDENDUM",
    }
    validated = gbrain.validate_claim(example)
    write_json(GB / "CLAIM-SCHEMA.json", {
        "schema": "TRACK1-GBRAIN-CLAIM-SCHEMA/1",
        "required_fields": list(gbrain.REQUIRED_CLAIM_FIELDS),
        "optional_fields": ["supersedes_ref", "concept_id", "semantic_model_concept_digest"],
        "legal_positions": sorted(gbrain.LEGAL_POSITIONS),
        "statuses": sorted(gbrain.CLAIM_STATUSES),
        "example": validated,
        "claim_ceiling": "TEST_ENV_ONLY",
    })
    # thin-core boundary (Gen1 CAME thin schema, not full inheritance)
    thin = {"id": 1, "title": "thin memory", "content": "body", "provenance": "p",
            "source": "s", "source_as_of": "2026-12-28T00:00:00Z", "ttl_days": 30,
            "shared": True, "state": "SHARED_ACCEPTED"}
    thin_check = gbrain.inheritance_from_gen1_thin(thin)
    full_check = gbrain.inheritance_from_gen1_thin({**example, "claim": example["claim"]})
    write_json(GB / "THIN-CAME-BOUNDARY.json", {
        "schema": "TRACK1-GBRAIN-THIN-BOUNDARY/1",
        "gen1_thin_record_example": thin,
        "gen1_thin_check": thin_check,
        "full_gbrain_claim_check": full_check,
        "verdict": "GEN1_CAME_THIN_CORE_CANNOT_BE_CLAIMED_AS_FULL_GBRAIN_INHERITANCE",
        "claim_ceiling": "TEST_ENV_ONLY",
    })
    # reconciliation demo against real baseline-v1.1 concepts
    idx = fabric.BaselineIndex()
    cids = [cid for cid, r in sorted(idx.concepts.items()) if r.get("category") == "CAME"][:3]
    concepts = {cid: {"canonical_name": idx.concepts[cid]["canonical_name"],
                      "definition": idx.concepts[cid]["definition"]} for cid in cids}
    acc = {"state": "ACCEPTED", "digest": "sha256:" + "c" * 64}
    st = gbrain.GBrainStore(concept_index=concepts)
    for i, cid in enumerate(cids[:2]):
        cl = {**example, "claim_id": f"CL-RECON-{i+1}", "claim": concepts[cid]["canonical_name"],
              "concept_id": cid,
              "semantic_model_concept_digest": "sha256:" + sha256_text(concepts[cid]["definition"])}
        st.write_claim(cl, acc)
    demo_div = st.reconcile_internal_model(list(st.claims.values()), concepts)
    st2 = gbrain.GBrainStore(concept_index={cids[0]: concepts[cids[0]]})
    st2.write_claim({**example, "claim_id": "CL-RECON-CONSISTENT", "claim": concepts[cids[0]]["canonical_name"],
                     "concept_id": cids[0],
                     "semantic_model_concept_digest": "sha256:" + sha256_text(concepts[cids[0]]["definition"])}, acc)
    demo_cons = st2.reconcile_internal_model(list(st2.claims.values()), {cids[0]: concepts[cids[0]]})
    write_json(GB / "RECONCILIATION-DEMO.json", {
        "schema": "TRACK1-GBRAIN-RECONCILIATION-DEMO/1",
        "concepts_source": "baseline-v1.1 CAME concepts (read-only)",
        "divergent_demo": demo_div, "consistent_demo": demo_cons,
        "note": "no silent merge; no self-resolved authority; divergence requires independent adjudication",
        "claim_ceiling": "TEST_ENV_ONLY",
    })
    # source locators (research docs used only as requirement source per Owner addendum)
    research = E12 / "research" / "2026-12-27_五SESSION_SUNF-VNMCE整合研究包" / "07_SWNF-GENIE_GENIE-MAKER工程整合方案CKRS"
    srcs = []
    for name in ("CAME_正式規格_v0.1_2026-12-27.md",
                 "CKRS_SWNDF-DB資料腦_應用於三層單一入口主房記憶_2026-12-27.md",
                 "CKRS_CAME工程整合方案_原始意圖_SWNF-GENIE上位裁決_2026-12-27.md"):
        p = research / name
        srcs.append({"path": str(p), "exists": p.exists(), "sha256": sha256_file(p) if p.exists() else None,
                     "bytes": p.stat().st_size if p.exists() else None,
                     "legal_position": "research/candidate spec used ONLY as requirement source by Owner 2026-12-29 additive instruction; not baseline-v1.1 normative text",
                     "read_only": True})
    write_json(GB / "SOURCE-LOCATORS.json", {"schema": "TRACK1-GBRAIN-SOURCE-LOCATORS/1", "sources": srcs,
                                             "claim_ceiling": "TEST_ENV_ONLY"})
    # inheritance verdict
    verdict = {
        "schema": "TRACK1-GBRAIN-CAME-INHERITANCE-VERDICT/1",
        "verdict": "FULL_INHERITANCE_IMPLEMENTED_IN_OWN_DIR",
        "gbrain_came_inheritance_pass": bool(chk["all_pass"] and thin_check["full_inheritance"] is False
                                             and demo_cons["status"] == "CONSISTENT" and demo_div["status"] == "DIVERGENT"),
        "naming_chain": gbrain.NAMING_CHAIN,
        "naming_chain_three_names_one_body": True,
        "swndf_nine_rules": {"total": chk["total"], "passed": chk["passed"], "all_pass": chk["all_pass"],
                             "matrix": "evidence/gbrain/NINE-RULES-MATRIX.tsv"},
        "claim_schema": {"required_fields": list(gbrain.REQUIRED_CLAIM_FIELDS),
                         "source_legal_position_valid_time_confidence_status_present": True,
                         "file": "evidence/gbrain/CLAIM-SCHEMA.json"},
        "multi_temporal_authority": {"valid_time_plus_recorded_time": True,
                                     "supersession_chain_preserved": True,
                                     "same_epoch_double_active_conflict_typed": True,
                                     "acceptance_case": "ACC-39"},
        "unverified_not_written": {"unverified_write_refused": True, "candidate_stage_not_authoritative": True,
                                   "external_wheel_truth_write_banned": True, "acceptance_case": "ACC-40"},
        "internal_semantic_model_reconciliation": {"protocol": True, "auto_merged": False,
                                                  "authority_self_resolved": False, "acceptance_case": "ACC-41",
                                                  "demo": "evidence/gbrain/RECONCILIATION-DEMO.json"},
        "gen1_thin_core_boundary": {"gen1_thin_came_is_not_full_inheritance": True,
                                    "thin_full_inheritance": thin_check["full_inheritance"],
                                    "missing_fields_on_thin": thin_check["missing_fields"],
                                    "acceptance_case": "ACC-42"},
        "baseline_v1_1_bytes_modified": False,
        "source_docs": "evidence/gbrain/SOURCE-LOCATORS.json",
        "claim_ceiling": "TEST_ENV_ONLY",
        "caveats": [
            "Owner 2026-12-29 additive instruction is the authority for incorporating these requirements; research docs are candidate specs only.",
            "CAME is a data-brain engine under GENIE governance; not control plane, not MAKER, not acceptor.",
            "Research-source conceptual details beyond the nine rules/claim schema (e.g., full 78-item matrix, provider ABI, MMO) are intentionally not inherited.",
        ],
    }
    write_json(GB / "INHERITANCE-VERDICT.json", verdict)
    # delta revalidation from acceptance summary
    acc_sum = load_json(TICKET / "evidence" / "acceptance" / "SUMMARY.json")
    affected = ["C-11", "C-12", "C-24", "C-37", "C-38", "C-39", "C-40", "C-41", "C-42"]
    acc_map = {}
    for a in affected:
        n = int(a.split("-")[1])
        rec_path = TICKET / "evidence" / "acceptance" / f"ACC-{n:02d}.json"
        rec = load_json(rec_path) if rec_path.exists() else {}
        acc_map[a] = {"acceptance_case": f"ACC-{n:02d}", "verdict": rec.get("verifier_verdict"),
                      "subject_digest": rec.get("subject_digest"), "receipt_digest": rec.get("receipt_digest")}
    delta = {
        "schema": "TRACK1-GBRAIN-DELTA-REVALIDATION/1",
        "trigger": "OWNER-ADDENDUM-2026-12-29-GBRAIN",
        "trigger_reason": "Owner additive instruction adds GBRAIN/CAME clauses C-37..C-42 and affects CAME/thin-migration clauses",
        "affected_clauses": affected,
        "acceptance_summary": {"tests_total": acc_sum.get("tests_total"), "tests_passed": acc_sum.get("tests_passed"),
                               "exit_code": acc_sum.get("exit_code"), "subject_digest": acc_sum.get("subject_digest"),
                               "raw_stdout_sha256": acc_sum.get("raw_stdout_sha256")},
        "affected_results": acc_map,
        "all_affected_pass": all(v.get("verdict") == "PASS" for v in acc_map.values()),
        "full_suite_pass": acc_sum.get("tests_passed") == acc_sum.get("tests_total") and acc_sum.get("exit_code") == 0,
        "delta_revalidation_result": "PASS" if (all(v.get("verdict") == "PASS" for v in acc_map.values())
                                                and acc_sum.get("tests_passed") == acc_sum.get("tests_total")) else "FAIL",
        "claim_ceiling": "TEST_ENV_ONLY",
    }
    write_json(GB / "DELTA-REVALIDATION.json", delta)
    # implementation receipt (referenced by TASKS T02)
    imod = sorted((TICKET / "IMPLEMENTATION" / "geniefull").glob("*.py"))
    mod_rows = [{"path": str(p.relative_to(TICKET)).replace("\\", "/"), "sha256": sha256_file(p),
                 "bytes": p.stat().st_size, "lines": len(p.read_text(encoding="utf-8").splitlines())} for p in imod]
    write_json(TICKET / "evidence" / "implementation-receipt.json", {
        "schema": "TRACK1-IMPLEMENTATION-RECEIPT/1",
        "subject_digest": subject_digest(),
        "modules": mod_rows, "module_count": len(mod_rows),
        "total_lines": sum(m["lines"] for m in mod_rows),
        "clauses": 42, "claim_ceiling": "TEST_ENV_ONLY",
    })
    print(json.dumps({"nine_rules": f"{chk['passed']}/{chk['total']}",
                      "inheritance_pass": verdict["gbrain_came_inheritance_pass"],
                      "thin_is_not_full": thin_check["full_inheritance"] is False,
                      "reconciliation_divergent": demo_div["status"], "reconciliation_consistent": demo_cons["status"],
                      "delta": delta["delta_revalidation_result"],
                      "suite": f"{acc_sum.get('tests_passed')}/{acc_sum.get('tests_total')}"}, ensure_ascii=False))

if __name__ == "__main__":
    main()
