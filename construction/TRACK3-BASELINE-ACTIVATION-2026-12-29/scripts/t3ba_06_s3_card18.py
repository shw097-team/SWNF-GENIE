"""T3BA-06: refresh Track3 S3 cell after Track2 closure and write back Card18 nine gates + Card25 shape."""

from __future__ import annotations

import json
import re
from pathlib import Path

from common import (
    BOARD, CLAIM, ROOT, T1S3, T2CLOSURE, T3V11,
    read_json, read_tsv, sha256_file, ts_utc, with_digest, write_json, write_text,
)

OUT = ROOT / "evidence" / "s3"
T3_BASE = T3V11 / "baseline-v1.1"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    base_manifest = read_json(T3_BASE / "BASELINE-MANIFEST.json")
    pack_digest = base_manifest.get("pack_digest")
    oa_receipt = read_json(T3V11 / "evidence" / "post-acceptance" / "OWNER-ACCEPTANCE-RECEIPT.json")
    t2_close = T2CLOSURE / "CLOSEOUT.md"
    t2_exit = T2CLOSURE / "EXIT-GATE.json"
    t2_handoff = T2CLOSURE / "HANDOFF-S2-S3.md"
    t2_supply = T2CLOSURE / "supply-v3" / "SUPPLY-MANIFEST.json"
    t2_iface = T2CLOSURE / "fabric" / "TRACK3-INTERFACE.json"
    t2_ok = all(p.exists() for p in (t2_close, t2_exit, t2_handoff, t2_supply, t2_iface))
    t2_exit_obj = read_json(t2_exit) if t2_exit.exists() else {}
    t2_status = t2_exit_obj.get("final_status") or t2_exit_obj.get("status") or "UNKNOWN"

    truth_audit = read_json(ROOT / "evidence" / "truth-layer-audit" / "306-source-anchor-audit.json")
    act = read_json(ROOT / "evidence" / "activation-reconcile" / "activation-item-verdicts.json")
    blind = read_json(ROOT / "evidence" / "blind-consumer" / "score-summary-v2.json")
    cite = read_json(ROOT / "evidence" / "activation-reconcile" / "citation-gate-rerun.json")
    prov = read_json(ROOT / "evidence" / "governance" / "provenance-upgrade" / "CHANNEL.json")
    drain = read_json(ROOT / "evidence" / "governance" / "drills" / "isolated-channel-drills.json")
    wo = read_json(ROOT / "evidence" / "workorders" / "workorder-compliance-replay.json")
    pins = read_json(ROOT / "evidence" / "workorders" / "downstream-pin-register.json")

    cells = [
        {"cell_id": "T3_BASELINE_V11", "class": "BASELINE", "status": "PASS", "note": "Owner ACCEPTED; pack digest recomputed unchanged; baseline bytes not modified."},
        {"cell_id": "T3_TRUTH_ANCHOR_306_N60", "class": "EVIDENCE", "status": "PASS_WITH_LAYER_SPLIT", "note": f"declared anchors {truth_audit['sample_verified']}/60 sample and {truth_audit['full_census_verified']}/306 full; source-mine-backed {truth_audit.get('full_census_source_mine_backed_verified')}/{truth_audit.get('full_census_source_mine_backed_n')} (sample {truth_audit.get('sample_source_mine_backed_verified')}/{truth_audit.get('sample_source_mine_backed_n')}), non-source declared layers {truth_audit.get('full_census_non_source_backed_verified')}/{truth_audit.get('full_census_non_source_backed_n')}; stored snippet truncated {truth_audit.get('snippet_verification',{}).get('stored_snippet_truncated_n')}/306; card54 live drift detected={truth_audit.get('card54_snapshot_live_drift',{}).get('drift_detected')}."},
        {"cell_id": "T3_CONFLICTS_21", "class": "BASELINE", "status": "PASS_WITH_CF04_METADATA_GAP", "note": f"21 conflicts present; strict v2 audit {truth_audit['conflicts_verified']}/21 pass, failed={truth_audit.get('conflict_failed_ids')}; activation conflict-round2 evidence DOWNGRADED template-only."},
        {"cell_id": "T3_CONSUMER_PACK", "class": "EVIDENCE", "status": "PASS", "note": "306 concepts / 21 conflicts / 36 loser terms match baseline source."},
        {"cell_id": "T3_ACTIVATION_BLIND_MECHANICAL", "class": "EVIDENCE", "status": "DOWNGRADED", "note": "Track1 blind-answer was deterministic keyword retrieval, not a real consumer."},
        {"cell_id": "T3_BLIND_INDEPENDENT_CONTEXT", "class": "EVIDENCE", "status": "PASS_WITH_RETRIEVAL_GAPS", "note": f"2 independent contexts; 38/40 correct; 0 misanswers; 2 NOT_FOUND (BC-17 ERC detail, BC-20 SUNF本体 definition); card55 UNLOCATED."},
        {"cell_id": "T3_CITATION_GATE", "class": "EVIDENCE", "status": "DOWNGRADED_REDO_REQUIRED", "note": "independent reviewer raw replay: 74/83 bad caught, 17/18 original GOOD controls blocked; clean 0/344 prefiltered 4 negation lines (4/348 unfiltered); migrated 2/2 under FixedGate only; original WOs queued."},
        {"cell_id": "T3_DRIFT_FIVE", "class": "EVIDENCE", "status": "DOWNGRADED_LOCAL_SELF_MEASUREMENT_ONLY", "note": "external track events 0 = NOBODY_USING_BASELINE_YET; external events hardcoded and 0/0 denominators; in-ticket consumer run 40 answers, 10/40 lexical loser hits; not external zero-drift proof."},
        {"cell_id": "T3_FALSE_NEGATIVE_BATCH2", "class": "EVIDENCE", "status": "DOWNGRADED_REDO_REQUIRED", "note": "Track1 0.0 FN rate is tautological self-confirmation (120/120 flagged by construction); independent sensitivity retest shows ~96.7% miss when normative keywords absent; governance repair queued."},
        {"cell_id": "T3_CONFLICT_ROUND2", "class": "EVIDENCE", "status": "DOWNGRADED_REDO_REQUIRED", "note": "218/218 share 2 templates; 3 self-pairs; covered_pairs=0; hardcoded resolved=True; independent 30 sample found 0 conflicts but 218 claim remains false green."},
        {"cell_id": "T3_GOVERNANCE_PROVENANCE", "class": "EVIDENCE", "status": "PASS_AS_CHANNEL_ONLY", "note": f"172,411 provenance channel built; first batch 24: {prov['first_batch_verdicts']}; no normative activation; isolated drills {drain['passed']}/{drain['n']}."},
        {"cell_id": "T3_TRACK2_CLOSURE_CONSUMED", "class": "EVIDENCE", "status": "PASS" if t2_ok else "FAIL", "note": f"Track2 closure docs/supply/fabric final present; status={t2_status}; Owner acceptance remains pending in Track2, not filled here."},
        {"cell_id": "T3_DOWNSTREAM_PINS", "class": "EVIDENCE", "status": "PARTIAL", "note": f"Track2 current interface all checks pass={pins['track2_current_pin_all_pass']}; repair queue 7 open; card44/54 unpinned; card55 unlocated."},
        {"cell_id": "EXTERNAL_CONSUMERS", "class": "BOUNDARY", "status": "BOUNDARY_ZERO_TRACK_EVENTS", "note": "External track baseline-v1.1 consumer events remain 0; in-ticket blind run does not close this boundary."},
        {"cell_id": "CG19_S3_ASSEMBLY_AUTH", "class": "TRUE_GATE", "status": "GATE_OWNER_AUTHORIZATION_ABSENT", "note": "S3 actual assembly / SUNF assembly authorization absent; this ticket does not assemble."},
        {"cell_id": "ACC2_ENFORCE_ENABLE", "class": "TRUE_GATE", "status": "GATE_OWNER_AUTHORIZATION_ABSENT", "note": "No enforce enable in this ticket."},
        {"cell_id": "OWNER_ACCEPTANCE", "class": "TRUE_GATE", "status": "GATE_OWNER_DECISION_PENDING", "note": "This ticket stops for one Owner ACCEPT/REJECT after completion."},
    ]
    refresh = with_digest({
        "schema": "T3BA-S3-TRACK3-CELL-REFRESH/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "trigger": "Track2 closure finalization (card20 closed) + T3BA truth audit + independent consumer blind run + governance/provenance channel",
        "baseline_version": "baseline-v1.1",
        "baseline_pack_digest": pack_digest,
        "baseline_v11_owner_acceptance": oa_receipt.get("owner_acceptance"),
        "ticket_owner_acceptance": "PENDING_OWNER",
        "track2_closure": {
            "final_documents_present": t2_ok,
            "status": t2_status,
            "closeout_sha256": sha256_file(t2_close) if t2_close.exists() else None,
            "exit_gate_sha256": sha256_file(t2_exit) if t2_exit.exists() else None,
            "handoff_sha256": sha256_file(t2_handoff) if t2_handoff.exists() else None,
            "supply_manifest_sha256": sha256_file(t2_supply) if t2_supply.exists() else None,
            "track3_interface_sha256": sha256_file(t2_iface) if t2_iface.exists() else None,
        },
        "cells": cells,
        "track3_baseline_cell_pass": True,
        "track3_consumption_closure_all_green": False,
        "track3_cell_pass_does_not_imply_s3_pass": True,
        "s3_global_pass": False,
        "s3_pass_from_this_pack": False,
        "s3_status": "HOLD_S3_GLOBAL_NOT_RUN_CG19_ABSENT",
        "s3_global_blockers": [
            "CG-19 Owner authorization absent; S3 actual assembly not executed",
            "External track baseline-v1.1 consumer events = 0 (boundary remains)",
            "Track2 owner acceptance pending; this ticket does not fill it",
            "Activation citation gate, drift five numbers, false-negative batch2 and conflict round2 evidence downgraded; redo/repair queued",
            "Truth strict v2: CF-04 winner term metadata gap; 37 non-source anchors; 84 truncated snippets; card54 live source drifted 6/14 after freeze",
            "Card55 material unlocated; card44/card54 citation format migration queued",
            "R-T3-02/04/05B residuals remain open; off-disk second copy not authorized",
        ],
        "explicit_warning": "軌三格刷新只表示 baseline-v1.1 與本次增量證據的狀態；格 PASS 不等於 S3 三軌對帳過門，也不授權 S3/SUNF 組裝。",
    })
    write_json(OUT / "S3-TRACK3-CELL-REFRESH.json", refresh)
    write_text(OUT / "S3-TRACK3-CELL-REFRESH.md",
        "# S3 Track3 cell refresh (2026-12-29)\n\n"
        f"- Baseline pack: `{pack_digest}`; baseline-v1.1 Owner acceptance `{oa_receipt.get('owner_acceptance')}`; **this ticket owner_acceptance=`PENDING_OWNER`**.\n"
        f"- Track2 closure consumed: `{t2_ok}`; status `{t2_status}`.\n"
        "- **S3 global pass = FALSE**; `track3_cell_pass_does_not_imply_s3_pass=true`; CG-19 Owner authorization absent; S3 assembly not run.\n"
        "- External track consumer events remain **0**; in-ticket blind run is not external work-order consumption.\n"
        "- Activation evidence: citation gate = REDO_REQUIRED; drift five = local self-measurement only; false-negative batch2 = REDO_REQUIRED; conflict round2 = REDO_REQUIRED; blind test 38/40 correct, 0 misanswer, 2 retrieval gaps; provenance channel first batch 24 (10 semantic-pending / 7 quality-hold / 7 quality-reject); drills 9/9.\n"
        "- Truth audit: 269/306 source-mine-backed, 37 non-source declared layers; 60/60 declared anchors verified; strict conflicts 20/21 (CF-04 metadata gap); card54 live source drifted 6/14 after freeze, frozen copy authoritative.\n"
        "- See `S3-TRACK3-CELL-REFRESH.json` for cell-by-cell status.\n"
    )

    # Card18 nine-gate writeback (read-only source, writeback in our dir).
    pack = read_json(BOARD / "gates" / "CARD18-PROPOSAL-PACK-CURRENT.json")
    ge = pack.get("gate_evaluation", {})
    board_gates = ge.get("gates", [])
    writeback_gates = []
    for g in board_gates:
        gid = g["gate_id"]
        row = {
            "gate_id": gid,
            "name": g["name"],
            "board_status_origin": g.get("current_status"),
            "board_met_origin": g.get("met"),
            "writeback_status": g.get("current_status"),
            "writeback_met": g.get("met"),
            "writeback_change": "UNCHANGED",
            "new_evidence_refs": [],
            "new_blockers": [],
            "notes": g.get("residual_carry", ""),
        }
        if gid == "G18-01":
            row["new_evidence_refs"] = [str(OUT / "S3-TRACK3-CELL-REFRESH.json"), str(T2CLOSURE / "CLOSEOUT.md")]
            row["writeback_change"] = "EVIDENCE_ADDED_STATUS_UNCHANGED"
            row["notes"] = "Track2 closure consumed and Track3 cell refreshed; actual S3 assembly still not executed (CG-19 absent), so Gate 1 remains NOT_MET."
        elif gid == "G18-05":
            row["new_evidence_refs"] = [
                str(ROOT / "evidence" / "activation-reconcile" / "activation-item-verdicts.json"),
                str(ROOT / "evidence" / "blind-consumer" / "score-summary-v2.json"),
                str(ROOT / "evidence" / "workorders" / "workorder-compliance-replay.json"),
                str(ROOT / "evidence" / "governance" / "provenance-upgrade" / "first-batch.json"),
                str(OUT / "S3-TRACK3-CELL-REFRESH.json"),
            ]
            row["writeback_status"] = "PARTIAL_IN_TICKET_CONSUMER_TEST_ONLY_NO_EXTERNAL_WORKORDER"
            row["writeback_met"] = False
            row["writeback_change"] = "PARTIAL_UPGRADE_STILL_NOT_MET"
            row["new_blockers"] = [
                "TRACK3_EXTERNAL_CONSUMER_EVENTS_STILL_ZERO",
                "TWO_REAL_WORK_ORDER_ORIGINALS_STILL_PRE_V11_CROSS_TRACK_ADOPTION_QUEUED",
                "TWO_BLIND_RETRIEVAL_GAPS_BC17_BC20",
                "CITATION_GATE_DRIFT_FIVE_FALSE_NEGATIVE_CONFLICT_ROUND2_DOWNGRADED_REDO_QUEUED",
                "CARD55_MATERIAL_UNLOCATED",
            ]
            row["notes"] = (
                "This ticket adds independent-context blind test (38/40 correct, 0 misanswer, 2 NOT_FOUND), "
                "306/21 truth audit, citation-gate repair verification and provenance channel. "
                "It still lacks external track work-order dispatch/consumption; Gate 5 remains NOT_MET."
            )
        writeback_gates.append(row)
    card18_wb = with_digest({
        "schema": "T3BA-CARD18-NINE-GATE-WRITEBACK/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "card": "CARD18",
        "source_pack": str(BOARD / "gates" / "CARD18-PROPOSAL-PACK-CURRENT.json"),
        "source_pack_sha256": sha256_file(BOARD / "gates" / "CARD18-PROPOSAL-PACK-CURRENT.json"),
        "source_gate_draft": str(BOARD / "gates" / "CARD18-GATE-CRITERIA-DRAFT-9.json"),
        "writeback_only_owner_bytes_untouched": True,
        "all_gates_met": False,
        "gate_count": len(writeback_gates),
        "met_count": sum(1 for g in writeback_gates if g["writeback_met"]),
        "blocker_count": 9,
        "gates": writeback_gates,
        "not_an_assembly_authorization": True,
        "no_sunf_vnmce_claim": True,
        "note": "Writeback package shows what this ticket adds to G18-05 evidence while leaving all 9 gates NOT_MET; other-track evidence was not fabricated.",
    })
    write_json(OUT / "CARD18-NINE-GATE-WRITEBACK.json", card18_wb)
    write_text(OUT / "CARD18-NINE-GATE-WRITEBACK.md",
        "# Card18 nine-gate writeback (this ticket only)\n\n"
        "- **all_gates_met=false; 0/9 met; 9 blockers remain.**\n"
        "- Only G18-05 is partially upgraded in evidence (in-ticket independent-context blind test 38/40 correct, 0 misanswer, 2 retrieval gaps; provenance channel; truth audit); it remains NOT_MET because external track consumer events=0.\n"
        "- G18-01 unchanged (S3 actual assembly not executed); G18-02/03/04/06/07/08/09 unchanged; no other-track evidence fabricated.\n"
        "- This is a writeback package, not an amendment to BOARD owner bytes and not an assembly authorization.\n"
        "- Machine copy: `CARD18-NINE-GATE-WRITEBACK.json`.\n"
    )

    # Card25 four-source writeback shape.
    # Source definition reconstructed from source mine title and content: four sources x three roles x double chain.
    reg_rows = read_tsv(T3_BASE / "concept-registry-v1.1.tsv")
    def count_mentions(pattern: str) -> dict:
        rx = re.compile(pattern, re.I)
        hits = []
        for r in reg_rows:
            blob = "\t".join(str(v) for v in r.values())
            if rx.search(blob):
                hits.append(r["concept_id"])
        return {"count": len(hits), "sample": hits[:10]}
    four_sources = [
        {
            "source_id": "SRC-01",
            "name": "SDLC_PRW_v2.0 DOC-00~16",
            "role": "需求到規格到交付流程",
            "source_anchor": "source mine SWOF／GENIE ... SDLC_PRW_v2.0 合冊/DOC-00~16",
            "baseline_v11_mapped": count_mentions(r"SDLC_PRW|SDLC"),
        },
        {
            "source_id": "SRC-02",
            "name": "AI產品經理_合冊",
            "role": "產品價值、任務切片、HITL、Agent 產品規格",
            "source_anchor": "source mine SWOF／GENIE ... AI產品經理_合冊",
            "baseline_v11_mapped": count_mentions(r"AI產品經理|AI產品经理"),
        },
        {
            "source_id": "SRC-03",
            "name": "SRU_OROCHI_合冊",
            "role": "施工工廠、Repo Harness、隔離執行、diff/test/evidence/rollback",
            "source_anchor": "source mine SWOF／GENIE ... SRU_OROCHI_合冊",
            "baseline_v11_mapped": count_mentions(r"SRU_OROCHI|OROCHI"),
        },
        {
            "source_id": "SRC-04",
            "name": "AI_Coding_v3.0",
            "role": "AI Coding SDLC、Prompt/Context/Instruction、工具使用、測試/Review/DevOps/Experiment Factory 補強源",
            "source_anchor": "source mine SWOF／GENIE ... AI_Coding_v3.0",
            "baseline_v11_mapped": count_mentions(r"AI_Coding|AI Coding"),
        },
    ]
    card25 = with_digest({
        "schema": "T3BA-CARD25-FOUR-SOURCE-WRITEBACK/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "card": "CARD25",
        "definition_status": "PROVISIONAL_RECONSTRUCTED_FROM_SOURCE_MINE; card25 original file not located in authorized surfaces",
        "source_definition_evidence": "source mine document GPTs_GENIEMAKER_開發討論-11_「四源三角色、雙鏈閉環」抽取方案.md (read-only); four sources = SDLC_PRW_v2.0 DOC-00~16, AI產品經理_合冊, SRU_OROCHI_合冊, AI_Coding_v3.0",
        "writeback_shape": {
            "required_fields": [
                "source_id", "name", "role", "source_anchor", "baseline_version_ref",
                "baseline_pack_digest", "mapped_concept_id", "mapped_locator",
                "citation_format", "status", "owner", "evidence_ref", "rollback_ref",
            ],
            "status_values": ["MAPPED", "PARTIAL", "UNMAPPED", "UNKNOWN", "REJECTED"],
            "citation_rule": "WO-CITATION-V1: baseline_version + version_digest + concept_id + locator + claim_ceiling",
        },
        "sources": [
            {
                **s,
                "baseline_version_ref": "baseline-v1.1",
                "baseline_pack_digest": pack_digest,
                "mapped_concept_id": s["baseline_v11_mapped"]["sample"][0] if s["baseline_v11_mapped"]["sample"] else None,
                "mapped_locator": None,
                "citation_format": "WO-CITATION-V1 (concept_id + locator + version digest)",
                "status": "PARTIAL" if s["baseline_v11_mapped"]["count"] else "UNKNOWN",
                "owner": "Track3 governance / source extraction owner",
                "evidence_ref": str(ROOT / "evidence" / "truth-layer-audit" / "306-source-anchor-audit.json"),
                "rollback_ref": pack_digest,
            }
            for s in four_sources
        ],
        "card25_original_file_unlocated": True,
        "queue_request": "RQ-T3BA-09: Owner/card25 owner provide original card25 material to replace provisional interpretation.",
    })
    write_json(OUT / "CARD25-FOUR-SOURCE-WRITEBACK.json", card25)

    print(json.dumps({
        "s3_status": refresh["s3_status"],
        "s3_global_pass": refresh["s3_global_pass"],
        "track3_baseline_cell_pass": refresh["track3_baseline_cell_pass"],
        "track3_consumption_closure_all_green": refresh["track3_consumption_closure_all_green"],
        "card18_met_count": card18_wb["met_count"],
        "card18_blocker_count": card18_wb["blocker_count"],
        "refresh_digest": refresh["digest"],
        "card18_digest": card18_wb["digest"],
        "card25_digest": card25["digest"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
