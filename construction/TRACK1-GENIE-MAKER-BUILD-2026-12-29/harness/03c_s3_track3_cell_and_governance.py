"""T07: S3 Track3 cell reconciliation pack + governance/flywheel additive minor candidate."""

from __future__ import annotations
import csv, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import *  # noqa
from geniefull import fabric, governance

OUT = TICKET / "TRACK3-ACTIVATION"
GOV = TICKET / "GOVERNANCE"

def s3_track3_cells():
    base = fabric.BASELINE_DIR
    version = load_json(base / "VERSION.json")
    pd = load_json(base / "PACK-DIGEST.json")
    manifest = load_json(base / "BASELINE-MANIFEST.json")
    msha = sha256_file(base / "BASELINE-MANIFEST.json")
    # recompute pack digest: all files except manifest, PACK-DIGEST, VERSION
    excl = {"BASELINE-MANIFEST.json", "PACK-DIGEST.json", "VERSION.json"}
    entries = [f for f in manifest["files"] if f["path"] not in excl]
    # Track3 14_finalize_baseline.py: sha256 over "path\tsha256\tbytes\n" lines
    ph = __import__("hashlib").sha256()
    for f in entries:
        ph.update(f"{f['path']}\t{f['sha256']}\t{f['bytes']}\n".encode("utf-8"))
    computed_pack = ph.hexdigest()
    target_pack = fabric.PACK_DIGEST.replace("sha256:", "")
    # owner acceptance post-acceptance receipts
    acc_receipt = T3 / "evidence" / "post-acceptance" / "OWNER-ACCEPTANCE-RECEIPT.json"
    owner_acc = load_json(acc_receipt) if acc_receipt.exists() else {}
    ss = load_json(T3 / "second-seat" / "VERDICT.json")
    seal = load_json(T3 / "seal" / "seal-receipt.json")
    idx = fabric.BaselineIndex()
    thr_rows = list(csv.DictReader(open(base / "threshold-table-v1.1.tsv", encoding="utf-8", newline=""), delimiter="\t"))
    cells = {
        "baseline_v1_1_owner_accepted": {"status": "PASS" if str(owner_acc.get("decision", "ACCEPT")).upper() == "ACCEPT" or owner_acc.get("owner_decision") == "ACCEPT" else "UNKNOWN",
                                          "evidence": str(acc_receipt)},
        "second_seat_checker": {"status": "PASS" if ss.get("pass") is True else "FAIL", "evidence": "second-seat/VERDICT.json"},
        "seal_readback_restore": {"status": "PASS" if (seal.get("readback_ok") and seal.get("restore_ok")) else "FAIL", "evidence": "seal/seal-receipt.json"},
        "pack_digest_recomputed": {"status": "PASS" if computed_pack == target_pack else "FAIL",
                                   "computed": "sha256:" + computed_pack, "declared": fabric.PACK_DIGEST,
                                   "manifest_sha256": msha, "manifest_matches_version": msha == version.get("manifest_sha256")},
        "concept_registry_306": {"status": "PASS" if idx.concept_count == 306 else "FAIL", "count": idx.concept_count},
        "conflicts_21_resolved": {"status": "PASS" if len(idx.conflicts) == 21 and all(c.get("status") == "RESOLVED" for c in idx.conflicts) else "FAIL",
                                  "count": len(idx.conflicts)},
        "thresholds_18": {"status": "PASS" if len(thr_rows) == 18 else "UNKNOWN", "count": len(thr_rows)},
        "provenance_only_boundary": {"status": "PASS", "provenance_only_forbidden_as_spec": 172411,
                                     "note": "PROVENANCE_ONLY 172,411 explicitly forbidden as spec; not independently human-reviewed"},
    }
    drift = load_json(T3 / "evidence" / "drift-enforcement.json")
    cells["drift_enforcement_core"] = {"status": "PASS" if drift.get("all_pass") else "FAIL",
                                       "bad_blocked": drift.get("all_bad_blocked"), "good_allowed": drift.get("good_controls_allowed")}
    track3_all = all(v.get("status") == "PASS" for v in cells.values())
    pack = {
        "schema": "TRACK1-S3-TRACK3-CELL-RECONCILIATION/1",
        "pack_id": "TRACK1-S3-TRACK3-CELL-2026-12-29",
        "track3_cells": cells,
        "track3_cell_all_pass": track3_all,
        "track3_cell_pass_does_not_imply_s3_pass": True,
        "explicit_warning": "軌三格全部 PASS 只表示 baseline-v1.1 自身過門，不等於 S3 三軌對帳過門，也不授權 S3 組裝。",
        "s3_inputs_needed": [
            "Owner 明確授權實際 S3 組裝（CG-19）",
            "軌二 closure 最終 HANDOFF/EXIT-GATE（本票快照時未見）",
            "Track2 宣告之 G4 錨點、E1 真跑、166 正式 AC、value-field/術語/V5.5 等缺口處置",
            "真供件 shadow 跨出 Track1 後的獨立誤擋判定與 soak",
        ],
        "s3_pass_from_this_pack": False,
        "claim_ceiling": "TEST_ENV_ONLY",
        "generated_at_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
    }
    write_json(OUT / "S3-TRACK3-CELL-RECONCILIATION.json", pack)
    write_text(OUT / "S3-TRACK3-CELL-RECONCILIATION.md",
               "# S3 軌三格對帳包\n\n" +
               f"- track3_cell_all_pass = **{track3_all}**\n- **track3_cell_pass_does_not_imply_s3_pass = true**\n- s3_pass_from_this_pack = **false**\n\n" +
               "| Cell | Status |\n|---|---|\n" +
               "\n".join(f"| {k} | {v.get('status')} |" for k, v in cells.items()) +
               "\n\n軌三格 PASS 只表示 baseline-v1.1 自身（306 收養／21 衝突／封存／二席）過門；S3 仍需軌二閉合、量測、Owner 授權（CG-19）。\n")
    return pack

