"""T3BA-00: freeze truth-layer inputs and verify registered digest/path existence."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from common import (
    BOARD, CARD5, CARD44, CLAIM, GENEXP, ROOT, SHARED, SOURCE_MINE,
    SWNF, T1BUILD, T1S3, T2CLOSURE, T2FULL, T3V1, T3V11, WO_AES, WO_GEN1,
    copy_file, list_files, now_utc, read_tsv, rel, sha256_file, sha256_json,
    ts_local, ts_utc, with_digest, write_json,
)


def sha_or_none(p: Path) -> str | None:
    return sha256_file(p) if p.exists() and p.is_file() else None


def main() -> int:
    started = now_utc()
    ctrl = ROOT / "control"
    ctrl.mkdir(parents=True, exist_ok=True)
    audit = ROOT / "evidence" / "truth-layer-audit"
    audit.mkdir(parents=True, exist_ok=True)

    pins = json.loads((T3V1 / "state" / "pins.json").read_text(encoding="utf-8"))
    pin_results = []
    for name, p in pins.get("pins", {}).items():
        path = Path(p["path"])
        actual = sha_or_none(path)
        pin_results.append({
            "pin_name": name,
            "path": str(path),
            "exists": path.exists(),
            "declared_sha256": p.get("sha256"),
            "actual_sha256": actual,
            "match": actual == p.get("sha256"),
            "bytes_declared": p.get("bytes"),
            "bytes_actual": path.stat().st_size if path.exists() else None,
        })
    extra_results = []
    for name, p in pins.get("extra_pins", {}).items():
        path = Path(p["path"])
        actual = sha_or_none(path)
        extra_results.append({
            "pin_name": name,
            "path": str(path),
            "exists": path.exists(),
            "declared_sha256": p.get("sha256"),
            "actual_sha256": actual,
            "match": actual == p.get("sha256"),
        })

    # Recompute baseline-v1.1 pack digest from manifest list (all 17 files).
    v11_dir = T3V11 / "baseline-v1.1"
    manifest_path = v11_dir / "BASELINE-MANIFEST.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_file_checks = []
    pack_basis = []
    for item in manifest["files"]:
        p = v11_dir / item["path"]
        actual = sha_or_none(p)
        manifest_file_checks.append({
            "path": item["path"],
            "declared_sha256": item["sha256"],
            "actual_sha256": actual,
            "match": actual == item["sha256"],
            "bytes": p.stat().st_size if p.exists() else None,
        })
        pack_basis.append({
            "path": item["path"],
            "sha256": actual,
            "bytes": p.stat().st_size if p.exists() else None,
        })
    ph = hashlib.sha256()
    for x in sorted(pack_basis, key=lambda y: y["path"].casefold()):
        ph.update(f"{x['path']}\t{x['sha256']}\t{x['bytes']}\n".encode("utf-8"))
    pack_digest_recomputed = "sha256:" + ph.hexdigest()
    manifest_sha256 = sha_or_none(manifest_path)

    # Freeze card54 nine-dim baseline draft snapshot by copy + hash inventory.
    snap_src = GENEXP / "baseline"
    snap_dst = audit / "card54-frozen-snapshot"
    snap_entries = []
    for p in list_files(snap_src):
        r = rel(p, snap_src)
        dst = snap_dst / r
        copy_file(p, dst)
        snap_entries.append({
            "relative_path": r,
            "source_path": str(p),
            "sha256": sha256_file(p),
            "bytes": p.stat().st_size,
            "copied_sha256": sha256_file(dst),
        })
    snapshot_digest = "sha256:" + sha256_json(snap_entries)
    write_json(audit / "card54-snapshot-freeze.json", {
        "schema": "T3BA-CARD54-SNAPSHOT-FREEZE/1",
        "claim_ceiling": CLAIM,
        "frozen_at_utc": ts_utc(started),
        "source_dir": str(snap_src),
        "frozen_copy_dir": rel(snap_dst),
        "entries": snap_entries,
        "snapshot_digest": snapshot_digest,
        "entry_count": len(snap_entries),
        "note": "Card54 referenced here is the GENIE-MAKER-EXPANSION-2026-12-29/baseline nine-dim draft snapshot; original is read-only and copy is for drift detection.",
    })

    # Resolve source mine root and spot-check one registered primary_path.
    sample_pin_path = None
    sample_resolved = None
    sample_exists = False
    sample_sha_match = None
    reg_tsv = T3V11 / "baseline-v1.1" / "concept-registry-v1.1.tsv"
    first = read_tsv(reg_tsv)[0]
    pp = first.get("primary_path", "")
    if pp.startswith("SWNF資料庫/"):
        sample_resolved = SOURCE_MINE / pp[len("SWNF資料庫/"):]
        sample_pin_path = pp
        sample_exists = sample_resolved.exists()
        if sample_exists:
            sample_sha_match = sha256_file(sample_resolved) == first.get("primary_sha256")
    source_archive_receipt = json.loads((T3V1 / "source-archive" / "SOURCE-ARCHIVE-RECEIPT.json").read_text(encoding="utf-8"))

    # Key truth-layer and derived-layer files (hash only).
    key_paths = {
        "owner_acceptance_receipt": T3V11 / "evidence" / "post-acceptance" / "OWNER-ACCEPTANCE-RECEIPT.json",
        "v11_handoff": T3V11 / "HANDOFF.md",
        "v11_pack_digest": v11_dir / "PACK-DIGEST.json",
        "v11_version": v11_dir / "VERSION.json",
        "v11_concept_registry": reg_tsv,
        "v11_conflicts": v11_dir / "conflicts-v1.1.tsv",
        "v11_aliases": v11_dir / "concept-aliases-v1.1.tsv",
        "v11_baseline_doc": v11_dir / "BASELINE-V1.1.md",
        "wo_aes_original": WO_AES,
        "wo_gen1_truth_events_original": WO_GEN1,
        "track1_activation_pack_manifest": T1BUILD / "TRACK3-ACTIVATION" / "CONSUMER-SUPPORT" / "PACK-MANIFEST.json",
        "track1_activation_blind_score": T1BUILD / "evidence" / "track3" / "blind-answer.json",
        "track1_activation_citation_gate": T1BUILD / "evidence" / "track3" / "citation-gate.json",
        "track1_activation_false_negative_batch2": T1BUILD / "evidence" / "track3" / "false-negative-batch2.json",
        "track1_activation_conflict_round2": T1BUILD / "evidence" / "track3" / "conflict-round2.json",
        "track1_activation_drift_five": T1BUILD / "evidence" / "track3" / "drift-five-numbers.json",
        "track1_activation_s3_cell": T1BUILD / "TRACK3-ACTIVATION" / "S3-TRACK3-CELL-RECONCILIATION.json",
        "track2_interface_current": T2CLOSURE / "fabric" / "TRACK3-INTERFACE.json",
        "track2_interface_old": T2FULL / "fabric" / "TRACK3-INTERFACE.json",
        "track2_closure_closeout": T2CLOSURE / "CLOSEOUT.md",
        "track2_closure_exit_gate": T2CLOSURE / "EXIT-GATE.json",
        "track2_closure_handoff": T2CLOSURE / "HANDOFF-S2-S3.md",
        "track2_supply_manifest": T2CLOSURE / "supply-v3" / "SUPPLY-MANIFEST.json",
        "track1_s3_determination_v2": T1S3 / "evidence" / "zone1-freeze" / "S3-DETERMINATION-v2.json",
        "track1_s3_grid_v2": T1S3 / "evidence" / "zone1-freeze" / "S3-GRID-v2.tsv",
        "board_card18_gate_draft": BOARD / "gates" / "CARD18-GATE-CRITERIA-DRAFT-9.json",
        "board_card18_pack": BOARD / "gates" / "CARD18-PROPOSAL-PACK-CURRENT.json",
        "card5_binding_assessment": CARD5 / "scope" / "CARD5-BINDING-ASSESSMENT.json",
        "card44_ambp": CARD44 / "02_總管看板能力_AMBP_v1.0.md",
        "card44_manifest": CARD44 / "DELIVERY-MANIFEST.json",
        "card54_snapshot_md": snap_dst / "NINE-DIM-BASELINE-v1.md",
        "card54_snapshot_json": snap_dst / "NINE-DIM-BASELINE-v1.json",
        "shared_receipt_account": SHARED,
    }
    key_files = []
    for name, p in key_paths.items():
        key_files.append({
            "name": name,
            "path": str(p),
            "exists": p.exists(),
            "sha256": sha_or_none(p),
            "bytes": p.stat().st_size if p.exists() and p.is_file() else None,
        })

    # Locate card55 material across currently authorized read-only surfaces.
    card55_candidates = []
    for base in (BOARD, GENEXP, CARD5, T1S3, T1BUILD, CARD44, T3V11, T3V1):
        for p in list_files(base):
            if "55" in p.name and ("CARD" in p.name.upper() or "卡" in p.name):
                card55_candidates.append(str(p))
    card55_candidates = sorted(set(card55_candidates))[:50]

    out = with_digest({
        "schema": "T3BA-START-SNAPSHOT/1",
        "claim_ceiling": CLAIM,
        "goal_id": "G-T3-BASELINE-ACTIVATION-2026-12-29",
        "plan_id": "P-T3-BASELINE-ACTIVATION-R1",
        "started_at_utc": ts_utc(started),
        "started_at_local": ts_local(started),
        "write_boundary": [str(ROOT), str(SHARED) + " (append only)"],
        "pins_all_ok": all(x["match"] and x["exists"] for x in pin_results),
        "pins": pin_results,
        "extra_pins_all_ok": all(x["match"] and x["exists"] for x in extra_results),
        "extra_pins": extra_results,
        "baseline_v11_manifest_file_checks": manifest_file_checks,
        "baseline_v11_pack_digest_declared": manifest.get("pack_digest"),
        "baseline_v11_pack_digest_recomputed": pack_digest_recomputed,
        "baseline_v11_pack_digest_match": pack_digest_recomputed == manifest.get("pack_digest"),
        "baseline_v11_manifest_sha256": manifest_sha256,
        "source_mine": {
            "root": str(SOURCE_MINE),
            "exists": SOURCE_MINE.exists(),
            "registered_sample_primary_path": sample_pin_path,
            "resolved_sample_path": str(sample_resolved) if sample_resolved else None,
            "sample_exists": sample_exists,
            "sample_sha256_match": sample_sha_match,
            "archive_receipt_files": source_archive_receipt.get("files_rehashed"),
            "archive_receipt_tree_digest": source_archive_receipt.get("tree_digest"),
        },
        "card54_snapshot": {
            "source_dir": str(snap_src),
            "frozen_copy_dir": rel(snap_dst),
            "snapshot_digest": snapshot_digest,
            "entry_count": len(snap_entries),
        },
        "key_files": key_files,
        "card55_search": {
            "status": "UNLOCATED_IN_AUTHORIZED_READ_ONLY_SURFACES",
            "candidates": card55_candidates,
            "note": "User named card44/54/55 current work-order materials; card55 literal was not found. Card44 and Card54 are present; card55 will be disclosed as UNKNOWN/UNLOCATED unless later found, and current two real work orders plus track1/2 closure materials are used as real consumer materials without pretending card55 existed.",
        },
        "native_goal": {
            "objective_bound": True,
            "token_budget": None,
            "note": "Native goal created without token budget; remainingTokens null.",
        },
    })
    write_json(ctrl / "start-snapshot.json", out)

    write_json(ctrl / "goal-plan-setup.json", with_digest({
        "schema": "T3BA-GOAL-PLAN-SETUP/1",
        "claim_ceiling": CLAIM,
        "goal_id": "G-T3-BASELINE-ACTIVATION-2026-12-29",
        "plan_id": "P-T3-BASELINE-ACTIVATION-R1",
        "mission": "t3-baseline-v11-consumption-closure-full",
        "native_goal_no_token_budget": True,
        "orchestration": "JIT x HARNESS x LOOP x dynamic DAG; native subagents; no loop cap; RCA every unsettled cycle",
        "bound_at_utc": ts_utc(started),
    }))

    write_json(ctrl / "jit-state.json", with_digest({
        "schema": "T3BA-JIT-STATE/1",
        "claim_ceiling": CLAIM,
        "phase": "T3BA-00_DONE",
        "ready": ["T3BA-01", "T3BA-02", "T3BA-03", "T3BA-04"],
        "completed": ["T3BA-00"],
        "loop_round": 0,
        "updated_at_utc": ts_utc(),
    }))

    print(json.dumps({
        "pins_all_ok": out["pins_all_ok"],
        "pack_digest_match": out["baseline_v11_pack_digest_match"],
        "source_mine_exists": out["source_mine"]["exists"],
        "sample_primary_sha_match": sample_sha_match,
        "card54_snapshot_entries": len(snap_entries),
        "card55_status": out["card55_search"]["status"],
        "snapshot_digest": out["digest"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
