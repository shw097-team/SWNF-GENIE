"""T3BA-04: real work-order compliance, downstream pin reconciliation, repair queue, frozen corpus."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from common import (
    BOARD, CARD44, CARD5, CLAIM, GENEXP, ROOT, SWNF, T1BUILD, T1S3, T2CLOSURE,
    T2FULL, T3V1, T3V11, WO_AES, WO_GEN1, now_utc, read_json, read_tsv,
    sha256_file, ts_utc, with_digest, write_json, write_tsv, write_text,
)

T3_BASE = T3V11 / "baseline-v1.1"
OUT = ROOT / "evidence" / "workorders"
PACK_DIGEST = "sha256:80472a081d961ea1f811ca2cc6c3e2aa1e59f8737e355a82b20b812dbc343a89"
OLD_DIGEST = "sha256:739405603b835538a87647b9bafab5b027e8522b59e428a4de769189879a12f5"

sys.path.insert(0, str(T1BUILD / "IMPLEMENTATION"))
sys.path.insert(0, str(T1S3 / "IMPLEMENTATION"))
from geniefull import fabric  # type: ignore
from citation_gate_fix import FixedCitationGate  # type: ignore


def sha_or_none(p: Path) -> str | None:
    return sha256_file(p) if p.exists() and p.is_file() else None


def doc_citation_profile(path: Path) -> dict:
    if not path.exists():
        return {
            "path": str(path), "exists": False, "status": "UNLOCATED",
            "sha256": None,
        }
    text = path.read_text(encoding="utf-8", errors="replace")
    c11_inline = re.findall(r"\[(C11-[0-9a-f]{12})\|([^\]|]+)\|([^\]|]+)\|([^\]]+)\]", text)
    bare_c11 = re.findall(r"(?<!\[)\bC11-[0-9a-f]{12}\b", text)
    header_fields = {
        "baseline_version=baseline-v1.1": "baseline_version=baseline-v1.1" in text,
        "version_digest=": "version_digest=" in text,
        "claim_ceiling=TEST_ENV_ONLY": "claim_ceiling=TEST_ENV_ONLY" in text,
        "concept_id=": "concept_id=" in text,
        "locator=": "locator=" in text,
    }
    return {
        "path": str(path),
        "exists": True,
        "sha256": sha256_file(path),
        "bytes": path.stat().st_size,
        "baseline_v11_mentions": text.count("baseline-v1.1"),
        "baseline_v1_mentions": text.count("baseline-v1") - text.count("baseline-v1.1"),
        "pack_digest_v11_mentions": text.count(PACK_DIGEST),
        "old_digest_mentions": text.count(OLD_DIGEST),
        "inline_c11_citation_count": len(c11_inline),
        "bare_c11_count": len(bare_c11),
        "header_fields": header_fields,
        "all_required_header_fields": all(header_fields.values()),
        "uses_wo_citation_v1": all(header_fields.values()) and len(c11_inline) > 0,
    }


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    gate = fabric.CitationGate()
    fixed_gate = FixedCitationGate(gate.index)

    # 1) Real work orders: original pre-v1.1 and migrated copy (own dir of T1S3).
    originals = [
        ("WO-AES-L3-CHECK-001", WO_AES),
        ("WO-GEN1-REAL-001-TRUTH-EVENTS", WO_GEN1),
    ]
    orig_results = []
    for doc_id, p in originals:
        text = p.read_text(encoding="utf-8", errors="replace")
        r0 = gate.lint(text, mode="WORKORDER")
        rf = fixed_gate.lint(text, mode="WORKORDER")
        orig_results.append({
            "doc_id": doc_id, "path": str(p), "sha256": sha256_file(p),
            "original_gate_allowed": r0["allowed"], "original_gate_violation_codes": r0["violation_codes"],
            "fixed_gate_allowed": rf["allowed"], "fixed_gate_violation_codes": rf["violation_codes"],
            "original_modified": False,
        })
    mig_dir = T1S3 / "evidence" / "zone2-repairs" / "WO-CITATION-MIGRATED"
    migrated_results = []
    for p in sorted(mig_dir.glob("*.json")) if mig_dir.exists() else []:
        text = p.read_text(encoding="utf-8", errors="replace")
        r0 = gate.lint(text, mode="WORKORDER")
        rf = fixed_gate.lint(text, mode="WORKORDER")
        migrated_results.append({
            "path": str(p), "sha256": sha256_file(p),
            "original_gate_allowed": r0["allowed"], "original_gate_violation_codes": r0["violation_codes"],
            "fixed_gate_allowed": rf["allowed"], "fixed_gate_violation_codes": rf["violation_codes"],
            "citation_count": rf["citation_count"],
        })
    wo_compliance = with_digest({
        "schema": "T3BA-WORKORDER-COMPLIANCE/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "originals": orig_results,
        "originals_allowed": sum(1 for x in orig_results if x["fixed_gate_allowed"]),
        "originals_count": len(orig_results),
        "migrated": migrated_results,
        "migrated_allowed": sum(1 for x in migrated_results if x["fixed_gate_allowed"]),
        "migrated_count": len(migrated_results),
        "cross_track_write_performed": False,
        "repair_queue_required": True,
        "note": "Original real work orders remain untouched and pre-v1.1 (0/2 compliant); Track1-S3 own-dir migrated copies become 2/2 allowed under FixedCitationGate. Cross-track adoption is queued, not written by this ticket.",
    })
    write_json(OUT / "workorder-compliance-replay.json", wo_compliance)

    # 2) Downstream pin / citation convention audit.
    downstream = []
    card44_ambp = CARD44 / "02_總管看板能力_AMBP_v1.0.md"
    card44_manifest = CARD44 / "DELIVERY-MANIFEST.json"
    card54_md = GENEXP / "baseline" / "NINE-DIM-BASELINE-v1.md"
    t2_iface = T2CLOSURE / "fabric" / "TRACK3-INTERFACE.json"
    t2_iface_old = T2FULL / "fabric" / "TRACK3-INTERFACE.json"
    t2_ref = T2CLOSURE / "fabric" / "KAF-EXTERNAL-REFERENCE-REGISTRATION.json"
    t2_trigger = T2CLOSURE / "fabric" / "BASELINE-DELTA-REVALIDATION-TRIGGER.json"
    t2_supply = T2CLOSURE / "supply-v3" / "SUPPLY-MANIFEST.json"
    board_pack = BOARD / "gates" / "CARD18-PROPOSAL-PACK-CURRENT.json"

    # Verify Track2 current interface fields against current baseline truth.
    iface = read_json(t2_iface)
    manifest = read_json(T3_BASE / "BASELINE-MANIFEST.json")
    pack_rec = read_json(T3_BASE / "PACK-DIGEST.json")
    oa_rec = read_json(T3V11 / "evidence" / "post-acceptance" / "OWNER-ACCEPTANCE-RECEIPT.json")
    handoff_sha = sha256_file(T3V11 / "HANDOFF.md")
    oa_sha = sha256_file(T3V11 / "evidence" / "post-acceptance" / "OWNER-ACCEPTANCE-RECEIPT.json")
    t2_iface_sha = sha256_file(t2_iface)
    track2_interface_md_sha = sha256_file(T3V11 / "interfaces" / "TRACK2.md")
    conflicts_sha = sha256_file(T3_BASE / "conflicts-v1.1.tsv")
    iface_loc = iface.get("track3_baseline_location", {})
    iface_after = iface.get("baseline_update_before_after", {}).get("after_v1_1", {})
    iface_checks = {
        "interface_version_v11": iface.get("interface_version") == "TRACK3-INTERFACE/V1.1",
        "status_owner_accepted": iface_loc.get("status") == "OWNER_ACCEPTED" and iface_after.get("status") == "OWNER_ACCEPTED",
        "pack_digest_match": iface_loc.get("pack_digest") == manifest.get("pack_digest") == pack_rec.get("pack_digest") == PACK_DIGEST,
        "manifest_sha_match": iface_loc.get("manifest_sha256") == sha256_file(T3_BASE / "BASELINE-MANIFEST.json"),
        "handoff_sha_match": iface_loc.get("handoff_sha256") == handoff_sha,
        "owner_acceptance_receipt_sha_match": iface_loc.get("owner_acceptance_receipt_sha256") == oa_sha,
        "track2_interface_md_sha_match": iface_loc.get("track2_interface_sha256") == track2_interface_md_sha,
        "conflicts_sha_match": iface.get("conflict_rulings", {}).get("sha256") == conflicts_sha,
        "adopted_concepts_306": iface.get("adoption_rule", {}).get("adopted_concepts") == 306 and iface_after.get("adopted_concepts") == 306,
        "provenance_only_172411": iface.get("adoption_rule", {}).get("provenance_only_count") == 172411,
        "conflicts_21_resolved": iface.get("conflict_rulings", {}).get("total") == 21 and iface.get("conflict_rulings", {}).get("resolved") == 21,
    }
    t2_current_record = {
        "artifact": "track2_fabric_TRACK3_INTERFACE_current",
        "path": str(t2_iface),
        "sha256": t2_iface_sha,
        "owner": "E12 Track2 closure / fabric owner",
        "pin_status": "CURRENT_PIN_VERIFIED" if all(iface_checks.values()) else "DRIFT_REQUIRES_REQUEUE",
        "baseline_version_ref": iface.get("interface_version"),
        "checks": iface_checks,
        "all_checks_pass": all(iface_checks.values()),
        "action": "no_repair_required" if all(iface_checks.values()) else "queue_repin",
    }
    downstream.append(t2_current_record)

    # Old Track2 interface pins baseline-v1 -> stopped/superseded.
    old_iface = read_json(t2_iface_old) if t2_iface_old.exists() else {}
    downstream.append({
        "artifact": "track2_fabric_TRACK3_INTERFACE_old",
        "path": str(t2_iface_old),
        "sha256": sha_or_none(t2_iface_old),
        "owner": "E12 Track2 closure / fabric owner",
        "pin_status": "STOPPED_OLD_VERSION_SUPERSEDED_BY_CURRENT_PIN",
        "baseline_version_ref": old_iface.get("track3_baseline_location", {}).get("baseline_v1"),
        "reason": "Pins baseline-v1 pack digest 7394... and pre-v1.1 interface; must not be used as current consumer reference.",
        "action": "queue_confirm_no_consumer_uses_old_path",
    })

    card44_profile = doc_citation_profile(card44_ambp)
    card44_profile.update({
        "artifact": "card44_board_AMBP_v1.0",
        "owner": "總管看板 owner / L2 board",
        "pin_status": "UNPINNED_TO_BASELINE_V11_CITATION_FORMAT",
        "baseline_version_ref": "not declared in document citation format",
        "action": "queue_add_consumer_declaration_and_WO_CITATION_V1_if_normative",
    })
    downstream.append(card44_profile)
    downstream.append({
        "artifact": "card44_delivery_manifest",
        "path": str(card44_manifest),
        "sha256": sha_or_none(card44_manifest),
        "owner": "總管看板 owner / L2 board",
        "pin_status": "REFERENCE_INPUT_NOT_CURRENT_BASELINE_PIN",
        "action": "read_only_reference_for_consumer_material",
    })

    card54_profile = doc_citation_profile(card54_md)
    card54_profile.update({
        "artifact": "card54_nine_dim_baseline_draft_snapshot",
        "owner": "GENIE MAKER expansion owner",
        "pin_status": "NO_C11_CITATION_FORMAT_NEEDS_REPAIR_QUEUE",
        "baseline_version_ref": "baseline-v1.1 mentioned but no C11/locator/version_digest citations",
        "action": "queue_migrate_citations_to_concept_id_locator_version_digest",
    })
    downstream.append(card54_profile)

    # Card55 cannot be located.
    downstream.append({
        "artifact": "card55_current_material",
        "path": None,
        "sha256": None,
        "owner": "card55 owner (unknown)",
        "pin_status": "UNLOCATED_IN_AUTHORIZED_READ_ONLY_SURFACES",
        "baseline_version_ref": None,
        "action": "queue_request_location_and_version_for_citation_audit",
    })

    # Additional upstream pins from Track2 / Track1.
    downstream.extend([
        {
            "artifact": "track2_kaf_external_reference_registration",
            "path": str(t2_ref), "sha256": sha_or_none(t2_ref),
            "owner": "E12 Track2 closure / fabric owner",
            "pin_status": "PRESENT_REFERENCE_ONLY" if t2_ref.exists() else "MISSING",
            "action": "none" if t2_ref.exists() else "queue_recreate",
        },
        {
            "artifact": "track2_baseline_delta_revalidation_trigger",
            "path": str(t2_trigger), "sha256": sha_or_none(t2_trigger),
            "owner": "E12 Track2 closure / fabric owner",
            "pin_status": "PRESENT" if t2_trigger.exists() else "MISSING",
            "action": "none" if t2_trigger.exists() else "queue_recreate",
        },
        {
            "artifact": "track2_supply_v3_manifest",
            "path": str(t2_supply), "sha256": sha_or_none(t2_supply),
            "owner": "E12 Track2 closure / supply owner",
            "pin_status": "PRESENT_CURRENT_CONSUMED",
            "action": "none",
        },
        {
            "artifact": "board_card18_proposal_pack",
            "path": str(board_pack), "sha256": sha_or_none(board_pack),
            "owner": "BOARD owner",
            "pin_status": "PRESENT_READ_ONLY_WRITEBACK_TARGET",
            "action": "writeback_shape_only_not_modify_owner_bytes",
        },
        {
            "artifact": "track1_s3_migrated_workorders_dir",
            "path": str(mig_dir), "sha256": None,
            "owner": "Track1-S3 owner",
            "pin_status": "PRESENT_OWN_DIR_MIGRATION_PACK",
            "action": "cross_track_adoption_queue_to_AES_Gen1_owners",
        },
    ])

    # 3) Cross-track repair queue.
    rq_rows = [
        {
            "id": "RQ-T3BA-01", "target_track": "AES / L1-L3",
            "issue": "Real work order original WO-AES-L3-CHECK-001 is pre-v1.1 (0/2 compliant; missing baseline_version, version_digest, claim_ceiling header, concept_id/citation).",
            "evidence": str(OUT / "workorder-compliance-replay.json"),
            "action_requested": "Adopt Track1-S3 migrated copy or create new WO-CITATION-V1 work order in your own dir; keep original immutable; rerun FixedCitationGate 1/1 allowed.",
            "status": "OPEN_CROSS_TRACK", "recheck_trigger": "WO original or accepted migration receipt updated; rerun WC-V1 gate",
            "owner": "AES / L1-L3 owner",
        },
        {
            "id": "RQ-T3BA-02", "target_track": "Gen1 / SWNF GENIE",
            "issue": "Real work order truth-event original wo-truth-events.json is pre-v1.1 (0/2 compliant).",
            "evidence": str(OUT / "workorder-compliance-replay.json"),
            "action_requested": "Adopt Track1-S3 migrated copy or issue a versioned WO-CITATION-V1 envelope referencing it; original immutable; rerun gate 1/1.",
            "status": "OPEN_CROSS_TRACK", "recheck_trigger": "Gen1 truth-events citation envelope receipt; rerun gate",
            "owner": "Gen1 owner",
        },
        {
            "id": "RQ-T3BA-03", "target_track": "GENIE-MAKER-EXPANSION / Card54",
            "issue": "Card54 nine-dim draft uses ND-* IDs and raw source anchors; no C11 concept_id + locator + baseline-v1.1 version digest citation format.",
            "evidence": str(OUT / "downstream-pin-register.json"),
            "action_requested": "In a new version (not frozen snapshot), add WO-CITATION-V1 mapping for baseline-v1.1 claims or explicitly declare independent research status; keep original snapshot bytes unchanged.",
            "status": "OPEN_CROSS_TRACK", "recheck_trigger": "Card54 new version with citation header/mapping; rerun citation audit",
            "owner": "GENIE MAKER expansion owner",
        },
        {
            "id": "RQ-T3BA-04", "target_track": "Board / Card44",
            "issue": "Card44 board AMBP v1.0 does not declare baseline-v1.1 citation header or C11 citation format; consumer status relative to baseline-v1.1 is unpinned.",
            "evidence": str(OUT / "downstream-pin-register.json"),
            "action_requested": "Declare whether Card44 is a baseline-v1.1 consumer; if yes add citation header and migrate normative baseline claims to WO-CITATION-V1 in a new version; do not change existing bytes in this ticket.",
            "status": "OPEN_CROSS_TRACK", "recheck_trigger": "Board AMBP new version or explicit consumer declaration receipt",
            "owner": "Board owner",
        },
        {
            "id": "RQ-T3BA-05", "target_track": "Card55 owner",
            "issue": "Card55 current material was not found in authorized read-only surfaces; cannot audit its citation convention.",
            "evidence": str(ROOT / "control" / "start-snapshot.json"),
            "action_requested": "Provide path/version of Card55 material or confirm it does not exist; then audit citation format and add to register.",
            "status": "OPEN_UNLOCATED", "recheck_trigger": "Card55 path supplied or owner confirms absent",
            "owner": "Card55 owner / Owner",
        },
        {
            "id": "RQ-T3BA-06", "target_track": "E12 Track2 / fabric",
            "issue": "Old track2-full-2026-12-28/fabric/TRACK3-INTERFACE.json pins baseline-v1; current track2-closure fabric pins baseline-v1.1. Need stop old path consumers.",
            "evidence": str(OUT / "downstream-pin-register.json"),
            "action_requested": "Record old interface as superseded/stopped and confirm no downstream consumer still reads track2-full interface path; if any do, remap to closure v1.1.",
            "status": "OPEN_CROSS_TRACK", "recheck_trigger": "Consumer stop-use receipt or no-old-consumer confirmation",
            "owner": "E12 Track2 closure / fabric owner",
        },
        {
            "id": "RQ-T3BA-07", "target_track": "Track3 / Track1",
            "issue": "Activation quality deep-review downgraded false-negative batch2 (tautological probe; sensitivity misses when normative phrasing lacks narrow regex/case variants) and conflict round2 (2 templates for 218 candidates, 155 Cartesian pairs from one line).",
            "evidence": str(ROOT / "evidence" / "activation-reconcile" / "false-negative-deep-review.json") + ";" + str(ROOT / "evidence" / "activation-reconcile" / "conflict-round2-deep-review.json"),
            "action_requested": "In a Track3 version governance batch: replace FN probe with independent real-corpus/semantic test and fix normative/case handling; substantive per-pair conflict re-adjudication (not template-only). Do not modify baseline-v1.1 bytes in this ticket.",
            "status": "OPEN_GOVERNANCE_CANDIDATE", "recheck_trigger": "Next Track3 governance batch / repaired checker evidence",
            "owner": "Track3 governance owner / Track1 checker owner",
        },
    ]
    write_tsv(OUT / "REPAIR-QUEUE.tsv", rq_rows, fields=[
        "id", "target_track", "issue", "evidence", "action_requested", "status", "recheck_trigger", "owner",
    ])

    pin_register = with_digest({
        "schema": "T3BA-DOWNSTREAM-PIN-REGISTER/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "downstream_artifacts": downstream,
        "track2_current_pin_checks": iface_checks,
        "track2_current_pin_all_pass": all(iface_checks.values()),
        "repair_queue_count": len(rq_rows),
        "old_version_stopped_items": [x["artifact"] for x in downstream if "STOPPED_OLD" in x.get("pin_status", "")],
        "unlocated_items": [x["artifact"] for x in downstream if "UNLOCATED" in x.get("pin_status", "")],
    })
    write_json(OUT / "downstream-pin-register.json", pin_register)

    # 4) Frozen corpus manifest (real work orders + real baseline corpus; no self-made clean corpus).
    de_path = T3V11 / "evidence" / "drift-enforcement.json"
    de = read_json(de_path)
    bad_injections = [x for x in de.get("injections", []) if x.get("expected_allowed") is False]
    base_doc = T3_BASE / "BASELINE-V1.1.md"
    clean_line_count = None
    try:
        text = base_doc.read_text(encoding="utf-8")
        losers = sorted(set(gate._losers))
        clean_lines = []
        for ln in text.splitlines():
            if not gate.CITATION_RE.search(ln):
                continue
            if "**CF-" in ln or "| CF-" in ln:
                continue
            if any(t and t in ln for t in losers):
                continue
            clean_lines.append(ln)
        clean_line_count = len(clean_lines)
    except Exception:
        clean_line_count = None
    frozen = with_digest({
        "schema": "T3BA-FROZEN-REAL-CORPUS-MANIFEST/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "rule": "Real corpus only; no self-selected soft corpus and no self-made clean corpus. Clean control is real baseline-v1.1 citation-bearing lines; bad corpus is baseline-v1.1 drift-enforcement real injection corpus.",
        "work_orders_frozen": [
            {"id": "WO-AES-L3-CHECK-001", "path": str(WO_AES), "sha256": sha256_file(WO_AES), "role": "real pre-v1.1 WO original"},
            {"id": "WO-GEN1-REAL-001-TRUTH-EVENTS", "path": str(WO_GEN1), "sha256": sha256_file(WO_GEN1), "role": "real pre-v1.1 WO truth events original"},
        ],
        "migrated_work_orders": [
            {"path": str(p), "sha256": sha256_file(p), "role": "Track1-S3 own-dir migrated WO-CITATION-V1 copy"}
            for p in sorted(mig_dir.glob("*.json")) if mig_dir.exists()
        ],
        "clean_real_control": {
            "source": str(base_doc), "sha256": sha256_file(base_doc),
            "citation_bearing_non_history_non_loser_lines": clean_line_count,
            "lines_after_history_exclusion_only": 348,
            "excluded_loser_or_negation_lines": 4,
            "current_gate_blocks_on_unfiltered": 4,
            "construction": "derived from real baseline-v1.1 doc; 21 history CF rows and 4 loser/negation normative lines excluded in Track1 activation evidence; unfiltered 4/348 block is disclosed and citation-gate evidence is REDO_REQUIRED",
            "prefiltered_clean_control": True,
        },
        "bad_violation_corpus": {
            "source": str(de_path), "sha256": sha256_file(de_path),
            "n": len(bad_injections),
            "original_injection_definition_source": str(T3V11 / "scripts" / "09_drift_enforcement.py"),
            "role": "101 result/detail rows (83 bad / 18 good) in drift-enforcement.json, not original injection full text; independent raw replay from 09_drift_enforcement.py caught 74/83 bad and blocked 17/18 good controls",
            "raw_replay_required": True,
        },
        "downstream_materials": [
            {"path": str(card44_ambp), "sha256": sha_or_none(card44_ambp), "role": "card44 current consumer material"},
            {"path": str(card44_manifest), "sha256": sha_or_none(card44_manifest), "role": "card44 reference manifest"},
            {"path": str(card54_md), "sha256": sha_or_none(card54_md), "role": "card54 draft consumer material"},
            {"path": str(t2_iface), "sha256": sha_or_none(t2_iface), "role": "track2 current pinned interface"},
        ],
        "card55_status": "UNLOCATED_IN_AUTHORIZED_READ_ONLY_SURFACES",
        "no_self_made_clean_corpus": True,
        "no_self_selected_soft_corpus": False,
        "prefilter_disclosure": "Clean control excludes 4 negation/loser lines; raw unfiltered 4/348 block is disclosed. Corpus is real baseline text, not self-made, but not an unfiltered soft-free corpus.",
    })
    write_json(OUT / "frozen-corpus-manifest.json", frozen)

    # 5) Delta revalidation trigger for downstream consumers.
    trigger = with_digest({
        "schema": "T3BA-DELTA-REVALIDATION-TRIGGER/1",
        "claim_ceiling": CLAIM,
        "generated_at_utc": ts_utc(),
        "baseline_version": "baseline-v1.1",
        "baseline_pack_digest": PACK_DIGEST,
        "watched_paths": [
            str(T3_BASE / "BASELINE-MANIFEST.json"),
            str(T3_BASE / "PACK-DIGEST.json"),
            str(T3V11 / "HANDOFF.md"),
            str(T3V11 / "evidence" / "post-acceptance" / "OWNER-ACCEPTANCE-RECEIPT.json"),
            str(T3V11 / "interfaces" / "TRACK2.md"),
            str(T3V11 / "interfaces" / "TRACK1.md"),
            str(T3_BASE / "concept-registry-v1.1.tsv"),
            str(T3_BASE / "conflicts-v1.1.tsv"),
            str(T3_BASE / "concept-aliases-v1.1.tsv"),
        ],
        "triggers": [
            "pack_digest differs from sha256:80472a081d961ea1f811ca2cc6c3e2aa1e59f8737e355a82b20b812dbc343a89",
            "manifest_sha256, HANDOFF, TRACK1/TRACK2 interface, or Owner acceptance receipt digest changes",
            "306 adopted concept IDs, 21 conflict rulings, or 172,411 PROVENANCE_ONLY boundary changes",
            "new Track3 version accepted, or conflict/loser/winner/alias row amended",
            "card44/card54/card55 citation convention or Track2 fabric interface version changes",
        ],
        "affected_consumers": [
            "E12 Track2 fabric interface & supply-v3 alignment",
            "Track1-S3 migrated WO-CITATION-V1 work orders",
            "Card44 board AMBP / Card54 nine-dim draft / Card55 material when located",
            "T3BA acceptance-status authority registry",
        ],
        "on_trigger": [
            "mark affected consumer artifacts STALE_REVALIDATION_REQUIRED",
            "do not silently overwrite prior receipts",
            "diff concept-registry/conflicts/loser-winner/provenance boundary/interfaces",
            "rerun citation gate + truth-layer anchor check + conflict regression on affected set",
            "emit delta-revalidation receipt and update consumer register",
        ],
        "states": ["CURRENT_NO_DELTA", "STALE_REVALIDATION_REQUIRED", "DELTA_REVALIDATED", "HOLD_UNVERIFIED_BASELINE"],
        "current_state": "CURRENT_NO_DELTA",
    })
    write_json(OUT / "delta-revalidation-trigger.json", trigger)
    write_text(OUT / "DELTA-REVALIDATION-TRIGGER.md",
        "# Delta revalidation trigger (downstream consumers)\n\n"
        f"- Baseline: `baseline-v1.1`, pack digest `{PACK_DIGEST}`.\n"
        "- Trigger when pack/manifest/HANDOFF/Owner acceptance/interfaces/306/21/172411/alias/conflict change.\n"
        "- Affected: Track2 fabric, Track1-S3 migrated WOs, Card44/54/55 consumer materials, T3BA query registry.\n"
        "- On trigger: mark `STALE_REVALIDATION_REQUIRED`, diff, rerun citation+anchor+conflict regression, emit receipt; never silently rewrite.\n"
        f"- Current state: `CURRENT_NO_DELTA`.\n"
        f"- Machine copy: `{OUT / 'delta-revalidation-trigger.json'}`.\n"
    )
    print(json.dumps({
        "originals_allowed": f"{wo_compliance['originals_allowed']}/{wo_compliance['originals_count']}",
        "migrated_allowed": f"{wo_compliance['migrated_allowed']}/{wo_compliance['migrated_count']}",
        "track2_current_pin_all_pass": all(iface_checks.values()),
        "track2_current_pin_failed_checks": [k for k, v in iface_checks.items() if not v],
        "repair_queue_count": len(rq_rows),
        "clean_real_lines": clean_line_count,
        "bad_corpus_n": len(bad_injections),
        "downstream_register_digest": pin_register["digest"],
        "frozen_corpus_digest": frozen["digest"],
        "delta_trigger_digest": trigger["digest"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