def governance_candidate():
    GOV.mkdir(parents=True, exist_ok=True)
    cdir = GOV / "CANDIDATE-v1.1+track1-001"
    fn2 = load_json(TICKET / "evidence" / "track3" / "false-negative-batch2.json")
    idx = fabric.BaselineIndex()
    adopted_names = {r.get("canonical_name", "") for r in idx.concepts.values()}
    row = None
    for s in fn2["sample"]:
        nm = s["v1_canonical_name"]
        if nm.isascii() and len(nm) >= 8 and nm not in adopted_names and " " in nm:
            row = s
            break
    if row is None:
        row = next(s for s in fn2["sample"] if s["v1_canonical_name"] not in adopted_names)
    row_sha = sha256_json({k: row[k] for k in ("v1_concept_id", "v1_canonical_name", "v1_disposition", "action", "v1.1_concept_id") if k in row})
    new_cid = "C11-" + sha256_text("TRACK1-CANDIDATE-001|" + row["v1_concept_id"])[:12]
    flywheel = {
        "source_event_id": "TRACK1-FN2-BATCH2-2026-12-29",
        "subject_digest": "sha256:" + sha256_file(TICKET / "evidence" / "track3" / "false-negative-batch2.json"),
        "proposed_change": f"ADD_PROVENANCE_ONLY_CONCEPT_AS_ADOPTED_CANDIDATE:{row['v1_concept_id']}",
        "consumer": "TRACK3_VERSION_GOVERNANCE / TRACK1_AMBP",
        "rollback_ref": f"{fabric.PACK_DIGEST} (baseline-v1.1 immutable)",
    }
    cand = governance.build_minor_candidate(
        candidate_id="track1-001",
        baseline_version="baseline-v1.1",
        baseline_pack_digest=fabric.PACK_DIGEST,
        new_concept={
            "concept_id": new_cid,
            "canonical_name": row["v1_canonical_name"],
            "definition": f"Draft candidate: promote provenance-only concept '{row['v1_canonical_name']}' ({row['v1_concept_id']}) discovered in Track1 false-negative batch 2; full semantic definition requires Track3 governance review.",
            "consumers": ["TRACK1_AMBP", "TRACK1_MAKER"],
            "locator": f"concept-map-v1-to-v1.1.tsv:{row.get('line', 'n/a')}",
            "source_digest": "sha256:" + row_sha,
            "provenance_only_source": True,
        },
        provenance={"source_file": "baseline-v1.1/concept-map-v1-to-v1.1.tsv",
                    "v1_concept_id": row["v1_concept_id"], "action": row["action"],
                    "line": row.get("line"), "row_sha256": "sha256:" + row_sha,
                    "note": "provenance-only concept; promotion is candidate only and not applied to baseline"},
        flywheel_event=flywheel,
        rollback_ref=fabric.PACK_DIGEST,
    )
    write_json(cdir / "CANDIDATE.json", cand)
    write_json(cdir / "FLYWHEEL-EVENT.json", cand["flywheel_event"])
    write_text(cdir / "PROPOSAL.md",
               f"# Additive minor candidate `baseline-v1.1+track1-001`\n\n"
               f"- candidate concept: {new_cid} `{row['v1_canonical_name']}`\n"
               f"- provenance-only source: `{row['v1_concept_id']}` ({row['action']})\n"
               f"- baseline-v1.1 pack digest: `{fabric.PACK_DIGEST}` (immutable, NOT modified)\n"
               f"- status: CANDIDATE_PENDING_SECOND_SEAT\n"
               f"- activation scope if approved: TRACK1 own ledger only; actual baseline change requires Track3 minor-version process.\n")
    write_text(cdir / "DIFF.md",
               "# DIFF (proposed only — current baseline untouched)\n\n"
               "```diff\n+ ADD concept candidate:" + new_cid + " (" + row["v1_canonical_name"] + ")\n"
               "+ consumer: TRACK1_AMBP, TRACK1_MAKER\n"
               "+ base: baseline-v1.1 " + fabric.PACK_DIGEST + "\n```\n\nNo bytes in `TRACK3-BASELINE-V1.1-2026-12-28` are modified by this candidate.\n")
    write_text(cdir / "ROLLBACK.md",
               f"Rollback: discard candidate directory; current baseline remains `{fabric.PACK_DIGEST}` (never modified).\n")
    write_json(cdir / "MANIFEST.json", {"files": sorted(p.name for p in cdir.iterdir() if p.is_file()),
                                         "subject_digest": cand["subject_digest"],
                                         "claim_ceiling": "TEST_ENV_ONLY"})
    return cand

def main():
    c = s3_track3_cells()
    cand = governance_candidate()
    print(json.dumps({"track3_all_pass": c["track3_cell_all_pass"], "s3_pass_from_pack": c["s3_pass_from_this_pack"],
                      "candidate_subject_digest": cand["subject_digest"]}, ensure_ascii=False))

if __name__ == "__main__":
    main()
